"""Level L3b bot (held out for testing): sigma-lognormal mouse and per-digraph gamma typing."""

from typing import Any

from ..common.models import BotLevel
from ..l3a.bot import L3aBot
from .generator import generate_l3b_login_plan
from .plan import Plan


class L3bBot(L3aBot):
    """
    Level L3b bot (held out for testing).

    Inherits all browser execution behavior from `L3aBot` (patched fingerprint, real-time
    replay, decision capture, labeling, and speed-factor tagging) and swaps only the `Plan`
    generator to Sigma-Lognormal mouse trajectories (Plamondon) and per-digraph Gamma
    typing. Isolating the generator ensures evaluation measures generalization across
    synthetic families. Accepts the same parameters as `L3aBot`.
    """

    level = BotLevel.L3B

    def _generate_plan(self, **kwargs: Any) -> Plan:
        """Builds an L3b `Plan` (sigma-lognormal trajectories + per-digraph gamma typing)."""
        return generate_l3b_login_plan(**kwargs)
