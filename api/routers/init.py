# GIVES THE SDK A SINGLE-USE INIT_TOKEN BEFORE IT SENDS THE TELEMETRY

from fastapi import APIRouter, Depends, Response

from config import INIT_TOKEN_TTL
from context.ratelimit import limit_ip
from security.tokens import create_init_token


router = APIRouter(prefix="/v1")


# rate limit per IP: nobody can request thousands of tokens
@router.get("/init", dependencies=[Depends(limit_ip)])
def get_init_token(response: Response):
    """
    Creates a new init_token for one login attempt.

    Params:
        response: used to set the headers
    Returns:
        init_token (JWT) and expires_in (seconds until it expires)
    Raises:
        HTTPException 429: too many requests from this IP
    """
    # the token is single-use: no browser or proxy should store and reuse it
    response.headers["Cache-Control"] = "no-store"
    return {"init_token": create_init_token(), "expires_in": INIT_TOKEN_TTL}
