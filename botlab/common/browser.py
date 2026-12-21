"""Shared helpers for the browser bots (L1, L2, L3a, L3b).

Intercepts the real SDK's traffic (POST /v1/telemetry and /web/login; if the API decides
block/verify/abstain, login.js does not send the login) and handles labelling through /web/botlab.
"""

from typing import Any, Optional
import time
from urllib.parse import quote, urlparse

from playwright.sync_api import BrowserContext, Page, Route

from .base import count_attempt  # noqa: f401  (re-exported for the browser bots)
from .config import validate_target_url
from .models import AttemptResult, TokenMode

# Synthetic HTTP code for the cases where the API blocks the attempt (same convention as L0b).
BLOCKED_STATUS_CODE = 403

# Decisions where login.js shows a CAPTCHA instead of sending the login request.
CHALLENGE_DECISIONS = ("verify", "abstain")
CHALLENGE_MESSAGE = "Access held by BotShield: CAPTCHA required"

API_REJECTION_CODES = (401, 403, 422)

# telemetryData is a global constant, not a property of window.
_SDK_SID_JS = "() => (typeof telemetryData !== 'undefined' ? telemetryData.sid : null)"


def describe_telemetry_status(status: Optional[int]) -> Optional[str]:
    """Describes how the API handled the telemetry, or None if it accepted it."""
    if status is None:
        return "the telemetry never reached the API"
    if 200 <= status < 300:
        return None
    if status in API_REJECTION_CODES:
        return f"telemetry rejected by the API: HTTP {status}"
    return f"API unavailable: HTTP {status}"


class LoginCapture:
    """Intercepts /v1/telemetry and /web/login on a page.

    Ignores login.js's local copy to /web/telemetry so it does not overwrite the API decision.
    """

    def __init__(self) -> None:
        self.telemetry: dict[str, Any] = {}
        self.login: dict[str, Any] = {}

    def attach(self, page: Page) -> None:
        page.route("**/v1/telemetry", self._on_telemetry)
        page.route("**/web/login", self._on_login)

    def _on_telemetry(self, route: Route) -> None:
        try:
            body = route.request.post_data_json
            if isinstance(body, dict):
                self.telemetry["sid"] = body.get("sid")
            response = route.fetch()
            self.telemetry["status"] = response.status
            try:
                self.telemetry["response"] = response.json()
            except Exception:
                self.telemetry["response"] = {"text": response.text()}
            route.fulfill(response=response)
        except Exception as exc:
            self.telemetry["error"] = str(exc)
            try:
                route.continue_()
            except Exception:
                pass

    def _on_login(self, route: Route) -> None:
        try:
            response = route.fetch()
            self.login["status"] = response.status
            try:
                self.login["data"] = response.json()
            except Exception:
                self.login["text"] = response.text()
            route.fulfill(response=response)
        except Exception as exc:
            self.login["route_error"] = str(exc)
            try:
                route.continue_()
            except Exception:
                pass

    @property
    def decision(self) -> Optional[str]:
        """API decision, only if the API answered with a 2xx code."""
        status = self.telemetry.get("status")
        response = self.telemetry.get("response")
        if status is not None and 200 <= status < 300 and isinstance(response, dict):
            return response.get("decision")
        return None

    @property
    def blocked(self) -> bool:
        return self.decision == "block"

    @property
    def challenged(self) -> bool:
        """The API asked for a CAPTCHA and the page did not send the login."""
        return self.decision in CHALLENGE_DECISIONS and "status" not in self.login

    def wait_for_outcome(self, page: Page, timeout_s: float) -> None:
        """Waits for the login response or a block/CAPTCHA decision (which prevents the login)."""
        deadline = time.monotonic() + timeout_s
        while (
            time.monotonic() < deadline
            and "status" not in self.login
            and not self.blocked
            and not self.challenged
        ):
            page.wait_for_timeout(100)


def label_session(context: BrowserContext, page_url: str, bot_name: str, timeout_s: float) -> dict[str, Any]:
    """Visits /web/botlab?bot=<name> to get the bs_source cookie in the browser context.

    Returns {'labeled', 'label', 'status'}; if the route returns 404, it carries on without a label.
    """
    parsed = urlparse(page_url)
    name = bot_name.lower()
    label_url = validate_target_url(f"{parsed.scheme}://{parsed.netloc}/web/botlab?bot={quote(name)}")
    info: dict[str, Any] = {"labeled": False, "label": f"botlab:{name}", "status": None}
    try:
        # context.request shares the cookie store of the browser context.
        response = context.request.get(label_url, max_redirects=0, timeout=timeout_s * 1000)
        info["status"] = response.status
        cookies = context.cookies(f"{parsed.scheme}://{parsed.netloc}/")
        info["labeled"] = any(c["name"] == "bs_source" for c in cookies)
    except Exception as exc:
        info["error"] = str(exc)
    return info


def build_browser_result(
    level: str,
    username: str,
    page: Page,
    capture: LoginCapture,
    start_time: float,
    timestamp_iso: str,
    result_selector: str,
    extra_raw: Optional[dict[str, Any]] = None,
) -> AttemptResult:
    """Builds the AttemptResult from the network capture and the DOM state."""
    # When an attempt is blocked, login.js updates the result box asynchronously.
    if capture.blocked:
        try:
            page.wait_for_function(
                f"() => {{ const el = document.querySelector({result_selector!r}); "
                "return el && el.textContent && el.textContent !== 'Checking...'; }",
                timeout=1000,
            )
        except Exception:
            pass

    dom_message = ""
    try:
        element = page.query_selector(result_selector)
        if element:
            dom_message = element.inner_text().strip()
    except Exception:
        pass

    sid = capture.telemetry.get("sid")
    if not sid:
        try:
            sid = page.evaluate(_SDK_SID_JS)
        except Exception:
            sid = None

    redirected_to_welcome = "welcome.html" in page.url
    login_data = capture.login.get("data")

    if capture.blocked:
        success = False
        status_code = BLOCKED_STATUS_CODE
        message = dom_message or "Access blocked by BotShield"
    elif capture.challenged:
        success = False
        status_code = BLOCKED_STATUS_CODE
        message = f"{CHALLENGE_MESSAGE} (decision: {capture.decision})"
    else:
        status_code = capture.login.get("status", 200 if redirected_to_welcome else 0)
        if isinstance(login_data, dict):
            success = bool(login_data.get("ok", False) or redirected_to_welcome)
            message = login_data.get("message") or dom_message or ("Login successful" if success else "Login failed")
        else:
            success = redirected_to_welcome
            message = dom_message or ("Login successful" if success else "No login response")

    note = describe_telemetry_status(capture.telemetry.get("status"))
    if note:
        message = f"{message} [{note}]"

    raw: dict[str, Any] = {
        "login": login_data if isinstance(login_data, dict) else None,
        "telemetry_status": capture.telemetry.get("status"),
        "telemetry": capture.telemetry.get("response"),
    }
    if extra_raw:
        raw.update(extra_raw)

    return AttemptResult(
        level=level,
        username=username,
        success=success,
        status_code=status_code,
        message=message,
        session_id=str(sid) if sid else None,
        token_mode=TokenMode.REAL,
        token=None,  # the SDK handles the token inside the browser
        decision=capture.decision,
        elapsed_ms=round((time.perf_counter() - start_time) * 1000.0, 2),
        timestamp=timestamp_iso,
        raw_response=raw,
    )


def place_cursor_before_navigation(page: Page, x: float, y: float) -> None:
    """Places the cursor at (x, y) on a blank document before loading the login.

    Prevents Chromium from emitting a synthetic pointermove at (0, 0) on load and polluting the SDK's first sample.
    """
    page.set_content("<html><body style='margin:0;height:100vh'></body></html>")
    page.mouse.move(x, y)


# (t_ms relative to t_zero, kind [move|mouse_down|mouse_up|key_down|key_up], x, y, key)
TimedAction = tuple[float, str, Optional[float], Optional[float], Optional[str]]


def execute_timed_actions(
    page: Page,
    actions: list[TimedAction],
    t_zero: float,
    speed_factor: float = 1.0,
) -> dict[str, float]:
    """Replays timed actions in real time relative to t_zero (perf_counter).

    When running late (mouse.move waits ~16.7 ms/frame), it skips intermediate moves but never clicks or keys,
    and keeps each press's planned duration from the actual down. Returns moves_skipped and max_lag_ms.
    """
    ordered = sorted(actions, key=lambda a: a[0])
    speed = max(float(speed_factor), 0.1)

    def due(t_ms: float) -> float:
        return t_zero + t_ms / (1000.0 * speed)

    # press_id -> (planned t_ms, actual perf_counter of the down)
    pressed: dict[str, tuple[float, float]] = {}
    skipped = 0
    max_lag = 0.0

    for i, (t_ms, kind, x, y, key) in enumerate(ordered):
        target = due(t_ms)

        if kind == "move":
            following = ordered[i + 1] if i + 1 < len(ordered) else None
            if following is not None and following[1] == "move" and time.perf_counter() >= due(following[0]):
                skipped += 1
                continue

        press_id = "mouse" if kind.startswith("mouse_") else f"key:{key}"
        if kind in ("mouse_up", "key_up") and press_id in pressed:
            planned_down, actual_down = pressed.pop(press_id)
            duration = (t_ms - planned_down) / (1000.0 * speed)
            target = max(target, actual_down + duration)

        wait = target - time.perf_counter()
        if wait > 0.001:
            time.sleep(wait)
        max_lag = max(max_lag, (time.perf_counter() - due(t_ms)) * 1000.0)

        if kind == "move":
            page.mouse.move(x, y)
        elif kind == "mouse_down":
            page.mouse.down()
        elif kind == "mouse_up":
            page.mouse.up()
        elif kind == "key_down":
            page.keyboard.down(key)
        elif kind == "key_up":
            page.keyboard.up(key)

        if kind in ("mouse_down", "key_down"):
            pressed[press_id] = (t_ms, time.perf_counter())

    return {"moves_skipped": skipped, "max_lag_ms": round(max_lag, 1)}


HEADED_CLOSE_DELAY_S = 1.0

# Draws a virtual Playwright cursor in headed mode (the operating system does not draw it).
# Uses pointer-events: none so it does not alter the events the page and the SDK receive.
_CURSOR_OVERLAY_SCRIPT = """
(() => {
    if (window.__botlabCursor) return;
    window.__botlabCursor = true;
    const dot = document.createElement('div');
    dot.style.cssText = 'position:fixed;left:0;top:0;width:18px;height:18px;margin:-9px 0 0 -9px;'
        + 'border-radius:50%;background:rgba(220,38,38,.55);border:2px solid #fff;'
        + 'box-shadow:0 0 4px rgba(0,0,0,.6);pointer-events:none;z-index:2147483647;display:none;'
        + 'transition:transform .08s';
    const attach = () => document.documentElement.appendChild(dot);
    if (document.documentElement) attach(); else document.addEventListener('DOMContentLoaded', attach);
    document.addEventListener('mousemove', (e) => {
        dot.style.display = 'block';
        dot.style.left = e.clientX + 'px';
        dot.style.top = e.clientY + 'px';
    }, true);
    document.addEventListener('mousedown', () => { dot.style.transform = 'scale(0.6)'; }, true);
    document.addEventListener('mouseup', () => { dot.style.transform = 'scale(1)'; }, true);
})();
"""


def show_cursor_if_headed(context: BrowserContext, headless: bool) -> None:
    """In a visible browser (demos), draws the mouse position on the page. Does nothing in headless mode."""
    if not headless:
        context.add_init_script(_CURSOR_OVERLAY_SCRIPT)


def linger_if_headed(page: Page, headless: bool) -> None:
    """In a visible browser (demos), keeps the window open for a moment so the result can be seen."""
    if headless:
        return
    try:
        page.wait_for_timeout(HEADED_CLOSE_DELAY_S * 1000)
    except Exception:
        pass


def speed_note(speed_factor: float) -> Optional[str]:
    """Note for accelerated runs: their timing is not human and must not be used as data."""
    if abs(speed_factor - 1.0) < 1e-9:
        return None
    return f"accelerated ×{speed_factor:g}: non-human timing"
