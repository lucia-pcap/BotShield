# SYNTHETIC SESSION GENERATOR WITH THE SAME JSON FORMAT AS SDK 1.3.0
#
# Each *_session(rng) function returns a dict identical to what the SDK sends to /v1/telemetry
# (keys, mouse, clicks, form, meta...). That way the CSV is built with hg_features exactly as
# it will be with real data, and the model trained here can be used by the API unchanged.
#
# Profiles:
#   humans  -> typist (types everything), autofill (password manager), paste (pastes the password)
#   bots    -> selenium (send_keys + click in the centre), js (fills the DOM, untrusted events),
#              puppeteer (page.type with a fixed delay), humanized (random delays + mouse curves)
#
# All times in ms since page load, positions in window px.
# The numbers are reasonable approximations, NOT tuned with real data.

import math
import random
import uuid

SDK_VERSION = "1.3.0"
VIEWPORT = (1280, 632)
# position of the fields on the current login: [x, y, width, height]
TARGETS = {"user": [490, 241, 300, 46], "pass": [490, 331, 300, 46], "submit": [490, 421, 300, 46]}
FORM_IDS = {"user": "username", "pass": "password"}

# QWERTY keyboard to compute the distance between keys, like the SDK's calculateDistance()
_ROWS = ["1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"]
_POS = {ch: (r, c) for r, row in enumerate(_ROWS) for c, ch in enumerate(row)}
USER_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789"


def key_distance(prev: str | None, ch: str) -> int | None:
    """Distance (0..3) between two keys; None for the first one."""
    if prev is None or prev not in _POS or ch not in _POS:
        return None
    (r1, c1), (r2, c2) = _POS[prev], _POS[ch]
    return min(3, round(math.hypot(r2 - r1, c2 - c1)))


def category(ch: str) -> str:
    return "D" if ch.isdigit() else "L"


# ---------------------------------------------------------------------------
# JSON builder
# ---------------------------------------------------------------------------

class Builder:
    """Accumulates a session's events and finally turns them into the SDK JSON."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.keys = {"user": [], "pass": [], "other": []}
        self.form = []
        self.clicks = []
        self.mouse_pts = []      # (t, x, y) of every pointermove, before the SDK filter
        self.untrusted = 0
        self.pos = None          # current cursor position

    # --- basic events ---
    def key(self, field, down, up, cat, dist=None):
        self.keys[field].append([round(down), None if up is None else round(up), cat, dist])

    def form_ev(self, kind, t, field, input_type=None):
        ev = [kind, round(t, 1), FORM_IDS.get(field, field)]
        if input_type is not None:
            ev.append(input_type)
        self.form.append(ev)

    def click(self, down, up, x, y, field):
        self.clicks.append([round(down), round(up), round(x), round(y), 0, "mouse", field])

    # --- mouse ---
    def move_to(self, t, x, y, style, extra=None):
        """Moves the cursor to (x, y) starting at t. Returns the arrival time."""
        if self.pos is None:
            # first move: the cursor enters the window from somewhere
            self.pos = (self.rng.uniform(0, VIEWPORT[0]), self.rng.uniform(0, VIEWPORT[1]))
        pts = MOVES[style](self.rng, t, self.pos, (x, y), **(extra or {}))
        self.mouse_pts.extend(pts)
        self.pos = (x, y)
        return pts[-1][0] if pts else t

    def _encode_mouse(self):
        """Applies the SDK filter (sample if it moved >= 5 px or >= 50 ms passed) and encodes as deltas."""
        if not self.mouse_pts:
            return {"t0": None, "x0": 0, "y0": 0, "dt": [], "dx": [], "dy": []}
        pts = sorted(self.mouse_pts)
        kept = [pts[0]]
        for p in pts[1:]:
            last = kept[-1]
            if math.hypot(p[1] - last[1], p[2] - last[2]) >= 5 or p[0] - last[0] >= 50:
                kept.append(p)
        r = [(round(t), round(x), round(y)) for t, x, y in kept]
        return {
            "t0": r[0][0], "x0": r[0][1], "y0": r[0][2],
            "dt": [b[0] - a[0] for a, b in zip(r, r[1:])],
            "dx": [b[1] - a[1] for a, b in zip(r, r[1:])],
            "dy": [b[2] - a[2] for a, b in zip(r, r[1:])],
        }

    def build(self, t_first_input, t_submit, submit_kind, n_repeats=0):
        self.form_ev("submit", t_submit, submit_kind)
        for f in self.keys.values():
            f.sort(key=lambda k: k[1] if k[1] is not None else k[0])   # the SDK stores them in keyup order
        self.form.sort(key=lambda e: e[1])
        self.clicks.sort(key=lambda c: c[0])
        return {
            "v": 1,
            "sid": str(uuid.UUID(int=self.rng.getrandbits(128))),
            "attempt": 1,
            "init_token": "synthetic",
            "meta": {
                "sdk": SDK_VERSION,
                "t_attempt_start": 0,
                "t_first_input": None if t_first_input is None else round(t_first_input, 1),
                "t_submit": round(t_submit),
                "untrusted": self.untrusted,
                "truncated": False,
                "key_repeats": n_repeats,
                "device": {"pointer_primary": "fine", "hover": True, "max_touch_points": 0,
                           "pointer_types_seen": ["mouse"] if self.clicks or self.mouse_pts else [],
                           "is_mobile": False, "platform": "Win32",
                           "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                 "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36"},
                "screen": {"screen": [1280, 720], "viewport": list(VIEWPORT), "dpr": 1.5},
                "env": {"lang": "es-ES", "tz": "Europe/Madrid"},
                "targets": TARGETS,
                "self_report": {"input_device": "mouse"},
            },
            "keys": self.keys,
            "mouse": self._encode_mouse(),
            "clicks": self.clicks,
            "form": self.form,
            "env": [],
        }


# ---------------------------------------------------------------------------
# Mouse paths
# ---------------------------------------------------------------------------

def _bezier(p0, p1, p2, s):
    return ((1 - s) ** 2 * p0[0] + 2 * (1 - s) * s * p1[0] + s ** 2 * p2[0],
            (1 - s) ** 2 * p0[1] + 2 * (1 - s) * s * p1[1] + s ** 2 * p2[1])


def _control_point(rng, a, b, spread):
    # control point shifted perpendicular to the line a-b: the path curves
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy) or 1
    off = rng.gauss(0, spread * d)
    return (mx - dy / d * off, my + dx / d * off)


def move_human(rng, t, a, b):
    """Smooth curve with a bell-shaped speed profile (minimum jerk), tremor and sometimes overshooting the target."""
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    dur = (180 + 110 * math.log2(d / 40 + 1)) * rng.lognormvariate(0, 0.25)   # approximate Fitts's law
    ctrl = _control_point(rng, a, b, 0.18)
    overshoot = rng.random() < 0.3
    end = (b[0] + rng.gauss(0, 12), b[1] + rng.gauss(0, 6)) if overshoot else b
    pts, el = [], 0.0
    while el < dur:
        el += rng.choice([7, 7, 8, 8, 9])       # the browser coalesces pointermove at ~120 Hz
        tau = min(el / dur, 1)
        s = 10 * tau ** 3 - 15 * tau ** 4 + 6 * tau ** 5
        x, y = _bezier(a, ctrl, end, s)
        pts.append((t + el, x + rng.gauss(0, 0.3), y + rng.gauss(0, 0.3)))
    if overshoot:                                # small final correction
        t2 = t + el + rng.uniform(40, 120)
        for i in range(1, 6):
            s = i / 5
            pts.append((t2 + i * 8, end[0] + (b[0] - end[0]) * s, end[1] + (b[1] - end[1]) * s))
    return pts


def move_humanized(rng, t, a, b):
    """Bot with a Bézier curve but constant speed and evenly spaced samples (simple ghost-cursor style)."""
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    dur = max(150.0, d / rng.uniform(0.4, 1.0))
    ctrl = _control_point(rng, a, b, 0.12)
    n = max(3, int(dur / 16))
    return [(t + i * 16, *_bezier(a, ctrl, b, i / n)) for i in range(1, n + 1)]


def move_linear(rng, t, a, b, steps=None):
    """Puppeteer mouse.move(x, y, {steps}): straight line, every step in the same ms or almost."""
    steps = steps or rng.choice([1, 1, 5, 10, 20])
    return [(t + i * rng.choice([0, 0, 1]),
             a[0] + (b[0] - a[0]) * i / steps,
             a[1] + (b[1] - a[1]) * i / steps) for i in range(1, steps + 1)]


def move_teleport(rng, t, a, b):
    """Selenium: a single pointermove right at the destination."""
    return [(t, b[0], b[1])]


MOVES = {"human": move_human, "humanized": move_humanized, "linear": move_linear, "teleport": move_teleport}


def aim(rng, field, precision):
    """Point inside a field. precision: 'human' (off-centre), 'near' (close to the centre), 'center' (exact)."""
    x, y, w, h = TARGETS[field]
    if precision == "center":
        return x + w / 2, y + h / 2
    if precision == "near":
        return x + w / 2 + rng.uniform(-0.2, 0.2) * w, y + h / 2 + rng.uniform(-0.2, 0.2) * h
    rx = min(max(rng.gauss(0.45, 0.18), 0.03), 0.97)
    ry = min(max(rng.gauss(0.52, 0.18), 0.08), 0.92)
    return x + rx * w, y + ry * h


# ---------------------------------------------------------------------------
# Typing
# ---------------------------------------------------------------------------

def random_text(rng, lo, hi):
    return "".join(rng.choice(USER_CHARS) for _ in range(rng.randint(lo, hi)))


def type_human(b: Builder, t, field, text, speed, hold, typo_p=0.03):
    """Human: lognormal intervals, slower between distant keys, pauses and typos fixed with Backspace."""
    rng, prev = b.rng, None
    for ch in text:
        if rng.random() < typo_p:                # typo: wrong key + Backspace
            wrong = rng.choice(USER_CHARS)
            t = _press_human(b, t, field, wrong, prev, speed, hold)
            t += speed * rng.lognormvariate(0.4, 0.3)
            h = hold * rng.lognormvariate(0, 0.2)
            b.key(field, t, t + h, "BACK", None if field == "pass" else 0)
            b.form_ev("input", t + rng.uniform(1, 6), field, "deleteContentBackward")
            t += speed * rng.lognormvariate(0, 0.3)
        if rng.random() < 0.04:                  # pause to think
            t += rng.uniform(300, 1200)
        t = _press_human(b, t, field, ch, prev, speed, hold)
        prev = ch
    return t


def _press_human(b, t, field, ch, prev, speed, hold):
    rng = b.rng
    dist = None if field == "pass" else key_distance(prev, ch)
    h = hold * rng.lognormvariate(0, 0.22)
    b.key(field, t, t + h, "K" if field == "pass" else category(ch), dist)
    b.form_ev("input", t + rng.uniform(1, 8), field, "insertText")
    return t + speed * rng.lognormvariate(0, 0.35) * (1 + 0.07 * ((dist or 1) - 1))


def type_bot(b: Builder, t, field, text, dd, hold, untrusted_inputs=False):
    """Bot: dd() and hold() are functions that give each interval. No typos, pauses or distance."""
    prev = None
    for ch in text:
        dist = None if field == "pass" else key_distance(prev, ch)
        b.key(field, t, t + hold(), "K" if field == "pass" else category(ch), dist)
        b.form_ev("input", t + b.rng.uniform(0, 2), field, "insertText")
        prev = ch
        t += dd()
    return t


# ---------------------------------------------------------------------------
# Human profiles
# ---------------------------------------------------------------------------

def _human_click(b, t, field):
    """Moves the mouse to the field and clicks it. Returns (t_down, t_up)."""
    rng = b.rng
    x, y = aim(rng, field, "human")
    t = b.move_to(t, x, y, "human")
    down = t + rng.lognormvariate(math.log(200), 0.5)
    up = down + rng.lognormvariate(math.log(180), 0.35)
    b.click(down, up, x, y, None if field not in TARGETS else field)
    return down, up


def human_session(rng: random.Random, profile: str | None = None) -> tuple[str, dict]:
    profile = profile or rng.choices(["human_typist", "human_autofill", "human_paste"], [0.82, 0.12, 0.06])[0]
    b = Builder(rng)
    speed = min(max(rng.lognormvariate(math.log(125), 0.35), 60), 400)   # ms between keys for this person
    hold = rng.uniform(85, 160)

    # some people wiggle the mouse before going to the field
    t = rng.uniform(250, 1400)
    if rng.random() < 0.4:
        t = b.move_to(t, rng.uniform(100, 1100), rng.uniform(80, 550), "human") + rng.uniform(100, 600)

    down, up = _human_click(b, t, "user")
    t_first = down + rng.uniform(1, 4)
    b.form_ev("focus", t_first, "user")

    if profile == "human_autofill":
        # the password manager fills both fields, without keys
        t = up + rng.uniform(300, 1500)
        b.form_ev("autofill", t, "user", "insertReplacementText")
        b.form_ev("autofill", t + rng.uniform(1, 5), "pass", "insertReplacementText")
        t += rng.uniform(300, 1200)
        sdown, sup = _human_click(b, t, "submit")
        return profile, b.build(t_first, sup + rng.uniform(2, 8), "click")

    t = up + rng.uniform(150, 600)
    t = type_human(b, t, "user", random_text(rng, 5, 12), speed, hold)

    # switch to the password: TAB or mouse
    if rng.random() < 0.6:
        t += rng.uniform(80, 350)
        b.key("user", t, t + hold * rng.lognormvariate(0, 0.2), "TAB", None)
        b.form_ev("blur", t + 1, "user")
        b.form_ev("focus", t + 2, "pass")
        t += rng.uniform(150, 450)
    else:
        down, up = _human_click(b, t + rng.uniform(150, 500), "pass")
        b.form_ev("blur", down + 1, "user")
        b.form_ev("focus", down + 2, "pass")
        t = up + rng.uniform(150, 500)

    if profile == "human_paste":
        # Ctrl+V: the V is pressed while Ctrl is held, hg_features does not count it as typing
        b.key("pass", t, t + rng.uniform(250, 450), "MOD", None)
        v = t + rng.uniform(80, 200)
        b.key("pass", v, v + rng.uniform(70, 120), "K", None)
        b.form_ev("paste", v + 1, "pass")
        b.form_ev("input", v + 3, "pass", "insertFromPaste")
        t = v + rng.uniform(300, 900)
    else:
        t = type_human(b, t, "pass", random_text(rng, 6, 14), speed * rng.uniform(1.0, 1.25), hold)

    # submit: Enter or click on the button
    if rng.random() < 0.5:
        t += rng.uniform(100, 500)
        b.key("pass", t, None, "ENTER", None)    # the SDK sends it with the key still held
        return profile, b.build(t_first, t + rng.uniform(3, 10), "enter")
    sdown, sup = _human_click(b, t + rng.uniform(100, 400), "submit")
    return profile, b.build(t_first, sup + rng.uniform(2, 8), "click")


# ---------------------------------------------------------------------------
# Bot profiles
# ---------------------------------------------------------------------------

def bot_selenium(rng):
    """send_keys: trusted keys but almost instantaneous, exact click in the centre with no previous move."""
    b = Builder(rng)
    t = rng.choice([500, 1000, 2000]) + rng.uniform(0, 30)        # the script's fixed sleep()
    for field in ("user", "pass"):
        x, y = aim(rng, field, "center")
        t = b.move_to(t, x, y, "teleport")
        b.click(t, t + rng.uniform(0, 3), x, y, field)
        if field == "user":
            t_first = t + 1
        else:
            b.form_ev("blur", t + 1, "user")
        b.form_ev("focus", t + 1, field)
        t = type_bot(b, t + rng.uniform(2, 15), field, random_text(rng, 5, 12),
                     dd=lambda: rng.uniform(0, 6), hold=lambda: rng.uniform(0, 2))
    x, y = aim(rng, "submit", "center")
    t = b.move_to(t + rng.uniform(5, 50), x, y, "teleport")
    b.click(t, t + rng.uniform(0, 3), x, y, "submit")
    return "bot_selenium", b.build(t_first, t + 4, "click")


def bot_js(rng):
    """Fills the DOM from JavaScript: inputs without keys, no mouse or clicks, events with isTrusted = false."""
    b = Builder(rng)
    t = rng.uniform(50, 600)
    t_first = t
    for field in ("user", "pass"):
        b.form_ev("focus", t, field)
        b.form_ev("input", t + rng.uniform(0, 2), field, "insertText")
        b.form_ev("blur", t + rng.uniform(1, 3), field)
        b.untrusted += 3
        t += rng.uniform(1, 20)
    b.untrusted += 1
    return "bot_js", b.build(t_first, t + rng.uniform(1, 10), "click")


def bot_puppeteer(rng):
    """page.type(..., {delay}): constant interval, key released immediately; page.click in the centre."""
    b = Builder(rng)
    delay = rng.choice([0, 30, 50, 80, 100, 150])
    t = rng.uniform(200, 1500)
    for field in ("user", "pass"):
        x, y = aim(rng, field, rng.choice(["center", "center", "near"]))
        t = b.move_to(t, x, y, "linear")
        b.click(t + 1, t + 1 + rng.choice([0, 1]), x, y, field)
        if field == "user":
            t_first = t + 2
        else:
            b.form_ev("blur", t + 2, "user")
        b.form_ev("focus", t + 2, field)
        t = type_bot(b, t + rng.uniform(1, 10), field, random_text(rng, 5, 12),
                     dd=lambda: delay + rng.uniform(0, 4), hold=lambda: rng.uniform(0, 3))
    if rng.random() < 0.5:
        b.key("pass", t, None, "ENTER", None)
        return "bot_puppeteer", b.build(t_first, t + 2, "enter")
    x, y = aim(rng, "submit", "center")
    t = b.move_to(t + rng.uniform(1, 20), x, y, "linear")
    b.click(t + 1, t + 2, x, y, "submit")
    return "bot_puppeteer", b.build(t_first, t + 4, "click")


def bot_humanized(rng):
    """Bot trying to look human: uniform independent delays, Bézier curves at constant speed."""
    b = Builder(rng)
    lo, hi = sorted((rng.uniform(60, 160), rng.uniform(160, 320)))
    hlo, hhi = sorted((rng.uniform(60, 110), rng.uniform(110, 180)))
    t = rng.uniform(500, 3000)
    for field in ("user", "pass"):
        x, y = aim(rng, field, "near")
        t = b.move_to(t, x, y, "humanized")
        down = t + rng.uniform(80, 400)
        up = down + rng.uniform(90, 300)
        b.click(down, up, x, y, field)
        if field == "user":
            t_first = down + 1
        else:
            b.form_ev("blur", down + 1, "user")
        b.form_ev("focus", down + 1, field)
        t = type_bot(b, up + rng.uniform(100, 400), field, random_text(rng, 5, 12),
                     dd=lambda: rng.uniform(lo, hi), hold=lambda: rng.uniform(hlo, hhi))
        t += rng.uniform(100, 500)
    x, y = aim(rng, "submit", "near")
    t = b.move_to(t, x, y, "humanized")
    down = t + rng.uniform(80, 400)
    up = down + rng.uniform(90, 300)
    b.click(down, up, x, y, "submit")
    return "bot_humanized", b.build(t_first, up + rng.uniform(1, 6), "click")


BOT_PROFILES = {"bot_selenium": (bot_selenium, 0.25), "bot_js": (bot_js, 0.10),
                "bot_puppeteer": (bot_puppeteer, 0.30), "bot_humanized": (bot_humanized, 0.35)}


def bot_session(rng: random.Random, profile: str | None = None) -> tuple[str, dict]:
    if profile is None:
        names = list(BOT_PROFILES)
        profile = rng.choices(names, [BOT_PROFILES[n][1] for n in names])[0]
    return BOT_PROFILES[profile][0](rng)
