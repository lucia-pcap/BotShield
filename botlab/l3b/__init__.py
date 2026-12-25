"""
BotShield Botlab level L3b package.

Alternative generator based on sigma-lognormal trajectories and per-digraph gamma typing.
Held out: used for testing only.
"""

from .bot import L3bBot
from .generator import (
    generate_gamma_digram_typing,
    generate_l3b_login_plan,
    generate_sigma_lognormal_trajectory,
    sample_gamma_bounded,
    sigma_lognormal_cumulative_distance,
    sigma_lognormal_speed,
)
from .keyboard_layout import KEY_COORDINATES, calculate_digram_distance
from .plan import Plan, PlanAction, PlanActionType

__all__ = [
    "L3bBot",
    "Plan",
    "PlanAction",
    "PlanActionType",
    "KEY_COORDINATES",
    "calculate_digram_distance",
    "generate_l3b_login_plan",
    "generate_sigma_lognormal_trajectory",
    "generate_gamma_digram_typing",
    "sample_gamma_bounded",
    "sigma_lognormal_speed",
    "sigma_lognormal_cumulative_distance",
]
