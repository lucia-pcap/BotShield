"""
Pure synthetic behavior generator for level L3a (training family).

Given element bounds, credentials, and a seed, builds a timed `Plan` combining
Fitts's law, cubic Bézier trajectories, minimum-jerk velocity modulation
(Flash & Hogan, 1985), and lognormal typing timings.
"""

import math
import random
from typing import Optional

from .plan import Plan, PlanAction, PlanActionType


def minimum_jerk_step(tau: float) -> float:
    """
    Time-modulation function of the minimum-jerk model (Flash & Hogan, 1985).

    Minimizes the third derivative of position (jerk) over the movement.
    For tau in [0, 1], evaluates the polynomial s(tau) = 10*tau^3 - 15*tau^4 + 6*tau^5.

    Properties:
        s(0) = 0, s(1) = 1.
        s'(0) = 0, s'(1) = 0 (zero velocity at both endpoints).
        s''(0) = 0, s''(1) = 0 (zero acceleration at both endpoints).
        Symmetric bell-shaped velocity profile peaking at tau = 0.5.
    """
    if tau <= 0.0:
        return 0.0
    if tau >= 1.0:
        return 1.0
    return 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)


def minimum_jerk_velocity(tau: float, total_duration_ms: float) -> float:
    """
    Derivative of the minimum-jerk function: ds/dt in units of 1/ms.
    ds/dtau = 30*tau^2 - 60*tau^3 + 30*tau^4 = 30 * tau^2 * (1 - tau)^2.
    ds/dt = (ds/dtau) / total_duration_ms.
    """
    if tau <= 0.0 or tau >= 1.0 or total_duration_ms <= 0.0:
        return 0.0
    ds_dtau = 30.0 * (tau ** 2) * ((1.0 - tau) ** 2)
    return ds_dtau / total_duration_ms


def cubic_bezier_point(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    u: float,
) -> tuple[float, float]:
    """
    Evaluates a cubic Bézier curve at parameter u in [0, 1].

    B(u) = (1-u)^3 * P0 + 3(1-u)^2 * u * P1 + 3(1-u) * u^2 * P2 + u^3 * P3
    """
    u = max(0.0, min(1.0, u))
    inv = 1.0 - u
    c0 = inv ** 3
    c1 = 3.0 * (inv ** 2) * u
    c2 = 3.0 * inv * (u ** 2)
    c3 = u ** 3

    x = c0 * p0[0] + c1 * p1[0] + c2 * p2[0] + c3 * p3[0]
    y = c0 * p0[1] + c1 * p1[1] + c2 * p2[1] + c3 * p3[1]
    return (x, y)


def fitts_movement_time(
    distance: float,
    target_width: float = 40.0,
    a_intercept_ms: float = 140.0,
    b_slope_ms: float = 130.0,
    rng: Optional[random.Random] = None,
) -> float:
    """
    Computes the estimated movement time according to Fitts's law (Shannon formulation):
        MT = a + b * log2(1 + D / W)

    where:
        D: Euclidean distance between the origin and the target.
        W: target width or characteristic dimension along the direction of movement.
        a: base time / intercept (preparation and final homing).
        b: psychomotor processing rate (empirical slope in ms/bit).
    """
    if rng is None:
        rng = random.Random()

    target_width = max(1.0, target_width)
    index_of_difficulty = math.log2(1.0 + max(0.0, distance) / target_width)

    # Small realistic stochastic variation between trials
    noise_a = rng.gauss(0.0, 15.0)
    noise_b = rng.gauss(0.0, 10.0)

    a = max(80.0, a_intercept_ms + noise_a)
    b = max(80.0, b_slope_ms + noise_b)

    mt = a + b * index_of_difficulty
    # Physiological lower bound for voluntary movements
    return max(180.0, mt)


def generate_bezier_control_points(
    p0: tuple[float, float],
    p3: tuple[float, float],
    rng: random.Random,
    curvature_range: tuple[float, float] = (0.08, 0.22),
) -> tuple[tuple[float, float], tuple[float, float]]:
    """
    Generates control points P1 and P2 for a cubic Bézier curve
    with gentle, natural curvature between P0 and P3.
    """
    dx = p3[0] - p0[0]
    dy = p3[1] - p0[1]
    dist = math.hypot(dx, dy)

    if dist < 1e-4:
        return (p0, p3)

    # Unit tangent vector and orthogonal unit normal
    ux = dx / dist
    uy = dy / dist
    nx = -uy
    ny = ux

    # Curvature side selection (+1 or -1)
    side = 1.0 if rng.random() < 0.5 else -1.0

    # Stochastic lateral deviation amplitude
    c1 = rng.uniform(curvature_range[0], curvature_range[1])
    c2 = rng.uniform(curvature_range[0], curvature_range[1])

    # Slight longitudinal asymmetry
    t1 = 0.33 + rng.uniform(-0.06, 0.06)
    t2 = 0.66 + rng.uniform(-0.06, 0.06)

    p1 = (
        p0[0] + t1 * dx + side * c1 * dist * nx,
        p0[1] + t1 * dy + side * c1 * dist * ny,
    )
    p2 = (
        p0[0] + t2 * dx + side * c2 * dist * nx,
        p0[1] + t2 * dy + side * c2 * dist * ny,
    )
    return (p1, p2)


def generate_mouse_trajectory(
    p0: tuple[float, float],
    p3: tuple[float, float],
    target_width: float = 40.0,
    start_t_ms: float = 0.0,
    sampling_dt_ms: float = 10.0,
    rng: Optional[random.Random] = None,
) -> tuple[list[PlanAction], float]:
    """
    Generates a complete kinematic mouse trajectory combining:
    1. Fitts's law to compute total duration T.
    2. Cubic Bézier curve for spatial geometry.
    3. Minimum jerk for temporal velocity and acceleration profiles.

    Returns the list of PlanAction(MOUSE_MOVE) actions and the final timestamp.
    """
    if rng is None:
        rng = random.Random()

    dist = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    duration_ms = fitts_movement_time(dist, target_width=target_width, rng=rng)

    p1, p2 = generate_bezier_control_points(p0, p3, rng)

    n_samples = max(4, int(math.ceil(duration_ms / sampling_dt_ms)))
    actions: list[PlanAction] = []

    for i in range(n_samples + 1):
        tau = i / n_samples
        s_val = minimum_jerk_step(tau)
        x, y = cubic_bezier_point(p0, p1, p2, p3, s_val)
        t_current = start_t_ms + tau * duration_ms

        actions.append(
            PlanAction(
                action_type=PlanActionType.MOUSE_MOVE,
                t_ms=t_current,
                x=x,
                y=y,
                metadata={
                    "tau": tau,
                    "s_val": s_val,
                    "target_dist": dist,
                },
            )
        )

    end_t_ms = start_t_ms + duration_ms
    return actions, end_t_ms


def sample_lognormal(
    median_val: float,
    sigma: float,
    rng: random.Random,
    min_val: float = 0.0,
    max_val: float = float("inf"),
) -> float:
    """
    Samples from a lognormal distribution with the given median:
    mu = ln(median_val), X = exp(N(mu, sigma)).
    """
    mu = math.log(max(1e-4, median_val))
    val = math.exp(rng.gauss(mu, sigma))
    return max(min_val, min(max_val, val))


# Gap between releasing a key and pressing the same key again (ms)
SAME_KEY_GAP_MS = (20.0, 60.0)


def delay_until_released(
    down_t: float,
    char: str,
    release_t: dict[str, float],
    rng: random.Random,
) -> float:
    """
    Returns the press time of `char`, delayed if its key is still down at `down_t`.

    Rollover between different keys is human, but the same key cannot be pressed again before
    it is released: the browser would report an auto-repeat and the SDK would drop the key.
    `release_t` maps each key (lowercase character) to its last release time.
    """
    released = release_t.get(char.lower())
    if released is None or down_t > released:
        return down_t
    return released + rng.uniform(*SAME_KEY_GAP_MS)


def generate_typing_actions(
    text: str,
    field_name: str,
    start_t_ms: float,
    rng: Optional[random.Random] = None,
    median_hold_ms: float = 85.0,
    sigma_hold: float = 0.22,
    median_flight_ms: float = 135.0,
    sigma_flight: float = 0.28,
) -> tuple[list[PlanAction], float]:
    """
    Generates keyboard actions to type `text` using lognormal distributions:
    - Hold time: duration the key remains pressed (keydown -> keyup).
    - Flight time: interval between consecutive key presses (keydown(i) -> keydown(i+1)).

    Ensures no duration drops below 52 ms to respect human-detection thresholds
    (FAST_MS = 50 ms) and models realistic key overlap (rollover).
    """
    if rng is None:
        rng = random.Random()

    actions: list[PlanAction] = []
    current_down_t = start_t_ms
    # Release time of each physical key, to avoid pressing it again while it is still down
    release_t: dict[str, float] = {}

    for i, char in enumerate(text):
        hold_time = sample_lognormal(
            median_val=median_hold_ms,
            sigma=sigma_hold,
            rng=rng,
            min_val=52.0,
            max_val=240.0,
        )
        up_t = current_down_t + hold_time
        release_t[char.lower()] = up_t

        actions.append(
            PlanAction(
                action_type=PlanActionType.KEY_DOWN,
                t_ms=current_down_t,
                key=char,
                field=field_name,
                metadata={"hold_time": hold_time},
            )
        )
        actions.append(
            PlanAction(
                action_type=PlanActionType.KEY_UP,
                t_ms=up_t,
                key=char,
                field=field_name,
                metadata={"hold_time": hold_time},
            )
        )

        if i < len(text) - 1:
            flight_time = sample_lognormal(
                median_val=median_flight_ms,
                sigma=sigma_flight,
                rng=rng,
                min_val=60.0,
                max_val=350.0,
            )
            current_down_t += flight_time
            current_down_t = delay_until_released(current_down_t, text[i + 1], release_t, rng)

    # The end of the typing sequence is the last keyup
    last_up_t = max((a.t_ms for a in actions if a.action_type == PlanActionType.KEY_UP), default=start_t_ms)
    return actions, last_up_t


def sample_element_target_point(
    box: dict[str, float],
    rng: random.Random,
    margin_ratio: float = 0.25,
) -> tuple[float, float]:
    """
    Samples a natural target point inside an element's bounding box,
    concentrated near the center via a truncated normal distribution.
    """
    x = box.get("x", 0.0)
    y = box.get("y", 0.0)
    w = box.get("width", 100.0)
    h = box.get("height", 30.0)

    cx = x + w * 0.5
    cy = y + h * 0.5

    # Standard deviation proportional to width and height
    sigma_x = w * 0.15
    sigma_y = h * 0.15

    dx = rng.gauss(0.0, sigma_x)
    dy = rng.gauss(0.0, sigma_y)

    # Clamp to stay within the safe margins of the element
    max_dx = w * (0.5 - margin_ratio)
    max_dy = h * (0.5 - margin_ratio)

    px = cx + max(-max_dx, min(max_dx, dx))
    py = cy + max(-max_dy, min(max_dy, dy))
    return (px, py)


def generate_login_plan(
    user_box: dict[str, float],
    pass_box: dict[str, float],
    submit_box: dict[str, float],
    username: str,
    password: str,
    initial_mouse_pos: tuple[float, float] = (100.0, 100.0),
    seed: Optional[int] = None,
) -> Plan:
    """
    Builds a complete L3a login `Plan` covering username entry, password entry,
    and submit click with Fitts/Bézier/minimum-jerk mouse paths and lognormal typing.
    """
    rng = random.Random(seed)
    plan = Plan(seed=seed, generator_name="L3a (min-jerk, bezier, fitts, lognormal)")

    t_current = 50.0 + rng.uniform(20.0, 60.0)  # Brief initial delay after page load

    # 1. Movement to the username field
    target_user = sample_element_target_point(user_box, rng)
    user_width = user_box.get("width", 150.0)
    user_moves, t_current = generate_mouse_trajectory(
        p0=initial_mouse_pos,
        p3=target_user,
        target_width=user_width,
        start_t_ms=t_current,
        rng=rng,
    )
    for m in user_moves:
        plan.add_action(m)

    # Pause before clicking the username field
    t_current += rng.uniform(40.0, 90.0)
    # Click on the username field
    click_dur = sample_lognormal(80.0, 0.20, rng, min_val=50.0, max_val=150.0)
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_DOWN, t_ms=t_current, x=target_user[0], y=target_user[1], field="user"))
    t_current += click_dur
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_UP, t_ms=t_current, x=target_user[0], y=target_user[1], field="user"))

    # Pause before starting to type the username
    t_current += sample_lognormal(160.0, 0.25, rng, min_val=80.0, max_val=350.0)

    # 2. Username typing
    user_keys, t_current = generate_typing_actions(username, "user", t_current, rng=rng)
    for k in user_keys:
        plan.add_action(k)

    # 3. Username -> password transition
    t_current += sample_lognormal(320.0, 0.28, rng, min_val=180.0, max_val=550.0)

    # Movement to the password field
    target_pass = sample_element_target_point(pass_box, rng)
    pass_width = pass_box.get("width", 150.0)
    pass_moves, t_current = generate_mouse_trajectory(
        p0=target_user,
        p3=target_pass,
        target_width=pass_width,
        start_t_ms=t_current,
        rng=rng,
    )
    for m in pass_moves:
        plan.add_action(m)

    # Click on the password field
    t_current += rng.uniform(40.0, 90.0)
    click_dur = sample_lognormal(80.0, 0.20, rng, min_val=50.0, max_val=150.0)
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_DOWN, t_ms=t_current, x=target_pass[0], y=target_pass[1], field="pass"))
    t_current += click_dur
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_UP, t_ms=t_current, x=target_pass[0], y=target_pass[1], field="pass"))

    # Pause before typing the password
    t_current += sample_lognormal(160.0, 0.25, rng, min_val=80.0, max_val=350.0)

    # 4. Password typing
    pass_keys, t_current = generate_typing_actions(password, "pass", t_current, rng=rng)
    for k in pass_keys:
        plan.add_action(k)

    # 5. Password -> submit button transition
    t_current += sample_lognormal(300.0, 0.25, rng, min_val=160.0, max_val=500.0)

    # Movement to the submit button
    target_submit = sample_element_target_point(submit_box, rng)
    submit_width = submit_box.get("width", 100.0)
    submit_moves, t_current = generate_mouse_trajectory(
        p0=target_pass,
        p3=target_submit,
        target_width=submit_width,
        start_t_ms=t_current,
        rng=rng,
    )
    for m in submit_moves:
        plan.add_action(m)

    # Preparation pause before clicking submit
    t_current += sample_lognormal(120.0, 0.25, rng, min_val=60.0, max_val=250.0)

    # 6. Submit click
    click_dur = sample_lognormal(85.0, 0.20, rng, min_val=50.0, max_val=160.0)
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_DOWN, t_ms=t_current, x=target_submit[0], y=target_submit[1], field="submit"))
    t_current += click_dur
    plan.add_action(PlanAction(action_type=PlanActionType.MOUSE_UP, t_ms=t_current, x=target_submit[0], y=target_submit[1], field="submit"))

    plan.sort_actions()
    return plan
