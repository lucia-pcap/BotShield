# Checks the API key of the client backends that call /v1/verify

import secrets

from fastapi import Header, HTTPException

from config import CLIENT_API_KEYS

# same message whether the key is missing or wrong
INVALID_API_KEY_DETAIL = "invalid api key"


def require_api_key(x_api_key: str | None = Header(default=None)) -> str:
    """
    FastAPI dependency: only lets through requests with a valid API key.

    Params:
        x_api_key: value of the X-API-Key header (None if absent)
    Returns:
        the API key, if valid
    Raises:
        HTTPException 401: the header is missing or the key belongs to no client
    """
    if x_api_key is None:
        raise HTTPException(status_code=401, detail=INVALID_API_KEY_DETAIL)

    # compare_digest takes the same time whether it fails on the first character or the last
    for key in CLIENT_API_KEYS:
        if secrets.compare_digest(x_api_key.encode(), key.encode()):
            return x_api_key

    raise HTTPException(status_code=401, detail=INVALID_API_KEY_DETAIL)
