from decision.engine import (
    BLOCK_THRESHOLD,
    MIN_KEYSTROKES,
    VERIFY_THRESHOLD,
    Outcome,
    decide,
)

# enough keys so that evidence is never the reason for the decision
ENOUGH_KEYS = MIN_KEYSTROKES + 10


# --- normal cases ---

def test_low_score_allows():
    assert decide(0.1, ENOUGH_KEYS) == Outcome.ALLOW


def test_medium_score_verifies():
    assert decide(0.5, ENOUGH_KEYS) == Outcome.VERIFY


def test_high_score_blocks():
    assert decide(0.95, ENOUGH_KEYS) == Outcome.BLOCK


# --- not enough evidence ---

def test_no_score_abstains():
    assert decide(None, ENOUGH_KEYS) == Outcome.ABSTAIN


def test_few_keystrokes_abstains_even_if_score_is_high():
    assert decide(0.95, MIN_KEYSTROKES - 1) == Outcome.ABSTAIN


# --- boundaries ---

def test_exactly_verify_threshold_verifies():
    assert decide(VERIFY_THRESHOLD, ENOUGH_KEYS) == Outcome.VERIFY


def test_exactly_block_threshold_blocks():
    assert decide(BLOCK_THRESHOLD, ENOUGH_KEYS) == Outcome.BLOCK


def test_exactly_min_keystrokes_decides():
    assert decide(0.1, MIN_KEYSTROKES) == Outcome.ALLOW
