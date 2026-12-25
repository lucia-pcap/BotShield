"""
Telemetry forgery module for level L4a (also reused by L4b).

Converts a synthetic `Plan` into the exact BotShield SDK v1 telemetry JSON
(`web_login/static/collector.js`) without running a browser.
"""

import math
import random
from typing import Any, Optional

from ..common.config import SDK_VERSION
from ..l3a.generator import generate_login_plan
from ..l3a.plan import Plan
from ..l3b.keyboard_layout import KEY_COORDINATES

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

DEFAULT_VIEWPORT = (1920, 950)

# Page field IDs (the ones the SDK writes into form events)
FIELD_IDS = {"user": "username", "pass": "password"}

# The focus event arrives right after pointerdown; submit arrives right after pointerup
FOCUS_DELAY_MS = 0.3
SUBMIT_DELAY_MS = 1.0


def _sdk_key_coordinates(char: str) -> Optional[tuple[float, float]]:
    """Coordinates the SDK uses: only Key*, Digit*, Backquote and Space keys."""
    if (char.isascii() and char.isalpha()) or char.isdigit() or char in ("`", " "):
        return KEY_COORDINATES.get(char.lower())
    return None


def _sdk_category(char: str) -> str:
    """Category of a username key according to the SDK's getCategory()."""
    if char.isascii() and char.isalpha():
        return "L"
    if char.isdigit():
        return "D"
    if char == " ":
        return "SP"
    return "S"


def _sdk_distances(chars: list[str]) -> list[Optional[int]]:
    """Replicates the SDK's `calculateDistance()` for consecutive keys."""
    distances: list[Optional[int]] = []
    last: Optional[tuple[float, float]] = None
    for char in chars:
        current = _sdk_key_coordinates(char)
        if current is None or last is None:
            last = current
            distances.append(None)
            continue
        row_diff, col_diff = abs(last[0] - current[0]), abs(last[1] - current[1])
        last = current
        max_diff = max(row_diff, col_diff)
        if row_diff == 0 and col_diff == 0:
            distances.append(0)
        elif max_diff <= 1.5:
            distances.append(1)
        elif max_diff <= 3.0:
            distances.append(2)
        else:
            distances.append(3)
    return distances


def _mouse_payload(plan: Plan) -> dict[str, Any]:
    """
    Mouse samples as the SDK records them: rounded positions, first sample in
    t0/x0/y0 and then only moves of 5 px or more, or after 50 ms.
    """
    payload: dict[str, Any] = {"t0": None, "x0": 0, "y0": 0, "dt": [], "dx": [], "dy": []}
    moves = [a for a in plan.actions if a.action_type.value == "mouse_move" and a.x is not None]
    if not moves:
        return payload

    first = moves[0]
    last_t, last_x, last_y = first.t_ms, round(first.x), round(first.y)
    payload.update({"t0": round(first.t_ms), "x0": last_x, "y0": last_y})

    prev_x, prev_y = last_x, last_y
    for move in moves[1:]:
        x, y = round(move.x), round(move.y)
        # The browser fires no pointermove if the cursor stays on the same pixel.
        if (x, y) == (prev_x, prev_y):
            continue
        prev_x, prev_y = x, y
        dx, dy = x - last_x, y - last_y
        dt = move.t_ms - last_t
        if math.hypot(dx, dy) >= 5 or dt >= 50:
            payload["dt"].append(round(dt))
            payload["dx"].append(dx)
            payload["dy"].append(dy)
            last_t, last_x, last_y = move.t_ms, x, y
    return payload


def plan_to_telemetry_payload(
    plan: Plan,
    sid: str,
    init_token: str,
    targets: Optional[dict[str, list[int]]] = None,
    sdk_version: str = SDK_VERSION,
    user_agent: str = DEFAULT_USER_AGENT,
    viewport: tuple[int, int] = DEFAULT_VIEWPORT,
) -> dict[str, Any]:
    """
    Translates a `Plan` into the SDK v1 (`collector.js`) telemetry JSON payload.

    Replicates SDK semantics (integer timestamps, focus/blur on field clicks,
    `t_first_input` at first focus, `t_submit` on submit release, and SDK inter-key
    distance rules) so forged telemetry differs only in what each level tests.
    """
    if targets is None:
        targets = {
            "user": [100, 150, 180, 35],
            "pass": [100, 220, 180, 35],
            "submit": [100, 300, 100, 40],
        }

    def of(kind: str) -> list:
        return [a for a in plan.actions if a.action_type.value == kind]

    mouse_downs, mouse_ups = of("mouse_down"), of("mouse_up")
    key_downs, key_ups = of("key_down"), of("key_up")

    # 1. Clicks [down, up, x, y, button, pointer type, field], paired by field
    clicks: list[tuple[float, float, Optional[str]]] = []  # (down, up, field) unrounded
    clicks_payload: list[list[Any]] = []
    for md in mouse_downs:
        mu = next((u for u in mouse_ups if u.field == md.field and u.t_ms >= md.t_ms), None)
        up_t = mu.t_ms if mu else md.t_ms + 80.0
        clicks.append((md.t_ms, up_t, md.field))
        clicks_payload.append([round(md.t_ms), round(up_t), round(md.x or 0), round(md.y or 0), 0, "mouse", md.field])

    # 2. Keys [down, up, category, distance]
    # Each key_up belongs to one key_down only: with a repeated character, the second press
    # must not be paired with the release of the first one
    pending_ups = sorted(key_ups, key=lambda u: u.t_ms)

    def key_up_time(kd) -> float:
        for index, ku in enumerate(pending_ups):
            if ku.field == kd.field and ku.key == kd.key and ku.t_ms >= kd.t_ms:
                del pending_ups[index]
                return ku.t_ms
        return kd.t_ms + 80.0

    user_downs = sorted((k for k in key_downs if k.field == "user"), key=lambda k: k.t_ms)
    pass_downs = sorted((k for k in key_downs if k.field == "pass"), key=lambda k: k.t_ms)
    user_dist = _sdk_distances([k.key or "" for k in user_downs])
    keys_user = [
        [round(k.t_ms), round(key_up_time(k)), _sdk_category(k.key or ""), d]
        for k, d in zip(user_downs, user_dist)
    ]
    # Password: hidden category 'K' and no distance (privacy)
    keys_pass = [[round(k.t_ms), round(key_up_time(k)), "K", None] for k in pass_downs]

    # 3. Form events: focus/blur when clicking each field, inputs, and submission
    form_events: list[list[Any]] = []
    focused: Optional[str] = None
    for down_t, _, field in clicks:
        t_focus = round(down_t + FOCUS_DELAY_MS)
        if focused is not None and focused != field:
            form_events.append(["blur", t_focus, FIELD_IDS[focused]])
        if field in FIELD_IDS and field != focused:
            form_events.append(["focus", t_focus, FIELD_IDS[field]])
            focused = field
        elif field not in FIELD_IDS:
            focused = None
    for k in user_downs + pass_downs:
        form_events.append(["input", round(k.t_ms), FIELD_IDS[k.field], "insertText"])

    submit_click = next((c for c in clicks if c[2] == "submit"), None)
    t_submit = round((submit_click[1] if submit_click else plan.total_duration_ms) + SUBMIT_DELAY_MS)
    form_events.append(["submit", t_submit, "click"])
    form_events.sort(key=lambda e: e[1])

    first_focus = next((e[1] for e in form_events if e[0] == "focus"), None)

    meta_payload: dict[str, Any] = {
        "sdk": sdk_version,
        "t_attempt_start": 0,
        "t_first_input": first_focus,
        "t_submit": t_submit,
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
            "ua": user_agent,
        },
        "screen": {
            "screen": [1920, 1080],
            "viewport": [viewport[0], viewport[1]],
            "dpr": 1,
        },
        "env": {
            "lang": "es-ES",
            "tz": "Europe/Madrid",
        },
        "targets": targets,
        "self_report": {"input_device": "mouse"},
    }

    return {
        "v": 1,
        "sid": sid,
        "attempt": 1,
        "init_token": init_token,
        "meta": meta_payload,
        "keys": {
            "user": keys_user,
            "pass": keys_pass,
            "other": [],
        },
        "mouse": _mouse_payload(plan),
        "clicks": clicks_payload,
        "form": form_events,
        "env": [],
    }


def mouse_start_rng(seed: Optional[int]) -> random.Random:
    """
    Random generator for the initial mouse position, independent of the plan generator.

    The plan generators create their own random.Random(seed). Reusing that same seed here made
    both draw the same first number, so mouse.x0 and the initial delay (mouse.t0) were
    perfectly correlated in the forged telemetry.
    """
    return random.Random() if seed is None else random.Random(f"mouse-start:{seed}")


def random_mouse_start(rng: random.Random, viewport: tuple[int, int] = DEFAULT_VIEWPORT) -> tuple[float, float]:
    """Random initial mouse position inside the viewport (not always the same pixel)."""
    return (round(rng.uniform(20.0, viewport[0] - 20.0), 1), round(rng.uniform(20.0, viewport[1] - 20.0), 1))


def forge_login_telemetry(
    username: str,
    password: str,
    sid: str,
    init_token: str,
    targets: Optional[dict[str, list[int]]] = None,
    seed: Optional[int] = None,
    initial_mouse_pos: Optional[tuple[float, float]] = None,
) -> dict[str, Any]:
    """
    High-level function: generates a complete synthetic Plan and serializes it
    into a forged telemetry payload ready to be sent directly over HTTP.
    """
    if targets is None:
        targets = {
            "user": [120, 160, 180, 36],
            "pass": [120, 230, 180, 36],
            "submit": [120, 310, 100, 40],
        }
    if initial_mouse_pos is None:
        initial_mouse_pos = random_mouse_start(mouse_start_rng(seed))

    user_box = {"x": targets["user"][0], "y": targets["user"][1], "width": targets["user"][2], "height": targets["user"][3]}
    pass_box = {"x": targets["pass"][0], "y": targets["pass"][1], "width": targets["pass"][2], "height": targets["pass"][3]}
    submit_box = {"x": targets["submit"][0], "y": targets["submit"][1], "width": targets["submit"][2], "height": targets["submit"][3]}

    plan = generate_login_plan(
        user_box=user_box,
        pass_box=pass_box,
        submit_box=submit_box,
        username=username,
        password=password,
        initial_mouse_pos=initial_mouse_pos,
        seed=seed,
    )

    return plan_to_telemetry_payload(
        plan=plan,
        sid=sid,
        init_token=init_token,
        targets=targets,
    )
