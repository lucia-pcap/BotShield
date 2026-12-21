# Feature computation from a Session (see adapter.py).
# Every function is pure: Session -> dict. A feature that cannot be computed is NaN.
# Times in ms, distances in pixels.

import math
import statistics

from .adapter import Session

NAN = float("nan")

# thresholds (provisional, to be tuned with data)
MIN_VALUES = 3            # minimum number of values to compute statistics
FAST_MS = 50              # key "too fast" for a human
ENTROPY_BIN_MS = 25       # width of the DD histogram bins
KEY_INPUT_WINDOW_MS = 50  # an input from a key has a keydown within these previous ms
ACTION_GAP_MS = 400       # pause that separates two mouse actions
SUBMIT_CLICK_MS = 500     # click on submit right before submitting
NO_MOVE_MS = 1000         # click with no previous movement within this time


# --- helpers ---

def _median(v):
    return statistics.median(v) if len(v) >= MIN_VALUES else NAN


def _std(v):
    return statistics.pstdev(v) if len(v) >= MIN_VALUES else NAN


def _pct(v, p):
    if len(v) < MIN_VALUES:
        return NAN
    s = sorted(v)
    k = (len(s) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _ratio(n, d):
    return n / d if d else NAN


def _entropy(values, bin_size):
    if len(values) < MIN_VALUES:
        return NAN
    counts = {}
    for v in values:
        b = math.floor(v / bin_size)
        counts[b] = counts.get(b, 0) + 1
    total = len(values)
    return abs(-sum((c / total) * math.log2(c / total) for c in counts.values()))


def _dist(a, b):
    return math.hypot(b.x - a.x, b.y - a.y)


def _mean_or_nan(v):
    return statistics.fmean(v) if v else NAN


def _end(k):
    # end of a key: the keyup, or the keydown if it was submitted with the key held (up = None)
    return k.up if k.up is not None else k.down


# --- keyboard ---

def keyboard(s: Session) -> dict:
    keys = _typing([k for k in s.keys if k.field in ("user", "pass")])
    holds = [k.up - k.down for k in keys if k.up is not None]

    # DD and UD only between consecutive keys in the same field
    dd, ud, dd_near, dd_far = [], [], [], []
    for fld in ("user", "pass"):
        fk = [k for k in keys if k.field == fld]
        for a, b in zip(fk, fk[1:]):
            dd.append(b.down - a.down)
            if a.up is not None:
                ud.append(b.down - a.up)
            if fld == "user":
                if b.dist == 1:
                    dd_near.append(b.down - a.down)
                elif b.dist == 3:
                    dd_far.append(b.down - a.down)

    dd_mean = statistics.fmean(dd) if len(dd) >= MIN_VALUES else NAN
    span = (max(_end(k) for k in keys) - min(k.down for k in keys)) if keys else 0

    return {
        "n_keys": len(keys),
        "hold_median": _median(holds),
        "hold_p10": _pct(holds, 0.10),
        "hold_p90": _pct(holds, 0.90),
        "hold_std": _std(holds),
        "dd_median": _median(dd),
        "dd_cv": _std(dd) / dd_mean if dd_mean and not math.isnan(dd_mean) else NAN,
        "ud_median": _median(ud),
        "rollover_ratio": _ratio(sum(1 for u in ud if u < 0), len(ud)) if len(ud) >= MIN_VALUES else NAN,
        "fast_dd_ratio": _ratio(sum(1 for d in dd if d < FAST_MS), len(dd)) if len(dd) >= MIN_VALUES else NAN,
        "fast_hold_ratio": _ratio(sum(1 for h in holds if h < FAST_MS), len(holds)) if len(holds) >= MIN_VALUES else NAN,
        "timing_entropy": _entropy(dd, ENTROPY_BIN_MS),
        "dist_ratio": (statistics.median(dd_far) / statistics.median(dd_near)
                       if len(dd_far) >= 2 and len(dd_near) >= 2 and statistics.median(dd_near) > 0 else NAN),
        "typing_speed": len(keys) / (span / 1000) if len(keys) >= MIN_VALUES and span > 0 else NAN,
    }


# keys that type a character (TAB, SHIFT, MOD, ENTER, arrows... do not count)
TYPING_CATS = {"L", "D", "S", "SP", "K"}


def _typing(keys):
    # also drops shortcuts: keys pressed while Ctrl/Alt/Meta (MOD) is held, e.g. Ctrl+V
    mods = [k for k in keys if k.cat == "MOD"]
    return [k for k in keys
            if k.cat in TYPING_CATS and not any(m.down <= k.down <= _end(m) for m in mods)]


def _user_to_pass(user, pw):
    # only the last switch from username to password: first password key after the last username key
    if not user or not pw:
        return NAN
    last_user = max(_end(k) for k in user)
    after = [k.down for k in pw if k.down >= last_user]
    return min(after) - last_user if after else NAN


# --- form ---

def form(s: Session) -> dict:
    inserts = [e for e in s.form if e.kind == "input" and e.input_type == "insertText"]
    deletes = [e for e in s.form if e.kind == "input" and (e.input_type or "").startswith("delete")]
    # inputs with no key pressed right before or held (text that appears without typing).
    # Held: a key's auto-repeat produces inputs without their own keydown.
    # +2 ms margin: the SDK rounds the times and the keydown can land just after
    without_key = sum(1 for e in inserts
                      if not any(k.down - 2 <= e.t <= max(_end(k), k.down + KEY_INPUT_WINDOW_MS) + 2
                                 for k in s.keys))
    n_focus = sum(1 for e in s.form if e.kind == "focus")

    return {
        "inputs_without_key": _ratio(without_key, len(inserts)),
        "has_autofill": int(any(e.kind == "autofill" for e in s.form)),
        "has_paste": int(any(e.kind == "paste" or e.input_type == "insertFromPaste" for e in s.form)),
        "n_deletes": len(deletes),
        "delete_ratio": _ratio(len(deletes), len(inserts)),
        "n_field_switches": max(n_focus - 1, 0),
    }


# --- global timing ---

def timing(s: Session) -> dict:
    typed = _typing(s.keys)
    user = [k for k in typed if k.field == "user"]
    pw = [k for k in typed if k.field == "pass"]
    # the pause before submitting ignores the key held at submit time (Enter, up = None)
    released = [k for k in user + pw if k.up is not None]
    t_first, t_submit = s.t_first_input, s.t_submit

    return {
        # relative to the start of the attempt: on the 2nd attempt the time of the first must not count
        "t_first_input": t_first - s.t_attempt_start if t_first is not None else NAN,
        "t_fill": t_submit - t_first if t_first is not None and t_submit is not None else NAN,
        "t_user_to_pass": _user_to_pass(user, pw),
        "t_last_key_to_submit": (t_submit - max(k.up for k in released)) if released and t_submit is not None else NAN,
    }


# --- clicks ---

def clicks(s: Session) -> dict:
    out = {
        "n_clicks": len(s.clicks),
        "n_clicks_outside": sum(1 for c in s.clicks if c.field is None),
        "click_dur_median": statistics.median([c.up - c.down for c in s.clicks]) if s.clicks else NAN,
        "submit_rel_x": NAN,
        "submit_rel_y": NAN,
        "submit_center_dist": NAN,
        "submit_via_click": NAN,
    }

    submit_clicks = [c for c in s.clicks if c.field == "submit"]
    target = s.targets.get("submit")
    if submit_clicks and target and target[2] and target[3]:
        c = submit_clicks[-1]
        tx, ty, tw, th = target
        rx, ry = (c.x - tx) / tw, (c.y - ty) / th
        out["submit_rel_x"], out["submit_rel_y"] = rx, ry
        out["submit_center_dist"] = math.hypot(rx - 0.5, ry - 0.5)

    if s.t_submit is not None:
        out["submit_via_click"] = int(any(abs(s.t_submit - c.up) <= SUBMIT_CLICK_MS for c in submit_clicks))
    return out


# --- mouse ---

def _action_before(samples, t_click):
    # samples right before the click, going back until a pause > ACTION_GAP_MS
    prev = [m for m in samples if m.t <= t_click]
    if not prev:
        return []
    seg = [prev[-1]]
    for m in reversed(prev[:-1]):
        if seg[0].t - m.t > ACTION_GAP_MS:
            break
        seg.insert(0, m)
    return seg


def _max_deviation(seg):
    a, b = seg[0], seg[-1]
    length = _dist(a, b)
    if length == 0:
        return max(_dist(a, m) for m in seg)
    # distance from each point to the line a-b
    return max(abs((b.x - a.x) * (a.y - m.y) - (a.x - m.x) * (b.y - a.y)) / length for m in seg)


def _speed_profile(seg):
    # speed (px/s) between consecutive samples with dt > 0
    v = []
    for a, b in zip(seg, seg[1:]):
        dt = b.t - a.t
        if dt > 0:
            v.append((b.t, _dist(a, b) / dt * 1000))
    return v


def _n_peaks(speeds):
    if len(speeds) < MIN_VALUES:
        return NAN
    # moving-average smoothing over 3 and peaks above 50% of the maximum
    sm = [statistics.fmean(speeds[max(i - 1, 0):i + 2]) for i in range(len(speeds))]
    top = max(sm)
    return sum(1 for i in range(1, len(sm) - 1)
               if sm[i] > sm[i - 1] and sm[i] >= sm[i + 1] and sm[i] >= 0.5 * top)


def mouse(s: Session) -> dict:
    paths, effs, devs, durs, sp_mean, sp_max, peaks, peak_ratio, pauses, no_move = ([] for _ in range(10))

    for c in s.clicks:
        before = [m for m in s.mouse if m.t <= c.down]
        no_move.append(int(not any(c.down - m.t <= NO_MOVE_MS for m in before)))
        if before:
            pauses.append(c.down - before[-1].t)

        seg = _action_before(s.mouse, c.down)
        if len(seg) < MIN_VALUES:
            continue
        path = sum(_dist(a, b) for a, b in zip(seg, seg[1:]))
        if path == 0:
            continue
        dur = seg[-1].t - seg[0].t
        paths.append(path)
        effs.append(_dist(seg[0], seg[-1]) / path)
        devs.append(_max_deviation(seg))

        # timing features: unreliable while the SDK has the dt bug
        if dur > 0:
            durs.append(dur)
            sp_mean.append(path / dur * 1000)
            prof = _speed_profile(seg)
            if prof:
                speeds = [v for _, v in prof]
                sp_max.append(max(speeds))
                p = _n_peaks(speeds)
                if not math.isnan(p):
                    peaks.append(p)
                t_peak = prof[speeds.index(max(speeds))][0]
                peak_ratio.append((t_peak - seg[0].t) / dur)

    return {
        "path_length": _mean_or_nan(paths),
        "efficiency": _mean_or_nan(effs),
        "max_deviation": _mean_or_nan(devs),
        "move_duration": _mean_or_nan(durs),
        "speed_mean": _mean_or_nan(sp_mean),
        "speed_max": max(sp_max) if sp_max else NAN,
        "n_speed_peaks": _mean_or_nan(peaks),
        "peak_time_ratio": _mean_or_nan(peak_ratio),
        "pause_before_click": _mean_or_nan(pauses),
        "click_without_move": _mean_or_nan(no_move),
    }


# --- flags (not used by the model) ---

def flags(s: Session) -> dict:
    dts = s.mouse_dt[1:]  # the first dt is the time since page load
    return {
        "flag_untrusted": int(s.untrusted > 0),
        "flag_truncated": int(s.truncated),
        "flag_dt_unreliable": int(bool(dts) and sum(1 for d in dts if d == 0) / len(dts) > 0.5),
        "flag_device": s.pointer_primary or "",
    }
