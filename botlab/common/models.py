"""Shared data models for BotShield Botlab."""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class BotLevel(str, Enum):
    """Official bot levels according to the BotShield specification."""
    L0A = "L0a"      # Direct HTTP without JavaScript, with a fake or absent token; creates no session.
    L0B = "L0b"      # Real /init and valid but empty or constant telemetry.
    L1 = "L1"        # Default Playwright (fill, click).
    L2 = "L2"        # Chromium with fingerprint patches, uniform typing, and linear mouse movement with jitter.
    L3A = "L3a"      # Synthetic generator (minimum-jerk + Bézier + Fitts; lognormal typing) [Training].
    L3B = "L3b"      # Alternative generator (sigma-lognormal; per-digraph gamma typing) [Held out for testing].
    L4A = "L4a"      # No browser: forged telemetry sent immediately (inconsistent clock).
    L4B = "L4b"      # Consistent forgery: measures real layout and waits in real time (consistent clock).


class TokenMode(str, Enum):
    """Token handling mode for bot requests."""
    ABSENT = "absent"    # No token and no telemetry
    FAKE = "fake"        # Fake or fabricated token
    REAL = "real"        # Real token legitimately obtained from /v1/init


class AttemptResult(BaseModel):
    """Result of a single login attempt performed by a bot."""
    level: str = Field(description="Level of the bot that ran (e.g. L0a, L0b)")
    username: str = Field(description="Username used")
    success: bool = Field(description="Whether the login succeeded according to the server response")
    status_code: int = Field(description="HTTP status code returned by the server")
    message: str = Field(default="", description="Message returned by the server or description of the result")
    session_id: Optional[str] = Field(default=None, description="Session identifier (None if no session is created)")
    token_mode: TokenMode = Field(default=TokenMode.ABSENT, description="Token mode used")
    token: Optional[str] = Field(default=None, description="Token sent (None if absent)")
    decision: Optional[str] = Field(default=None, description="Decision issued by the BotShield API if there was telemetry")
    elapsed_ms: float = Field(description="Total time spent on the attempt in milliseconds")
    timestamp: str = Field(description="ISO timestamp of the attempt")
    raw_response: Optional[dict[str, Any]] = Field(default=None, description="JSON body of the response received")


class CampaignResult(BaseModel):
    """Aggregated result of a campaign of multiple login attempts."""
    level: str = Field(description="Level of the bot evaluated")
    total_attempts: int = Field(description="Total number of attempts run")
    successful_logins: int = Field(description="Number of successful logins")
    failed_logins: int = Field(description="Number of rejected logins")
    errors: int = Field(description="Number of network errors or exceptions")
    duration_ms: float = Field(description="Total campaign duration in milliseconds")
    attempts: list[AttemptResult] = Field(default_factory=list, description="Detailed list of attempts")
