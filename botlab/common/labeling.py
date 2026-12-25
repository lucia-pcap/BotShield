"""Server-side bot session labeling via `/web/botlab` for training data collection.

HTTP bots (L0b, L4a, L4b) use `label_http_session`; browser bots use `common.browser.label_session`.
"""

from typing import Any, Optional
from urllib.parse import quote, urlparse

import requests

from .config import validate_target_url

SOURCE_COOKIE = "bs_source"


def botlab_label_url(target_url: str, bot_name: str) -> str:
    """Build the `/web/botlab` URL on the same host as the target web application."""
    parsed = urlparse(target_url)
    return validate_target_url(f"{parsed.scheme}://{parsed.netloc}/web/botlab?bot={quote(bot_name.lower())}")


def label_http_session(
    session: requests.Session, target_url: str, bot_name: str, timeout_s: float
) -> dict[str, Any]:
    """Visit `/web/botlab` with the bot's HTTP session to store the `bs_source` cookie.

    The server sets the cookie (never the bot's JSON payload), which is then sent with
    `/v1/init` and `/v1/telemetry`. Returns a dict with `labeled`, `label`, and `status`;
    if the route is disabled (HTTP 404), the bot continues unlabeled.
    """
    info: dict[str, Any] = {"labeled": False, "label": f"botlab:{bot_name.lower()}", "status": None}
    try:
        response = session.get(botlab_label_url(target_url, bot_name), allow_redirects=False, timeout=timeout_s)
        info["status"] = response.status_code
        info["labeled"] = session.cookies.get(SOURCE_COOKIE) is not None
    except requests.RequestException as exc:
        info["error"] = str(exc)
    return info


def unlabeled_note(info: Optional[dict[str, Any]]) -> Optional[str]:
    """Return a status note when a label was requested but could not be obtained."""
    if info is None or info.get("labeled"):
        return None
    return f"unlabelled session: /web/botlab HTTP {info.get('status')}"
