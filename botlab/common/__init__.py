"""Shared base classes, data models, and configuration for Botlab."""

from .base import BaseBot
from .config import DEFAULT_API_URL, DEFAULT_TIMEOUT, DEFAULT_WEB_URL, validate_target_url
from .models import AttemptResult, BotLevel, CampaignResult, TokenMode

__all__ = [
    "BaseBot",
    "BotLevel",
    "TokenMode",
    "AttemptResult",
    "CampaignResult",
    "DEFAULT_API_URL",
    "DEFAULT_WEB_URL",
    "DEFAULT_TIMEOUT",
    "validate_target_url",
]
