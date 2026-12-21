"""Botlab bot registry and orchestrator (lookup, instantiation and execution)."""

from typing import Any, Optional, Type

from .common.base import BaseBot
from .common.models import AttemptResult, BotLevel, CampaignResult
from .l0a.bot import L0aBot
from .l0b.bot import L0bBot
from .l1.bot import L1Bot
from .l2.bot import L2Bot
from .l3a.bot import L3aBot
from .l3b.bot import L3bBot
from .l4a.bot import L4aBot
from .l4b.bot import L4bBot

_IMPLEMENTED_BOTS: dict[BotLevel, Type[BaseBot]] = {
    BotLevel.L0A: L0aBot,
    BotLevel.L0B: L0bBot,
    BotLevel.L1: L1Bot,
    BotLevel.L2: L2Bot,
    BotLevel.L3A: L3aBot,
    BotLevel.L3B: L3bBot,
    BotLevel.L4A: L4aBot,
    BotLevel.L4B: L4bBot,
}

BOT_SPECIFICATIONS: dict[BotLevel, dict[str, Any]] = {
    BotLevel.L0A: {
        "name": "Direct HTTP without JS",
        "description": "Direct HTTP without JavaScript, with a fake or missing token; creates no session.",
    },
    BotLevel.L0B: {
        "name": "Real /init and empty/constant telemetry",
        "description": "Real /init and valid but empty or constant telemetry.",
    },
    BotLevel.L1: {
        "name": "Default Playwright",
        "description": "Default Playwright (fill, click).",
    },
    BotLevel.L2: {
        "name": "Chromium fingerprint + uniform typing + jitter mouse",
        "description": "Chromium with fingerprint patches, uniform typing and linear mouse with jitter.",
    },
    BotLevel.L3A: {
        "name": "Synthetic minimum jerk + Fitts (Training)",
        "description": "Synthetic generator (minimum jerk + Bézier + Fitts; lognormal typing).",
    },
    BotLevel.L3B: {
        "name": "Synthetic sigma-lognormal + gamma (Held-out test)",
        "description": "Alternative generator (sigma-lognormal; gamma typing per digraph).",
    },
    BotLevel.L4A: {
        "name": "Immediate browserless forgery (inconsistent clock)",
        "description": "No browser: forged telemetry sent immediately (inconsistent clock).",
    },
    BotLevel.L4B: {
        "name": "Consistent forgery with real layout and timing",
        "description": "Consistent forgery: measures the real layout and waits in real time (consistent clock).",
    },
}


def register_bot_class(level: BotLevel, bot_cls: Type[BaseBot]) -> None:
    """Registers a bot class for a given level."""
    _IMPLEMENTED_BOTS[level] = bot_cls


def parse_level(level: str | BotLevel) -> BotLevel:
    """Turns a string into a BotLevel instance."""
    if isinstance(level, BotLevel):
        return level

    level_norm = level.strip().lower()
    for lvl in BotLevel:
        if lvl.value.lower() == level_norm:
            return lvl
    raise ValueError(f"Unknown bot level: '{level}'. Options: {[l.value for l in BotLevel]}")


def list_levels() -> list[dict[str, Any]]:
    """Returns every defined level with its implementation status."""
    levels_info = []
    for lvl, spec in BOT_SPECIFICATIONS.items():
        is_implemented = lvl in _IMPLEMENTED_BOTS
        levels_info.append({
            "level": lvl.value,
            "name": spec["name"],
            "description": spec["description"],
            "status": "implemented" if is_implemented else "pending",
        })
    return levels_info


def get_bot(level: str | BotLevel, **kwargs) -> BaseBot:
    """Instantiates the bot for the given level (raises ValueError or NotImplementedError if invalid/unimplemented)."""
    bot_level = parse_level(level)
    spec = BOT_SPECIFICATIONS[bot_level]
    bot_cls: Optional[Type[BaseBot]] = _IMPLEMENTED_BOTS.get(bot_level)

    if bot_cls is None:
        raise NotImplementedError(
            f"Level '{bot_level.value}' ({spec['name']}) is not implemented yet. "
            f"The incremental development policy requires implementing and verifying one level at a time."
        )

    return bot_cls(**kwargs)


def run_bot(level: str | BotLevel, username: str, password: str, **kwargs) -> AttemptResult:
    """Runs a single attempt with the bot of the given level."""
    bot = get_bot(level, **kwargs)
    return bot.run_attempt(username, password)


def run_campaign(
    level: str | BotLevel,
    credentials: list[tuple[str, str]],
    delay_range: tuple[float, float] = (0.0, 0.0),
    **kwargs,
) -> CampaignResult:
    """Runs a credentials campaign with the bot of the given level."""
    bot = get_bot(level, **kwargs)
    return bot.run_campaign(credentials, delay_range=delay_range)
