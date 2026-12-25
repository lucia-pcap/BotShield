"""Level L3a bot: synthetic minimum-jerk/Bézier/Fitts mouse and lognormal typing executor."""

from datetime import datetime, timezone
import random
import time
from typing import Any, Optional
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from ..common.base import BaseBot
from ..common.browser import (
    LoginCapture,
    TimedAction,
    build_browser_result,
    count_attempt,
    execute_timed_actions,
    label_session,
    linger_if_headed,
    place_cursor_before_navigation,
    show_cursor_if_headed,
    speed_note,
)
from ..common.config import DEFAULT_API_URL, DEFAULT_TIMEOUT, DEFAULT_WEB_URL, validate_target_url
from ..common.models import AttemptResult, BotLevel, CampaignResult, TokenMode
from ..l1.bot import resolve_page_url
from ..l2.patches import PATCHED_LAUNCH_ARGS, apply_fingerprint_patches, patched_context_options
from .generator import generate_login_plan
from .plan import Plan, PlanActionType

# Translation of Plan actions into the shared executor's format.
# Indexed by value ("mouse_move", etc.) rather than by class, because L3b defines
# its own copy of PlanActionType with the same values.
_PLAN_KINDS = {
    PlanActionType.MOUSE_MOVE.value: "move",
    PlanActionType.MOUSE_DOWN.value: "mouse_down",
    PlanActionType.MOUSE_UP.value: "mouse_up",
    PlanActionType.KEY_DOWN.value: "key_down",
    PlanActionType.KEY_UP.value: "key_up",
}


def plan_to_timed_actions(plan: Plan) -> list[TimedAction]:
    """Convert a Plan (from L3a or L3b) into timed actions for `execute_timed_actions`."""
    return [
        (a.t_ms, _PLAN_KINDS[a.action_type.value], a.x, a.y, a.key)
        for a in plan.actions
        if a.action_type.value in _PLAN_KINDS
    ]


def random_start_position(rng: random.Random, viewport: dict[str, int]) -> tuple[float, float]:
    """Random initial mouse position inside the viewport (not always the same pixel)."""
    width, height = viewport["width"], viewport["height"]
    return (round(rng.uniform(20.0, width - 20.0), 1), round(rng.uniform(20.0, height - 20.0), 1))


class L3aBot(BaseBot):
    """
    Level L3a bot (training family).

    Decouples pure synthetic behavior generation from browser execution: measures the
    live DOM element bounds, builds a seed-reproducible `Plan` using Fitts's law,
    cubic Bézier curves, minimum-jerk velocity profiles, and lognormal typing, and
    replays it in real time in Chromium with L2's patched fingerprint.

    Setting `speed_factor != 1` accelerates replay for testing, but produces non-human
    timings and flags the result so it is excluded from training data.

    Attributes:
        target_url: Login page or endpoint URL (e.g. `http://localhost:8080/web/login`).
        api_url: Base URL of the BotShield API (e.g. `http://localhost:8000/v1`).
        browser_type: Playwright browser engine ('chromium' by default).
        headless: Run without a visible browser window.
        timeout: Maximum wait time in seconds per operation.
        speed_factor: Plan replay acceleration factor (1.0 = real time).
        seed: Random seed for reproducible plans.
        label: If True, labels the session as a bot via /web/botlab before login.
    """

    level = BotLevel.L3A

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        browser_type: str = "chromium",
        headless: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
        speed_factor: float = 1.0,
        seed: Optional[int] = None,
        user_selector: str = "#username",
        pass_selector: str = "#password",
        submit_selector: str = "button[type='submit']",
        result_selector: str = "#result",
        label: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(seed=seed)
        self.target_url = validate_target_url(target_url)
        self.api_url = validate_target_url(api_url)
        self.page_url = resolve_page_url(self.target_url)
        self.browser_type = browser_type.lower()
        self.headless = headless
        self.timeout = timeout
        self.speed_factor = max(0.1, float(speed_factor))
        self.user_selector = user_selector
        self.pass_selector = pass_selector
        self.submit_selector = submit_selector
        self.result_selector = result_selector
        self.label = label

        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context_options: dict[str, Any] = {}
        self._in_context: bool = False

    def _ensure_browser(self) -> Browser:
        if self._browser is None or not self._browser.is_connected():
            self._playwright = sync_playwright().start()
            launcher = getattr(self._playwright, self.browser_type, self._playwright.chromium)
            self._browser = launcher.launch(headless=self.headless, args=PATCHED_LAUNCH_ARGS)
            self._context_options = patched_context_options(self._browser)
        return self._browser

    def close(self) -> None:
        if self._browser is not None:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None

        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
            self._playwright = None

    def __enter__(self) -> "L3aBot":
        self._in_context = True
        self._ensure_browser()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._in_context = False
        self.close()

    def _get_bounding_box(self, page: Page, selector: str) -> dict[str, float]:
        """Retrieve the bounding box of an element on the page."""
        locator = page.locator(selector)
        locator.wait_for(state="visible", timeout=int(self.timeout * 1000))
        box = locator.bounding_box()
        if not box:
            return {"x": 100.0, "y": 100.0, "width": 150.0, "height": 35.0}
        return {"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]}

    def _generate_plan(self, **kwargs: Any) -> Plan:
        """Build the synthetic `Plan` for an attempt (overridden by subclasses such as L3b)."""
        return generate_login_plan(**kwargs)

    def execute_plan(self, page: Page, plan: Plan) -> dict[str, float]:
        """Replay the `Plan` in real time (scaled by `speed_factor`) via the shared executor."""
        return execute_timed_actions(page, plan_to_timed_actions(plan), time.perf_counter(), self.speed_factor)

    def run_attempt(self, username: str = "demo", password: str = "1234", **kwargs) -> AttemptResult:
        """Run a single login attempt using this family's synthetic generator."""
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()

        was_open = self._browser is not None
        browser = self._ensure_browser()
        context: BrowserContext = browser.new_context(**self._context_options)
        apply_fingerprint_patches(context)
        page = context.new_page()
        capture = LoginCapture()
        label_info: Optional[dict[str, Any]] = None

        try:
            capture.attach(page)
            show_cursor_if_headed(context, self.headless)
            page.set_default_timeout(int(self.timeout * 1000))

            if self.label:
                label_info = label_session(context, self.page_url, self.level.value, self.timeout)

            # 1. Place the mouse at a random initial point and load the page
            viewport = page.viewport_size or {"width": 1280, "height": 720}
            initial_mouse_pos = random_start_position(self.rng, viewport)
            place_cursor_before_navigation(page, *initial_mouse_pos)
            page.goto(self.page_url)
            page.wait_for_selector(self.user_selector)

            # 2. Measure the actual layout of the elements
            user_box = self._get_bounding_box(page, self.user_selector)
            pass_box = self._get_bounding_box(page, self.pass_selector)
            submit_box = self._get_bounding_box(page, self.submit_selector)

            # 3. Generate the pure synthetic Plan using the family's generator
            plan = self._generate_plan(
                user_box=user_box,
                pass_box=pass_box,
                submit_box=submit_box,
                username=username,
                password=password,
                initial_mouse_pos=initial_mouse_pos,
                seed=self.rng.randint(0, 2**31 - 1),
            )

            # 4. Replay the Plan in the browser
            execution = self.execute_plan(page, plan)

            # 5. Wait for the login outcome or an API block
            capture.wait_for_outcome(page, self.timeout)

            result = build_browser_result(
                level=self.level.value,
                username=username,
                page=page,
                capture=capture,
                start_time=start_time,
                timestamp_iso=timestamp_iso,
                result_selector=self.result_selector,
                extra_raw={
                    "label": label_info,
                    "speed_factor": self.speed_factor,
                    "plan_seed": plan.seed,
                    "execution": execution,
                },
            )
            note = speed_note(self.speed_factor)
            if note:
                result.message = f"{result.message} [{note}]"
            if label_info is not None and not label_info["labeled"]:
                result.message = f"{result.message} [unlabeled session: /web/botlab HTTP {label_info['status']}]"
            return result

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AttemptResult(
                level=self.level.value,
                username=username,
                success=False,
                status_code=0,
                message=f"Error running {self.level.value}: {exc}",
                session_id=None,
                token_mode=TokenMode.REAL,
                token=None,
                decision=None,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
                raw_response={"error": str(exc)},
            )
        finally:
            linger_if_headed(page, self.headless)
            try:
                page.close()
            except Exception:
                pass
            try:
                context.close()
            except Exception:
                pass
            if not self._in_context and not was_open:
                self.close()

    def run_campaign(
        self,
        credentials: list[tuple[str, str]],
        delay_range: tuple[float, float] = (0.0, 0.0),
        seed: Optional[int] = None,
        **kwargs,
    ) -> CampaignResult:
        """
        Run a campaign of multiple login attempts.
        An API block counts as a failed login, not as a bot error.
        """
        if seed is not None:
            self.seed = seed
            self.rng = random.Random(seed)

        was_open = self._browser is not None
        start_time = time.perf_counter()
        attempts: list[AttemptResult] = []
        totals = {"success": 0, "failed": 0, "error": 0}

        min_delay, max_delay = delay_range

        try:
            self._ensure_browser()
            for i, (username, password) in enumerate(credentials):
                if i > 0 and max_delay > 0:
                    time.sleep(self.rng.uniform(min_delay, max_delay))

                result = self.run_attempt(username, password, **kwargs)
                attempts.append(result)
                totals[count_attempt(result)] += 1

            total_duration_ms = (time.perf_counter() - start_time) * 1000.0

            return CampaignResult(
                level=self.level.value,
                total_attempts=len(credentials),
                successful_logins=totals["success"],
                failed_logins=totals["failed"],
                errors=totals["error"],
                duration_ms=round(total_duration_ms, 2),
                attempts=attempts,
            )
        finally:
            if not was_open:
                self.close()
