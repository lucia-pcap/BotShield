"""Base class for all BotShield bot levels."""

from abc import ABC, abstractmethod
import random
import time
from typing import Optional

from .models import AttemptResult, BotLevel, CampaignResult


def count_attempt(result: AttemptResult) -> str:
    """Classify an attempt for campaign totals: 'success', 'failed', or 'error'.

    An API block or CAPTCHA challenge counts as a failed login, not a bot error.
    """
    if result.success:
        return "success"
    if result.decision in ("block", "verify", "abstain"):
        return "failed"
    if result.status_code >= 400 or result.status_code == 0:
        return "error"
    return "failed"


class BaseBot(ABC):
    """Abstract base class for bot implementations."""

    level: BotLevel

    def __init__(self, seed: Optional[int] = None, **kwargs) -> None:
        self.seed = seed
        self.rng = random.Random(seed)

    @abstractmethod
    def run_attempt(self, username: str, password: str, **kwargs) -> AttemptResult:
        """Run a single login attempt against the configured target."""
        pass

    def run_campaign(
        self,
        credentials: list[tuple[str, str]],
        delay_range: tuple[float, float] = (0.0, 0.0),
        **kwargs,
    ) -> CampaignResult:
        """Run a campaign across multiple credentials."""
        start_time = time.perf_counter()
        attempts: list[AttemptResult] = []
        totals = {"success": 0, "failed": 0, "error": 0}

        min_delay, max_delay = delay_range

        for i, (username, password) in enumerate(credentials):
            if i > 0 and max_delay > 0:
                sleep_time = self.rng.uniform(min_delay, max_delay)
                time.sleep(sleep_time)

            try:
                result = self.run_attempt(username, password, **kwargs)
                attempts.append(result)
                totals[count_attempt(result)] += 1
            except Exception as exc:
                totals["error"] += 1
                attempts.append(
                    AttemptResult(
                        level=self.level.value,
                        username=username,
                        success=False,
                        status_code=0,
                        message=f"Botlab exception: {exc}",
                        session_id=None,
                        elapsed_ms=0.0,
                        timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    )
                )

        total_duration_ms = (time.perf_counter() - start_time) * 1000.0

        return CampaignResult(
            level=self.level.value,
            total_attempts=len(credentials),
            successful_logins=totals["success"],
            failed_logins=totals["failed"],
            errors=totals["error"],
            duration_ms=round(total_duration_ms, 2),
            attempts=attempts,
        )
