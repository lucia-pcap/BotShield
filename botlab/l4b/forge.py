"""
Consistent telemetry forgery for level L4b.

Builds the v1 telemetry on the real measured layout coordinates with L3b or L3a
and returns both the JSON and the `Plan` to coordinate the real-time wait.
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
    Generates a `Plan` over the `targets` boxes ([x, y, w, h] for 'user', 'pass', 'submit')
    with `generator_type` ('l3b' by default or 'l3a') and serializes it to the BotShield v1 contract.
    Returns `(telemetry_payload, plan)`.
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
        # By default, L4b uses the L3b generator.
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

    if "meta" in payload and "screen" in payload["meta"]:
        payload["meta"]["screen"]["viewport"] = [viewport[0], viewport[1]]

    return payload, plan
