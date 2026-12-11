"""Enumerations shared by models and schemas."""

import enum


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    EDITOR = "EDITOR"
    VIEWER = "VIEWER"


class ArticleStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    IN_REVIEW = "IN_REVIEW"
    PUBLISHED = "PUBLISHED"
    NEEDS_UPDATE = "NEEDS_UPDATE"
    ARCHIVED = "ARCHIVED"


class ReviewStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    CANCELLED = "CANCELLED"


class NotificationType(str, enum.Enum):
    REVIEW_REQUESTED = "REVIEW_REQUESTED"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_CHANGES_REQUESTED = "REVIEW_CHANGES_REQUESTED"
    ARTICLE_UPDATED = "ARTICLE_UPDATED"
    MENTION = "MENTION"
    COMMENT = "COMMENT"
    HEALTH_ALERT = "HEALTH_ALERT"
    OUTDATED_REPORT = "OUTDATED_REPORT"


class CollectionKind(str, enum.Enum):
    PLAYBOOK = "PLAYBOOK"
    ONBOARDING = "ONBOARDING"
    POLICY = "POLICY"
    RUNBOOK = "RUNBOOK"
    CUSTOM = "CUSTOM"
