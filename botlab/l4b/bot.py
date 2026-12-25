"""Level L4b bot: browserless telemetry forgery with real layout measurement and a consistent clock."""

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
from ..l3a.plan import Plan
from ..l4a.forge import DEFAULT_USER_AGENT
from .forge import forge_consistent_login_telemetry
from .layout import DEFAULT_MEASURED_TARGETS, try_measure_page_layout

# Desktop browser viewport on a 1920x1080 screen (browser chrome accounts for the difference)
DEFAULT_VIEWPORT = (1920, 950)


class L4bBot(BaseBot):
    """
    Level L4b bot.

    Browserless HTTP attacker that addresses both of L4a's weaknesses: it probes the
    rendered login page once to measure the real element coordinates, and after
    fetching `init_token` (t = 0) it waits in real time until `t_submit` before
    submitting telemetry so the server-observed clock stays consistent.

    Setting `speed_factor != 1` shortens the wait for testing, breaking clock
    consistency and flagging the attempt result.

    Attributes:
        target_url: Login form or endpoint URL (e.g. http://localhost:8080/web/login).
        api_url: Base URL of the BotShield API (e.g. http://localhost:8000/v1).
        timeout: Maximum wait time in seconds per request.
        speed_factor: Wait acceleration factor (1.0 = real time; other values break clock consistency).
        generator_type: Synthetic generator to use ('l3b' by default, or 'l3a').
        seed: Campaign seed from which per-attempt seeds are derived.
        targets: Fixed or previously measured coordinates; measured live if None and `auto_measure_layout` is True.
        auto_measure_layout: If True, measures the target page layout automatically.
        viewport: Viewport size used for layout measurement and reported in telemetry.
        label: If True, labels the session as a bot via /web/botlab before /init.
    """

    level = BotLevel.L4B

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        timeout: float = DEFAULT_TIMEOUT,
        speed_factor: float = 1.0,
        generator_type: str = "l3b",
        seed: Optional[int] = None,
        session: Optional[requests.Session] = None,
        targets: Optional[dict[str, list[int]]] = None,
        auto_measure_layout: bool = True,
        viewport: tuple[int, int] = DEFAULT_VIEWPORT,
        label: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(seed=seed)
        self.target_url = validate_target_url(target_url)
        self.api_url = validate_target_url(api_url)
        self.timeout = timeout
        self.speed_factor = max(0.1, float(speed_factor))
        self.generator_type = generator_type
        self.http_session = session or requests.Session()
        self.targets = dict(targets) if targets is not None else None
        self.auto_measure_layout = auto_measure_layout
        self.viewport = viewport
        self.label = label
        # Layout measurement error (None if measured successfully or coordinates were explicitly provided)
        self.layout_error: Optional[str] = None

    def get_layout_targets(self) -> dict[str, list[int]]:
        """
        Coordinates of the form elements. Measured once from the rendered page
        and reused; if measurement fails, reference coordinates are used
        and the error is recorded in `layout_error`.
        """
        if self.targets is None:
            if self.auto_measure_layout:
                self.targets, self.layout_error = try_measure_page_layout(
                    target_url=self.target_url,
                    viewport=self.viewport,
                    timeout=self.timeout,
                )
            else:
                self.targets = dict(DEFAULT_MEASURED_TARGETS)
                self.layout_error = "measurement disabled"
        return dict(self.targets)

    def fetch_init_token(self) -> str:
        """Fetches a fresh init_token from /v1/init."""
        init_url = f"{self.api_url.rstrip('/')}/init"
        response = self.http_session.get(init_url, headers={"Accept": "application/json"}, timeout=self.timeout)
        if response.status_code != 200:
            raise RuntimeError(f"Failed to get init_token from {init_url}: code {response.status_code}")
        init_token = response.json().get("init_token")
        if not init_token:
            raise RuntimeError(f"Unexpected response from {init_url}: it does not contain 'init_token'")
        return str(init_token)

    def send_telemetry(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Sends the forged telemetry to /v1/telemetry."""
        response = self.http_session.post(
            f"{self.api_url.rstrip('/')}/telemetry",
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

    def _notes(self, telemetry_status: Optional[int]) -> list[str]:
        """Warnings that go with the attempt result."""
        notes = []
        api_note = describe_telemetry_status(telemetry_status)
        if api_note:
            notes.append(api_note)
        if self.layout_error is not None:
            notes.append("layout not measured: default coordinates")
        if abs(self.speed_factor - 1.0) > 1e-9:
            notes.append(f"accelerated ×{self.speed_factor:g}: inconsistent clock")
        return notes

    def _forge_telemetry(
        self,
        username: str,
        password: str,
        sid: str,
        targets: dict[str, list[int]],
        seed: int,
    ) -> tuple[dict[str, Any], Plan]:
        """
        Generates the plan and the forged telemetry (without init_token, which is requested later).
        """
        payload, plan = forge_consistent_login_telemetry(
            username=username,
            password=password,
            sid=sid,
            init_token="",
            targets=targets,
            generator_type=self.generator_type,
            seed=seed,
            viewport=self.viewport,
        )
        return payload, plan

    def run_attempt(self, username: str, password: str, **kwargs) -> AttemptResult:
        """Runs a single login attempt with measured-layout forged telemetry and real-time pacing."""
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        sid = str(uuid.uuid4())
        init_token: Optional[str] = None
        decision: Optional[str] = None
        raw: dict[str, Any] = {}

        try:
            # 0. Optional session labeling (cookie bs_source=botlab:l4b), outside the plan clock
            label_info = None
            if self.label:
                label_info = label_http_session(self.http_session, self.target_url, self.level.value, self.timeout)
                raw["label"] = label_info
            label_note = unlabeled_note(label_info)

            # 1-2. Layout and plan (before the token: excluded from the server's clock)
            targets = self.get_layout_targets()
            payload, plan = self._forge_telemetry(
                username, password, sid, targets, self.rng.randint(0, 2**31 - 1)
            )
            raw.update({
                "plan_duration_ms": plan.total_duration_ms,
                "measured_targets": targets,
                "layout_error": self.layout_error,
                "speed_factor": self.speed_factor,
            })

            # 3. Token: from this point onward the server measures elapsed time
            t_init = time.perf_counter()
            init_token = self.fetch_init_token()
            payload["init_token"] = init_token

            # 4. Consistent clock: telemetry is sent when the simulated user clicks submit
            send_at = t_init + (payload["meta"]["t_submit"] / 1000.0) / self.speed_factor
            remaining = send_at - time.perf_counter()
            if remaining > 0.001:
                time.sleep(remaining)
            telemetry_res = self.send_telemetry(payload)
            raw["init_to_telemetry_ms"] = round((time.perf_counter() - t_init) * 1000.0, 1)
            decision = telemetry_res["decision"]
            raw.update({"telemetry_status": telemetry_res["status_code"], "telemetry": telemetry_res["raw"]})
            notes = self._notes(telemetry_res["status_code"])
            if label_note:
                notes.append(label_note)

            # 5a. Blocked: like login.js, the login is not submitted
            if decision == "block":
                message = "Access blocked by BotShield after telemetry evaluation"
                return self._result(username, False, 403, message, notes, sid, init_token, decision,
                                    start_time, timestamp_iso, raw)

            # 5b. Login with the same body as login.js, plus bs_token if returned by the API
            login_payload: dict[str, Any] = {"username": username, "password": password}
            telemetry_raw = telemetry_res["raw"]
            if isinstance(telemetry_raw, dict) and telemetry_raw.get("bs_token"):
                login_payload["bs_token"] = telemetry_raw["bs_token"]

            resp = self.http_session.post(
                self.target_url,
                json=login_payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": DEFAULT_USER_AGENT,
                },
                timeout=self.timeout,
            )
            try:
                body = resp.json()
            except ValueError:
                body = {"text": resp.text}
            raw["login"] = body

            success = bool(resp.status_code == 200 and isinstance(body, dict) and body.get("ok", False))
            message = str(body.get("message", "")) if isinstance(body, dict) else ""
            return self._result(username, success, resp.status_code, message, notes, sid, init_token, decision,
                                start_time, timestamp_iso, raw)

        except Exception as exc:
            raw["error"] = str(exc)
            return self._result(username, False, 0, f"Error running {self.level.value}: {exc}", [], sid, init_token,
                                decision, start_time, timestamp_iso, raw)

    def _result(
        self,
        username: str,
        success: bool,
        status_code: int,
        message: str,
        notes: list[str],
        sid: str,
        init_token: Optional[str],
        decision: Optional[str],
        start_time: float,
        timestamp_iso: str,
        raw: dict[str, Any],
    ) -> AttemptResult:
        if notes:
            message = message + "".join(f" [{n}]" for n in notes)
        return AttemptResult(
            level=self.level.value,
            username=username,
            success=success,
            status_code=status_code,
            message=message,
            session_id=sid,
            token_mode=TokenMode.REAL,
            token=init_token,
            decision=decision,
            elapsed_ms=round((time.perf_counter() - start_time) * 1000.0, 2),
            timestamp=timestamp_iso,
            raw_response=raw,
        )

    def run_campaign(
        self,
        credentials: list[tuple[str, str]],
        delay_range: tuple[float, float] = (0.0, 0.0),
        seed: Optional[int] = None,
        **kwargs,
    ) -> CampaignResult:
        """
        Runs a credentials campaign with the L4b bot.
        The layout is measured only once at the start and reused for every attempt.
        An API block counts as a failed login, not as a bot error.
        """
        if seed is not None:
            self.seed = seed
            self.rng = random.Random(seed)

        self.get_layout_targets()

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
            elif result.status_code == 0 or result.status_code >= 400:
                errors += 1
            else:
                failed += 1

        return CampaignResult(
            level=self.level.value,
            total_attempts=len(attempts),
            successful_logins=successful,
            failed_logins=failed,
            errors=errors,
            duration_ms=round((time.perf_counter() - start_time) * 1000.0, 2),
            attempts=attempts,
        )

    def close(self) -> None:
        """Closes the underlying HTTP session."""
        self.http_session.close()
