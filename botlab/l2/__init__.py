"""
Level L2: Chromium with fingerprint patches, uniform typing, and jittered linear mouse movement.
"""

from .bot import L2Bot
from .motion import compute_linear_trajectory_with_jitter, move_linear_with_jitter
from .patches import FINGERPRINT_PATCH_SCRIPT, apply_fingerprint_patches

__all__ = [
    "L2Bot",
    "apply_fingerprint_patches",
    "FINGERPRINT_PATCH_SCRIPT",
    "compute_linear_trajectory_with_jitter",
    "move_linear_with_jitter",
]
