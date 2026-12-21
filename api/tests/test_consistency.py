# CONSISTENCY: the browser must not contradict itself (HTTP headers vs what the SDK reads)

import pytest
from fastapi.testclient import TestClient

from context.consistency import PLATFORM_MISMATCH, TOUCH_MISMATCH, UA_HEADER_MISMATCH, check
from decision.engine import BLOCK_THRESHOLD, MIN_KEYSTROKES, VERIFY_THRESHOLD, Outcome, decide
from main import app
from models.telemetry import Device

client = TestClient(app)

# real user agents
CHROME_WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
FIREFOX_LINUX = "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0"
SAFARI_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
SAFARI_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
CHROME_ANDROID = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36"
PYTHON_REQUESTS = "python-requests/2.31.0"


def device(ua, platform, max_touch_points=0):
    """Builds the meta.device the SDK would send."""
    return Device(ua=ua, platform=platform, max_touch_points=max_touch_points)


# --- real browsers: no contradiction ---

@pytest.mark.parametrize("ua, platform, touch", [
    (CHROME_WINDOWS, "Win32", 0),
    (FIREFOX_LINUX, "Linux x86_64", 0),
    (SAFARI_MAC, "MacIntel", 0),
    (SAFARI_IPHONE, "iPhone", 5),
    (CHROME_ANDROID, "Linux armv8l", 5),
])
def test_real_browsers_are_consistent(ua, platform, touch):
    assert check(ua, device(ua, platform, touch)) == []


def test_ipad_in_desktop_mode_is_consistent():
    # the iPad (iPadOS 13+) presents itself as a Mac: Macintosh UA and MacIntel platform, but with a touch screen
    assert check(SAFARI_MAC, device(SAFARI_MAC, "MacIntel", 5)) == []


def test_no_ua_from_sdk_is_not_judged():
    # without navigator.userAgent there is nothing to compare
    assert check(PYTHON_REQUESTS, Device()) == []


# --- 1. User-Agent header vs navigator.userAgent ---

def test_script_with_its_own_user_agent_is_detected():
    # a script makes up the telemetry but its HTTP library sets the header
    assert check(PYTHON_REQUESTS, device(CHROME_WINDOWS, "Win32")) == [UA_HEADER_MISMATCH]


def test_missing_user_agent_header_is_detected():
    assert check(None, device(CHROME_WINDOWS, "Win32")) == [UA_HEADER_MISMATCH]


# --- 2. UA operating system vs navigator.platform ---

@pytest.mark.parametrize("ua, platform", [
    (CHROME_WINDOWS, "Linux x86_64"),   # claims Windows but runs on a Linux server
    (SAFARI_MAC, "Win32"),
    (FIREFOX_LINUX, "MacIntel"),
    (SAFARI_IPHONE, "Linux x86_64"),
])
def test_ua_and_platform_mismatch_is_detected(ua, platform):
    assert PLATFORM_MISMATCH in check(ua, device(ua, platform, 5))


def test_unknown_platform_is_not_judged():
    # empty or unknown navigator.platform: it cannot be said to contradict itself
    assert check(CHROME_WINDOWS, device(CHROME_WINDOWS, "")) == []


# --- 3. phone without a touch screen ---

@pytest.mark.parametrize("ua, platform", [(SAFARI_IPHONE, "iPhone"), (CHROME_ANDROID, "Linux armv8l")])
def test_mobile_without_touch_is_detected(ua, platform):
    assert check(ua, device(ua, platform, max_touch_points=0)) == [TOUCH_MISMATCH]


def test_several_reasons_at_once():
    reasons = check(PYTHON_REQUESTS, device(SAFARI_IPHONE, "Linux x86_64", 0))
    assert reasons == [UA_HEADER_MISMATCH, PLATFORM_MISMATCH, TOUCH_MISMATCH]


# --- decision engine ---

def test_inconsistent_raises_allow_to_verify():
    assert decide(0.0, MIN_KEYSTROKES, inconsistent=True) == Outcome.VERIFY


def test_inconsistent_raises_abstain_to_verify():
    # few keys but the browser contradicts itself: that is already evidence
    assert decide(0.0, 0, inconsistent=True) == Outcome.VERIFY
    assert decide(None, MIN_KEYSTROKES, inconsistent=True) == Outcome.VERIFY


def test_inconsistent_keeps_verify_and_block():
    # never lowers a decision, and never blocks only because of a contradiction
    assert decide(VERIFY_THRESHOLD, MIN_KEYSTROKES, inconsistent=True) == Outcome.VERIFY
    assert decide(BLOCK_THRESHOLD, MIN_KEYSTROKES, inconsistent=True) == Outcome.BLOCK


def test_consistent_does_not_change_the_decision():
    assert decide(0.0, MIN_KEYSTROKES) == Outcome.ALLOW
    assert decide(0.0, MIN_KEYSTROKES, inconsistent=False) == Outcome.ALLOW


# --- /v1/telemetry ---

def make_payload(ua, platform="Win32"):
    """Valid telemetry JSON, with enough keys for the fake score to give ALLOW."""
    init_token = client.get("/v1/init").json()["init_token"]
    key = [100, 180, "L", 1]
    return {
        "v": 1,
        "sid": "test-session",
        "init_token": init_token,
        "meta": {"device": {"ua": ua, "platform": platform}},
        "keys": {"user": [key] * 4, "pass": [key] * 4, "other": []},
    }


def test_consistent_browser_is_allowed():
    response = client.post("/v1/telemetry", json=make_payload(CHROME_WINDOWS), headers={"User-Agent": CHROME_WINDOWS})
    assert response.json()["decision"] == "allow"


def test_script_gets_verify_instead_of_allow():
    response = client.post("/v1/telemetry", json=make_payload(CHROME_WINDOWS), headers={"User-Agent": PYTHON_REQUESTS})
    assert response.status_code == 200
    assert response.json()["decision"] == "verify"


def test_reasons_are_not_sent_to_the_client():
    # the bot must not learn which check failed
    response = client.post("/v1/telemetry", json=make_payload(CHROME_WINDOWS), headers={"User-Agent": PYTHON_REQUESTS})
    assert set(response.json()) == {"sid", "decision", "bs_token"}
