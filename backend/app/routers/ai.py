"""AI controller: status, tag/category suggestions, Ask the Wiki and writing help."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.ai.diagnostics import check_ai_connection
from app.ai.provider import AIProvider, get_ai_provider
from app.ai.rate_limit import ai_rate_limit
from app.auth.dependencies import AdminUser, ContributorUser, CurrentUser
from app.core.exceptions import AIDisabledException
from app.database.session import get_db
from app.schemas.ai import (
    AIStatusOut,
    ArticleSummaryOut,
    AssistantAskOut,
    DraftOut,
    DraftRequest,
    GapSuggestionsOut,
    AskOut,
    AskRequest,
    MetadataSuggestionOut,
    SuggestMetadataRequest,
    WriteOut,
    WriteRequest,
)
from app.services.ai_service import AIService, AssistantFeatures

router = APIRouter(prefix="/ai", tags=["AI"])

AIProviderDep = Annotated[AIProvider | None, Depends(get_ai_provider)]


def get_ai_service(db: Annotated[Session, Depends(get_db)], provider: AIProviderDep) -> AIService:
    return AIService(db, provider)


def require_ai(provider: AIProviderDep) -> None:
    """Reject AI requests early (before rate limiting) when AI is disabled."""
    if provider is None:
        raise AIDisabledException("AI features are disabled on this server.")


AIServiceDep = Annotated[AIService, Depends(get_ai_service)]
# Declared as endpoint parameters *after* the user/role parameter, so FastAPI resolves them in this
# order: authentication and role check, then the AI-enabled check, then the rate limit.
AIEnabled = Annotated[None, Depends(require_ai)]
AIRateLimited = Annotated[None, Depends(ai_rate_limit)]


@router.get("/status", response_model=AIStatusOut, summary="Whether AI features are available")
def ai_status(_user: CurrentUser, provider: AIProviderDep) -> AIStatusOut:
    return AIStatusOut(enabled=provider is not None)


@router.get("/diagnostics", summary="Check the AI connection: Ollama reachable, models installed (Admin)")
def ai_diagnostics(_admin: AdminUser) -> dict:
    return check_ai_connection()


@router.post(
    "/suggest-metadata",
    response_model=MetadataSuggestionOut,
    summary="Suggest tags and a category for a draft (Admin/Editor)",
)
def suggest_metadata(
    payload: SuggestMetadataRequest,
    user: ContributorUser,
    _enabled: AIEnabled,
    _limit: AIRateLimited,
    service: AIServiceDep,
) -> MetadataSuggestionOut:
    return service.suggest_metadata(payload.title, payload.content, user)


@router.post("/ask", response_model=AskOut, summary="Ask the Wiki a question (answers use only articles you can read)")
def ask_the_wiki(
    payload: AskRequest, user: CurrentUser, _enabled: AIEnabled, _limit: AIRateLimited, service: AIServiceDep
) -> AskOut:
    return service.ask(payload.question, user)


@router.post("/write", response_model=WriteOut, summary="Summarize, improve or draft text (Admin/Editor)")
def writing_help(
    payload: WriteRequest, user: ContributorUser, _enabled: AIEnabled, _limit: AIRateLimited, service: AIServiceDep
) -> WriteOut:
    return service.write(payload, user)


# ---------------------------------------------------------------------- AI Assistant panel
@router.post(
    "/assistant/ask",
    response_model=AssistantAskOut,
    summary="Ask the Wiki with explanation, retrieved context and related documents",
)
def assistant_ask(
    payload: AskRequest, user: CurrentUser, _enabled: AIEnabled, _limit: AIRateLimited, service: AIServiceDep
) -> AssistantAskOut:
    return service.ask_detailed(payload.question, user)


@router.post("/articles/{article_id}/summarize", response_model=ArticleSummaryOut, summary="Summarize an article")
def summarize_article(
    article_id: Annotated[int, Path(ge=1)],
    user: CurrentUser,
    _enabled: AIEnabled,
    _limit: AIRateLimited,
    service: AIServiceDep,
) -> ArticleSummaryOut:
    return AssistantFeatures(service).summarize_article(article_id, user)


@router.post("/draft", response_model=DraftOut, summary="Generate an article draft, optionally from a template")
def generate_draft(
    payload: DraftRequest, user: ContributorUser, _enabled: AIEnabled, _limit: AIRateLimited, service: AIServiceDep
) -> DraftOut:
    return AssistantFeatures(service).draft(payload, user)


@router.post(
    "/knowledge-gaps", response_model=GapSuggestionsOut, summary="Recommend missing knowledge (Admin/Editor)"
)
def recommend_missing_knowledge(
    user: ContributorUser, _enabled: AIEnabled, _limit: AIRateLimited, service: AIServiceDep
) -> GapSuggestionsOut:
    return AssistantFeatures(service).gap_suggestions(user)
