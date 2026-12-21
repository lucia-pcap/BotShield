"""
L4a bot: browserless telemetry forgery, sent immediately (inconsistent clock).

Gets a real `init_token` (/v1/init), forges SDK-format telemetry from L3a and
sends it right away without waiting for `t_submit`; if the API does not return `'block'`, it sends the login over HTTP.
"""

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
    L4a level bot: browserless attacker that forges complete telemetry and sends it
    immediately before the login, leaving a clock inconsistent with when the token was issued.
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
        Gets a fresh init_token from /v1/init.
        Generates a session id with the same format as the SDK (UUID).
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
            raise RuntimeError(f"/init response without a valid init_token: {data}")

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
        """
        Runs an L4a attempt: gets `init_token` and `sid`, forges the telemetry and sends it
        immediately; if the API decides `'block'` it stops, otherwise it sends the login over HTTP.
        """
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        sid: Optional[str] = None
        init_token: Optional[str] = None
        label_info: Optional[dict[str, Any]] = None

        try:
            if self.label:
                label_info = label_http_session(self.http_session, self.target_url, self.level.value, self.timeout)
            label_note = unlabeled_note(label_info)

            sid, init_token = self.fetch_init_token()

            telemetry_payload = forge_login_telemetry(
                username=username,
                password=password,
                sid=sid,
                init_token=init_token,
                targets=self.targets,
                seed=self.rng.randint(0, 2**31 - 1),
            )

            # Sent immediately, without waiting: the timing does not match what the token implies.
            telemetry_res = self.send_telemetry(telemetry_payload)
            decision = telemetry_res["decision"]
            telemetry_status = telemetry_res["status_code"]
            telemetry_raw = telemetry_res["raw"]
            raw: dict[str, Any] = {"telemetry_status": telemetry_status, "telemetry": telemetry_raw}
            if label_info is not None:
                raw["label"] = label_info

            # Like login.js, if the API blocks the request the login is not sent.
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

            # Same body as login.js, with the bs_token if the API returns one.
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
