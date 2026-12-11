"""Text helpers."""

import re

_MARKDOWN_TOKENS = re.compile(r"(```.*?```)|[#>*_`~\[\]()|-]", re.DOTALL)
_WHITESPACE = re.compile(r"\s+")
_TAG_ALLOWED = re.compile(r"^[a-z0-9][a-z0-9 .+#_-]*$")


def make_excerpt(content: str, length: int = 180) -> str:
    """Return a plain text preview of markdown content."""
    plain = _MARKDOWN_TOKENS.sub(" ", content or "")
    plain = _WHITESPACE.sub(" ", plain).strip()
    if len(plain) <= length:
        return plain
    return plain[:length].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def normalize_tag(name: str) -> str:
    return _WHITESPACE.sub(" ", name.strip().lower())


def is_valid_tag(name: str) -> bool:
    return bool(_TAG_ALLOWED.match(name)) and 1 <= len(name) <= 40


def validate_password_strength(password: str) -> str:
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must contain at least one letter and one number")
    return password
