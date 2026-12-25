"""
Launcher for the Botlab command center.

    python -m botlab.dashboard                 # serve on http://127.0.0.1:8800
    python -m botlab.dashboard --host 0.0.0.0 --port 9000

The dashboard imports the botlab runner directly, so run it from the same
virtual environment used for the CLI (the one with Playwright installed).
"""

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m botlab.dashboard",
        description="BotShield Botlab web Command Center",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Listen address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8800, help="Listen port (default: 8800)")
    parser.add_argument("--reload", action="store_true", help="Auto-reload during development")
    args = parser.parse_args()

    banner = (
        "\n  BotShield // Command Center\n"
        f"  -> http://{args.host}:{args.port}\n"
    )
    print(banner)

    uvicorn.run(
        "botlab.dashboard.server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
