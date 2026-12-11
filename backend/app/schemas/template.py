"""Knowledge template schemas."""

from pydantic import BaseModel

from app.content.templates import Template


class TemplateSummary(BaseModel):
    key: str
    name: str
    description: str
    icon: str
    category_hint: str
    tags: list[str]
    title_placeholder: str

    @classmethod
    def from_template(cls, t: Template) -> "TemplateSummary":
        return cls(
            key=t.key,
            name=t.name,
            description=t.description,
            icon=t.icon,
            category_hint=t.category_hint,
            tags=list(t.tags),
            title_placeholder=t.title_placeholder,
        )


class TemplateOut(TemplateSummary):
    content: str

    @classmethod
    def from_template(cls, t: Template) -> "TemplateOut":
        return cls(**TemplateSummary.from_template(t).model_dump(), content=t.content)
