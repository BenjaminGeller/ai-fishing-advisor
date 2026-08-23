import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_device_id
from ..models import Catch, utcnow
from ..schemas import CatchCreate, CatchRead, CatchUpdate
from ..services.conditions import get_conditions

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["catches"])


def _to_read(row: Catch) -> CatchRead:
    return CatchRead(
        id=row.id,
        species=row.species,
        length_in=row.length_in,
        weight_lb=row.weight_lb,
        photo_ref=row.photo_ref,
        location_name=row.location_name,
        lat=row.lat,
        lon=row.lon,
        caught_at=row.caught_at,
        bait=row.bait,
        notes=row.notes,
        conditions=json.loads(row.conditions_json) if row.conditions_json else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _get_owned(db: Session, catch_id: int, device_id: str) -> Catch:
    row = db.get(Catch, catch_id)
    # 404 (not 403) for other devices' rows: don't leak that the id exists.
    if row is None or row.device_id != device_id:
        raise HTTPException(status_code=404, detail="Catch not found")
    return row


@router.post("/catches", response_model=CatchRead, status_code=201)
async def create_catch(
    payload: CatchCreate,
    device_id: str = Depends(get_device_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CatchRead:
    caught_at = payload.caught_at or utcnow()

    conditions_json = None
    if payload.capture_conditions and payload.lat is not None and payload.lon is not None:
        # Best-effort snapshot — never block logging a catch on an upstream outage.
        try:
            report = await get_conditions(payload.lat, payload.lon, caught_at.date(), settings)
            conditions_json = report.model_dump_json()
        except Exception as exc:
            logger.warning("Conditions snapshot failed for catch: %s", exc)

    row = Catch(
        device_id=device_id,
        species=payload.species,
        length_in=payload.length_in,
        weight_lb=payload.weight_lb,
        photo_ref=payload.photo_ref,
        location_name=payload.location_name,
        lat=payload.lat,
        lon=payload.lon,
        caught_at=caught_at,
        bait=payload.bait,
        notes=payload.notes,
        conditions_json=conditions_json,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_read(row)


@router.get("/catches", response_model=list[CatchRead])
def list_catches(
    limit: int = 50,
    offset: int = 0,
    device_id: str = Depends(get_device_id),
    db: Session = Depends(get_db),
) -> list[CatchRead]:
    limit = max(1, min(limit, 200))
    rows = db.scalars(
        select(Catch)
        .where(Catch.device_id == device_id)
        .order_by(Catch.caught_at.desc())
        .limit(limit)
        .offset(max(0, offset))
    ).all()
    return [_to_read(r) for r in rows]


@router.get("/catches/{catch_id}", response_model=CatchRead)
def read_catch(
    catch_id: int,
    device_id: str = Depends(get_device_id),
    db: Session = Depends(get_db),
) -> CatchRead:
    return _to_read(_get_owned(db, catch_id, device_id))


@router.patch("/catches/{catch_id}", response_model=CatchRead)
def update_catch(
    catch_id: int,
    payload: CatchUpdate,
    device_id: str = Depends(get_device_id),
    db: Session = Depends(get_db),
) -> CatchRead:
    row = _get_owned(db, catch_id, device_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return _to_read(row)


@router.delete("/catches/{catch_id}", status_code=204)
def delete_catch(
    catch_id: int,
    device_id: str = Depends(get_device_id),
    db: Session = Depends(get_db),
) -> Response:
    row = _get_owned(db, catch_id, device_id)
    db.delete(row)
    db.commit()
    return Response(status_code=204)
