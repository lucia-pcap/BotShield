"""
Level L4b: consistent forgery that measures the real layout and waits in real time (consistent clock).
"""

from .bot import L4bBot
from .forge import forge_consistent_login_telemetry
from .layout import DEFAULT_MEASURED_TARGETS, clear_layout_cache, measure_page_layout

__all__ = [
    "L4bBot",
    "measure_page_layout",
    "forge_consistent_login_telemetry",
    "DEFAULT_MEASURED_TARGETS",
    "clear_layout_cache",
]
