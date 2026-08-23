import re

from fastapi import Header, HTTPException

# Anonymous device identity: the mobile client generates a stable random ID on first
# launch (e.g. UUIDv4) and sends it on every request. No accounts in v1.
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


def get_device_id(x_device_id: str = Header(...)) -> str:
    if not _DEVICE_ID_RE.match(x_device_id):
        raise HTTPException(
            status_code=401,
            detail="X-Device-ID must be 8-128 chars of [A-Za-z0-9_-]",
        )
    return x_device_id
