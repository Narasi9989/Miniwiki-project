"""Deterministic (non-LLM) understanding for 'Ask the Wiki'.

Two kinds of questions must never be answered by the model, because the model can only guess at them
and guessing is exactly how hallucinated counts and titles happen:

1. Database-aware questions ("how many ... articles/categories/users exist?", "list the HR articles") -
   these have one correct answer that lives in the database, so we compute it directly.
2. Application-knowledge questions ("what is Mini Wiki?", "who can publish articles?") - these describe
   this application's own features/permissions, which are fixed facts, not wiki content.

Both are tried before the RAG pipeline in ``AIService.ask`` and only fall through to the LLM when neither
matches, so normal "about our VPN policy" style questions are unaffected.
"""

import re
from dataclasses import dataclass

from app.models.category import Category
from app.models.enums import ArticleStatus

# --------------------------------------------------------------------- database-aware questions

_COUNT_RE = re.compile(r"\bhow many\b|\bnumber of\b|\bcount of\b|\btotal number\b")
_LIST_RE = re.compile(r"\b(list|show me|show all|enumerate|which|what are)\b")

# Order matters: checked top to bottom, first match wins (e.g. "revision" before generic "version").
_SUBJECT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("version", ("version", "revision")),
    ("article", ("article",)),
    ("category", ("categor",)),
    ("tag", ("tag",)),
    ("user", ("user", "account")),
)

_STATUS_KEYWORDS: tuple[tuple[ArticleStatus, tuple[str, ...]], ...] = (
    (ArticleStatus.DRAFT, ("draft",)),
    (ArticleStatus.PUBLISHED, ("publish",)),
    (ArticleStatus.ARCHIVED, ("archiv",)),
)


@dataclass(slots=True)
class DbIntent:
    """What a question is asking the database for, once detected."""

    subject: str  # "article" | "category" | "user" | "tag" | "version"
    wants_list: bool  # True for "list the HR articles", False for "how many HR articles"
    status: ArticleStatus | None = None
    category: Category | None = None


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def looks_like_db_question(question: str) -> bool:
    """Cheap pre-check so callers only hit the database for candidate categories when it matters."""
    lowered = question.lower()
    return bool(_COUNT_RE.search(lowered) or _LIST_RE.search(lowered))


def detect_status(question: str) -> ArticleStatus | None:
    lowered = question.lower()
    for status, keywords in _STATUS_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return status
    return None


def detect_category(question: str, categories: list[Category]) -> Category | None:
    """Best matching category for a question, by whole-word overlap with the category name.

    "HR articles" matches "HR & People" because "hr" is one of its words; an exact substring match of
    the full category name scores higher than a partial word match.
    """
    q_tokens = _tokens(question)
    lowered = question.lower()
    best: tuple[int, Category] | None = None
    for category in categories:
        name_lower = category.name.lower()
        if name_lower in lowered:
            score = 100 + len(name_lower)  # exact phrase match always wins
        else:
            name_tokens = _tokens(category.name)
            overlap = {t for t in name_tokens if len(t) >= 2} & q_tokens
            if not overlap:
                continue
            score = len(overlap)
        if best is None or score > best[0]:
            best = (score, category)
    return best[1] if best else None


def detect_db_intent(question: str, categories: list[Category]) -> DbIntent | None:
    """Parse a database-aware question, or ``None`` when the question is not about counting/listing records."""
    lowered = question.lower()
    is_count = bool(_COUNT_RE.search(lowered))
    is_list = bool(_LIST_RE.search(lowered))
    if not is_count and not is_list:
        return None

    subject = next((name for name, keywords in _SUBJECT_KEYWORDS if any(k in lowered for k in keywords)), None)
    if subject is None:
        return None
    # "list the HR articles" and "how many HR articles" are both only meaningful for articles.
    if subject != "article" and is_list and not is_count:
        return None

    return DbIntent(
        subject=subject,
        wants_list=is_list,
        status=detect_status(question) if subject == "article" else None,
        category=detect_category(question, categories) if subject == "article" else None,
    )


# --------------------------------------------------------------------- application-knowledge questions

# (trigger phrases, answer). Checked in order; the first question whose phrases all appear in the
# (lowercased) question wins. Keep phrasing accurate to the real permissions/workflow in this codebase -
# this is read by users as ground truth about the application.
_APP_KNOWLEDGE: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("what is mini wiki", "what's mini wiki", "what is this app", "about mini wiki"),
        "Mini Wiki is an internal knowledge base portal for creating, organising, versioning and "
        "searching team articles, with role based access for Admins, Editors and Viewers.",
    ),
    (
        ("how do i create an article", "how to create an article", "how can i create an article"),
        "Admins and Editors can create an article from **Articles → New Article** (or the sidebar "
        "\"New Article\" link): give it a title, Markdown content, an optional category and tags, then "
        "save it as Draft or Published.",
    ),
    (
        ("how do version histories work", "how does version history work", "how do versions work", "how does versioning work"),
        "Every time an article's title or content is saved, the previous text is stored as a new "
        "version with the editor, timestamp and a change summary (written by you, or by AI if you "
        "leave it blank). Open **Version history** on an article to see every version, compare any two "
        "versions side by side, or restore an older version (which saves the current text as a new "
        "version first).",
    ),
    (
        ("who can publish articles", "who publishes articles", "who is allowed to publish"),
        "Admins and Editors can publish articles (set their status to Published). Viewers can only read "
        "published articles.",
    ),
    (
        ("who can manage categories", "who manages categories", "who creates categories"),
        "Only Admins can create, rename or delete categories.",
    ),
    (
        ("difference between admin and editor", "admin vs editor", "admin or editor"),
        "Editors can create, edit and publish articles and view version history. Admins can do "
        "everything Editors can, plus manage categories, manage users (including changing roles), "
        "archive or delete articles, and edit articles that are already archived.",
    ),
    (
        ("how does article restoration work", "how do i restore an article", "how does restore work"),
        "From an article's **Version history**, open any past version and choose **Restore**. This "
        "copies that version's title and content back onto the article and saves the *current* text as "
        "a new version first, so nothing is ever lost - restoring is just another edit.",
    ),
    (
        ("how does search work", "how do i search"),
        "Search (and the Articles list filters) matches your keyword against article titles, content, "
        "tags and category names, and viewers only ever see Published articles in results.",
    ),
    (
        ("how does ask the wiki work", "what is ask the wiki"),
        "Ask the Wiki finds the articles you have access to that are most relevant to your question "
        "(by title, category, tag and content match), then answers strictly from those articles - never "
        "from outside knowledge. Pure data questions, like article/category/user counts, are answered "
        "directly from the database instead of the AI model, so numbers are always accurate.",
    ),
)


def app_knowledge_answer(question: str) -> str | None:
    lowered = " ".join(question.lower().split())
    for phrases, answer in _APP_KNOWLEDGE:
        if any(phrase in lowered for phrase in phrases):
            return answer
    return None
