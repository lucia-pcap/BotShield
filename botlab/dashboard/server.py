"""
FastAPI backend for the Botlab command center.

The dashboard is a thin presentation layer over ``botlab.runner``: every button
in the browser maps to the same calls the CLI already makes (``run_attempt``,
once per credential pair). Long blocking work (network + browser automation)
runs in worker threads so the event loop stays responsive, and results are
pushed to the browser over Server-Sent Events so a demo audience sees each
decision land as it happens.
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..common.base import count_attempt
from ..common.config import DEFAULT_API_URL, DEFAULT_WEB_URL
from ..common.models import AttemptResult, BotLevel, TokenMode
from ..runner import get_bot, list_levels, parse_level

STATIC_DIR = Path(__file__).parent / "static"

# Levels that drive a real browser (Playwright/Chromium). The UI uses this to
# offer the "show the browser window" toggle only where it actually applies.
BROWSER_LEVELS = {"L1", "L2", "L3a", "L3b"}


class RunRequest(BaseModel):
    """
    Parameters of a run. ``credentials`` holds "user:pass" pairs separated by
    commas: one pair is a single attempt, several are a campaign.
    """

    level: str
    credentials: str = "demo:1234"
    url: str = DEFAULT_WEB_URL
    api_url: str = DEFAULT_API_URL
    token_mode: Optional[str] = None
    telemetry_mode: str = "empty"
    speed_factor: float = 1.0
    seed: Optional[int] = None
    headed: bool = False
    label: bool = False
    delay_min: float = 0.0
    delay_max: float = 0.0


def _bot_kwargs(req: RunRequest) -> dict[str, Any]:
    """Translate a request into the keyword arguments ``get_bot`` expects."""
    kwargs: dict[str, Any] = {
        "target_url": req.url,
        "api_url": req.api_url,
        "seed": req.seed,
    }
    if req.token_mode:
        # Same rule as the CLI: only L0a can choose its token.
        if parse_level(req.level) != BotLevel.L0A:
            raise ValueError("Token mode is only available on level L0a.")
        kwargs["token_mode"] = TokenMode(req.token_mode)
    if req.telemetry_mode:
        kwargs["telemetry_mode"] = req.telemetry_mode
    if req.speed_factor is not None:
        kwargs["speed_factor"] = req.speed_factor
    if req.label:
        kwargs["label"] = True
    if req.headed:
        kwargs["headless"] = False
    return kwargs


def _parse_credentials(raw: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            user, password = item.split(":", 1)
            pairs.append((user.strip(), password.strip()))
        else:
            pairs.append((item, item))
    return pairs


def _sse(event: str, data: dict[str, Any]) -> str:
    """Format one Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _attempt_payload(result: AttemptResult) -> dict[str, Any]:
    """Serialize an attempt into the compact shape the dashboard consumes."""
    return {
        "level": result.level,
        "username": result.username,
        "success": result.success,
        "status_code": result.status_code,
        "message": result.message,
        "session_id": result.session_id,
        "token_mode": result.token_mode.value,
        "token": result.token,
        "decision": result.decision,
        "elapsed_ms": round(result.elapsed_ms, 2),
        "timestamp": result.timestamp,
        "outcome": count_attempt(result),
    }


class _FreshStaticFiles(StaticFiles):
    """Static files that the browser must revalidate before reusing a cached copy."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def _index_html() -> str:
    """
    Returns index.html with a version stamp on its script and stylesheet URLs.

    Without it a plain reload keeps running the previously cached app.js, so a
    change to the dashboard would not show up until a hard refresh.
    """
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for name in ("app.js", "styles.css"):
        version = int((STATIC_DIR / name).stat().st_mtime)
        html = html.replace(f"/static/{name}", f"/static/{name}?v={version}")
    return html


def create_app() -> FastAPI:
    app = FastAPI(title="BotShield Botlab - Command Center", version="1.0.0")

    if STATIC_DIR.exists():
        app.mount("/static", _FreshStaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def index() -> HTMLResponse:
        return HTMLResponse(_index_html(), headers={"Cache-Control": "no-cache"})

    @app.get("/api/levels")
    async def api_levels() -> dict[str, Any]:
        levels = list_levels()
        for item in levels:
            item["browser"] = item["level"] in BROWSER_LEVELS
        return {
            "levels": levels,
            "defaults": {"web_url": DEFAULT_WEB_URL, "api_url": DEFAULT_API_URL},
        }

    @app.post("/api/run")
    async def api_run(req: RunRequest) -> StreamingResponse:
        """
        Stream the attempts for the given credentials, one at a time.

        The number of pairs decides what this is: a single pair is one attempt,
        more than one is a credential-stuffing campaign.
        """
        pairs = _parse_credentials(req.credentials)

        async def stream() -> AsyncIterator[str]:
            try:
                level = parse_level(req.level).value
            except Exception as exc:
                yield _sse("error", {"message": str(exc)})
                return

            if not pairs:
                yield _sse("error", {"message": "No credentials. Enter at least one user:password pair."})
                return

            mode = "campaign" if len(pairs) > 1 else "single"
            yield _sse("start", {"level": level, "total": len(pairs), "mode": mode})
            start = time.perf_counter()
            totals = {"success": 0, "failed": 0, "error": 0}

            def _make_bot():
                return get_bot(req.level, **_bot_kwargs(req))

            try:
                bot = await asyncio.to_thread(_make_bot)
            except Exception as exc:
                yield _sse("error", {"message": f"Could not create the bot: {exc}"})
                return

            try:
                for index, (username, password) in enumerate(pairs):
                    if index > 0 and req.delay_max > 0:
                        await asyncio.sleep(req.delay_max)
                    try:
                        result = await asyncio.to_thread(
                            bot.run_attempt, username, password
                        )
                        payload = _attempt_payload(result)
                        totals[payload["outcome"]] += 1
                        payload["index"] = index + 1
                        yield _sse("attempt", payload)
                    except Exception as exc:
                        totals["error"] += 1
                        yield _sse(
                            "attempt",
                            {
                                "level": level,
                                "username": username,
                                "success": False,
                                "status_code": 0,
                                "message": f"Exception: {exc}",
                                "decision": None,
                                "outcome": "error",
                                "elapsed_ms": 0.0,
                                "index": index + 1,
                            },
                        )
                    # Yield control so the frame is flushed to the browser live.
                    await asyncio.sleep(0)
            finally:
                if hasattr(bot, "close"):
                    await asyncio.to_thread(bot.close)

            yield _sse(
                "done",
                {
                    "level": level,
                    "mode": mode,
                    "total": len(pairs),
                    "successful": totals["success"],
                    "failed": totals["failed"],
                    "errors": totals["error"],
                    "duration_ms": round((time.perf_counter() - start) * 1000.0, 2),
                },
            )

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app


app = create_app()
