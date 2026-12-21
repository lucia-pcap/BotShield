# Adapter from the SDK JSON (v1) to stable internal structures.
# If the JSON format changes (v2), only a new adapter is needed: the features stay the same.

from dataclasses import dataclass, field


@dataclass
class Key:
    down: float
    up: float | None    # None: key still held when submitting (e.g. Enter, SDK 1.1)
    field: str          # user | pass | other
    cat: str | None     # L, D, SP, K...
    dist: float | None  # 0..3 or None


@dataclass
class MouseSample:
    t: float  # ms since startTime
    x: float  # absolute position in the window
    y: float


@dataclass
class Click:
    down: float
    up: float
    x: float
    y: float
    button: int | None
    pointer: str | None
    field: str | None   # user | pass | submit | None


@dataclass
class FormEvent:
    kind: str           # focus | input | autofill | paste | blur | submit
    t: float
    field: str | None
    input_type: str | None = None


@dataclass
class Session:
    sid: str
    version: int
    sdk: str | None
    keys: list[Key]
    mouse: list[MouseSample]
    clicks: list[Click]
    form: list[FormEvent]
    t_first_input: float | None
    t_submit: float | None
    t_attempt_start: float = 0.0  # start of the attempt (SDK < 1.2 does not send it: 0)
    targets: dict = field(default_factory=dict)
    untrusted: int = 0
    truncated: bool = False
    mouse_dt: list[float] = field(default_factory=list)
    pointer_primary: str | None = None


def _keys(raw: dict) -> list[Key]:
    keys = []
    # the current SDK uses user/pass/other; the original spec used u/p
    for name, fld in (("user", "user"), ("u", "user"), ("pass", "pass"), ("p", "pass"), ("other", "other")):
        for entry in raw.get(name, []) or []:
            keys.append(Key(
                down=float(entry[0]),
                up=float(entry[1]) if entry[1] is not None else None,
                field=fld,
                cat=entry[2] if len(entry) > 2 else None,
                dist=entry[3] if len(entry) > 3 else None,
            ))
    # the SDK stores them in keyup order: sort them by keydown
    keys.sort(key=lambda k: k.down)
    return keys


def _mouse(raw: dict) -> list[MouseSample]:
    # dt/dx/dy are deltas from the previous sample.
    # New SDK: t0/x0/y0 are the first real move (t0 in ms since startTime).
    # Old SDK: x0 = y0 = 0 always, the first dx/dy is already the absolute position and
    # the first dt the time since page load, so it starts at t = 0.
    dts, dxs, dys = raw.get("dt", []), raw.get("dx", []), raw.get("dy", [])
    x, y = float(raw.get("x0") or 0), float(raw.get("y0") or 0)
    new_format = raw.get("t0") is not None and (x or y)
    t = float(raw["t0"]) if new_format else 0.0
    samples = [MouseSample(t=t, x=x, y=y)] if new_format else []
    for dt, dx, dy in zip(dts, dxs, dys):
        t += dt
        x += dx
        y += dy
        samples.append(MouseSample(t=t, x=x, y=y))
    return samples


def _clicks(raw: list) -> list[Click]:
    clicks = []
    for c in raw or []:
        # SDK format: [down, up, x, y, button, pointer type, field]
        if len(c) < 4 or not isinstance(c[0], (int, float)):
            continue
        clicks.append(Click(
            down=float(c[0]), up=float(c[1]), x=float(c[2]), y=float(c[3]),
            button=c[4] if len(c) > 4 else None,
            pointer=c[5] if len(c) > 5 else None,
            field=c[6] if len(c) > 6 else None,
        ))
    clicks.sort(key=lambda c: c.down)
    return clicks


def _form(raw: list) -> list[FormEvent]:
    events = []
    for e in raw or []:
        events.append(FormEvent(
            kind=e[0],
            t=float(e[1]),
            field=e[2] if len(e) > 2 else None,
            input_type=e[3] if len(e) > 3 else None,
        ))
    events.sort(key=lambda e: e.t)
    return events


def _targets(meta: dict, env: list) -> dict:
    # meta.targets is measured when the page loads; if the window is resized,
    # the new SDK stores ["resize", t, width, height, targets] in env: keep the last one
    targets = meta.get("targets", {}) or {}
    for e in env or []:
        if isinstance(e, list) and e and e[0] == "resize" and len(e) > 4 and e[4]:
            targets = e[4]
    return targets


def parse_v1(data: dict) -> Session:
    meta = data.get("meta", {}) or {}
    mouse = data.get("mouse", {}) or {}
    return Session(
        sid=str(data.get("sid", "")),
        version=int(data.get("v", 1)),
        sdk=meta.get("sdk"),
        keys=_keys(data.get("keys", {}) or {}),
        mouse=_mouse(mouse),
        clicks=_clicks(data.get("clicks", [])),
        form=_form(data.get("form", [])),
        t_first_input=meta.get("t_first_input"),
        t_submit=meta.get("t_submit"),
        t_attempt_start=float(meta.get("t_attempt_start") or 0),
        targets=_targets(meta, data.get("env", [])),
        untrusted=int(meta.get("untrusted", 0) or 0),
        truncated=bool(meta.get("truncated", False)),
        mouse_dt=list(mouse.get("dt", [])),
        pointer_primary=(meta.get("device", {}) or {}).get("pointer_primary"),
    )
