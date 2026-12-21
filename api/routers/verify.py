# THE CLIENT BACKEND REDEEMS THE BS_TOKEN FOR THE DECISION

from fastapi import APIRouter, Depends, HTTPException

import store
from models.verify import VerifyRequest
from security.api_keys import require_api_key
from security.tokens import InvalidBsToken, verify_bs_token


router = APIRouter(prefix="/v1")

# same message for any problem with the token
INVALID_BS_TOKEN_DETAIL = "invalid bs_token"


@router.post("/verify", dependencies=[Depends(require_api_key)])
def verify(data: VerifyRequest):
    """
    Checks a bs_token and returns the decision it carries.

    Params:
        data: JSON with the bs_token, already validated
    Returns:
        sid and decision (allow, verify, block or abstain)
    Raises:
        HTTPException 401: the API key is invalid, or the bs_token is invalid,
        expired or already used
    """
    # 1. signature, expiry and typ
    try:
        claims = verify_bs_token(data.bs_token)
    except InvalidBsToken:
        raise HTTPException(status_code=401, detail=INVALID_BS_TOKEN_DETAIL)

    # 2. single use: a stolen bs_token cannot be redeemed again
    if not store.check_and_mark(claims["jti"], claims["exp"]):
        raise HTTPException(status_code=401, detail=INVALID_BS_TOKEN_DETAIL)

    return {"sid": claims["sid"], "decision": claims["decision"]}
