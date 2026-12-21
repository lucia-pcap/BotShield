"""
Level L4a package of BotShield Botlab.

Browserless telemetry forgery, sent immediately and with an inconsistent clock.
"""

from .bot import L4aBot
from .forge import forge_login_telemetry, plan_to_telemetry_payload

__all__ = [
    "L4aBot",
    "forge_login_telemetry",
    "plan_to_telemetry_payload",
]
