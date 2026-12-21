"""
L3b bot (family held out for testing): alternative sigma-lognormal + gamma-per-digraph generator.

It inherits all of L3a's execution and only changes the `Plan` generator, so that when evaluating
the model on this held-out family the only difference from L3a is the generator.
"""

from typing import Any

from ..common.models import BotLevel
from ..l3a.bot import L3aBot
from .generator import generate_l3b_login_plan
from .plan import Plan


class L3bBot(L3aBot):
    """
    L3b level bot (held out for testing): Sigma-Lognormal paths (Plamondon)
    and Gamma typing by digraph distance, executed the same way as `L3aBot`.
    """

    level = BotLevel.L3B

    def _generate_plan(self, **kwargs: Any) -> Plan:
        """Plan from the alternative generator: sigma-lognormal + gamma per digraph."""
        return generate_l3b_login_plan(**kwargs)
