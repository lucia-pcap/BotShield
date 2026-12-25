"""
BotShield Botlab level L3a package.

Synthetic generator based on minimum jerk, Bézier curves, and Fitts's law, with lognormal typing.
"""

from .bot import L3aBot
from .generator import (
    cubic_bezier_point,
    fitts_movement_time,
    generate_bezier_control_points,
    generate_login_plan,
    generate_mouse_trajectory,
    generate_typing_actions,
    minimum_jerk_step,
    minimum_jerk_velocity,
    sample_lognormal,
)
from .plan import Plan, PlanAction, PlanActionType

__all__ = [
    "L3aBot",
    "Plan",
    "PlanAction",
    "PlanActionType",
    "generate_login_plan",
    "generate_mouse_trajectory",
    "generate_typing_actions",
    "minimum_jerk_step",
    "minimum_jerk_velocity",
    "cubic_bezier_point",
    "fitts_movement_time",
    "generate_bezier_control_points",
    "sample_lognormal",
]
