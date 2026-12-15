"""Community rules and limits."""

from enum import StrEnum

TITLE_MIN_LENGTH = 5
TITLE_MAX_LENGTH = 150
BODY_MIN_LENGTH = 10
BODY_MAX_LENGTH = 5000
COMMENT_MAX_LENGTH = 2000
COMMENTS_PAGE_SIZE = 50  # comments shown with a post; more via GET .../comments
REASON_MIN_LENGTH = 3
REASON_MAX_LENGTH = 500
CAR_TEXT_MAX_LENGTH = 60
CAR_YEAR_MIN = 1950

# Per user, per hour (in-process limiter, DESIGN.md §11).
POSTS_PER_HOUR = 5
COMMENTS_PER_HOUR = 30
REPORTS_PER_HOUR = 20


class AuthorRole(StrEnum):
    """The author's role when writing; garage staff answers are labelled as such."""

    CUSTOMER = "CUSTOMER"
    GARAGE_STAFF = "GARAGE_STAFF"


class ReportStatus(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


class ReportAction(StrEnum):
    HIDE = "HIDE"  # the content breaks the rules: hide it
    DISMISS = "DISMISS"  # the content is fine: keep it
