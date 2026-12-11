"""AI feature schemas: API requests/responses and the structured outputs requested from the model."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.category import CategoryBrief
from app.schemas.user import UserBrief

WritingAction = Literal["summarize", "improve", "draft"]


# --------------------------------------------------------------------- API requests
class SuggestMetadataRequest(BaseModel):
    title: str = Field(default="", max_length=200)
    content: str = Field(min_length=1, max_length=200_000)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Write some content before asking for suggestions")
        return value


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500, examples=["How do I request VPN access?"])

    @field_validator("question")
    @classmethod
    def _question(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 3:
            raise ValueError("Question must have at least 3 characters")
        return value


class WriteRequest(BaseModel):
    action: WritingAction
    text: str = Field(min_length=1, max_length=50_000)
    title: str | None = Field(default=None, max_length=200)

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text cannot be empty")
        return value


# --------------------------------------------------------------------- API responses
class AIStatusOut(BaseModel):
    enabled: bool


class TagSuggestion(BaseModel):
    name: str
    existing: bool


class MetadataSuggestionOut(BaseModel):
    tags: list[TagSuggestion]
    category: CategoryBrief | None
    reason: str


class AskSource(BaseModel):
    id: int
    title: str
    excerpt: str
    # Added for source transparency (Phase 8): which category/author backs each cited article.
    category: CategoryBrief | None = None
    author: UserBrief | None = None


class AskOut(BaseModel):
    answered: bool
    answer: str
    sources: list[AskSource]
    # True when the answer came from a deterministic DB lookup or static app-knowledge answer
    # instead of the LLM (counts, category listings, "how does X work" questions).
    grounded_by: Literal["database", "application", "articles"] = "articles"


class AssistantAskOut(AskOut):
    """Ask the Wiki for the AI Assistant panel: AskOut plus explanation and related documents."""

    # How the cited articles support the answer ("Explain answers").
    explanation: str = ""
    # Further reading suggested from the cited sources (search-engine similarity, no LLM call).
    related: list[AskSource] = []
    # Articles retrieved for the model's context (RAG transparency), with retrieval scores.
    retrieved: list[AskSource] = []


class WriteOut(BaseModel):
    action: WritingAction
    text: str


# --------------------------------------------------------------------- model outputs
class ChangeSummaryOutput(BaseModel):
    summary: str


class MetadataOutput(BaseModel):
    tags: list[str]
    category: str | None
    reason: str


class AnswerOutput(BaseModel):
    answered: bool
    answer: str
    source_ids: list[int]


class ExplainedAnswerOutput(AnswerOutput):
    explanation: str


class ArticleSummaryOutput(BaseModel):
    summary: str
    key_points: list[str]


class DraftOutput(BaseModel):
    title: str
    content: str
    tags: list[str]


class GapSuggestionOutput(BaseModel):
    title: str
    reason: str
    outline: list[str]
    category: str | None = None


class GapSuggestionsOutput(BaseModel):
    suggestions: list[GapSuggestionOutput]


class WritingOutput(BaseModel):
    text: str


# --------------------------------------------------------------------- enterprise AI assistant
class ArticleSummaryOut(BaseModel):
    article_id: int
    summary: str
    key_points: list[str]


class DraftRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=300, examples=["Rotating database credentials"])
    template_key: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("topic")
    @classmethod
    def _topic(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 3:
            raise ValueError("Describe the topic in a few words")
        return value


class DraftOut(BaseModel):
    title: str
    content: str
    tags: list[str]
    template_key: str | None


class GapSuggestion(BaseModel):
    title: str
    reason: str
    outline: list[str]
    category: CategoryBrief | None = None


class GapSuggestionsOut(BaseModel):
    suggestions: list[GapSuggestion]
