"""
BotShield Botlab level L4a package.

Browserless telemetry forgery, sent immediately with an inconsistent clock.
"""

from .bot import L4aBot
from .forge import forge_login_telemetry, plan_to_telemetry_payload

__all__ = [
    "L4aBot",
    "forge_login_telemetry",
    "plan_to_telemetry_payload",
]
