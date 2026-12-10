"""HTTP routes for vehicles. Customers only; each route calls one service function."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.pagination import Page, PageParamsDep
from app.db.session import get_db
from app.modules.accounts.dependencies import require_role
from app.modules.accounts.domain import Role
from app.modules.accounts.service import CurrentUser
from app.modules.vehicles import service
from app.modules.vehicles.schemas import VehicleCreate, VehicleResponse, VehicleUpdate
from app.modules.vehicles.service import VehicleChanges, VehicleData, VehicleView

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

DbDep = Annotated[Session, Depends(get_db)]
CustomerDep = Annotated[CurrentUser, Depends(require_role(Role.CUSTOMER))]

_ERRORS = {
    401: {"description": "Not logged in"},
    403: {"description": "Not a customer, or CSRF check failed"},
    404: {"description": "No such vehicle among your active vehicles (`not_found`)"},
    422: {"description": "Invalid input"},
}


def _to_response(vehicle: VehicleView) -> VehicleResponse:
    return VehicleResponse(
        id=vehicle.id,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        fuel_type=vehicle.fuel_type,
        transmission=vehicle.transmission,
        plate_number=vehicle.plate_number,
        vin=vehicle.vin,
        created_at=vehicle.created_at,
        updated_at=vehicle.updated_at,
    )


@router.get(
    "",
    response_model=Page[VehicleResponse],
    summary="Your vehicles, newest first",
    responses={k: _ERRORS[k] for k in (401, 403)},
)
def list_vehicles(db: DbDep, user: CustomerDep, page: PageParamsDep) -> Page[VehicleResponse]:
    items, total = service.list_vehicles(db, owner_id=user.id, limit=page.limit, offset=page.offset)
    return Page(
        items=[_to_response(v) for v in items], total=total, limit=page.limit, offset=page.offset
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=VehicleResponse,
    summary="Add a vehicle",
    responses={k: _ERRORS[k] for k in (401, 403, 422)},
)
def add_vehicle(body: VehicleCreate, db: DbDep, user: CustomerDep) -> VehicleResponse:
    data = VehicleData(**body.model_dump())
    return _to_response(service.add_vehicle(db, owner_id=user.id, data=data))


@router.get(
    "/{vehicle_id}",
    response_model=VehicleResponse,
    summary="One of your vehicles",
    responses={k: _ERRORS[k] for k in (401, 403, 404)},
)
def get_vehicle(vehicle_id: uuid.UUID, db: DbDep, user: CustomerDep) -> VehicleResponse:
    return _to_response(service.get_vehicle(db, owner_id=user.id, vehicle_id=vehicle_id))


@router.patch(
    "/{vehicle_id}",
    response_model=VehicleResponse,
    summary="Edit one of your vehicles (send null to clear an optional field)",
    responses={k: _ERRORS[k] for k in (401, 403, 404, 422)},
)
def update_vehicle(
    vehicle_id: uuid.UUID, body: VehicleUpdate, db: DbDep, user: CustomerDep
) -> VehicleResponse:
    fields = frozenset(body.model_fields_set)
    changes = VehicleChanges(values=body.model_dump(include=set(fields)), fields=fields)
    return _to_response(
        service.update_vehicle(db, owner_id=user.id, vehicle_id=vehicle_id, changes=changes)
    )


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a vehicle from your list (archived, kept for repair history)",
    responses={k: _ERRORS[k] for k in (401, 403, 404)},
)
def archive_vehicle(vehicle_id: uuid.UUID, db: DbDep, user: CustomerDep) -> None:
    service.archive_vehicle(db, owner_id=user.id, vehicle_id=vehicle_id, now=datetime.now(UTC))
