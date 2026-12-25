"""
Consistent telemetry forgery for level L4b.

Builds a synthetic `Plan` (L3b by default, or L3a) against measured DOM layout
coordinates and returns both the SDK v1 telemetry payload and the `Plan` for
real-time pacing.
"""

from typing import Any, Optional

from ..l3a.generator import generate_login_plan
from ..l3a.plan import Plan
from ..l3b.generator import generate_l3b_login_plan
from ..l4a.forge import mouse_start_rng, plan_to_telemetry_payload


def forge_consistent_login_telemetry(
    username: str,
    password: str,
    sid: str,
    init_token: str,
    targets: dict[str, list[int]],
    generator_type: str = "l3b",
    seed: Optional[int] = None,
    initial_mouse_pos: Optional[tuple[float, float]] = None,
    viewport: tuple[int, int] = (1920, 1080),
) -> tuple[dict[str, Any], Plan]:
    """
    Generates a structured synthetic `Plan` on the real measured coordinates
    and serializes it into a telemetry payload conforming to the BotShield v1 contract.

    Args:
        username: Username to type.
        password: Password to type.
        sid: Session identifier obtained from /v1/init.
        init_token: Token issued by /v1/init.
        targets: Dictionary of measured boxes [x, y, width, height] for 'user', 'pass', and 'submit'.
        generator_type: Generator to use ('l3b' for sigma-lognormal or 'l3a' for min-jerk).
        seed: Seed for stochastic reproducibility.
        initial_mouse_pos: Initial cursor position (x, y).
        viewport: Browser viewport size (width, height).

    Returns:
        A `(telemetry_payload, plan)` tuple where `plan` contains the actual durations.
    """
    user_box = {
        "x": targets["user"][0],
        "y": targets["user"][1],
        "width": targets["user"][2],
        "height": targets["user"][3],
    }
    pass_box = {
        "x": targets["pass"][0],
        "y": targets["pass"][1],
        "width": targets["pass"][2],
        "height": targets["pass"][3],
    }
    submit_box = {
        "x": targets["submit"][0],
        "y": targets["submit"][1],
        "width": targets["submit"][2],
        "height": targets["submit"][3],
    }

    if initial_mouse_pos is None:
        rng = mouse_start_rng(seed if seed is not None else 1234)
        init_x = rng.uniform(50.0, float(viewport[0]) * 0.4)
        init_y = rng.uniform(50.0, float(viewport[1]) * 0.4)
        initial_mouse_pos = (init_x, init_y)

    gen_mode = generator_type.lower().replace("-", "_")
    if gen_mode == "l3a":
        plan = generate_login_plan(
            user_box=user_box,
            pass_box=pass_box,
            submit_box=submit_box,
            username=username,
            password=password,
            initial_mouse_pos=initial_mouse_pos,
            seed=seed,
        )
    else:
        # Defaults to L3b (held-out companion attacker for L4b)
        plan = generate_l3b_login_plan(
            user_box=user_box,
            pass_box=pass_box,
            submit_box=submit_box,
            username=username,
            password=password,
            initial_mouse_pos=initial_mouse_pos,
            seed=seed,
        )

    payload = plan_to_telemetry_payload(
        plan=plan,
        sid=sid,
        init_token=init_token,
        targets=targets,
    )

    # Update viewport dimensions in metadata
    if "meta" in payload and "screen" in payload["meta"]:
        payload["meta"]["screen"]["viewport"] = [viewport[0], viewport[1]]

    return payload, plan
