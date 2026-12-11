"""Line based diff used to compare article versions."""

import difflib
from dataclasses import dataclass
from typing import Literal

DiffType = Literal["added", "removed", "unchanged"]


@dataclass(slots=True)
class DiffLine:
    type: DiffType
    text: str
    old_line: int | None
    new_line: int | None


@dataclass(slots=True)
class DiffResult:
    lines: list[DiffLine]
    added: int
    removed: int
    similarity: float


def compute_line_diff(old: str, new: str) -> DiffResult:
    old_lines = (old or "").splitlines()
    new_lines = (new or "").splitlines()
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)

    lines: list[DiffLine] = []
    added = removed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                lines.append(DiffLine("unchanged", old_lines[i1 + offset], i1 + offset + 1, j1 + offset + 1))
            continue
        if tag in ("replace", "delete"):
            for i in range(i1, i2):
                lines.append(DiffLine("removed", old_lines[i], i + 1, None))
                removed += 1
        if tag in ("replace", "insert"):
            for j in range(j1, j2):
                lines.append(DiffLine("added", new_lines[j], None, j + 1))
                added += 1

    return DiffResult(lines=lines, added=added, removed=removed, similarity=round(matcher.ratio() * 100, 1))
