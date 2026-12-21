# MODEL OF THE JSON THE CLIENT BACKEND SENDS TO /v1/verify

from pydantic import BaseModel, Field


class VerifyRequest(BaseModel):
    """
    Request from the client backend to redeem a bs_token.

    Attributes:
        bs_token: JWT that /v1/telemetry gave to the browser
    """
    # size limit like the other fields: a normal JWT is ~300 characters
    bs_token: str = Field(max_length=2048)
