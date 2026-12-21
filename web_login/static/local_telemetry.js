/* Local tests: login.js calls this function with the same copy of the JSON sent to the API,
// and the backend stores it in data/ and computes the features (data/features.csv).
// In production /web/telemetry answers 503 (there is no hg_features in the image) and nothing happens.
*/
window.BotShieldDev = (payload) => {
    fetch("/web/telemetry", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        keepalive: true
    }).catch(err => console.warn("Could not store the local copy:", err));
};
