"""
Pure synthetic behavior generator for level L3b (held out for testing).

Combines Sigma-Lognormal mouse trajectories (Plamondon, 1995; O'Reilly & Plamondon,
2009) with per-digraph Gamma typing parameterized by QWERTY key distance.
"""

import math
import random
from typing import Optional

from ..l3a.generator import delay_until_released
from .keyboard_layout import calculate_digram_distance
from .plan import Plan, PlanAction, PlanActionType


def sigma_lognormal_speed(t_rel: float, d: float, t0: float, mu: float, sigma: float) -> float:
    """
    Computes the instantaneous scalar speed v(t) of a neuromuscular lognormal stroke:
        v(t) = (D / (sqrt(2*pi) * sigma * (t - t0))) * exp( - (ln(t - t0) - mu)^2 / (2 * sigma^2) )
    for t > t0.
    """
    dt = t_rel - t0
    if dt <= 1e-4:
        return 0.0
    denom = math.sqrt(2.0 * math.pi) * sigma * dt
    exponent = -((math.log(dt) - mu) ** 2) / (2.0 * (sigma ** 2))
    return (d / denom) * math.exp(exponent)


def sigma_lognormal_cumulative_distance(t_rel: float, d: float, t0: float, mu: float, sigma: float) -> float:
    """
    Evaluates the exact cumulative integral s(t) of the lognormal speed using the error function (erf):
        s(t) = (D / 2) * [1 + erf((ln(t - t0) - mu) / (sigma * sqrt(2)))]
    """
    dt = t_rel - t0
    if dt <= 1e-4:
        return 0.0
    z = (math.log(dt) - mu) / (sigma * math.sqrt(2.0))
    return (d * 0.5) * (1.0 + math.erf(z))


def generate_sigma_lognormal_trajectory(
    p0: tuple[float, float],
    p1: tuple[float, float],
    start_t_ms: float = 0.0,
    target_width: float = 40.0,
    sampling_dt_ms: float = 10.0,
    rng: Optional[random.Random] = None,
) -> tuple[list[PlanAction], float]:
    """
    Generates a kinematic mouse trajectory using the Sigma-Lognormal model.

    Characteristics:
    - Neuromuscular asymmetry: early velocity peak (~40% of total movement time)
      and a longer deceleration and homing phase.
    - Continuous angular curvature theta(t) governed by the integrated erf function.
    - Affine scaling and rotation to guarantee exact endpoint anchoring at p0 and p1.
    """
    if rng is None:
        rng = random.Random()

    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    dist = math.hypot(dx, dy)

    if dist < 1.0:
        # Negligible movement
        action = PlanAction(action_type=PlanActionType.MOUSE_MOVE, t_ms=start_t_ms + 50.0, x=p1[0], y=p1[1])
        return [action], start_t_ms + 50.0

    # Estimate total psychomotor duration T from the index of difficulty
    target_width = max(1.0, target_width)
    id_difficulty = math.log2(1.0 + dist / target_width)
    base_t = 160.0 + 130.0 * id_difficulty + rng.gauss(0.0, 15.0)
    total_duration_ms = max(200.0, base_t)

    # Sigma-Lognormal model parameters
    t0 = 0.0
    sigma = rng.uniform(0.28, 0.36)
    # Velocity peak at ~38-44% of total movement time (human asymmetry)
    peak_ratio = rng.uniform(0.38, 0.44)
    t_peak = max(40.0, total_duration_ms * peak_ratio)
    mu = math.log(t_peak) + (sigma ** 2)

    # Mean chord angle
    chord_angle = math.atan2(dy, dx)
    # Angular deviation of motor curvature (theta_s and theta_e)
    curvature_sign = 1.0 if rng.random() < 0.5 else -1.0
    delta_angle = curvature_sign * rng.uniform(0.12, 0.28)
    theta_s = chord_angle - delta_angle * 0.5
    theta_e = chord_angle + delta_angle * 0.5

    # Continuous temporal sampling
    n_samples = max(6, int(math.ceil(total_duration_ms / sampling_dt_ms)))
    dt_step = total_duration_ms / n_samples

    raw_x = [0.0]
    raw_y = [0.0]
    raw_times = [0.0]

    cur_x = 0.0
    cur_y = 0.0

    for i in range(1, n_samples + 1):
        t_current = i * dt_step
        # Evaluate the instantaneous angle theta(t)
        p_t = 0.5 * (1.0 + math.erf((math.log(max(1e-3, t_current)) - mu) / (sigma * math.sqrt(2.0))))
        theta_t = theta_s + (theta_e - theta_s) * p_t

        v_t = sigma_lognormal_speed(t_current, dist, t0, mu, sigma)

        vx = v_t * math.cos(theta_t)
        vy = v_t * math.sin(theta_t)

        cur_x += vx * dt_step
        cur_y += vy * dt_step

        raw_x.append(cur_x)
        raw_y.append(cur_y)
        raw_times.append(t_current)

    # Exact affine fit (translation, rotation, and closing scale) to match p0 and p1
    end_dx = raw_x[-1] - raw_x[0]
    end_dy = raw_y[-1] - raw_y[0]
    raw_dist = math.hypot(end_dx, end_dy)
    if raw_dist < 1e-4:
        scale = 1.0
        rot = 0.0
    else:
        scale = dist / raw_dist
        rot = chord_angle - math.atan2(end_dy, end_dx)

    cos_rot = math.cos(rot)
    sin_rot = math.sin(rot)

    actions: list[PlanAction] = []
    for rx, ry, rt in zip(raw_x, raw_y, raw_times):
        # Scale and rotate relative to the origin
        sx = rx * scale
        sy = ry * scale
        fx = sx * cos_rot - sy * sin_rot + p0[0]
        fy = sx * sin_rot + sy * cos_rot + p0[1]

        actions.append(
            PlanAction(
                action_type=PlanActionType.MOUSE_MOVE,
                t_ms=start_t_ms + rt,
                x=fx,
                y=fy,
                metadata={"t_rel": rt, "sigma_lognormal": True},
            )
        )

    # Pin the exact final point to p1
    actions[-1].x = p1[0]
    actions[-1].y = p1[1]

    end_t_ms = start_t_ms + total_duration_ms
    return actions, end_t_ms


def sample_gamma_bounded(
    alpha: float,
    beta: float,
    rng: random.Random,
    min_val: float = 50.0,
    max_val: float = 400.0,
) -> float:
    """
    Samples from a Gamma distribution with shape alpha and scale beta,
    bounding the result to a safe physiological interval [min_val, max_val].
    """
    val = rng.gammavariate(alpha, beta)
    return max(min_val, min(max_val, val))


# Empirical Gamma parameters (alpha=shape, beta=scale) for down-down intervals
# by digraph distance (0: same key, 1: adjacent/near, 2: medium, 3: far)
DIGRAM_GAMMA_PARAMS: dict[int, tuple[float, float]] = {
    0: (5.0, 24.0),  # Same key: mean = 120 ms
    1: (5.0, 22.0),  # Adjacent/near: mean = 110 ms
    2: (5.0, 29.0),  # Medium distance: mean = 145 ms
    3: (5.0, 36.0),  # Far/hand switch: mean = 180 ms
}


def generate_gamma_digram_typing(
    text: str,
    field_name: str,
    start_t_ms: float,
    rng: Optional[random.Random] = None,
    alpha_hold: float = 8.5,
    beta_hold: float = 10.2,
) -> tuple[list[PlanAction], float]:
    """
    Generates keyboard actions to type `text`, modeling typing intervals with a Gamma
    distribution indexed by the physical digraph distance.

    - Hold time: Gamma(alpha_hold, beta_hold) with mean ~87 ms (clamped >= 52 ms).
    - Flight time: Gamma dependent on calculate_digram_distance(prev_char, char).
    """
    if rng is None:
        rng = random.Random()

    actions: list[PlanAction] = []
    current_down_t = start_t_ms
    prev_char: Optional[str] = None
    # Release time of each physical key, to avoid pressing it again while it is still down
    release_t: dict[str, float] = {}

    for i, char in enumerate(text):
        # Key press duration (hold time)
        hold_time = sample_gamma_bounded(alpha_hold, beta_hold, rng, min_val=52.0, max_val=220.0)
        up_t = current_down_t + hold_time
        release_t[char.lower()] = up_t

        # Digraph distance relative to the previous key
        digram_dist = calculate_digram_distance(prev_char, char)

        actions.append(
            PlanAction(
                action_type=PlanActionType.KEY_DOWN,
                t_ms=current_down_t,
                key=char,
                field=field_name,
                metadata={
                    "hold_time": hold_time,
                    "digram_dist": digram_dist,
                    "distribution": "gamma",
                },
            )
        )
        actions.append(
            PlanAction(
                action_type=PlanActionType.KEY_UP,
                t_ms=up_t,
                key=char,
                field=field_name,
                metadata={
                    "hold_time": hold_time,
                    "digram_dist": digram_dist,
                    "distribution": "gamma",
                },
            )
        )

        prev_char = char

        if i < len(text) - 1:
            next_char = text[i + 1]
            next_dist = calculate_digram_distance(char, next_char)
            alpha_f, beta_f = DIGRAM_GAMMA_PARAMS.get(next_dist, (5.0, 28.0))
            flight_time = sample_gamma_bounded(alpha_f, beta_f, rng, min_val=55.0, max_val=380.0)
            current_down_t += flight_time
            current_down_t = delay_until_released(current_down_t, next_char, release_t, rng)

    last_up_t = max((a.t_ms for a in actions if a.action_type == PlanActionType.KEY_UP), default=start_t_ms)
    return actions, last_up_t


def sample_target_point_within_box(
    box: dict[str, float],
    rng: random.Random,
    margin_ratio: float = 0.22,
) -> tuple[float, float]:
    """
    Samples a landing point inside a form element's bounding box
    with a centered normal spread.
    """
    x = box.get("x", 0.0)
    y = box.get("y", 0.0)
    w = box.get("width", 100.0)
    h = box.get("height", 30.0)

    cx = x + w * 0.5
    cy = y + h * 0.5

    sigma_x = w * 0.14
    sigma_y = h * 0.14

    dx = rng.gauss(0.0, sigma_x)
    dy = rng.gauss(0.0, sigma_y)

    max_dx = w * (0.5 - margin_ratio)
    max_dy = h * (0.5 - margin_ratio)

    px = cx + max(-max_dx, min(max_dx, dx))
    py = cy + max(-max_dy, min(max_dy, dy))
    return (px, py)


def generate_l3b_login_plan(
    user_box: dict[str, float],
    pass_box: dict[str, float],
    submit_box: dict[str, float],
    username: str,
    password: str,
    initial_mouse_pos: tuple[float, float] = (80.0, 80.0),
    seed: Optional[int] = None,
) -> Plan:
    """
    Builds a complete L3b login `Plan` with Sigma-Lognormal mouse trajectories,
    per-digraph Gamma typing, and physiological clicks and pauses.
    """
    rng = random.Random(seed)
    plan = Plan(seed=seed, generator_name="L3b (sigma-lognormal, gamma digraphs)")

    t_current = 40.0 + rng.uniform(20.0, 50.0)

    # 1. Sigma-Lognormal movement to the username field
    target_user = sample_target_point_within_box(user_box, rng)
    user_moves, t_current = generate_sigma_lognormal_trajectory(
        p0=initial_mouse_pos,
        p1=target_user,
        target_width=user_box.get("width", 150.0),
        start_t_ms=t_current,
        rng=rng,
    )
    for m in user_moves:
        plan.add_action(m)

    # Click on the username field
    t_current += rng.uniform(35.0, 75.0)
    click_dur = sample_gamma_bounded(8.0, 10.0, rng, min_val=50.0, max_val=140.0)
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_DOWN, t_ms=t_current, x=target_user[0], y=target_user[1], field="user"))
    t_current += click_dur
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_UP, t_ms=t_current, x=target_user[0], y=target_user[1], field="user"))

    # Preparation pause before typing
    t_current += sample_gamma_bounded(6.0, 25.0, rng, min_val=80.0, max_val=300.0)

    # 2. Per-digraph Gamma typing of username
    user_keys, t_current = generate_gamma_digram_typing(username, "user", t_current, rng=rng)
    for k in user_keys:
        plan.add_action(k)

    # 3. Inter-field pause: username -> password
    t_current += sample_gamma_bounded(6.0, 50.0, rng, min_val=160.0, max_val=500.0)

    # Sigma-Lognormal movement to the password field
    target_pass = sample_target_point_within_box(pass_box, rng)
    pass_moves, t_current = generate_sigma_lognormal_trajectory(
        p0=target_user,
        p1=target_pass,
        target_width=pass_box.get("width", 150.0),
        start_t_ms=t_current,
        rng=rng,
    )
    for m in pass_moves:
        plan.add_action(m)

    # Click on the password field
    t_current += rng.uniform(35.0, 75.0)
    click_dur = sample_gamma_bounded(8.0, 10.0, rng, min_val=50.0, max_val=140.0)
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_DOWN, t_ms=t_current, x=target_pass[0], y=target_pass[1], field="pass"))
    t_current += click_dur
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_UP, t_ms=t_current, x=target_pass[0], y=target_pass[1], field="pass"))

    # Preparation pause before typing the password
    t_current += sample_gamma_bounded(6.0, 25.0, rng, min_val=80.0, max_val=300.0)

    # 4. Gamma typing of password
    pass_keys, t_current = generate_gamma_digram_typing(password, "pass", t_current, rng=rng)
    for k in pass_keys:
        plan.add_action(k)

    # 5. Inter-field pause: password -> submit button
    t_current += sample_gamma_bounded(6.0, 45.0, rng, min_val=150.0, max_val=450.0)

    # Sigma-Lognormal movement to the submit button
    target_submit = sample_target_point_within_box(submit_box, rng)
    submit_moves, t_current = generate_sigma_lognormal_trajectory(
        p0=target_pass,
        p1=target_submit,
        target_width=submit_box.get("width", 100.0),
        start_t_ms=t_current,
        rng=rng,
    )
    for m in submit_moves:
        plan.add_action(m)

    # Pause before clicking submit
    t_current += sample_gamma_bounded(6.0, 20.0, rng, min_val=60.0, max_val=220.0)

    # 6. Submit click
    click_dur = sample_gamma_bounded(8.5, 10.0, rng, min_val=50.0, max_val=150.0)
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_DOWN, t_ms=t_current, x=target_submit[0], y=target_submit[1], field="submit"))
    t_current += click_dur
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_UP, t_ms=t_current, x=target_submit[0], y=target_submit[1], field="submit"))

    plan.sort_actions()
    return plan
