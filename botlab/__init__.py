"""Botlab — modular bot evaluation harness for BotShield.

Provides bot implementations across difficulty tiers (L0a-L4b) and helpers to run
single login attempts or multi-credential campaigns.
"""

__version__ = "0.1.0"

from .common.models import AttemptResult, BotLevel, CampaignResult, TokenMode
from .l0a.bot import L0aBot
from .l0b.bot import L0bBot
from .l1.bot import L1Bot
from .l2.bot import L2Bot
from .l3a.bot import L3aBot
from .l3b.bot import L3bBot
from .l4a.bot import L4aBot
from .l4b.bot import L4bBot
from .runner import get_bot, list_levels, run_bot, run_campaign

__all__ = [
    "BotLevel",
    "TokenMode",
    "AttemptResult",
    "CampaignResult",
    "L0aBot",
    "L0bBot",
    "L1Bot",
    "L2Bot",
    "L3aBot",
    "L3bBot",
    "L4aBot",
    "L4bBot",
    "get_bot",
    "list_levels",
    "run_bot",
    "run_campaign",
    "__version__",
]
