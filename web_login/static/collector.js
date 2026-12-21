console.log("BotShield SDK loaded successfully!");

// Generates a unique session id (UUID v4). Uses randomUUID on HTTPS and getRandomValues on HTTP.
function newSid() {
    if (crypto.randomUUID) return crypto.randomUUID();
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 0x0f) | 0x40; // version 4
    b[8] = (b[8] & 0x3f) | 0x80; // RFC 4122 variant
    const h = Array.from(b, x => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

const telemetryData = {
    v: 1,
    sid: newSid(),
    attempt: 1, // login attempt counter within the same page
    init_token: null, // single-use token obtained from GET /api/v1/init
    meta: {
        sdk: "1.3.2",
        t_attempt_start: 0,
        t_first_input: null,
        t_submit: null,
        untrusted: 0,
        truncated: false,
        key_repeats: 0,
        virtual_keys: 0,
        device: {
            pointer_primary: getPointerPrimary(),
            hover: window.matchMedia('(hover: hover)').matches,
            max_touch_points: navigator.maxTouchPoints,
            pointer_types_seen: [],
            is_mobile: detectMobile(),
            platform: navigator.platform,
            ua: navigator.userAgent
        },
        screen: {
            screen: [window.screen.width, window.screen.height],
            viewport: [window.innerWidth, window.innerHeight],
            dpr: window.devicePixelRatio
        },
        env: {
            lang: navigator.language,
            tz: Intl.DateTimeFormat().resolvedOptions().timeZone
        },
        targets: {},
        self_report: { input_device: "none" }
    },
    keys: { user: [], pass: [], other: [] },
    mouse: { t0: null, x0: 0, y0: 0, dt: [], dx: [], dy: [] },
    clicks: [],
    form: [],
    env: []
};

// Behind Traefik it shares the domain (/api); locally the website (8080) and the API (8000) use different ports
const API_BASE = window.BOTSHIELD_API_BASE
    || (location.hostname === "localhost" && location.port === "8080" ? "http://localhost:8000" : "/api");

// Requests a single-use init_token from the API without using the cache. Returns null on failure.
async function newToken() {
    try {
        const res = await fetch(`${API_BASE}/v1/init`, { cache: "no-store" });
        return res.ok ? (await res.json()).init_token : null;
    } catch (err) {
        console.warn("BotShield: could not get the init_token", err);
        return null;
    }
}

newToken().then(t => { telemetryData.init_token = t; });

let startTime = performance.now();
let lastMouseTime = startTime;
let lastX = 0;
let lastY = 0;
const pointerTypesSet = new Set();

const activeKeys = new Map();
let lastKeyCoordinates = null;
const activeClicks = new Map();
let lastKeydown = { code: null, key: null, t: null };
let lastPhysicalKeyT = -1e9;
const VK_WINDOW_MS = 50; // time window to tell virtual keyboards apart from physical keys

// When the DOM loads, stores the position and size [x, y, w, h] of the fields and the submit button.
window.addEventListener('DOMContentLoaded', () => {
    const userField = document.getElementById('username');
    const passwField = document.getElementById('password');
    const submitBtn = document.querySelector('button[type="submit"]');

    if (userField && passwField && submitBtn) {
        const userRect = userField.getBoundingClientRect();
        const passwRect = passwField.getBoundingClientRect();
        const submitRect = submitBtn.getBoundingClientRect();

        telemetryData.meta.targets.user = [Math.round(userRect.x), Math.round(userRect.y), Math.round(userRect.width), Math.round(userRect.height)];
        telemetryData.meta.targets.pass = [Math.round(passwRect.x), Math.round(passwRect.y), Math.round(passwRect.width), Math.round(passwRect.height)];
        telemetryData.meta.targets.submit = [Math.round(submitRect.x), Math.round(submitRect.y), Math.round(submitRect.width), Math.round(submitRect.height)];
    }
});

// Determines the primary pointer type (fine for a mouse, coarse for touch, or none).
function getPointerPrimary() {
    if (window.matchMedia('(pointer: fine)').matches) return "fine";
    if (window.matchMedia('(pointer: coarse)').matches) return "coarse";
    return "none";
}

// Detects a phone through userAgentData or, as a fallback, a touch screen with a coarse pointer.
function detectMobile() {
    return navigator.userAgentData?.mobile ?? (navigator.maxTouchPoints > 0 && window.matchMedia('(pointer: coarse)').matches);
}

// Identifies which form field the click belongs to (user, pass, submit or null).
function getClickField(target) {
    if (!target) return null;
    if (target.id === 'username') return 'user';
    if (target.id === 'password') return 'pass';
    if (target.tagName === 'BUTTON' || target.type === 'submit' || target.closest('button[type="submit"]')) return 'submit';
    return null;
}

// Closes the click record by matching it on pointerId and appends it to telemetryData.clicks.
window.addEventListener('pointerup', (event) => {
    if (activeClicks.has(event.pointerId)) {
        const clickData = activeClicks.get(event.pointerId);
        const upTime = Math.round(performance.now() - startTime);

        telemetryData.clicks.push([
            clickData.down,
            upTime,
            clickData.x,
            clickData.y,
            clickData.button,
            clickData.pointerType,
            clickData.field
        ]);
        activeClicks.delete(event.pointerId);
    }
});

// Starts tracking a click (down), records the pointer type and counts untrusted events.
window.addEventListener('pointerdown', (event) => {
    if (event.pointerType) pointerTypesSet.add(event.pointerType);
    if (!event.isTrusted) telemetryData.meta.untrusted++;

    activeClicks.set(event.pointerId, {
        down: Math.round(performance.now() - startTime),
        x: Math.round(event.clientX),
        y: Math.round(event.clientY),
        button: event.button,
        pointerType: event.pointerType || "mouse",
        field: getClickField(event.target)
    });
});

// Records the pointer path as deltas (dt, dx, dy) and caps memory at 2,000 samples.
window.addEventListener('pointermove', (event) => {
    if (event.pointerType) pointerTypesSet.add(event.pointerType);

    // Captures coalesced samples so no intermediate positions are lost in fast moves
    const coalesced = event.getCoalescedEvents ? event.getCoalescedEvents() : [];
    const events = coalesced.length ? coalesced : [event];

    events.forEach(ev => {
        if (!ev.isTrusted) telemetryData.meta.untrusted++;

        const now = ev.timeStamp;
        const currentX = Math.round(ev.clientX);
        const currentY = Math.round(ev.clientY);

        if (telemetryData.mouse.t0 === null) {
            telemetryData.mouse.t0 = Math.round(now - startTime);
            telemetryData.mouse.x0 = currentX;
            telemetryData.mouse.y0 = currentY;
            lastX = currentX;
            lastY = currentY;
            lastMouseTime = now;
            return;
        }

        const dx = currentX - lastX;
        const dy = currentY - lastY;
        const distance = Math.hypot(dx, dy);
        const dt = now - lastMouseTime;

        if (distance >= 5 || dt >= 50) {
            // When dropping the oldest sample, advance t0/x0/y0 so the path can still be rebuilt
            if (telemetryData.mouse.dt.length >= 2000) {
                telemetryData.mouse.t0 += telemetryData.mouse.dt.shift();
                telemetryData.mouse.x0 += telemetryData.mouse.dx.shift();
                telemetryData.mouse.y0 += telemetryData.mouse.dy.shift();
                telemetryData.meta.truncated = true;
            }

            telemetryData.mouse.dt.push(Math.round(dt));
            telemetryData.mouse.dx.push(dx);
            telemetryData.mouse.dy.push(dy);

            lastMouseTime = now;
            lastX = currentX;
            lastY = currentY;
        }
    });
});

// Closes the key press, stores it in its field (ring buffer of 200) and removes it from activeKeys.
window.addEventListener('keyup', (event) => {
    const code = event.code;

    if (activeKeys.has(code)) {
        const keyData = activeKeys.get(code);
        const upTime = Math.round(performance.now() - startTime);
        const keyEntry = [keyData.down, upTime, keyData.category, keyData.distance];

        let targetList;
        if (keyData.field === 'user') targetList = telemetryData.keys.user;
        else if (keyData.field === 'pass') targetList = telemetryData.keys.pass;
        else targetList = telemetryData.keys.other;

        if (targetList.length >= 200) targetList.shift();
        targetList.push(keyEntry);
        activeKeys.delete(code);
    }
});

// Records the start of a physical key press and auto-repeats, and prepares the distance computation.
window.addEventListener('keydown', (event) => {
    if (!event.isTrusted) telemetryData.meta.untrusted++;
    if (event.repeat) telemetryData.meta.key_repeats++;

    const t = Math.round(performance.now() - startTime);
    lastKeydown = { code: event.code, key: event.key, t };

    // Virtual keys without a reliable code are captured later in the 'input' event
    if (!event.code || event.key === 'Unidentified') return;

    lastPhysicalKeyT = t;
    if (activeKeys.has(event.code)) return;

    const field = getTargetField(event.target);
    activeKeys.set(event.code, {
        down: t,
        field,
        category: getCategory(event, field),
        distance: field === 'pass' ? null : calculateDistance(event.code)
    });
});

// Clears the active keys when the window loses focus so they do not get stuck without a keyup.
window.addEventListener('blur', () => {
    activeKeys.clear();
});

const formInputs = document.querySelectorAll('input');
const VK_TYPES = new Set(["insertText", "insertCompositionText", "deleteContentBackward"]);

formInputs.forEach(input => {
    // Records when the user enters a field and stores the first input time if not set yet.
    input.addEventListener('focus', (e) => {
        if (!e.isTrusted) telemetryData.meta.untrusted++;
        const t = Math.round(performance.now() - startTime);
        if (telemetryData.meta.t_first_input === null) telemetryData.meta.t_first_input = t;
        telemetryData.form.push(["focus", t, e.target.id]);
    });

    // Records typing and autofill, and captures presses coming from virtual keyboards.
    input.addEventListener('input', (e) => {
        if (!e.isTrusted) telemetryData.meta.untrusted++;

        const t = Math.round(performance.now() - startTime);
        const fieldId = e.target.id;
        const inputType = e.inputType;

        if (inputType === "insertReplacementText") {
            telemetryData.form.push(["autofill", t, fieldId, inputType]);
        } else {
            telemetryData.form.push(["input", t, fieldId, inputType]);
        }

        // If there was no recent physical key, it is recorded as a virtual keyboard press (up = null)
        if (VK_TYPES.has(e.inputType) && t - lastPhysicalKeyT > VK_WINDOW_MS) {
            const field = getTargetField(e.target);
            let cat;
            if (e.inputType === "deleteContentBackward") cat = "BACK";
            else if (field === "pass") cat = "K";
            else if (e.data && e.data.length > 1) cat = "S";
            else if (/^\d$/.test(e.data || "")) cat = "D";
            else if (e.data === " ") cat = "SP";
            else cat = "L";

            const list = telemetryData.keys[field];
            if (list.length >= 200) list.shift();
            list.push([t, null, cat, null]);
            telemetryData.meta.virtual_keys++;
        }
    });

    // Records text pasted (copy-paste) into the field.
    input.addEventListener('paste', (e) => {
        if (!e.isTrusted) telemetryData.meta.untrusted++;
        telemetryData.form.push(["paste", Math.round(performance.now() - startTime), e.target.id]);
    });

    // Records when the user leaves the text field.
    input.addEventListener('blur', (e) => {
        if (!e.isTrusted) telemetryData.meta.untrusted++;
        telemetryData.form.push(["blur", Math.round(performance.now() - startTime), e.target.id]);
    });
});

// Closes the current attempt, records how it was submitted (Enter or click), flushes pending keys and returns a copy.
function closeAttempt(event) {
    if (event && !event.isTrusted) telemetryData.meta.untrusted++;

    const detectedTypes = Array.from(pointerTypesSet);
    telemetryData.meta.device.pointer_types_seen = detectedTypes;
    telemetryData.meta.self_report.input_device = detectedTypes[0] ?? "none";

    const tSubmit = Math.round(performance.now() - startTime);
    telemetryData.meta.t_submit = tSubmit;

    const viaEnter = lastKeydown.t !== null && tSubmit - lastKeydown.t < 100 &&
        (lastKeydown.key === 'Enter' || (lastKeydown.code || '').endsWith('Enter'));
    telemetryData.form.push(["submit", tSubmit, viaEnter ? "enter" : "click"]);

    activeKeys.forEach(k => {
        telemetryData.keys[k.field].push([k.down, null, k.category, k.distance]);
    });
    activeKeys.clear();

    ['user', 'pass', 'other'].forEach(field => {
        telemetryData.keys[field].sort((a, b) => a[0] - b[0]);
    });

    return structuredClone(telemetryData);
}

// Resets the metrics for the next attempt, keeping the sid. If a field has focus, it records it again.
function resetAttempt() {
    const tStart = Math.round(performance.now() - startTime);
    telemetryData.attempt++;
    telemetryData.init_token = null;
    telemetryData.keys = { user: [], pass: [], other: [] };
    telemetryData.mouse = { t0: null, x0: 0, y0: 0, dt: [], dx: [], dy: [] };
    telemetryData.clicks = [];
    telemetryData.form = [];
    telemetryData.env = [];
    telemetryData.meta.t_attempt_start = tStart;
    telemetryData.meta.t_first_input = null;
    telemetryData.meta.t_submit = null;
    telemetryData.meta.untrusted = 0;
    telemetryData.meta.truncated = false;
    telemetryData.meta.key_repeats = 0;
    telemetryData.meta.virtual_keys = 0;
    lastKeyCoordinates = null;
    activeClicks.clear();
    pointerTypesSet.clear();

    const active = document.activeElement;
    if (active && (active.id === 'username' || active.id === 'password')) {
        telemetryData.meta.t_first_input = tStart;
        telemetryData.form.push(["focus", tStart, active.id]);
    }
}

// Sends the telemetry payload serialized as JSON to the API.
function postTelemetry(payload) {
    return fetch(`${API_BASE}/v1/telemetry`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    });
}

window.BotShield = {
    // Closes the attempt, sends the data (retrying once if the token expired) and fails open if the API fails.
    async send(event) {
        const payload = closeAttempt(event);
        resetAttempt();
        let decision = null;
        let bs_token = null;
        try {
            if (!payload.init_token) payload.init_token = await newToken();
            let res = await postTelemetry(payload);
            if (res.status === 401) {
                payload.init_token = await newToken();
                res = await postTelemetry(payload);
            }
            if (res.ok) {
                const data = await res.json();
                decision = data.decision;
                bs_token = data.bs_token || null;
            } else {
                console.warn("BotShield: the API rejected the telemetry", res.status, await res.text());
            }
        } catch (err) {
            console.warn("BotShield: could not send the telemetry", err);
        }
        newToken().then(t => { telemetryData.init_token = t; });
        return { decision, bs_token, payload };
    }
};

const keyCoordinates = {
    'Backquote': [0, 0], 'Digit1': [0, 1], 'Digit2': [0, 2], 'Digit3': [0, 3], 'Digit4': [0, 4],
    'Digit5': [0, 5], 'Digit6': [0, 6], 'Digit7': [0, 7], 'Digit8': [0, 8], 'Digit9': [0, 9], 'Digit0': [0, 10],
    'KeyQ': [1, 1.5], 'KeyW': [1, 2.5], 'KeyE': [1, 3.5], 'KeyR': [1, 4.5], 'KeyT': [1, 5.5],
    'KeyY': [1, 6.5], 'KeyU': [1, 7.5], 'KeyI': [1, 8.5], 'KeyO': [1, 9.5], 'KeyP': [1, 10.5],
    'KeyA': [2, 1.7], 'KeyS': [2, 2.7], 'KeyD': [2, 3.7], 'KeyF': [2, 4.7], 'KeyG': [2, 5.7],
    'KeyH': [2, 6.7], 'KeyJ': [2, 7.7], 'KeyK': [2, 8.7], 'KeyL': [2, 9.7],
    'KeyZ': [3, 2.2], 'KeyX': [3, 3.2], 'KeyC': [3, 4.2], 'KeyV': [3, 5.2], 'KeyB': [3, 6.2],
    'KeyN': [3, 7.2], 'KeyM': [3, 8.2],
    'Space': [4, 5.0]
};

// Computes the discretized distance (0 same key, 1 adjacent, 2 medium, 3 far) between two consecutive keys.
function calculateDistance(code) {
    const currentCoord = keyCoordinates[code];
    if (!currentCoord || !lastKeyCoordinates) {
        lastKeyCoordinates = currentCoord || null;
        return null;
    }

    const [r1, c1] = lastKeyCoordinates;
    const [r2, c2] = currentCoord;
    lastKeyCoordinates = currentCoord;

    const rowDiff = Math.abs(r1 - r2);
    const colDiff = Math.abs(c1 - c2);
    const maxDiff = Math.max(rowDiff, colDiff);

    if (rowDiff === 0 && colDiff === 0) return 0;
    if (maxDiff <= 1.5) return 1;
    if (maxDiff <= 3.0) return 2;
    return 3;
}

// Classifies the key into a functional category and masks password characters (returns 'K') for privacy.
function getCategory(event, field) {
    if (field === 'pass' && event.key.length === 1) return 'K';

    const key = event.key;
    const code = event.code;

    if (code.startsWith('Key')) return 'L';
    if (code.startsWith('Digit')) return 'D';
    if (code === 'Space') return 'SP';
    if (code === 'Backspace') return 'BACK';
    if (code === 'Delete') return 'DEL';
    if (code === 'Tab') return 'TAB';
    if (code === 'Enter') return 'ENTER';
    if (code.includes('Shift')) return 'SHIFT';
    if (code.includes('Control') || code.includes('Alt') || code.includes('Meta')) return 'MOD';
    if (code.startsWith('Arrow')) return 'ARROW';

    if (key.length === 1) return 'S';
    return 'OTHER';
}

// Determines which form field the keyboard event belongs to (user, pass or other).
function getTargetField(target) {
    if (!target) return 'other';
    if (target.id === 'username') return 'user';
    if (target.id === 'password') return 'pass';
    return 'other';
}

// Records tab visibility changes (hidden or visible) with their timestamp.
document.addEventListener('visibilitychange', () => {
    const t = Math.round(performance.now() - startTime);
    telemetryData.env.push([document.hidden ? "hidden" : "visible", t]);
});

// Records window resizes and recomputes the current position of the form elements.
window.addEventListener('resize', () => {
    const t = Math.round(performance.now() - startTime);
    const currentTargets = {};
    const userField = document.getElementById('username');
    const passwField = document.getElementById('password');
    const submitBtn = document.querySelector('button[type="submit"]');

    if (userField && passwField && submitBtn) {
        const userRect = userField.getBoundingClientRect();
        const passwRect = passwField.getBoundingClientRect();
        const submitRect = submitBtn.getBoundingClientRect();

        currentTargets.user = [Math.round(userRect.x), Math.round(userRect.y), Math.round(userRect.width), Math.round(userRect.height)];
        currentTargets.pass = [Math.round(passwRect.x), Math.round(passwRect.y), Math.round(passwRect.width), Math.round(passwRect.height)];
        currentTargets.submit = [Math.round(submitRect.x), Math.round(submitRect.y), Math.round(submitRect.width), Math.round(submitRect.height)];
    }

    telemetryData.env.push(["resize", t, window.innerWidth, window.innerHeight, currentTargets]);
});