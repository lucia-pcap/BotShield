# MAKES THE FINAL DECISION: BLOCK, ALLOW, CAPTCHA OR ABSTAIN

# imports
from enum import Enum

# provisional thresholds, the ML team sets the final numbers
VERIFY_THRESHOLD = 0.3
BLOCK_THRESHOLD = 0.7
MIN_KEYSTROKES = 5 


class Outcome(Enum):
    BLOCK = "block"
    ALLOW = "allow"
    ABSTAIN = "abstain"
    VERIFY = "verify"


# @ params: score -> probability of being a bot
#           inconsistent -> the browser contradicts itself (see context/consistency.py)
def decide(score: float | None, n_keys: int, inconsistent: bool = False) -> Outcome:
    # 1. Not enough evidence
    if score is None or n_keys < MIN_KEYSTROKES:
        result = Outcome.ABSTAIN
    # 2. High score
    elif score >= BLOCK_THRESHOLD:
        result = Outcome.BLOCK
    # 3. Medium score
    elif score >= VERIFY_THRESHOLD:
        result = Outcome.VERIFY
    # 4. Any other case
    else:
        result = Outcome.ALLOW

    # 5. The browser contradicts itself: at least a CAPTCHA, even if the score is low or evidence is missing.
    #    Never BLOCK for this alone: some real users spoof the UA (extensions, anti-fingerprinting)
    if inconsistent and result in (Outcome.ALLOW, Outcome.ABSTAIN):
        result = Outcome.VERIFY

    return result
