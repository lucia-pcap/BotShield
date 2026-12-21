"""Basic browser fingerprint patches for L2.

They act on three fronts: the `--disable-blink-features=AutomationControlled` argument
(native `navigator.webdriver` set to `false`), the context with a User-Agent without "Headless" and a `locale`,
and an injected script (`window.chrome`, simulated plugins and `permissions.query`). They are deliberately basic.
"""

from typing import Any, Optional
from playwright.sync_api import Browser, BrowserContext

PATCHED_LAUNCH_ARGS: list[str] = ["--disable-blink-features=AutomationControlled"]

PATCHED_LOCALE = "es-ES"

FINGERPRINT_PATCH_SCRIPT = """
(() => {
    // 1. Simulates window.chrome with runtime.
    try {
        if (!window.chrome) {
            window.chrome = {
                runtime: {},
                loadTimes: function() {},
                csi: function() {},
                app: {}
            };
        }
    } catch (e) {}

    // 2. Simulates a non-empty plugin list.
    try {
        const fakePlugins = [
            { name: "Chrome PDF Plugin", filename: "internal-pdf-viewer", description: "Portable Document Format" },
            { name: "Chrome PDF Viewer", filename: "mhjfbmdgcfjbbpaeojofohoefgiehjai", description: "" },
            { name: "Native Client", filename: "internal-nacl-plugin", description: "" }
        ];
        Object.defineProperty(navigator, 'plugins', {
            get: () => fakePlugins,
            configurable: true
        });
    } catch (e) {}

    // 3. Replaces navigator.permissions.query.
    try {
        // Calling a native method without its object raises "Illegal invocation".
        const originalQuery = window.navigator.permissions.query.bind(window.navigator.permissions);
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
    } catch (e) {}
})();
"""


def unheadless_user_agent(browser: Browser) -> str:
    """
    Returns the real User-Agent of the launched browser without the "Headless" mark
    (HeadlessChrome/156... -> Chrome/156...), keeping the version and platform.
    """
    context = browser.new_context()
    try:
        page = context.new_page()
        user_agent = page.evaluate("() => navigator.userAgent")
    finally:
        context.close()
    return user_agent.replace("HeadlessChrome", "Chrome")


def patched_context_options(browser: Browser) -> dict[str, Any]:
    """Options for `browser.new_context()` with the modified fingerprint (User-Agent and locale)."""
    return {
        "user_agent": unheadless_user_agent(browser),
        "locale": PATCHED_LOCALE,
    }


def apply_fingerprint_patches(
    context: BrowserContext,
    custom_script: Optional[str] = None,
) -> None:
    """
    Injects the fingerprint modification scripts into the Playwright context.
    They run before any script of the web page.
    """
    script = custom_script or FINGERPRINT_PATCH_SCRIPT
    context.add_init_script(script)
