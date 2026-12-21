"""Shared configuration and environment variables for Botlab."""

import os
from urllib.parse import urlparse

# By default it targets the local stack started with api/compose.test.yaml.
DEFAULT_WEB_URL = os.environ.get("BOTSHIELD_WEB_URL", "http://localhost:8080/web/login")
DEFAULT_API_URL = os.environ.get("BOTSHIELD_API_URL", "http://localhost:8000/v1")

# SDK version declared by the levels that generate telemetry (L0b, L4a and L4b):
# the one in web_login/static/collector.js. If it does not match, meta.sdk reveals
# that the telemetry was not generated with this SDK version.
SDK_VERSION = "1.3.2"

DEFAULT_TIMEOUT = float(os.environ.get("BOTSHIELD_TIMEOUT", "5.0"))

# Safety invariant: botlab must never target /study.
FORBIDDEN_PATHS = ("/study", "/web/study")


def validate_target_url(url: str) -> str:
    """Validates the target URL; raises ValueError if it is empty or points to /study endpoints."""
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
