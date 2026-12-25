"""Level L4a bot: browserless telemetry forgery sent immediately with an inconsistent clock."""

from datetime import datetime, timezone
import random
import time
from typing import Any, Optional
import uuid
import requests

from ..common.base import BaseBot
from ..common.browser import describe_telemetry_status
from ..common.config import DEFAULT_API_URL, DEFAULT_TIMEOUT, DEFAULT_WEB_URL, validate_target_url
from ..common.labeling import label_http_session, unlabeled_note
from ..common.models import AttemptResult, BotLevel, CampaignResult, TokenMode
from .forge import DEFAULT_USER_AGENT, forge_login_telemetry


class L4aBot(BaseBot):
    """
    Level L4a bot.

    Browserless HTTP attacker that fetches a real `init_token` from `/v1/init`, forges
    SDK-format telemetry from an L3a plan, and submits it immediately without waiting
    for the planned delays. Because server-observed elapsed time is milliseconds while
    the payload claims seconds (`t_submit`), the clock is inconsistent. Matches
    `login.js` by aborting on `'block'` and otherwise submitting the login over HTTP.

    Attributes:
        target_url: Login endpoint URL (e.g. http://localhost:8080/web/login).
        api_url: Base URL of the BotShield API (e.g. http://localhost:8000/v1).
        timeout: Maximum wait time in seconds per request.
        seed: Random seed for reproducible forged telemetry.
        label: If True, labels the session as a bot via /web/botlab before /init.
    """

    level = BotLevel.L4A

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        timeout: float = DEFAULT_TIMEOUT,
        seed: Optional[int] = None,
        session: Optional[requests.Session] = None,
        targets: Optional[dict[str, list[int]]] = None,
        label: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(seed=seed)
        self.target_url = validate_target_url(target_url)
        self.api_url = validate_target_url(api_url)
        self.timeout = timeout
        self.http_session = session or requests.Session()
        self.targets = targets
        self.label = label

    def fetch_init_token(self) -> tuple[str, str]:
        """
        Fetches a fresh init_token from /v1/init.
        Generates a session ID in the same format as the SDK (UUID).
        """
        sid = str(uuid.uuid4())

        init_url = f"{self.api_url.rstrip('/')}/init"
        validate_target_url(init_url)

        response = self.http_session.get(init_url, headers={"Accept": "application/json"}, timeout=self.timeout)
        if response.status_code != 200:
            raise RuntimeError(
                f"Failed to get init_token from {init_url}: code {response.status_code} - {response.text}"
            )

        data = response.json()
        init_token = data.get("init_token")
        if not init_token:
            raise RuntimeError(f"/v1/init response missing a valid init_token: {data}")

        return sid, str(init_token)

    def send_telemetry(self, payload: dict[str, Any]) -> dict[str, Any]:
        """
        Sends the forged payload to /v1/telemetry immediately, without waiting.
        """
        telemetry_url = f"{self.api_url.rstrip('/')}/telemetry"
        validate_target_url(telemetry_url)

        response = self.http_session.post(
            telemetry_url,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": DEFAULT_USER_AGENT,
            },
            timeout=self.timeout,
        )

        try:
            data = response.json()
        except ValueError:
            data = {"raw_text": response.text}

        ok = 200 <= response.status_code < 300
        return {
            "status_code": response.status_code,
            "decision": data.get("decision") if ok and isinstance(data, dict) else None,
            "raw": data,
        }

    def run_attempt(self, username: str = "demo", password: str = "1234", **kwargs) -> AttemptResult:
        """Runs a single browserless login attempt with immediately submitted forged telemetry."""
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        sid: Optional[str] = None
        init_token: Optional[str] = None
        label_info: Optional[dict[str, Any]] = None

        try:
            # 0. Optional session labeling (bs_source=botlab:l4a cookie)
            if self.label:
                label_info = label_http_session(self.http_session, self.target_url, self.level.value, self.timeout)
            label_note = unlabeled_note(label_info)

            # 1. Fetch token
            sid, init_token = self.fetch_init_token()

            # 2. Forge telemetry
            telemetry_payload = forge_login_telemetry(
                username=username,
                password=password,
                sid=sid,
                init_token=init_token,
                targets=self.targets,
                seed=self.rng.randint(0, 2**31 - 1),
            )

            # 3. IMMEDIATE telemetry submission (clock inconsistent with actual issuance time)
            telemetry_res = self.send_telemetry(telemetry_payload)
            decision = telemetry_res["decision"]
            telemetry_status = telemetry_res["status_code"]
            telemetry_raw = telemetry_res["raw"]
            raw: dict[str, Any] = {"telemetry_status": telemetry_status, "telemetry": telemetry_raw}
            if label_info is not None:
                raw["label"] = label_info

            # 4a. Blocked: like login.js, the login is not submitted
            if decision == "block":
                return AttemptResult(
                    level=self.level.value,
                    username=username,
                    success=False,
                    status_code=403,
                    message="Access blocked by BotShield after telemetry evaluation"
                    + (f" [{label_note}]" if label_note else ""),
                    session_id=sid,
                    token_mode=TokenMode.REAL,
                    token=init_token,
                    decision=decision,
                    elapsed_ms=round((time.perf_counter() - start_time) * 1000.0, 2),
                    timestamp=timestamp_iso,
                    raw_response=raw,
                )

            # 4b. Login with the same body as login.js, plus bs_token if returned by the API
            login_payload: dict[str, Any] = {"username": username, "password": password}
            if isinstance(telemetry_raw, dict) and telemetry_raw.get("bs_token"):
                login_payload["bs_token"] = telemetry_raw["bs_token"]

            login_res = self.http_session.post(
                self.target_url,
                json=login_payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": DEFAULT_USER_AGENT,
                },
                timeout=self.timeout,
            )
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0

            try:
                login_data = login_res.json()
            except ValueError:
                login_data = {"raw_text": login_res.text}

            success = bool(login_res.status_code == 200 and login_data.get("ok", False))
            message = login_data.get("message", "Response received")
            note = describe_telemetry_status(telemetry_status)
            if note:
                message = f"{message} [{note}]"
            if label_note:
                message = f"{message} [{label_note}]"

            raw["login"] = login_data if isinstance(login_data, dict) else {"raw_text": str(login_data)}
            return AttemptResult(
                level=self.level.value,
                username=username,
                success=success,
                status_code=login_res.status_code,
                message=message,
                session_id=sid,
                token_mode=TokenMode.REAL,
                token=init_token,
                decision=decision,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
                raw_response=raw,
            )

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AttemptResult(
                level=self.level.value,
                username=username,
                success=False,
                status_code=0,
                message=f"Error running L4a: {exc}",
                session_id=sid,
                token_mode=TokenMode.REAL,
                token=init_token,
                decision=None,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
                raw_response={"error": str(exc)},
            )

    def run_campaign(
        self,
        credentials: list[tuple[str, str]],
        delay_range: tuple[float, float] = (0.0, 0.0),
        seed: Optional[int] = None,
        **kwargs,
    ) -> CampaignResult:
        """
        Runs a credentials campaign with the L4a bot.
        An API block counts as a failed login, not as a bot error.
        """
        if seed is not None:
            self.seed = seed
            self.rng = random.Random(seed)

        start_time = time.perf_counter()
        attempts: list[AttemptResult] = []
        successful = failed = errors = 0

        min_delay, max_delay = delay_range

        for i, (username, password) in enumerate(credentials):
            if i > 0 and max_delay > 0:
                time.sleep(self.rng.uniform(min_delay, max_delay))

            result = self.run_attempt(username, password, **kwargs)
            attempts.append(result)

            if result.success:
                successful += 1
            elif result.decision == "block":
                failed += 1
            elif result.status_code >= 400 or result.status_code == 0:
                errors += 1
            else:
                failed += 1

        return CampaignResult(
            level=self.level.value,
            total_attempts=len(credentials),
            successful_logins=successful,
            failed_logins=failed,
            errors=errors,
            duration_ms=round((time.perf_counter() - start_time) * 1000.0, 2),
            attempts=attempts,
        )
