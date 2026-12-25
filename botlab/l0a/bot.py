"""Level L0a bot: direct HTTP login without JavaScript or session initialization."""

from datetime import datetime, timezone
import time
from typing import Any, Optional
import requests

from ..common.base import BaseBot
from ..common.config import DEFAULT_API_URL, DEFAULT_TIMEOUT, DEFAULT_WEB_URL, validate_target_url
from ..common.models import AttemptResult, BotLevel, TokenMode


class L0aBot(BaseBot):
    """Level L0a bot (direct HTTP, no JavaScript).

    Posts credentials directly to the login endpoint with either no `bs_token` or a
    fabricated one. Never calls `/v1/init` and never creates a BotShield session.

    Attributes:
        target_url: Login endpoint URL (e.g. `http://localhost:8080/web/login`).
        api_url: BotShield API base URL (e.g. `http://localhost:8000/v1`).
        token_mode: Token mode (`TokenMode.ABSENT` or `TokenMode.FAKE`).
        fake_token: Token value sent when `token_mode` is `TokenMode.FAKE`.
        timeout: Per-request timeout in seconds.
        seed: Random seed for campaign delay reproducibility.
    """

    level = BotLevel.L0A

    # L0a only accepts a missing or fake token: a real token requires going through /init (L0b or above)
    ALLOWED_TOKEN_MODES = (TokenMode.ABSENT, TokenMode.FAKE)

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        token_mode: TokenMode = TokenMode.ABSENT,
        fake_token: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        seed: Optional[int] = None,
        session: Optional[requests.Session] = None,
        **kwargs,
    ) -> None:
        super().__init__(seed=seed)
        self.target_url = validate_target_url(target_url)
        self.api_url = validate_target_url(api_url)
        self.token_mode = self._check_token_mode(token_mode)
        self.fake_token = fake_token or "l0a-fake-token-00000000"
        self.timeout = timeout
        self.http_session = session or requests.Session()

    @classmethod
    def _check_token_mode(cls, token_mode: TokenMode | str) -> TokenMode:
        """Validate that `token_mode` is allowed for L0a (`absent` or `fake`).

        Raises:
            ValueError: If the mode is neither `absent` nor `fake`.
        """
        mode = TokenMode(token_mode)
        if mode not in cls.ALLOWED_TOKEN_MODES:
            raise ValueError(
                f"L0a only accepts a missing or fake token (absent/fake), not '{mode.value}'. "
                "For a real token from /v1/init, use L0b or a higher level."
            )
        return mode

    def run_attempt(
        self,
        username: str,
        password: str,
        token_mode: Optional[TokenMode] = None,
        fake_token: Optional[str] = None,
        **kwargs,
    ) -> AttemptResult:
        """Execute a direct HTTP login attempt without JavaScript."""
        effective_mode = self._check_token_mode(token_mode or self.token_mode)
        token_val: Optional[str] = None

        payload: dict[str, Any] = {
            "username": username,
            "password": password,
        }

        # Fake token in the same field where the app expects the legitimate bs_token
        if effective_mode == TokenMode.FAKE:
            token_val = fake_token or self.fake_token
            payload["bs_token"] = token_val

        # No custom User-Agent: sends requests' default, just like a raw script
        headers = {"Content-Type": "application/json"}

        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()

        try:
            response = self.http_session.post(
                self.target_url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0

            try:
                data = response.json()
            except ValueError:
                data = {"raw_text": response.text}

            is_ok = bool(response.status_code == 200 and isinstance(data, dict) and data.get("ok") is True)
            msg = data.get("message", "") if isinstance(data, dict) else response.text

            return AttemptResult(
                level=self.level.value,
                username=username,
                success=is_ok,
                status_code=response.status_code,
                message=msg,
                session_id=None,  # L0a NEVER creates a legitimate session
                token_mode=effective_mode,
                token=token_val,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
                raw_response=data if isinstance(data, dict) else None,
            )

        except requests.RequestException as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AttemptResult(
                level=self.level.value,
                username=username,
                success=False,
                status_code=0,
                message=f"HTTP connection error: {exc}",
                session_id=None,
                token_mode=effective_mode,
                token=token_val,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
            )

    def probe_telemetry_endpoint(
        self,
        token_mode: Optional[TokenMode] = None,
        fake_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """Probe the API telemetry endpoint (`/v1/telemetry`) directly.

        Classifies the response into `outcome`:
            - `rejected`: The API rejected the request (401, 403, or 422), as expected.
            - `accepted`: The API accepted the request (2xx), indicating a security failure.
            - `unavailable`: The API did not respond or returned 404/5xx, so rejection
              could not be verified.
        """
        effective_mode = self._check_token_mode(token_mode or self.token_mode)
        token_val = (fake_token or self.fake_token) if effective_mode == TokenMode.FAKE else None

        telemetry_url = f"{self.api_url.rstrip('/')}/telemetry"
        validate_target_url(telemetry_url)

        headers = {"Content-Type": "application/json"}

        payload: dict[str, Any] = {
            "v": 1,
            "sid": "l0a-unregistered-session",
        }
        if token_val is not None:
            payload["init_token"] = token_val

        try:
            response = self.http_session.post(
                telemetry_url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
            try:
                resp_json = response.json()
            except ValueError:
                resp_json = {"text": response.text}

            outcome = self._classify_probe_status(response.status_code)
            return {
                "target_url": telemetry_url,
                "status_code": response.status_code,
                "outcome": outcome,
                "rejected": outcome == "rejected",
                "token_mode": effective_mode.value,
                "session_created": False,
                "response": resp_json,
            }
        except requests.RequestException as exc:
            # Without a response, we cannot claim that the API rejected the request
            return {
                "target_url": telemetry_url,
                "status_code": 0,
                "outcome": "unavailable",
                "rejected": False,
                "token_mode": effective_mode.value,
                "session_created": False,
                "error": str(exc),
            }

    @staticmethod
    def _classify_probe_status(status_code: int) -> str:
        """Map a probe HTTP status code to `'rejected'`, `'accepted'`, or `'unavailable'`."""
        if status_code in (401, 403, 422):
            return "rejected"
        if 200 <= status_code < 300:
            return "accepted"
        return "unavailable"
