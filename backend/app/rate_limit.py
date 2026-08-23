from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AdvisorUsage


def check_and_increment(db: Session, device_id: str, daily_limit: int) -> None:
    """Enforce a per-device daily quota on AI advisor calls. Raises 429 when exhausted.

    The quota day rolls over at UTC midnight. Counting happens before the AI call, so a
    failed upstream call still consumes quota — acceptable for v1 abuse protection.
    """
    now = datetime.now(timezone.utc)
    day = now.date().isoformat()

    usage = db.get(AdvisorUsage, (device_id, day))
    if usage is None:
        usage = AdvisorUsage(device_id=device_id, day=day, count=0)
        db.add(usage)

    if usage.count >= daily_limit:
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), timezone.utc)
        retry_after = int((midnight - now).total_seconds())
        raise HTTPException(
            status_code=429,
            detail=f"Daily AI advice limit reached ({daily_limit}/day). Resets at 00:00 UTC.",
            headers={"Retry-After": str(retry_after)},
        )

    usage.count += 1
    db.commit()
