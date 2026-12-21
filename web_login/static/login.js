// Handles the login flow: sends the BotShield telemetry, asks for a CAPTCHA (Turnstile) if needed
// and forwards the credentials and tokens to the backend (app.py) to validate access.
// prevents double submit (double click/Enter): while a login is in progress, the others are ignored


// Control flag to avoid duplicate submissions (double click or Enter) while a login is in progress.
let sending = false;

// Maximum time to complete the CAPTCHA (below the bs_token's 2-minute expiry).
const CAPTCHA_TIMEOUT_MS = 90000;

let turnstilePromise = null;

// Lazily loads the Cloudflare Turnstile script once (only when the decision requires verification).
function loadTurnstile() {
    if (!turnstilePromise) {
        turnstilePromise = new Promise((resolve, reject) => {
            const s = document.createElement("script");
            s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
            s.async = true;
            s.onload = () => resolve(window.turnstile);
            s.onerror = () => {
                turnstilePromise = null; // allows retrying the load if the network fails
                reject(new Error("could not load the CAPTCHA"));
            };
            document.head.appendChild(s);
        });
    }
    return turnstilePromise;
}

// Gets the server config, renders the Turnstile widget and waits for the result, an error or the timeout.
async function requestCaptcha() {
    const { sitekey } = await (await fetch("/web/captcha/config")).json();
    const turnstile = await loadTurnstile();
    const cont = document.getElementById("captcha");
    cont.hidden = false;

    return new Promise(resolve => {
        let done = false;
        let widgetId = null;

        // Closes the flow only once: clears the timer, removes the widget and hides the container
        const finish = (token) => {
            if (done) return;
            done = true;
            clearTimeout(timer);
            if (widgetId !== null) turnstile.remove(widgetId);
            cont.hidden = true;
            resolve(token);
        };

        const timer = setTimeout(() => finish(null), CAPTCHA_TIMEOUT_MS);
        widgetId = turnstile.render(cont, {
            sitekey,
            callback: (token) => finish(token),
            "error-callback": () => finish(null),
            "expired-callback": () => finish(null)
        });
    });
}

// Handles the form submission: collects the telemetry, asks for a CAPTCHA if needed and validates the credentials on the server.
document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (sending) return;
    sending = true;
    const btn = e.target.querySelector('button[type="submit"]');
    if (btn) btn.disabled = true;

    const resDiv = document.getElementById("result");
    try {
        resDiv.textContent = "Checking...";
        resDiv.className = "";

        // 1. Sends the telemetry to the API to get the bs_token (fail-open: if it fails, the login goes on)
        let decision = null, bs_token = null, payload = null;
        try {
            if (window.BotShield) ({ decision, bs_token, payload } = await window.BotShield.send(e));
        } catch (err) {
            decision = null;
            bs_token = null;
        }
        if (payload && window.BotShieldDev) window.BotShieldDev(payload); // local-only debug hook
        console.log("BotShield: token received =", bs_token ? "OK" : "null", "decision =", decision);

        // 2. If the decision is 'verify' or 'abstain', the CAPTCHA must be completed before sending the login
        let captcha_token = null;
        if (decision === "verify" || decision === "abstain") {
            resDiv.textContent = "Verify that you are not a robot";
            captcha_token = await requestCaptcha();
            if (!captcha_token) {
                resDiv.textContent = "Verification not completed. Please try again";
                resDiv.className = "bad";
                return;
            }
            resDiv.textContent = "Checking...";
        }

        // 3. Sends the credentials and tokens to the backend for the final verification
        const res = await fetch("/web/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username: document.getElementById("username").value,
                password: document.getElementById("password").value,
                bs_token: bs_token,
                captcha_token: captcha_token
            })
        });

        const data = await res.json();
        resDiv.textContent = data.message;
        resDiv.className = data.ok ? "ok" : "bad";
        if (data.ok) {
            window.location.href = "/web/static/welcome.html";
        }
    } catch (err) {
        resDiv.textContent = "Could not connect to the server";
        resDiv.className = "bad";
    } finally {
        // Always re-enables the form at the end, on success or on error
        sending = false;
        if (btn) btn.disabled = false;
    }
});