"""Naive anti-detect Chromium fingerprint patches for level L2.

Covers launch flags, context User-Agent/locale, and an init script (`window.chrome`,
plugins, `permissions.query`). Deliberately basic: `navigator.plugins` is not a real
`PluginArray` and screen dimensions still match the viewport.
"""

from typing import Any, Optional
from playwright.sync_api import Browser, BrowserContext

# Chromium launch arguments to hide automation mode
PATCHED_LAUNCH_ARGS: list[str] = ["--disable-blink-features=AutomationControlled"]

# Simulated browser locale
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
    """Return the browser's User-Agent with `HeadlessChrome` replaced by `Chrome`."""
    context = browser.new_context()
    try:
        page = context.new_page()
        user_agent = page.evaluate("() => navigator.userAgent")
    finally:
        context.close()
    return user_agent.replace("HeadlessChrome", "Chrome")


def patched_context_options(browser: Browser) -> dict[str, Any]:
    """Build `browser.new_context()` options with the patched User-Agent and locale."""
    return {
        "user_agent": unheadless_user_agent(browser),
        "locale": PATCHED_LOCALE,
    }


def apply_fingerprint_patches(
    context: BrowserContext,
    custom_script: Optional[str] = None,
) -> None:
    """Inject the fingerprint patch script into `context` so it runs before page scripts."""
    script = custom_script or FINGERPRINT_PATCH_SCRIPT
    context.add_init_script(script)
