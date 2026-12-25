"""
Live DOM layout measurement for level L4b.

Uses a headless Playwright probe to read the exact bounding boxes of the login
form elements so forged telemetry matches the rendered page.
"""

from typing import Any, Optional
import warnings

from ..common.config import validate_target_url
from ..l1.bot import resolve_page_url

# Reference coordinates measured on web_login with a 1920x1080 viewport
DEFAULT_MEASURED_TARGETS: dict[str, list[int]] = {
    "user": [810, 468, 300, 43],
    "pass": [810, 553, 300, 43],
    "submit": [810, 623, 300, 42],
}

DEFAULT_SELECTORS: dict[str, str] = {
    "user": "#username",
    "pass": "#password",
    "submit": "button[type='submit']",
}

# In-memory cache to avoid launching the browser on repeated attempts
_LAYOUT_CACHE: dict[str, dict[str, list[int]]] = {}


def clear_layout_cache() -> None:
    """Clears the in-memory cache of layout measurements."""
    _LAYOUT_CACHE.clear()


def try_measure_page_layout(
    target_url: str,
    selectors: Optional[dict[str, str]] = None,
    viewport: tuple[int, int] = (1920, 1080),
    timeout: float = 10.0,
    use_cache: bool = True,
) -> tuple[dict[str, list[int]], Optional[str]]:
    """
    Like `measure_page_layout`, but without hiding the error: returns (targets, error).
    If the measurement fails, targets is the reference layout and error explains why.
    """
    try:
        targets = measure_page_layout(
            target_url=target_url,
            selectors=selectors,
            viewport=viewport,
            timeout=timeout,
            use_cache=use_cache,
            fallback_on_error=False,
        )
        return targets, None
    except RuntimeError as exc:
        return dict(DEFAULT_MEASURED_TARGETS), str(exc)


def measure_page_layout(
    target_url: str,
    selectors: Optional[dict[str, str]] = None,
    viewport: tuple[int, int] = (1920, 1080),
    timeout: float = 10.0,
    use_cache: bool = True,
    fallback_on_error: bool = True,
) -> dict[str, list[int]]:
    """
    Measures the coordinates and dimensions of the form elements directly
    on the target web page using headless Playwright.

    Args:
        target_url: URL of the login form or endpoint.
        selectors: Dictionary of CSS selectors ('user', 'pass', 'submit').
        viewport: Viewport resolution (width, height).
        timeout: Maximum wait time in seconds.
        use_cache: If True, reuses prior measurements for the same URL and viewport.
        fallback_on_error: If True, returns the reference layout on connection errors.

    Returns:
        Dictionary of [x, y, width, height] boxes for 'user', 'pass', and 'submit'.
    """
    valid_url = validate_target_url(target_url)
    page_url = resolve_page_url(valid_url)
    cache_key = f"{page_url}@{viewport[0]}x{viewport[1]}"

    if use_cache and cache_key in _LAYOUT_CACHE:
        return dict(_LAYOUT_CACHE[cache_key])

    active_selectors = dict(DEFAULT_SELECTORS)
    if selectors:
        active_selectors.update(selectors)

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
                page.goto(page_url, timeout=int(timeout * 1000.0), wait_until="domcontentloaded")

                measured: dict[str, list[int]] = {}
                for key, selector in active_selectors.items():
                    page.wait_for_selector(selector, timeout=int(timeout * 1000.0))
                    box = page.locator(selector).bounding_box()
                    if not box:
                        raise RuntimeError(f"Could not determine the bounding box for {selector}")
                    measured[key] = [
                        int(round(box["x"])),
                        int(round(box["y"])),
                        int(round(box["width"])),
                        int(round(box["height"])),
                    ]

                if use_cache:
                    _LAYOUT_CACHE[cache_key] = dict(measured)

                return measured
            finally:
                browser.close()

    except Exception as exc:
        if fallback_on_error:
            warnings.warn(
                f"Could not measure the live layout from {page_url}: {exc}. "
                "The default measured reference layout will be used.",
                RuntimeWarning,
                stacklevel=2,
            )
            return dict(DEFAULT_MEASURED_TARGETS)
        raise RuntimeError(f"Failed to measure the layout at {page_url}: {exc}") from exc
