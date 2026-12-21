"""L2 bot: Chromium with fingerprint patches, uniform typing and linear mouse with jitter.

Applies basic evasion patches (webdriver, User-Agent, locale, window.chrome, plugins),
types at fixed intervals and moves the mouse in a straight line with jitter to each field.
"""

from datetime import datetime, timezone
import time
from typing import Any, Optional
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from ..common.base import BaseBot
from ..common.browser import (
    LoginCapture,
    build_browser_result,
    count_attempt,
    label_session,
    linger_if_headed,
    show_cursor_if_headed,
)
from ..common.config import DEFAULT_API_URL, DEFAULT_TIMEOUT, DEFAULT_WEB_URL, validate_target_url
from ..common.models import AttemptResult, BotLevel, CampaignResult, TokenMode
from ..l1.bot import resolve_page_url
from .motion import move_linear_with_jitter
from .patches import PATCHED_LAUNCH_ARGS, apply_fingerprint_patches, patched_context_options


class L2Bot(BaseBot):
    """L2 bot on Chromium with fingerprint patches, uniform typing (`press_sequentially`)
    and linear mouse movement with jitter (~60 Hz).
    If `label=True`, it labels the session through /web/botlab before the login.
    """

    level = BotLevel.L2

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        browser_type: str = "chromium",
        headless: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
        seed: Optional[int] = None,
        typing_delay_ms: float = 80.0,
        jitter_px: float = 2.5,
        step_px: float = 15.0,
        step_interval_s: float = 0.016,
        patch_fingerprint: bool = True,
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
        self.typing_delay_ms = typing_delay_ms
        self.jitter_px = jitter_px
        self.step_px = step_px
        self.step_interval_s = step_interval_s
        self.patch_fingerprint = patch_fingerprint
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
        """Starts Playwright and the browser if they are not running."""
        if self._browser is None or not self._browser.is_connected():
            self._playwright = sync_playwright().start()
            launcher = getattr(self._playwright, self.browser_type, self._playwright.chromium)
            launch_args = PATCHED_LAUNCH_ARGS if self.patch_fingerprint else []
            self._browser = launcher.launch(headless=self.headless, args=launch_args)
            # The modified User-Agent depends on the launched browser: it is computed once per browser.
            self._context_options = patched_context_options(self._browser) if self.patch_fingerprint else {}
        return self._browser

    def _create_context(self, browser: Browser) -> BrowserContext:
        """Creates a context and applies the L2 fingerprint patches."""
        context = browser.new_context(**self._context_options)
        if self.patch_fingerprint:
            apply_fingerprint_patches(context)
        return context

    def close(self) -> None:
        """Closes the browser and the Playwright instance."""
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

    def __enter__(self) -> "L2Bot":
        self._in_context = True
        self._ensure_browser()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._in_context = False
        self.close()

    def _get_element_center(self, page: Page, selector: str) -> tuple[float, float]:
        """Gets the coordinates of the centre of the given element."""
        page.wait_for_selector(selector)
        box = page.locator(selector).bounding_box()
        if not box:
            raise RuntimeError(f"Could not determine the bounding box for {selector}")
        return (box["x"] + box["width"] / 2.0, box["y"] + box["height"] / 2.0)

    def _move_and_click(self, page: Page, cur_pos: tuple[float, float], selector: str) -> tuple[float, float]:
        """Moves the mouse in a straight line with jitter to the element's centre and clicks it."""
        target = self._get_element_center(page, selector)
        cur_pos = move_linear_with_jitter(
            page=page,
            start_pos=cur_pos,
            target_pos=target,
            rng=self.rng,
            jitter_px=self.jitter_px,
            step_px=self.step_px,
            step_interval_s=self.step_interval_s,
        )
        page.mouse.down()
        page.mouse.up()
        return cur_pos

    def run_attempt(self, username: str, password: str, **kwargs) -> AttemptResult:
        """Runs an L2 login attempt: creates a context with fingerprint patches,
        opens the form, moves the mouse with jitter and types uniformly until submit.
        """
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()

        was_open = self._browser is not None
        browser = self._ensure_browser()
        context: BrowserContext = self._create_context(browser)
        page: Page = context.new_page()
        capture = LoginCapture()
        label_info: Optional[dict[str, Any]] = None

        try:
            capture.attach(page)
            show_cursor_if_headed(context, self.headless)
            page.set_default_timeout(int(self.timeout * 1000))

            # Optional labelling (bs_source=botlab:l2 cookie).
            if self.label:
                label_info = label_session(context, self.page_url, self.level.value, self.timeout)

            page.goto(self.page_url)
            page.wait_for_selector(self.user_selector)

            cur_pos = (50.0, 50.0)
            page.mouse.move(*cur_pos)

            cur_pos = self._move_and_click(page, cur_pos, self.user_selector)
            page.locator(self.user_selector).press_sequentially(username, delay=self.typing_delay_ms)

            cur_pos = self._move_and_click(page, cur_pos, self.pass_selector)
            page.locator(self.pass_selector).press_sequentially(password, delay=self.typing_delay_ms)

            cur_pos = self._move_and_click(page, cur_pos, self.submit_selector)

            # If the API returns "block", the login request is not sent.
            capture.wait_for_outcome(page, self.timeout)

            result = build_browser_result(
                level=self.level.value,
                username=username,
                page=page,
                capture=capture,
                start_time=start_time,
                timestamp_iso=timestamp_iso,
                result_selector=self.result_selector,
                extra_raw={"label": label_info} if label_info is not None else None,
            )
            if label_info is not None and not label_info["labeled"]:
                result.message = f"{result.message} [unlabelled session: /web/botlab HTTP {label_info['status']}]"
            return result

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return AttemptResult(
                level=self.level.value,
                username=username,
                success=False,
                status_code=0,
                message=f"L2 browser error: {exc}",
                session_id=None,
                token_mode=TokenMode.REAL,
                token=None,
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp_iso,
            )
        finally:
            linger_if_headed(page, self.headless)
            page.close()
            context.close()
            if not self._in_context and not was_open:
                self.close()

    def run_campaign(
        self,
        credentials: list[tuple[str, str]],
        delay_range: tuple[float, float] = (0.0, 0.0),
        **kwargs,
    ) -> CampaignResult:
        """
        Runs an optimized campaign reusing the open browser.
        An API block counts as a failed login, not as a bot error.
        """
        was_open = self._browser is not None
        start_time = time.perf_counter()
        attempts: list[AttemptResult] = []
        totals = {"success": 0, "failed": 0, "error": 0}

        min_delay, max_delay = delay_range

        try:
            self._ensure_browser()
            for i, (username, password) in enumerate(credentials):
                if i > 0 and max_delay > 0:
                    sleep_time = self.rng.uniform(min_delay, max_delay)
                    time.sleep(sleep_time)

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
