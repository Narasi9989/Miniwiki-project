"""Tag schemas."""

from pydantic import BaseModel


class TagOut(BaseModel):
    id: int
    name: str
    article_count: int
