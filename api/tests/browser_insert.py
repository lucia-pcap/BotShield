"""Test with a real browser and the PostgreSQL of the local Compose stack.

Needs playwright and Chrome installed, or `playwright install chromium`.
Start api/compose.test.yaml first with the project name
botshield-insert-test. This test leaves a sample row in the local database.
"""

import json
from pathlib import Path
import shutil
import subprocess

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[2]
COMPOSE = [
    "docker", "compose", "-p", "botshield-insert-test",
    "-f", str(ROOT / "api/compose.test.yaml"),
]


def query(statement, sid=""):
    result = subprocess.run(
        COMPOSE + ["exec", "-T", "db", "psql", "-X", "-qAt", "-U", "bs",
                   "-d", "botshield", "-v", "ON_ERROR_STOP=1", "-v", f"sid={sid}"],
        input=statement, text=True, capture_output=True, check=True,
    )
    return result.stdout.strip()


def main():
    before_training = int(query("SELECT count(*) FROM ai_training_telemetry_events;"))
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("google-chrome"), headless=True)
        page = browser.new_page()
        captured = {}

        def capture_telemetry(route):
            # reads the response before the login navigates to welcome.html
            # the SDK's real request is forwarded without changing its data
            response = route.fetch()
            captured["payload"] = route.request.post_data_json
            captured["response"] = response.json()
            route.fulfill(response=response)

        page.route("http://localhost:8000/v1/telemetry", capture_telemetry)
        page.goto("http://localhost:8080/web/")
        page.locator("#username").press_sequentially("demo", delay=80)
        page.locator("#password").press_sequentially("1234", delay=80)
        with page.expect_response("http://localhost:8000/v1/telemetry") as received:
            with page.expect_response("http://localhost:8080/web/login") as login:
                page.locator('button[type="submit"]').click()
        response = received.value
        assert response.status == 200, response.text()
        assert login.value.status == 200
        page.wait_for_url("**/welcome.html")
        original = captured["payload"]
        result = captured["response"]
        row = json.loads(query(
            "SELECT jsonb_build_object('id',id,'telemetry',telemetry,"
            "'trust_score',trust_score,'decision',decision,'explanation',explanation) "
            "FROM ai_decision_events WHERE telemetry->>'sid' = :'sid' ORDER BY id DESC LIMIT 1;",
            original["sid"],
        ))
        assert row["telemetry"] == original
        assert row["trust_score"] == 0.9
        assert row["decision"] == result["decision"] == "allow"
        assert "Bot probability:" in row["explanation"]
        assert int(query("SELECT count(*) FROM ai_decision_events WHERE telemetry->>'sid' = :'sid';", original["sid"])) == 1
        # the telemetry is also stored in the training table: one row for this sid, with the JSON intact
        training = json.loads(query(
            "SELECT telemetry FROM ai_training_telemetry_events "
            "WHERE telemetry->>'sid' = :'sid' ORDER BY id DESC LIMIT 1;",
            original["sid"],
        ))
        assert training == original
        assert int(query("SELECT count(*) FROM ai_training_telemetry_events;")) == before_training + 1
        print(json.dumps({
            "result": "PASS", "row_id": row["id"], "sid": original["sid"],
            "trust_score": row["trust_score"], "decision": row["decision"],
            "original_json_preserved": True, "training_row_stored": True,
            "explanation": row["explanation"],
        }, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == "__main__":
    main()
