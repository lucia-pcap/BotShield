"""Botlab web dashboard launcher (`python -m botlab.dashboard`).

Run it from the same virtual environment as the CLI (with Playwright installed).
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
