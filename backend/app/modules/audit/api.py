"""HTTP route for reading the audit log (admins only). Entries are written by
the modules whose actions they record, never through the API."""

import uuid
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParamsDep
from app.db.session import get_db
from app.modules.accounts import admin as accounts_admin
from app.modules.accounts.dependencies import require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.audit import service
from app.modules.audit.domain import AuditEntity
from app.modules.audit.schemas import AuditEntryResponse

router = APIRouter(prefix="/admin/audit-log", tags=["admin"])

DbDep = Annotated[Session, Depends(get_db)]
AdminDep = Annotated[CurrentUser, Depends(require_role(Role.ADMIN))]


@router.get(
    "",
    response_model=Page[AuditEntryResponse],
    summary="Admin and operator actions, newest first",
    responses={401: {"description": "Not logged in"}, 403: {"description": "Not an admin"}},
)
def list_audit_log(
    db: DbDep,
    user: AdminDep,
    page: PageParamsDep,
    entity_type: AuditEntity | None = None,
    entity_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    entries, total = service.list_entries(
        db,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_id=actor_id,
        limit=page.limit,
        offset=page.offset,
    )
    names = accounts_admin.full_names(db, [e.actor_id for e in entries if e.actor_id])
    items = [
        {**asdict(e), "actor_name": names.get(e.actor_id) if e.actor_id else None} for e in entries
    ]
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}
