"""Opening a stored photo: GET /attachments/{id} (DESIGN.md §9).

Access is decided by the module that owns the photo's record. Allowed
callers are redirected to a presigned link that works for 5 minutes; anyone
else gets 404, so the response does not reveal that the photo exists.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.modules.accounts.dependencies import CurrentUserDep
from app.modules.accounts.domain import Role
from app.modules.media import service
from app.modules.media.domain import OwnerType
from app.modules.media.storage import Storage, StorageError, get_storage
from app.modules.repair_requests import service as repair_requests

router = APIRouter(prefix="/attachments", tags=["photos"])

DbDep = Annotated[Session, Depends(get_db)]
StorageDep = Annotated[Storage, Depends(get_storage)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    302: {"description": "Redirect to a short-lived link to the file"},
    401: {"description": "Not logged in"},
    404: {"description": "No such photo, or you may not see it (`not_found`)"},
    503: {"description": "Photo storage is unavailable (`storage_unavailable`)"},
}


@router.get(
    "/{attachment_id}",
    status_code=302,
    response_class=RedirectResponse,
    summary="Open a photo you may see",
    responses=_ERRORS,
)
def open_attachment(
    attachment_id: uuid.UUID, db: DbDep, user: CurrentUserDep, storage: StorageDep
) -> RedirectResponse:
    stored = service.get_file(db, attachment_id)
    if stored is None or not _may_view(db, user.id, user.role, stored):
        raise AppError(404, "not_found", "Photo not found.")
    try:
        url = storage.download_url(stored.storage_key, stored.content_type)
    except StorageError:
        raise AppError(
            503, "storage_unavailable", "Photos cannot be shown right now. Please try again later."
        ) from None
    # The link is personal and short-lived: never cache the redirect.
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


def _may_view(db: Session, user_id: uuid.UUID, role: Role, stored: service.StoredFile) -> bool:
    match stored.owner_type:
        case OwnerType.REPAIR_REQUEST:
            return repair_requests.can_view_request_photos(
                db, user_id=user_id, is_admin=role is Role.ADMIN, request_id=stored.owner_id
            )
