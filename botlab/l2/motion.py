"""Linear mouse trajectory generator with uniform per-step jitter for level L2."""

import math
import random
import time
from typing import Optional
from playwright.sync_api import Page


def compute_linear_trajectory_with_jitter(
    start_pos: tuple[float, float],
    target_pos: tuple[float, float],
    rng: random.Random,
    jitter_px: float = 2.0,
    step_px: float = 15.0,
) -> list[tuple[float, float]]:
    """Compute `(x, y)` waypoints along a straight line with uniform per-step jitter."""
    x0, y0 = start_pos
    xt, yt = target_pos

    dx = xt - x0
    dy = yt - y0
    distance = math.hypot(dx, dy)

    if distance < 1.0:
        return [target_pos]

    # Number of steps based on distance
    steps = max(5, int(distance / max(1.0, step_px)))
    points = []

    for i in range(1, steps):
        t = i / steps
        # Linear interpolation
        lx = x0 + t * dx
        ly = y0 + t * dy

        # Random perturbation (jitter)
        jx = rng.uniform(-jitter_px, jitter_px)
        jy = rng.uniform(-jitter_px, jitter_px)

        points.append((round(lx + jx, 1), round(ly + jy, 1)))

    # The final point is the exact target
    points.append((round(xt, 1), round(yt, 1)))
    return points


def move_linear_with_jitter(
    page: Page,
    start_pos: tuple[float, float],
    target_pos: tuple[float, float],
    rng: random.Random,
    jitter_px: float = 2.0,
    step_px: float = 15.0,
    step_interval_s: float = 0.016,
) -> tuple[float, float]:
    """Move Playwright's mouse along a jittered linear path and return `target_pos`."""
    points = compute_linear_trajectory_with_jitter(
        start_pos=start_pos,
        target_pos=target_pos,
        rng=rng,
        jitter_px=jitter_px,
        step_px=step_px,
    )

    for px, py in points:
        page.mouse.move(px, py)
        if step_interval_s > 0:
            time.sleep(step_interval_s)

    return target_pos
