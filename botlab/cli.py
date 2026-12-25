"""Command-line interface for listing levels, running attempts or campaigns, and probing the API."""

import argparse
import json
import os
import sys
from typing import Optional

# Support running as a standalone script (python cli.py) or as a module (python -m botlab)
if __package__ is None or __package__ == "":
    _CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
    _PARENT_DIR = os.path.dirname(_CURRENT_DIR)
    if _PARENT_DIR not in sys.path:
        sys.path.insert(0, _PARENT_DIR)
    from botlab.common.config import DEFAULT_API_URL, DEFAULT_WEB_URL
    from botlab.common.models import BotLevel, TokenMode
    from botlab.runner import get_bot, list_levels, parse_level
else:
    from .common.config import DEFAULT_API_URL, DEFAULT_WEB_URL
    from .common.models import BotLevel, TokenMode
    from .runner import get_bot, list_levels, parse_level


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m botlab",
        description="BotShield Botlab - level-based bot evaluation lab",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # 'list' command
    subparsers.add_parser("list", help="Lists the bot levels and their status")

    # 'run' command
    run_parser = subparsers.add_parser("run", help="Runs a single login attempt")
    run_parser.add_argument("--level", "-l", required=True, help="Bot level (e.g. L0a, L0b)")
    run_parser.add_argument("--username", "-u", default="demo", help="Login username (default: demo)")
    run_parser.add_argument("--password", "-p", default="1234", help="Login password (default: 1234)")
    run_parser.add_argument("--url", default=DEFAULT_WEB_URL, help=f"Login endpoint URL (default: {DEFAULT_WEB_URL})")
    run_parser.add_argument("--api-url", default=DEFAULT_API_URL, help=f"API base URL (default: {DEFAULT_API_URL})")
    run_parser.add_argument("--token-mode", choices=["absent", "fake"], default=None, help="Token mode (L0a only; default: absent)")
    run_parser.add_argument("--telemetry-mode", choices=["empty", "constant"], default="empty", help="Telemetry mode (for L0b)")
    run_parser.add_argument("--speed-factor", type=float, default=1.0, help="Replay speed factor (default: 1.0)")
    run_parser.add_argument("--label", action="store_true", help="Labels the session as a bot through /web/botlab (every level except L0a, which sends no telemetry)")
    run_parser.add_argument("--headed", action="store_true", help="Shows the browser window (headless=False) for demos; browser levels only (L1, L2, L3a, L3b)")
    run_parser.add_argument("--fake-token", default=None, help="Fake token value in fake mode (L0a only)")
    run_parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    run_parser.add_argument("--json", action="store_true", help="Raw JSON output")

    # 'campaign' command
    camp_parser = subparsers.add_parser("campaign", help="Runs a campaign over several credentials")
    camp_parser.add_argument("--level", "-l", required=True, help="Bot level (e.g. L0a, L0b)")
    camp_parser.add_argument("--url", default=DEFAULT_WEB_URL, help=f"Login endpoint URL (default: {DEFAULT_WEB_URL})")
    camp_parser.add_argument("--api-url", default=DEFAULT_API_URL, help=f"API base URL (default: {DEFAULT_API_URL})")
    camp_parser.add_argument(
        "--credentials",
        "-c",
        default="demo:1234,admin:admin,root:root,guest:guest",
        help="Comma-separated credentials in user:pass format (default: basic list)",
    )
    camp_parser.add_argument("--token-mode", choices=["absent", "fake"], default=None, help="Token mode (L0a only; default: absent)")
    camp_parser.add_argument("--telemetry-mode", choices=["empty", "constant"], default="empty", help="Telemetry mode (for L0b)")
    camp_parser.add_argument("--speed-factor", type=float, default=1.0, help="Replay speed factor (default: 1.0)")
    camp_parser.add_argument("--label", action="store_true", help="Labels the session as a bot through /web/botlab (every level except L0a, which sends no telemetry)")
    camp_parser.add_argument("--headed", action="store_true", help="Shows the browser window (headless=False) for demos; browser levels only (L1, L2, L3a, L3b)")
    camp_parser.add_argument("--fake-token", default=None, help="Fake token value in fake mode (L0a only)")
    camp_parser.add_argument("--delay-min", type=float, default=0.0, help="Minimum wait in seconds between attempts")
    camp_parser.add_argument("--delay-max", type=float, default=0.0, help="Maximum wait in seconds between attempts")
    camp_parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    camp_parser.add_argument("--json", action="store_true", help="Raw JSON output")

    # 'probe' command
    probe_parser = subparsers.add_parser("probe", help="Checks the API telemetry endpoint")
    probe_parser.add_argument("--level", "-l", default="L0a", help="Bot level (default: L0a)")
    probe_parser.add_argument("--api-url", default=DEFAULT_API_URL, help=f"API base URL (default: {DEFAULT_API_URL})")
    probe_parser.add_argument("--token-mode", choices=["absent", "fake"], default=None, help="Token mode (L0a only; default: absent)")
    probe_parser.add_argument("--fake-token", default=None, help="Fake token value in fake mode (L0a only)")
    probe_parser.add_argument("--json", action="store_true", help="Raw JSON output")

    # 'summary' command
    subparsers.add_parser("summary", help="Shows the consolidated summary of the botlab levels")

    return parser


def cmd_list(args: argparse.Namespace) -> int:
    levels = list_levels()
    print("=" * 80)
    print(f"{'LEVEL':<8} | {'STATUS':<14} | {'NAME':<30} | {'DESCRIPTION'}")
    print("=" * 80)
    for item in levels:
        status_tag = f"[{item['status'].upper()}]"
        print(f"{item['level']:<8} | {status_tag:<14} | {item['name']:<30} | {item['description']}")
    print("=" * 80)
    return 0


def _token_kwargs(args: argparse.Namespace) -> dict:
    """Extract token options for L0a; reject them for all other levels."""
    if not args.token_mode and not args.fake_token:
        return {}
    if parse_level(args.level) != BotLevel.L0A:
        raise ValueError("--token-mode and --fake-token are only available on level L0a.")
    kwargs = {}
    if args.token_mode:
        kwargs["token_mode"] = TokenMode(args.token_mode)
    if args.fake_token:
        kwargs["fake_token"] = args.fake_token
    return kwargs


def cmd_run(args: argparse.Namespace) -> int:
    try:
        kwargs = {
            "target_url": args.url,
            "api_url": args.api_url,
            "seed": args.seed,
        }
        kwargs.update(_token_kwargs(args))
        if hasattr(args, "telemetry_mode") and args.telemetry_mode:
            kwargs["telemetry_mode"] = args.telemetry_mode
        if hasattr(args, "speed_factor") and args.speed_factor is not None:
            kwargs["speed_factor"] = args.speed_factor
        if getattr(args, "label", False):
            kwargs["label"] = True
        if getattr(args, "headed", False):
            kwargs["headless"] = False

        bot = get_bot(args.level, **kwargs)
        try:
            result = bot.run_attempt(args.username, args.password)
        finally:
            if hasattr(bot, "close"):
                bot.close()

        if args.json:
            print(result.model_dump_json(indent=2))
        else:
            print(f"--- Bot attempt [{result.level}] ---")
            print(f"Username:        {result.username}")
            print(f"Login success:   {'YES' if result.success else 'NO'}")
            print(f"HTTP code:       {result.status_code}")
            print(f"Message:         {result.message}")
            print(f"Token mode:      {result.token_mode.value}")
            print(f"Token sent:      {result.token or '(none)'}")
            print(f"API decision:    {result.decision or '(none)'}")
            print(f"Session:         {result.session_id or 'NO (no session)'}")
            print(f"Latency:         {result.elapsed_ms:.2f} ms")
        return 0 if result.success else 1
    except Exception as exc:
        print(f"Error running the bot: {exc}", file=sys.stderr)
        return 2


def cmd_campaign(args: argparse.Namespace) -> int:
    pairs = []
    for item in args.credentials.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            u, p = item.split(":", 1)
            pairs.append((u.strip(), p.strip()))
        else:
            pairs.append((item, item))

    try:
        kwargs = {
            "target_url": args.url,
            "api_url": args.api_url,
            "seed": args.seed,
        }
        kwargs.update(_token_kwargs(args))
        if hasattr(args, "telemetry_mode") and args.telemetry_mode:
            kwargs["telemetry_mode"] = args.telemetry_mode
        if hasattr(args, "speed_factor") and args.speed_factor is not None:
            kwargs["speed_factor"] = args.speed_factor
        if getattr(args, "label", False):
            kwargs["label"] = True
        if getattr(args, "headed", False):
            kwargs["headless"] = False

        bot = get_bot(args.level, **kwargs)
        try:
            campaign = bot.run_campaign(
                pairs,
                delay_range=(args.delay_min, args.delay_max),
            )
        finally:
            if hasattr(bot, "close"):
                bot.close()

        if args.json:
            print(campaign.model_dump_json(indent=2))
        else:
            print(f"=== Bot campaign [{campaign.level}] ===")
            print(f"Total attempts:     {campaign.total_attempts}")
            print(f"Successful logins:  {campaign.successful_logins}")
            print(f"Failed logins:      {campaign.failed_logins}")
            print(f"Errors:             {campaign.errors}")
            print(f"Total duration:     {campaign.duration_ms:.2f} ms")
            print("--- Attempt details ---")
            for att in campaign.attempts:
                status = "OK" if att.success else f"FAIL ({att.status_code})"
                print(f"  [{status}] user={att.username} sid={att.session_id or 'none'} elapsed={att.elapsed_ms:.1f}ms msg={att.message}")
        return 0
    except Exception as exc:
        print(f"Error running the campaign: {exc}", file=sys.stderr)
        return 2


def cmd_probe(args: argparse.Namespace) -> int:
    try:
        _token_kwargs(args)
        bot = get_bot(args.level, api_url=args.api_url)
        if not hasattr(bot, "probe_telemetry_endpoint"):
            print(f"Bot {args.level} has no telemetry probe.", file=sys.stderr)
            return 2

        token_mode = TokenMode(args.token_mode) if args.token_mode else None
        probe_result = bot.probe_telemetry_endpoint(token_mode=token_mode, fake_token=args.fake_token)

        outcome = probe_result.get("outcome", "rejected" if probe_result["rejected"] else "accepted")
        outcome_text = {
            "rejected": "REJECTED (correct)",
            "accepted": "ACCEPTED (security failure)",
            "unavailable": "API UNAVAILABLE (cannot check)",
        }[outcome]

        if args.json:
            print(json.dumps(probe_result, indent=2))
        else:
            print(f"--- Telemetry probe [{args.level}] ---")
            print(f"Test URL:        {probe_result['target_url']}")
            print(f"HTTP code:       {probe_result['status_code']}")
            print(f"Result:          {outcome_text}")
            print(f"Token mode:      {probe_result['token_mode']}")
            print(f"Session created: {'YES' if probe_result['session_created'] else 'NO'}")
            print(f"API response:    {probe_result.get('response', probe_result.get('error'))}")
        # Return 0 only if the API rejects the request; 1 if it accepts it; 2 if it could not be checked.
        return {"rejected": 0, "accepted": 1, "unavailable": 2}[outcome]
    except Exception as exc:
        print(f"Error probing the API: {exc}", file=sys.stderr)
        return 2


def cmd_summary(args: argparse.Namespace) -> int:
    levels = list_levels()
    implemented_count = sum(1 for l in levels if l["status"] == "implemented")
    total_count = len(levels)
    print("=== BotShield Botlab level summary ===")
    print(f"Levels defined:          {total_count}")
    print(f"Implemented:             {implemented_count}/{total_count}")
    for item in levels:
        status_tag = f"[{item['status'].upper()}]"
        print(f"  - {item['level']:<6} {status_tag:<14} {item['name']}")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 1

    if args.command == "list":
        return cmd_list(args)
    elif args.command == "run":
        return cmd_run(args)
    elif args.command == "campaign":
        return cmd_campaign(args)
    elif args.command == "probe":
        return cmd_probe(args)
    elif args.command == "summary":
        return cmd_summary(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
