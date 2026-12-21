"""
Intermediate representation (Plan) for level L3a of BotShield Botlab.

Separates the synthetic behaviour generation from its execution in the browser,
so the planned actions and timings can be audited, serialized and tested
deterministically and independently of the executor.
"""

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class PlanActionType(str, Enum):
    """Types of actions that can be part of a Plan."""
    MOUSE_MOVE = "mouse_move"
    MOUSE_DOWN = "mouse_down"
    MOUSE_UP = "mouse_up"
    KEY_DOWN = "key_down"
    KEY_UP = "key_up"
    PAUSE = "pause"


class PlanAction(BaseModel):
    """Single timed action inside a `Plan` (move, click, key or pause)."""
    action_type: PlanActionType
    t_ms: float = Field(ge=0.0, description="Timestamp in ms relative to the start of the plan")
    x: Optional[float] = Field(default=None, description="Horizontal X coordinate")
    y: Optional[float] = Field(default=None, description="Vertical Y coordinate")
    key: Optional[str] = Field(default=None, description="Character or key name")
    field: Optional[str] = Field(default=None, description="Form field involved")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Auxiliary metadata")


class Plan(BaseModel):
    """
    Complete interaction plan of a bot.

    Holds a chronologically ordered sequence of timed actions.
    """
    actions: list[PlanAction] = Field(default_factory=list, description="Ordered list of actions")
    seed: Optional[int] = Field(default=None, description="Seed that generated the plan")
    generator_name: str = Field(default="L3a (min-jerk, bezier, fitts, lognormal)")

    def add_action(self, action: PlanAction) -> None:
        """Adds an action to the plan."""
        self.actions.append(action)

    @property
    def total_duration_ms(self) -> float:
        """Estimated total duration of the plan in milliseconds."""
        if not self.actions:
            return 0.0
        return max(a.t_ms for a in self.actions)

    def get_mouse_actions(self) -> list[PlanAction]:
        """Filters and returns only the mouse actions."""
        return [
            a for a in self.actions
            if a.action_type in (PlanActionType.MOUSE_MOVE, PlanActionType.MOUSE_DOWN, PlanActionType.MOUSE_UP)
        ]

    def get_keyboard_actions(self) -> list[PlanAction]:
        """Filters and returns only the keyboard actions."""
        return [
            a for a in self.actions
            if a.action_type in (PlanActionType.KEY_DOWN, PlanActionType.KEY_UP)
        ]

    def sort_actions(self) -> None:
        """Sorts the actions chronologically by their `t_ms` time."""
        self.actions.sort(key=lambda a: a.t_ms)
