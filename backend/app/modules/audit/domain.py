"""What the audit log records. Stored as plain strings; the database checks only
their format, so a new action needs no migration."""

from enum import StrEnum

# Free text on an entry (a reason or note) is cut to this length.
NOTE_MAX_LENGTH = 500


class AuditAction(StrEnum):
    GARAGE_CREATED = "garage.created"
    GARAGE_VERIFIED = "garage.verified"
    GARAGE_SUSPENDED = "garage.suspended"
    GARAGE_SERVICES_SET = "garage.services_set"
    # Written by the garage's owner from the garage workspace.
    GARAGE_PROFILE_UPDATED = "garage.profile_updated"
    GARAGE_HOURS_SET = "garage.hours_set"
    GARAGE_PHOTO_ADDED = "garage.photo_added"
    # Written by the owner, or by an admin (with a reason).
    GARAGE_PHOTO_REMOVED = "garage.photo_removed"
    GARAGE_REQUESTS_PAUSED = "garage.requests_paused"
    GARAGE_REQUESTS_RESUMED = "garage.requests_resumed"
    USER_DISABLED = "user.disabled"
    USER_ENABLED = "user.enabled"
    REVIEW_HIDDEN = "review.hidden"
    REVIEW_SHOWN = "review.shown"
    REPORT_RESOLVED = "community_report.resolved"
    REPORT_CONTENT_SHOWN = "community_report.content_shown"
    REPORT_DELETED = "community_report.deleted"
    DISPUTE_RESOLVED = "dispute.resolved"
    CATEGORY_CREATED = "service_category.created"
    CATEGORY_UPDATED = "service_category.updated"
    CATEGORY_HIDDEN = "service_category.hidden"
    CATEGORY_SHOWN = "service_category.shown"
    ARTICLE_CREATED = "kb_article.created"
    ARTICLE_UPDATED = "kb_article.updated"
    ARTICLE_PUBLISHED = "kb_article.published"
    ARTICLE_ARCHIVED = "kb_article.archived"
    # A chat message refused because it held contact details (only their kinds are kept).
    MESSAGE_CONTACT_BLOCKED = "message.contact_blocked"


class AuditEntity(StrEnum):
    GARAGE = "garage"
    USER = "user"
    REVIEW = "review"
    COMMUNITY_REPORT = "community_report"
    DISPUTE = "dispute"
    SERVICE_CATEGORY = "service_category"
    KB_ARTICLE = "kb_article"
    CONVERSATION = "conversation"
