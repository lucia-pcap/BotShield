"""Schema-valid v1 telemetry generators (`empty` and `constant`) for level L0b."""

from enum import Enum
from typing import Any, Optional

from ..common.config import SDK_VERSION

# Standard desktop Chrome User-Agent so the bot does not identify itself
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class TelemetryMode(str, Enum):
    """Telemetry variants for level L0b."""
    EMPTY = "empty"        # Schema-valid telemetry with no interaction events
    CONSTANT = "constant"  # Telemetry with constant, uniform signals


def build_empty_telemetry(
    sid: str,
    init_token: str,
    sdk_version: str = SDK_VERSION,
) -> dict[str, Any]:
    """Build a schema-valid v1 telemetry payload with no interaction events."""
    return {
        "v": 1,
        "sid": sid,
        "attempt": 1,  # the SDK always sends the attempt number
        "init_token": init_token,
        "meta": {
            "sdk": sdk_version,
            "t_attempt_start": 0,
            "t_first_input": None,
            "t_submit": 800.0,
            "untrusted": 0,
            "truncated": False,
            "key_repeats": 0,
            "device": {
                "pointer_primary": "fine",
                "hover": True,
                "max_touch_points": 0,
                "pointer_types_seen": ["mouse"],
                "is_mobile": False,
                "platform": "Linux x86_64",
                "ua": DEFAULT_USER_AGENT,
            },
            "screen": {
                "screen": [1920, 1080],
                "viewport": [1920, 950],
                "dpr": 1.0,
            },
            "env": {
                "lang": "es-ES",
                "tz": "Europe/Madrid",
            },
            "targets": {},
            "self_report": {"input_device": "mouse"},
        },
        "keys": {
            "user": [],
            "pass": [],
            "other": [],
        },
        "mouse": {
            "t0": None,
            "x0": 0,
            "y0": 0,
            "dt": [],
            "dx": [],
            "dy": [],
        },
        "clicks": [],
        "form": [],
        "env": [],
    }


def build_constant_telemetry(
    sid: str,
    init_token: str,
    n_user_keys: int = 4,
    n_pass_keys: int = 4,
    key_press_duration: float = 80.0,
    key_interval: float = 80.0,
    sdk_version: str = SDK_VERSION,
) -> dict[str, Any]:
    """Build a schema-valid v1 telemetry payload with periodic, constant-rate signals.

    Mirrors the real SDK (`collector.js`): the first username keystroke has no distance,
    password keystrokes use category `'K'` with no distance, and the straight-line mouse
    trajectory ends at the exact submit click point.
    """
    targets = {
        "user": (400, 200, 250, 35),
        "pass": (400, 260, 250, 35),
        "submit": (400, 320, 100, 40),
    }

    user_keys = []
    current_time = 100.0

    # Username field keystrokes with a fixed uniform cadence
    for i in range(n_user_keys):
        t_down = current_time
        t_up = current_time + key_press_duration
        # As in the SDK, the first key has no preceding key, so its distance is None
        user_keys.append([round(t_down, 1), round(t_up, 1), "L", None if i == 0 else 1])
        current_time = t_up + key_interval

    pass_keys = []
    current_time += 100.0  # Fixed pause between fields

    # Password field keystrokes with a fixed uniform cadence ('K': the SDK hides the category)
    for _ in range(n_pass_keys):
        t_down = current_time
        t_up = current_time + key_press_duration
        pass_keys.append([round(t_down, 1), round(t_up, 1), "K", None])
        current_time = t_up + key_interval

    submit_time = current_time + 100.0

    # Constant click at the exact center of the submit button
    sx, sy, sw, sh = targets["submit"]
    click_x, click_y = sx + sw // 2, sy + sh // 2

    # Straight-line movement at constant velocity to the click point:
    # samples every 16 ms with the same integer displacement, and the starting point
    # is adjusted so the trajectory ends exactly at the click
    mouse_samples = 10
    step_dx = round((click_x - 300) / mouse_samples)
    step_dy = round((click_y - 200) / mouse_samples)
    mouse_x0 = click_x - step_dx * mouse_samples
    mouse_y0 = click_y - step_dy * mouse_samples
    mouse_t0 = round(submit_time - 16.0 * mouse_samples - 50.0, 1)
    mouse_dt = [16.0] * mouse_samples
    mouse_dx = [step_dx] * mouse_samples
    mouse_dy = [step_dy] * mouse_samples

    clicks = [
        (round(submit_time, 1), round(submit_time + 80.0, 1), click_x, click_y, 0, "mouse", "submit")
    ]

    form_events = [
        ["focus", 50.0, "username"],
        ["blur", round(user_keys[-1][1] + 20.0, 1) if user_keys else 200.0, "username"],
        ["focus", round(pass_keys[0][0] - 20.0, 1) if pass_keys else 300.0, "password"],
        ["blur", round(pass_keys[-1][1] + 20.0, 1) if pass_keys else 500.0, "password"],
        # The SDK records how the form was submitted: "click" or "enter"
        ["submit", round(submit_time, 1), "click"],
    ]

    return {
        "v": 1,
        "sid": sid,
        "attempt": 1,
        "init_token": init_token,
        "meta": {
            "sdk": sdk_version,
            "t_attempt_start": 0,
            "t_first_input": 50.0,
            "t_submit": round(submit_time, 1),
            "untrusted": 0,
            "truncated": False,
            "key_repeats": 0,
            "device": {
                "pointer_primary": "fine",
                "hover": True,
                "max_touch_points": 0,
                "pointer_types_seen": ["mouse"],
                "is_mobile": False,
                "platform": "Linux x86_64",
                "ua": DEFAULT_USER_AGENT,
            },
            "screen": {
                "screen": [1920, 1080],
                "viewport": [1920, 950],
                "dpr": 1.0,
            },
            "env": {
                "lang": "es-ES",
                "tz": "Europe/Madrid",
            },
            "targets": targets,
            "self_report": {"input_device": "mouse"},
        },
        "keys": {
            "user": user_keys,
            "pass": pass_keys,
            "other": [],
        },
        "mouse": {
            "t0": mouse_t0,
            "x0": mouse_x0,
            "y0": mouse_y0,
            "dt": mouse_dt,
            "dx": mouse_dx,
            "dy": mouse_dy,
        },
        "clicks": clicks,
        "form": form_events,
        "env": [],
    }


def build_telemetry(
    mode: TelemetryMode | str,
    sid: str,
    init_token: str,
    **kwargs,
) -> dict[str, Any]:
    """Build an L0b telemetry payload for the requested mode (`empty` or `constant`)."""
    mode_enum = TelemetryMode(mode) if isinstance(mode, str) else mode
    if mode_enum == TelemetryMode.CONSTANT:
        return build_constant_telemetry(sid=sid, init_token=init_token, **kwargs)
    return build_empty_telemetry(sid=sid, init_token=init_token, **kwargs)
