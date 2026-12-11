"""AI features: change summaries, tag/category suggestions, Ask the Wiki and writing help.

All article access goes through ``ArticleService`` so the caller's existing permissions apply
(viewers only ever reach published articles).
"""

import re
import time
from html import escape

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.ai import intent, prompts
from app.ai.provider import AIProvider
from app.core.exceptions import AIDisabledException, AIServiceException
from app.core.logging_config import get_logger
from app.database.session import SessionLocal
from app.models.article import Article, ArticleVersion
from app.models.user import User
from app.repositories.ai_log_repository import AIQueryLogRepository
from app.repositories.article_repository import ArticleFilter, ArticleRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.tag_repository import TagRepository
from app.repositories.user_repository import UserRepository
from app.repositories.version_repository import VersionRepository
from app.content.templates import BY_KEY as TEMPLATES_BY_KEY
from app.core.exceptions import BadRequestException
from app.schemas.ai import (
    AnswerOutput,
    ArticleSummaryOut,
    ArticleSummaryOutput,
    AskOut,
    AskSource,
    AssistantAskOut,
    DraftOut,
    ExplainedAnswerOutput,
    DraftOutput,
    DraftRequest,
    GapSuggestion,
    GapSuggestionsOut,
    GapSuggestionsOutput,
    ChangeSummaryOutput,
    MetadataOutput,
    MetadataSuggestionOut,
    TagSuggestion,
    WriteOut,
    WriteRequest,
    WritingOutput,
)
from app.schemas.category import CategoryBrief
from app.schemas.user import UserBrief
from app.services.article_service import ArticleService
from app.utils.diff import compute_line_diff
from app.utils.text import is_valid_tag, normalize_tag

logger = get_logger(__name__)

# Prompt size limits (characters). Inputs above these are cut with an explicit marker.
MAX_DIFF_CHARS = 30_000
MAX_DRAFT_CHARS = 30_000
MAX_ARTICLE_CHARS = 12_000
MAX_SUGGESTED_TAGS = 6
SUMMARY_MAX_LENGTH = 500

# Ask the Wiki retrieval
MAX_SEARCH_TERMS = 8
RESULTS_PER_TERM = 10
MAX_CONTEXT_ARTICLES = 5
MAX_LISTED_ARTICLES = 20
NO_MATCH_ANSWER = "I could not find this information in the available wiki articles."

# Retrieval scoring priorities (Phase 3): title > category > tag > plain content match.
SCORE_TITLE_MATCH = 5
SCORE_CATEGORY_MATCH = 4
SCORE_TAG_MATCH = 3
SCORE_CONTENT_MATCH = 1

_WORD = re.compile(r"[a-z0-9][a-z0-9.+#_-]*")
_STOPWORDS = frozenset(
    """a about after all also am an and any are as at be been before being but by can could did do does
    doing for from get got had has have how i if in into is it its just me my need of on or our should so
    some than that the their them then there these they this those to up us use used using was we were what
    when where which who whom why will with would you your please tell know explain find want""".split()
)


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n[... truncated ...]"


def extract_search_terms(question: str) -> list[str]:
    """Keywords from a natural-language question, for the existing keyword search."""
    terms: list[str] = []
    for word in _WORD.findall(question.lower()):
        word = word.strip(".-_")
        if len(word) < 2 or word in _STOPWORDS or word in terms:
            continue
        terms.append(word)
    return terms[:MAX_SEARCH_TERMS]


def format_diff_for_prompt(old_title: str, old_content: str, new_title: str, new_content: str) -> str:
    parts: list[str] = []
    if old_title != new_title:
        parts.append(f"Title: {old_title!r} -> {new_title!r}")
    diff = compute_line_diff(old_content, new_content)
    changed = [("+ " if line.type == "added" else "- ") + line.text for line in diff.lines if line.type != "unchanged"]
    if changed:
        parts.append("Content lines removed (-) and added (+):\n" + "\n".join(changed))
    return _clip("\n\n".join(parts) or "No textual change.", MAX_DIFF_CHARS)


class AIService:
    def __init__(self, db: Session, provider: AIProvider | None) -> None:
        self.db = db
        self._provider = provider
        self.usage_log = AIQueryLogRepository(db)

    @property
    def provider(self) -> AIProvider:
        if self._provider is None:
            raise AIDisabledException("AI features are disabled on this server.")
        return self._provider

    @property
    def enabled(self) -> bool:
        return self._provider is not None

    def _log_usage(self, user: User, feature: str) -> None:
        """Best-effort usage tracking for the dashboard's AI-usage widget; never blocks the feature."""
        try:
            self.usage_log.log(user.id, feature)
            self.db.commit()
        except Exception:  # noqa: BLE001
            self.db.rollback()
            logger.warning("Failed to record AI usage log (user=%s feature=%s)", user.id, feature, exc_info=True)

    # ------------------------------------------------------------ change summaries
    def summarize_change(self, old_title: str, old_content: str, new_title: str, new_content: str) -> str:
        diff = format_diff_for_prompt(old_title, old_content, new_title, new_content)
        result = self.provider.generate(
            system=prompts.CHANGE_SUMMARY_SYSTEM,
            prompt=f"<diff>\n{diff}\n</diff>",
            output=ChangeSummaryOutput,
            effort="low",
            max_tokens=2000,
        )
        summary = " ".join(result.summary.split())
        return summary[:SUMMARY_MAX_LENGTH]

    # ------------------------------------------------------------ tags & category
    def suggest_metadata(self, title: str, content: str, user: User) -> MetadataSuggestionOut:
        categories = [category for category, _count in CategoryRepository(self.db).list_with_counts()]
        existing_tags = [tag.name for tag, _count in TagRepository(self.db).list_with_counts(limit=200)]

        prompt = (
            f"Existing categories: {', '.join(c.name for c in categories) or '(none)'}\n"
            f"Existing tags: {', '.join(existing_tags) or '(none)'}\n\n"
            f"<draft>\nTitle: {title.strip() or '(untitled)'}\n\n{_clip(content, MAX_DRAFT_CHARS)}\n</draft>"
        )
        result = self.provider.generate(
            system=prompts.METADATA_SYSTEM, prompt=prompt, output=MetadataOutput, effort="low", max_tokens=2000
        )

        known_tags = set(existing_tags)
        tags: list[TagSuggestion] = []
        for raw in result.tags:
            name = normalize_tag(raw)
            if not is_valid_tag(name) or any(t.name == name for t in tags):
                continue
            tags.append(TagSuggestion(name=name, existing=name in known_tags))
            if len(tags) == MAX_SUGGESTED_TAGS:
                break

        # Only ever suggest a category that already exists (creating one is an admin action).
        wanted = (result.category or "").strip().lower()
        match = next((c for c in categories if c.name.lower() == wanted), None)
        self._log_usage(user, "suggest-metadata")
        return MetadataSuggestionOut(
            tags=tags,
            category=CategoryBrief.model_validate(match) if match else None,
            reason=" ".join(result.reason.split())[:300],
        )

    # ------------------------------------------------------------ Ask the Wiki
    @staticmethod
    def _to_ask_source(article: Article) -> AskSource:
        """Attach category/author to every cited source for transparency (Phase 8)."""
        return AskSource(
            id=article.id,
            title=article.title,
            excerpt=article.excerpt,
            category=CategoryBrief.model_validate(article.category) if article.category else None,
            author=UserBrief.model_validate(article.author),
        )

    @staticmethod
    def _score_match(term: str, item) -> int:
        """Weighted relevance for one matched keyword against one candidate (Phase 3 priorities)."""
        term_l = term.lower()
        if term_l in item.title.lower():
            return SCORE_TITLE_MATCH
        if item.category and term_l in item.category.name.lower():
            return SCORE_CATEGORY_MATCH
        if any(term_l in tag.lower() for tag in item.tags):
            return SCORE_TAG_MATCH
        return SCORE_CONTENT_MATCH

    def find_relevant_articles(self, question: str, user: User) -> list[tuple[Article, int]]:
        """Rank articles from the existing keyword search: title > category > tag > content match,
        with a small recency tie-breaker (Phase 3). Returns (article, score) pairs, most relevant first.
        """
        articles = ArticleService(self.db)
        scores: dict[int, int] = {}
        last_updated: dict[int, float] = {}
        for term in extract_search_terms(question):
            page = articles.list_articles(
                ArticleFilter(keyword=term),
                page=1,
                size=RESULTS_PER_TERM,
                sort_by="updated_at",
                sort_order="desc",
                user=user,
            )
            for item in page.items:
                scores[item.id] = scores.get(item.id, 0) + self._score_match(term, item)
                last_updated[item.id] = max(last_updated.get(item.id, 0), item.updated_at.timestamp())

        # Priority 5: among equally-scored articles, the most recently updated ranks first.
        ranked = sorted(scores, key=lambda article_id: (-scores[article_id], -last_updated[article_id]))
        top_ids = ranked[:MAX_CONTEXT_ARTICLES]
        # RAG supplement: when keyword matching finds fewer than MAX_CONTEXT_ARTICLES, add hybrid
        # (BM25 + semantic/similarity) hits so paraphrased questions still retrieve context.
        if len(top_ids) < MAX_CONTEXT_ARTICLES:
            from app.services.search_service import SearchService  # noqa: PLC0415 - avoid import cycle

            for article_id, score in SearchService(self.db).retrieve_for_question(question, user, MAX_CONTEXT_ARTICLES):
                if article_id not in scores and len(top_ids) < MAX_CONTEXT_ARTICLES and score > 0.15:
                    top_ids.append(article_id)
                    scores[article_id] = SCORE_CONTENT_MATCH
        # Re-load each article through the permission-checked accessor before reading its content.
        return [(articles.get_visible_article(article_id, user), scores[article_id]) for article_id in top_ids]

    def _deterministic_db_answer(self, question: str, user: User) -> AskOut | None:
        """Phase 4/5: counts and category/status article listings, computed from the database so
        numbers and titles are never guessed by the model.
        """
        categories = [c for c, _count in CategoryRepository(self.db).list_with_counts()] if intent.looks_like_db_question(question) else []
        db_intent = intent.detect_db_intent(question, categories)
        if db_intent is None:
            return None

        if db_intent.subject != "article":
            totals = {
                "category": lambda: CategoryRepository(self.db).count(),
                "user": lambda: UserRepository(self.db).count(),
                "tag": lambda: TagRepository(self.db).count(),
                "version": lambda: VersionRepository(self.db).count(),
            }
            total = totals[db_intent.subject]()
            noun = {"category": "categories", "user": "users", "tag": "tags", "version": "article versions"}[
                db_intent.subject
            ]
            logger.info("Ask the Wiki (user %s): deterministic DB count - %s=%d", user.id, noun, total)
            return AskOut(answered=True, answer=f"There are {total} {noun}.", sources=[], grounded_by="database")

        allowed = ArticleService.visible_statuses(user)
        filters = ArticleFilter(
            status=db_intent.status,
            category_id=db_intent.category.id if db_intent.category else None,
            allowed_statuses=allowed,
        )
        repo = ArticleRepository(self.db)
        total = repo.count_matching(filters)

        if db_intent.category and db_intent.status:
            scope_desc = f"{db_intent.status.value.title()} articles in {db_intent.category.name}"
        elif db_intent.category:
            scope_desc = f"articles in {db_intent.category.name}"
        elif db_intent.status:
            scope_desc = f"{db_intent.status.value.title()} articles"
        else:
            scope_desc = "articles"

        # Enumerate titles whenever the question names a category/status, or explicitly asks for a list -
        # matches the reported bug: "how many HR articles" should name them, not just guess a number.
        show_list = bool(db_intent.category or db_intent.status or db_intent.wants_list) and total > 0
        matches = repo.find_matching(filters, limit=MAX_LISTED_ARTICLES) if show_list else []

        if show_list:
            lines = "\n".join(f"{i + 1}. {a.title}" for i, a in enumerate(matches))
            answer = f"There are {total} {scope_desc}:\n\n{lines}"
        else:
            answer = f"There are {total} {scope_desc}."

        logger.info(
            "Ask the Wiki (user %s): deterministic DB count - %s total=%d category=%s status=%s",
            user.id,
            scope_desc,
            total,
            db_intent.category.name if db_intent.category else None,
            db_intent.status.value if db_intent.status else None,
        )
        return AskOut(
            answered=True,
            answer=answer,
            sources=[self._to_ask_source(a) for a in matches[:MAX_CONTEXT_ARTICLES]],
            grounded_by="database",
        )

    def ask(self, question: str, user: User) -> AskOut:
        """Ask the Wiki (stable contract used by the dashboard widget and /ai/ask)."""
        detailed = self._ask(question, user, explain=False)
        self._log_question(user, question, detailed.answered, len(detailed.sources))
        return AskOut(
            answered=detailed.answered,
            answer=detailed.answer,
            sources=detailed.sources,
            grounded_by=detailed.grounded_by,
        )

    def _log_question(self, user: User, question: str, answered: bool, sources: int) -> None:
        from app.services.search_service import SearchService  # noqa: PLC0415

        SearchService(self.db).log_search(user, question, sources if answered else 0, source="ask")

    def _related_sources(self, source_ids: list[int], user: User, limit: int = 4) -> list[AskSource]:
        from app.services.search_service import SearchService  # noqa: PLC0415

        seen = set(source_ids)
        related: list[AskSource] = []
        search = SearchService(self.db)
        for source_id in source_ids[:2]:
            for item in search.related(source_id, user, limit=limit):
                if item.article.id in seen:
                    continue
                seen.add(item.article.id)
                related.append(
                    AskSource(
                        id=item.article.id,
                        title=item.article.title,
                        excerpt=item.article.excerpt,
                        category=item.article.category,
                        author=item.article.author,
                    )
                )
        return related[:limit]

    def ask_detailed(self, question: str, user: User) -> AssistantAskOut:
        result = self._ask(question, user, explain=True)
        self._log_question(user, question, result.answered, len(result.sources))
        if result.answered and result.sources:
            result.related = self._related_sources([s.id for s in result.sources], user)
        return result

    def _ask(self, question: str, user: User, *, explain: bool) -> AssistantAskOut:
        started = time.perf_counter()
        provider = self.provider  # fail fast when disabled, before touching any content
        self._log_usage(user, "ask")

        # Phase 5: pure data questions never go through the LLM.
        db_answer = self._deterministic_db_answer(question, user)
        if db_answer is not None:
            logger.info("Ask the Wiki (user %s): answered from database in %.0fms", user.id, (time.perf_counter() - started) * 1000)
            return AssistantAskOut(**db_answer.model_dump())

        # Phase 6: questions about the application itself (roles, versioning, search, ...) are static facts.
        app_answer = intent.app_knowledge_answer(question)
        if app_answer is not None:
            logger.info("Ask the Wiki (user %s): answered from application knowledge in %.0fms", user.id, (time.perf_counter() - started) * 1000)
            return AssistantAskOut(answered=True, answer=app_answer, sources=[], grounded_by="application")

        scored = self.find_relevant_articles(question, user)
        candidates = [article for article, _score in scored]
        logger.info(
            "Ask the Wiki (user %s): question=%r retrieved=%s",
            user.id,
            question,
            [(a.id, a.title, score) for a, score in scored],
        )
        if not candidates:
            logger.info("Ask the Wiki (user %s): no relevant articles found", user.id)
            return AssistantAskOut(answered=False, answer=NO_MATCH_ANSWER, sources=[])

        context = "\n\n".join(
            f'<article id="{a.id}" title="{escape(a.title)}">\n{_clip(a.content, MAX_ARTICLE_CHARS)}\n</article>'
            for a in candidates
        )
        prompt = f"{context}\n\nQuestion: {question}"
        logger.debug("Ask the Wiki (user %s): prompt sent to model (%d chars)", user.id, len(prompt))
        result = provider.generate(
            system=prompts.ASK_SYSTEM + (prompts.ASK_EXPLAIN_RULE if explain else ""),
            prompt=prompt,
            output=ExplainedAnswerOutput if explain else AnswerOutput,
            effort="medium",
            max_tokens=4000,
        )
        logger.debug("Ask the Wiki (user %s): raw model response=%r", user.id, result)

        by_article = {a.id: a for a in candidates}
        # Keep only ids of articles we actually supplied (and the user can read).
        source_ids = list(dict.fromkeys(i for i in result.source_ids if i in by_article))
        answered = result.answered and bool(source_ids)
        sources = [self._to_ask_source(by_article[i]) for i in source_ids] if answered else []
        answer = result.answer.strip() if result.answer.strip() else NO_MATCH_ANSWER
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "Ask the Wiki (user %s): %d candidates, answered=%s, sources=%s, took %.0fms",
            user.id,
            len(candidates),
            answered,
            source_ids,
            elapsed_ms,
        )
        return AssistantAskOut(
            answered=answered,
            answer=answer,
            sources=sources,
            grounded_by="articles",
            explanation=" ".join(getattr(result, "explanation", "").split())[:600] if answered else "",
            retrieved=[self._to_ask_source(a) for a in candidates],
        )

    # ------------------------------------------------------------ writing help
    def write(self, data: WriteRequest, user: User) -> WriteOut:
        title = f"Article title: {data.title.strip()}\n" if data.title and data.title.strip() else ""
        result = self.provider.generate(
            system=prompts.WRITING_SYSTEM,
            prompt=f"{prompts.WRITING_TASKS[data.action]}\n\n{title}<text>\n{data.text}\n</text>",
            output=WritingOutput,
            effort="medium",
            max_tokens=16000,
        )
        text = result.text.strip()
        if not text:
            raise AIServiceException("The AI returned an empty result. Please try again.")
        self._log_usage(user, f"write:{data.action}")
        return WriteOut(action=data.action, text=text)


class AssistantFeatures:
    """AI Assistant panel features beyond Q&A: summaries, drafts and knowledge-gap recommendations."""

    def __init__(self, service: "AIService") -> None:
        self.service = service
        self.db = service.db

    def summarize_article(self, article_id: int, user: User) -> ArticleSummaryOut:
        provider = self.service.provider
        article = ArticleService(self.db).get_visible_article(article_id, user)
        result = provider.generate(
            system=prompts.ARTICLE_SUMMARY_SYSTEM,
            prompt=f'<article title="{escape(article.title)}">\n{_clip(article.content, MAX_DRAFT_CHARS)}\n</article>',
            output=ArticleSummaryOutput,
            effort="low",
            max_tokens=2000,
        )
        self.service._log_usage(user, "summarize-article")  # noqa: SLF001
        points = [" ".join(p.split()) for p in result.key_points if p.strip()][:6]
        return ArticleSummaryOut(article_id=article.id, summary=result.summary.strip(), key_points=points)

    def draft(self, data: DraftRequest, user: User) -> DraftOut:
        provider = self.service.provider
        template = None
        if data.template_key:
            template = TEMPLATES_BY_KEY.get(data.template_key)
            if template is None:
                raise BadRequestException(f"Unknown template '{data.template_key}'")
        parts = [f"Topic: {data.topic}"]
        if template:
            parts.append(f"Template: {template.name}\n<text>\n{template.content}\n</text>")
        if data.notes:
            parts.append(f"Author notes:\n<text>\n{_clip(data.notes, MAX_DRAFT_CHARS)}\n</text>")
        result = provider.generate(
            system=prompts.DRAFT_SYSTEM,
            prompt="\n\n".join(parts),
            output=DraftOutput,
            effort="medium",
            max_tokens=16000,
        )
        content = result.content.strip()
        if not content:
            raise AIServiceException("The AI returned an empty draft. Please try again.")
        tags: list[str] = []
        for raw in [*result.tags, *(template.tags if template else [])]:
            name = normalize_tag(raw)
            if is_valid_tag(name) and name not in tags:
                tags.append(name)
        self.service._log_usage(user, "draft")  # noqa: SLF001
        return DraftOut(
            title=" ".join(result.title.split())[:200] or data.topic[:200],
            content=content,
            tags=tags[:MAX_SUGGESTED_TAGS],
            template_key=template.key if template else None,
        )

    def gap_suggestions(self, user: User) -> GapSuggestionsOut:
        from app.services.analytics_service import AnalyticsService  # noqa: PLC0415

        provider = self.service.provider
        gaps = AnalyticsService(self.db).knowledge_gaps()
        categories = [c for c, _count in CategoryRepository(self.db).list_with_counts()]
        titles = [a.title for a in ArticleRepository(self.db).find_matching(ArticleFilter(), limit=300)]
        searches = "\n".join(f"- {g.query} ({g.count}x)" for g in gaps.failed_searches) or "(none)"
        questions = "\n".join(f"- {g.query} ({g.count}x)" for g in gaps.unanswered_questions) or "(none)"
        thin = ", ".join(f"{c.name} ({c.published} published)" for c in gaps.thin_categories) or "(none)"
        prompt = (
            f"<searches>\n{searches}\n</searches>\n<questions>\n{questions}\n</questions>\n"
            f"Thin categories: {thin}\n"
            f"Existing categories: {', '.join(c.name for c in categories) or '(none)'}\n"
            f"Existing article titles:\n" + "\n".join(f"- {t}" for t in titles)
        )
        result = provider.generate(
            system=prompts.GAPS_SYSTEM, prompt=prompt, output=GapSuggestionsOutput, effort="medium", max_tokens=4000
        )
        by_name = {c.name.lower(): c for c in categories}
        suggestions = []
        for item in result.suggestions[:6]:
            match = by_name.get((item.category or "").strip().lower())
            suggestions.append(
                GapSuggestion(
                    title=" ".join(item.title.split())[:200],
                    reason=" ".join(item.reason.split())[:300],
                    outline=[" ".join(o.split())[:120] for o in item.outline if o.strip()][:8],
                    category=CategoryBrief.model_validate(match) if match else None,
                )
            )
        self.service._log_usage(user, "knowledge-gaps")  # noqa: SLF001
        return GapSuggestionsOut(suggestions=suggestions)


def generate_change_summary(
    provider: AIProvider,
    version_id: int,
    default_summary: str,
    old_title: str,
    old_content: str,
    new_title: str,
    new_content: str,
) -> None:
    """Background task: replace a version's default summary with an AI one.

    Runs after the save has been committed. Any failure keeps the default summary, so saving an
    article never depends on the AI service.
    """
    db = SessionLocal()
    try:
        summary = AIService(db, provider).summarize_change(old_title, old_content, new_title, new_content)
        if not summary:
            return
        # Only overwrite the auto-generated default, never a summary someone typed meanwhile.
        db.execute(
            update(ArticleVersion)
            .where(ArticleVersion.id == version_id, ArticleVersion.change_summary == default_summary)
            .values(change_summary=summary)
        )
        db.commit()
    except AIServiceException as exc:  # already logged by the provider
        db.rollback()
        logger.warning("AI change summary skipped for version %s (%s); keeping default", version_id, exc.message)
    except Exception:  # noqa: BLE001 - a failed summary must never surface as an error
        db.rollback()
        logger.warning("AI change summary failed for version %s; keeping default", version_id, exc_info=True)
    finally:
        db.close()
