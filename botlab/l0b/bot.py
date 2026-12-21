"""L0b bot: real /init and valid but empty or constant telemetry.

Gets a real `init_token` from /v1/init, sends empty or constant telemetry to /v1/telemetry
and, if the API does not block the request, POSTs the login.
"""

from datetime import datetime, timezone
import time
from typing import Any, Optional
import uuid
import requests

from ..common.base import BaseBot
from ..common.config import DEFAULT_API_URL, DEFAULT_TIMEOUT, DEFAULT_WEB_URL, validate_target_url
from ..common.labeling import label_http_session, unlabeled_note
from ..common.models import AttemptResult, BotLevel, TokenMode
from .telemetry import DEFAULT_USER_AGENT, TelemetryMode, build_telemetry


class L0bBot(BaseBot):
    """L0b bot: gets a real init_token from /v1/init, sends empty or constant telemetry
    to /v1/telemetry and, unless it gets 'block', runs the login.
    If `label=True`, it labels the session by visiting /web/botlab before /init.
    """

    level = BotLevel.L0B

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        telemetry_mode: TelemetryMode | str = TelemetryMode.EMPTY,
        timeout: float = DEFAULT_TIMEOUT,
        seed: Optional[int] = None,
        session: Optional[requests.Session] = None,
        label: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(seed=seed)
        self.target_url = validate_target_url(target_url)
        self.api_url = validate_target_url(api_url)
        self.telemetry_mode = (
            TelemetryMode(telemetry_mode)
            if isinstance(telemetry_mode, str)
            else telemetry_mode
        )
        self.timeout = timeout
        self.http_session = session or requests.Session()
        self.label = label

    def fetch_init_token(self) -> tuple[str, str]:
        """Requests a fresh init_token from /v1/init and generates a unique sid (UUID).
        Returns `(sid, init_token)`; raises RuntimeError if /init fails.
        """
        init_url = f"{self.api_url.rstrip('/')}/init"
        validate_target_url(init_url)

        # Without a custom User-Agent, Requests' default value is sent.
        headers = {"Accept": "application/json"}

        response = self.http_session.get(init_url, headers=headers, timeout=self.timeout)
        if response.status_code != 200:
            raise RuntimeError(
                f"Failed to get init_token from {init_url}: code {response.status_code} - {response.text}"
            )

        data = response.json()
        init_token = data.get("init_token")
        if not init_token:
            raise RuntimeError(f"/init response without a valid init_token: {data}")

        # Same format as the SDK (crypto.randomUUID): UUID with dashes.
        sid = str(uuid.uuid4())
        return sid, str(init_token)

    def send_telemetry(
        self,
        sid: str,
        init_token: str,
        telemetry_mode: Optional[TelemetryMode | str] = None,
    ) -> dict[str, Any]:
        """Sends valid telemetry (EMPTY or CONSTANT) to /v1/telemetry and returns
        `{"status_code", "decision", "raw"}`.
        """
        effective_mode = (
            TelemetryMode(telemetry_mode)
            if telemetry_mode
            else self.telemetry_mode
        )

        telemetry_url = f"{self.api_url.rstrip('/')}/telemetry"
        validate_target_url(telemetry_url)

        payload = build_telemetry(mode=effective_mode, sid=sid, init_token=init_token)

        headers = {
            "Content-Type": "application/json",
            "User-Agent": DEFAULT_USER_AGENT,
        }

        response = self.http_session.post(
            telemetry_url,
            json=payload,
            headers=headers,
            timeout=self.timeout,
        )

        try:
            data = response.json()
        except ValueError:
            data = {"raw_text": response.text}

        return {
            "status_code": response.status_code,
            "decision": data.get("decision") if isinstance(data, dict) else None,
            "raw": data,
        }

    def run_attempt(
        self,
        username: str,
        password: str,
        telemetry_mode: Optional[TelemetryMode | str] = None,
        **kwargs,
    ) -> AttemptResult:
        """Runs the L0b flow: GET /v1/init, POST /v1/telemetry (empty or constant)
        and, if the decision is not 'block', POST to the login.
        """
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        effective_mode = (
            TelemetryMode(telemetry_mode)
            if telemetry_mode
            else self.telemetry_mode
        )

        sid: Optional[str] = None
        init_token: Optional[str] = None
        api_decision: Optional[str] = None
        label_info: Optional[dict[str, Any]] = None

        try:
            # Optional labelling (bs_source=botlab:l0b cookie).
            if self.label:
                label_info = label_http_session(self.http_session, self.target_url, self.level.value, self.timeout)
            label_note = unlabeled_note(label_info)

            sid, init_token = self.fetch_init_token()

            telemetry_resp = self.send_telemetry(
                sid=sid,
                init_token=init_token,
                telemetry_mode=effective_mode,
            )
            api_decision = telemetry_resp.get("decision")
            telemetry_status = telemetry_resp.get("status_code")
            telemetry_raw = telemetry_resp.get("raw")

            if api_decision == "block":
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0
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
                    decision="block",
                    elapsed_ms=round(elapsed_ms, 2),
                    timestamp=timestamp_iso,
                    raw_response={"telemetry_status": telemetry_status, "telemetry": telemetry_raw,
                                  **({"label": label_info} if label_info is not None else {})},
                )

            # Same body as login.js: credentials and optional bs_token if the API returns one.
            headers = {
                "Content-Type": "application/json",
                "User-Agent": DEFAULT_USER_AGENT,
            }
            login_payload: dict[str, Any] = {
                "username": username,
                "password": password,
            }
            if isinstance(telemetry_raw, dict) and telemetry_raw.get("bs_token"):
                login_payload["bs_token"] = telemetry_raw["bs_token"]

            login_res = self.http_session.post(
                self.target_url,
                json=login_payload,
                headers=headers,
                timeout=self.timeout,
            )
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0

            try:
                data = login_res.json()
            except ValueError:
                data = {"raw_text": login_res.text}

            is_ok = bool(login_res.status_code == 200 and isinstance(data, dict) and data.get("ok") is True)
            msg = data.get("message", "") if isinstance(data, dict) else login_res.text

            # Like the SDK, if the API rejects the telemetry the login carries on anyway.
            # It is noted so the rejection is not mistaken for a decision about the login.
            if telemetry_status != 200:
                msg = f"{msg} [telemetry rejected by the API: HTTP {telemetry_status}]"
            if label_note:
                msg = f"{msg} [{label_note}]"

            return AttemptResult(
                level=self.level.value,
                username=username,
                success=is_ok,
                status_code=login_res.status_code,
                message=msg,
                session_id=sid,
                token_mode=TokenMode.REAL,
                token=init_token,
                decision=api_decision,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
                raw_response={
                    "login": data if isinstance(data, dict) else None,
                    "telemetry_status": telemetry_status,
                    "telemetry": telemetry_raw,
                    **({"label": label_info} if label_info is not None else {}),
                },
            )

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AttemptResult(
                level=self.level.value,
                username=username,
                success=False,
                status_code=0,
                message=f"Error in the L0b flow: {exc}",
                session_id=sid,
                token_mode=TokenMode.REAL if init_token else TokenMode.ABSENT,
                token=init_token,
                decision=api_decision,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
            )
