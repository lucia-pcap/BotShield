"""Web dashboard (FastAPI) for BotShield Botlab.

It wraps the botlab runner to launch attempts or campaigns from the browser
and watch the API decisions live.
"""

from .server import app, create_app

__all__ = ["app", "create_app"]
