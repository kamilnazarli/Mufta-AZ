"""Every module's SQLAlchemy models, in one place.

Tables of different modules reference each other (e.g. a garage review
links a booking). SQLAlchemy can only resolve such a foreign key when both
tables are registered, so anything that opens a session (the API, the
command-line tools) and Alembic import this module first.
"""

from app.modules.accounts import models as accounts_models
from app.modules.audit import models as audit_models
from app.modules.bookings import models as bookings_models
from app.modules.community import models as community_models
from app.modules.garages import models as garages_models
from app.modules.knowledge import models as knowledge_models
from app.modules.media import models as media_models
from app.modules.messaging import models as messaging_models
from app.modules.notifications import models as notifications_models
from app.modules.repair_requests import models as repair_requests_models
from app.modules.vehicles import models as vehicles_models

__all__ = [
    "accounts_models",
    "audit_models",
    "bookings_models",
    "community_models",
    "garages_models",
    "knowledge_models",
    "media_models",
    "messaging_models",
    "notifications_models",
    "repair_requests_models",
    "vehicles_models",
]
