"""Level L1 bot: default unpatched Playwright (`fill`, `click`)."""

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


def resolve_page_url(target_url: str) -> str:
    """Resolve the HTML login page URL from a form or POST endpoint URL."""
    url = target_url.strip()
    if url.endswith("/login"):
        return url[:-len("/login")] + "/"
    if url.endswith("/web"):
        return url + "/"
    return url


class L1Bot(BaseBot):
    """Level L1 bot (default Playwright without evasion).

    Drives an unpatched browser via Playwright so the login page's SDK collects real
    telemetry, and interacts with the form using standard `page.fill()` and
    `page.click()` primitives.

    Attributes:
        target_url: Login page or endpoint URL (e.g. `http://localhost:8080/web/login`).
        api_url: BotShield API base URL (e.g. `http://localhost:8000/v1`).
        browser_type: Playwright browser engine (`chromium`, `firefox`, or `webkit`).
        headless: Whether to run without a visible window.
        timeout: Per-operation timeout in seconds.
        seed: Random seed for campaign delay reproducibility.
        label: If True, labels the session via `/web/botlab` before login.
    """

    level = BotLevel.L1

    def __init__(
        self,
        target_url: str = DEFAULT_WEB_URL,
        api_url: str = DEFAULT_API_URL,
        browser_type: str = "chromium",
        headless: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
        seed: Optional[int] = None,
        slow_mo: float = 0.0,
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
        self.slow_mo = slow_mo
        self.user_selector = user_selector
        self.pass_selector = pass_selector
        self.submit_selector = submit_selector
        self.result_selector = result_selector
        self.label = label

        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._in_context: bool = False

    def _ensure_browser(self) -> Browser:
        """Initialize Playwright and launch the browser if not already running."""
        if self._browser is None or not self._browser.is_connected():
            self._playwright = sync_playwright().start()
            launcher = getattr(self._playwright, self.browser_type, self._playwright.chromium)
            self._browser = launcher.launch(
                headless=self.headless,
                slow_mo=self.slow_mo,
            )
        return self._browser

    def close(self) -> None:
        """Close the browser and stop the Playwright instance."""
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

    def __enter__(self) -> "L1Bot":
        self._in_context = True
        self._ensure_browser()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._in_context = False
        self.close()

    def run_attempt(self, username: str, password: str, **kwargs) -> AttemptResult:
        """Run a single login attempt using standard Playwright `fill` and `click`."""
        start_time = time.perf_counter()
        timestamp_iso = datetime.now(timezone.utc).isoformat()

        was_open = self._browser is not None
        browser = self._ensure_browser()
        context: BrowserContext = browser.new_context()
        page: Page = context.new_page()
        capture = LoginCapture()
        label_info: Optional[dict[str, Any]] = None

        try:
            capture.attach(page)
            show_cursor_if_headed(context, self.headless)
            page.set_default_timeout(int(self.timeout * 1000))

            # 1. Optional session labeling (bs_source=botlab:l1 cookie)
            if self.label:
                label_info = label_session(context, self.page_url, self.level.value, self.timeout)

            # 2. Navigate to the login page
            page.goto(self.page_url)
            page.wait_for_selector(self.user_selector)

            # 3. Fill fields using default Playwright (fill)
            page.fill(self.user_selector, username)
            page.fill(self.pass_selector, password)

            # 4. Submit form with standard click (click)
            page.click(self.submit_selector)

            # 5. Wait for login or API block (after a block, no login request is sent)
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
                message=f"L1 browser error: {exc}",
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
        """Run a campaign reusing a single browser instance across attempts."""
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
