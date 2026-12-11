"""Workspace settings (Admin panel) stored as JSON values in ``workspace_settings``.

These settings change real behaviour:
* ``require_review_to_publish`` - editors cannot publish directly; an approved review publishes.
* ``editors_can_approve``       - editors may approve reviews (otherwise only admins).
* ``allow_self_review``         - authors may pick themselves as reviewer.
* ``stale_after_days``          - Knowledge Health "stale" threshold.
* ``health_alert_threshold``    - a health scan below this score notifies admins.
"""

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.system import WorkspaceSetting
from app.models.user import User
from app.schemas.admin import WorkspaceSettingsOut, WorkspaceSettingsUpdate

DEFAULTS: dict[str, Any] = WorkspaceSettingsOut().model_dump()

# Internal flags (not part of the editable settings schema)
INTERNAL_PREFIX = "_"


class WorkspaceService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _raw(self) -> dict[str, Any]:
        rows = self.db.scalars(select(WorkspaceSetting)).all()
        values: dict[str, Any] = {}
        for row in rows:
            try:
                values[row.key] = json.loads(row.value)
            except ValueError:
                continue
        return values

    def get(self) -> WorkspaceSettingsOut:
        stored = {k: v for k, v in self._raw().items() if k in DEFAULTS}
        return WorkspaceSettingsOut(**{**DEFAULTS, **stored})

    def update(self, data: WorkspaceSettingsUpdate, user: User) -> WorkspaceSettingsOut:
        for key, value in data.model_dump(exclude_unset=True).items():
            if value is None:
                continue
            self._set(key, value, user.id)
        self.db.commit()
        return self.get()

    def _set(self, key: str, value: Any, user_id: int | None = None) -> None:
        row = self.db.get(WorkspaceSetting, key)
        encoded = json.dumps(value)
        if row is None:
            self.db.add(WorkspaceSetting(key=key, value=encoded, updated_by=user_id))
        else:
            row.value = encoded
            row.updated_by = user_id
        self.db.flush()

    # Internal one-off flags, e.g. "defaults seeded"
    def get_flag(self, name: str) -> bool:
        row = self.db.get(WorkspaceSetting, INTERNAL_PREFIX + name)
        return bool(row and json.loads(row.value))

    def set_flag(self, name: str) -> None:
        self._set(INTERNAL_PREFIX + name, True)
