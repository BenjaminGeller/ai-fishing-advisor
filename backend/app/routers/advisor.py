import anthropic
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_db
from ..deps import get_device_id
from ..rate_limit import check_and_increment
from ..schemas import AdviceRequest, AdviceResponse
from ..services.advisor import AdvisorError, generate_advice
from ..services.conditions import get_conditions

router = APIRouter(prefix="/v1", tags=["advisor"])


@router.post("/advice", response_model=AdviceResponse)
async def get_advice(
    req: AdviceRequest,
    device_id: str = Depends(get_device_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdviceResponse:
    check_and_increment(db, device_id, settings.advisor_daily_limit)

    conditions = req.conditions
    if conditions is None:
        conditions = await get_conditions(req.lat, req.lon, req.date, settings)

    try:
        advice = await generate_advice(
            location_name=req.location_name,
            lat=req.lat,
            lon=req.lon,
            day=req.date,
            conditions=conditions,
            target_species=req.target_species,
            kid_mode=req.kid_mode,
            settings=settings,
        )
    except AdvisorError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except anthropic.RateLimitError as exc:
        raise HTTPException(status_code=503, detail="AI service is busy, try again shortly") from exc
    except anthropic.APIStatusError as exc:
        raise HTTPException(status_code=502, detail="AI service error") from exc
    except anthropic.APIConnectionError as exc:
        raise HTTPException(status_code=502, detail="Could not reach AI service") from exc

    return AdviceResponse(advice=advice, conditions=conditions, model=settings.anthropic_model)
