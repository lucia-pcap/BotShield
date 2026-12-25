"""Shared configuration and environment variables for Botlab."""

import os
from urllib.parse import urlparse

# Default URLs for BotShield services (targeting the local stack from api/compose.test.yaml).
DEFAULT_WEB_URL = os.environ.get("BOTSHIELD_WEB_URL", "http://localhost:8080/web/login")
DEFAULT_API_URL = os.environ.get("BOTSHIELD_API_URL", "http://localhost:8000/v1")

# SDK version declared by forged telemetry levels (L0b, L4a, L4b), matching web_login/static/collector.js.
# If it does not match, the meta.sdk field reveals that the telemetry was forged.
SDK_VERSION = "1.3.2"

# Default timeout for network requests in seconds.
DEFAULT_TIMEOUT = float(os.environ.get("BOTSHIELD_TIMEOUT", "5.0"))

# Forbidden paths for Botlab (project safety invariant: never target /study).
FORBIDDEN_PATHS = ("/study", "/web/study")


def validate_target_url(url: str) -> str:
    """Validate that the target URL is non-empty and does not target `/study`.

    Raises:
        ValueError: If the URL is empty or targets a human study endpoint.
    """
    if not url:
        raise ValueError("The target URL cannot be empty.")

    parsed = urlparse(url)
    path = parsed.path.lower()

    for forbidden in FORBIDDEN_PATHS:
        if forbidden in path:
            raise ValueError(
                f"Safety invariant violated: Botlab must NEVER target human study "
                f"endpoints ('{forbidden}'). Blocked URL: {url}"
            )

    return url
