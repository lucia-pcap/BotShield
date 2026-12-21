"""Labelling of bot sessions for training data through /web/botlab.

The server (with BOTSHIELD_COLLECT=1) sets the cookie bs_source=botlab:<name>; it never comes from the bot's JSON.
Browser bots use common.browser.label_session and HTTP-forged ones use label_http_session.
"""

from typing import Any, Optional
from urllib.parse import quote, urlparse

import requests

from .config import validate_target_url

SOURCE_COOKIE = "bs_source"


def botlab_label_url(target_url: str, bot_name: str) -> str:
    """URL of /web/botlab on the same host as the target website."""
    parsed = urlparse(target_url)
    return validate_target_url(f"{parsed.scheme}://{parsed.netloc}/web/botlab?bot={quote(bot_name.lower())}")


def label_http_session(
    session: requests.Session, target_url: str, bot_name: str, timeout_s: float
) -> dict[str, Any]:
    """Visits /web/botlab with the HTTP session so it stores bs_source for /v1/init and /v1/telemetry.

    Returns {'labeled', 'label', 'status'}; if the route returns 404, it carries on without a label.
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
    """Note for the result message when a label was requested but not obtained."""
    if info is None or info.get("labeled"):
        return None
    return f"unlabelled session: /web/botlab HTTP {info.get('status')}"
