from datetime import date

from fastapi import APIRouter, Depends, Query

from ..config import Settings, get_settings
from ..deps import get_device_id
from ..schemas import ConditionsReport
from ..services.conditions import get_conditions

router = APIRouter(prefix="/v1", tags=["conditions"])


@router.get("/conditions", response_model=ConditionsReport)
async def read_conditions(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    on: date | None = Query(default=None, alias="date", description="Defaults to today (UTC)"),
    device_id: str = Depends(get_device_id),
    settings: Settings = Depends(get_settings),
) -> ConditionsReport:
    from datetime import datetime, timezone

    day = on or datetime.now(timezone.utc).date()
    return await get_conditions(lat, lon, day, settings)
