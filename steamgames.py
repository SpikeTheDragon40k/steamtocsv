#!/usr/bin/env python3
"""Fetch owned games from the Steam Web API and export as TSV, CSV, or JSON."""

import argparse
import csv
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from urllib.parse import urlencode, urlparse

STEAM_API_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v0001/"
REQUEST_TIMEOUT = 15
SANITIZED_URL_DISPLAY = "<URL redacted — API key omitted from logs>"


def sanitize_url(url: str) -> str:
    """Return a safe version of the URL for logging (redact the API key)."""
    parsed = urlparse(url)
    redacted = urlencode(
        [(k, "***" if k == "key" else v) for k, v in (p.split("=", 1) for p in parsed.query.split("&") if p)]
    )
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{redacted}"


def build_ssl_context() -> ssl.SSLContext:
    """Build a verified SSL context — never disable cert checks."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


def safe_output_path(path: str) -> str:
    """Resolve a path and reject directory-traversal sequences."""
    # Block explicit traversal components
    parts = os.path.normpath(path).split(os.sep)
    if ".." in parts:
        raise ValueError(
            f"Path '{path}' contains '..' traversal sequences, which is not allowed."
        )
    return os.path.abspath(path)


def write_file_secure(path: str, data: str) -> None:
    """Write a file with owner-only read/write permissions (0o600)."""
    # Set umask so that the file is created 0o600 regardless of process umask
    old_umask = os.umask(0o177)
    try:
        with open(path, "w") as f:
            f.write(data)
    finally:
        os.umask(old_umask)


def load_dotenv(path: str | None = None) -> None:
    """Load a .env file into os.environ (no external dependencies).

    Lines are expected in KEY=VALUE format. Blank lines and lines starting
    with '#' are ignored. Values may be optionally quoted with single or
    double quotes; quotes are stripped.
    """
    path = path or ".env"
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip()
                # Strip matching quotes
                if len(val) > 1 and val[0] == val[-1] and val[0] in ('"', "'"):
                    val = val[1:-1]
                if key:
                    os.environ.setdefault(key, val)
    except FileNotFoundError:
        pass  # .env is optional


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch and export owned Steam games via the Steam Web API.",
        epilog=(
            "The API key is resolved from (highest priority first):\n"
            "  1. --api-key CLI argument\n"
            "  2. STEAM_API_KEY in the .env file (auto-loaded from CWD)\n"
            "  3. STEAM_API_KEY environment variable\n"
            "Using a .env file or env var avoids exposing the key in the process list."
        ),
    )

    parser.add_argument(
        "--env-file",
        "-e",
        default=".env",
        help="Path to .env file with STEAM_API_KEY (default: .env in CWD; auto-loaded)",

    )

    # --api-key: CLI arg with env var fallback
    def api_key_arg(value: str) -> str:
        if not value:
            raise argparse.ArgumentTypeError("API key cannot be empty")
        return value

    parser.add_argument(
        "--api-key",
        type=api_key_arg,
        default=os.environ.get("STEAM_API_KEY"),
        help="Steam Web API key (or set STEAM_API_KEY env var / .env file)",
    )

    parser.add_argument(
        "--steam-id",
        required=True,
        help="64-bit Steam ID of the target user",
    )

    parser.add_argument(
        "--json",
        "-j",
        action="store_true",
        dest="as_json",
        help="Export full game list as a JSON file",
    )

    parser.add_argument(
        "--csv",
        "-c",
        action="store_true",
        dest="as_csv",
        help="Output as CSV (with header) instead of TSV",
    )

    parser.add_argument(
        "--output",
        "-o",
        default=None,
        help="Output file path (used with --json or --csv; auto-named if omitted)",
    )

    args = parser.parse_args(argv)

    if not args.api_key:
        parser.error(
            "API key is required. Provide it via --api-key or set the STEAM_API_KEY "
            "environment variable."
        )

    # Warn if key came from the command line
    if "--api-key" in " ".join(argv or sys.argv):
        print(
            "WARNING: API key was provided as a CLI argument. It may be visible to "
            "other users via 'ps aux' and persisted in shell history. Consider using "
            "the STEAM_API_KEY environment variable instead.",
            file=sys.stderr,
        )

    if not args.steam_id.strip().isdigit():
        parser.error("steam-id must be a numeric 64-bit Steam ID")

    return args


def fetch_games(api_key: str, steam_id: str) -> dict:
    """Hit the Steam API and return the parsed JSON response."""
    params = urlencode(
        {
            "key": api_key,
            "steamid": steam_id,
            "include_appinfo": "true",
            "format": "json",
        }
    )
    url = f"{STEAM_API_URL}?{params}"

    ctx = build_ssl_context()
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT, context=ctx) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        print(
            f"HTTP {exc.code} from Steam API for steamid={steam_id}. "
            f"{SANITIZED_URL_DISPLAY}",
            file=sys.stderr,
        )
        sys.exit(1)
    except urllib.error.URLError as exc:
        print(
            f"Failed to reach Steam API: {exc.reason}. "
            f"{SANITIZED_URL_DISPLAY}",
            file=sys.stderr,
        )
        sys.exit(1)
    except OSError as exc:
        print(
            f"Network error during request: {exc}. "
            f"{SANITIZED_URL_DISPLAY}",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        print(
            f"Invalid JSON response from Steam API: {exc}. "
            f"First 200 chars received: {body[:200]}",
            file=sys.stderr,
        )
        sys.exit(1)

    return payload


def extract_games(payload: dict) -> list[dict]:
    """Extract the games array and validate it."""
    response = payload.get("response")
    if response is None:
        print(
            "Unexpected API response structure: missing 'response' key. "
            "Raw payload keys: " + ", ".join(payload.keys()),
            file=sys.stderr,
        )
        sys.exit(1)

    games = response.get("games")
    if games is None:
        print(
            "API response is missing the 'games' array. "
            "The profile may be private or the Steam ID may be invalid.",
            file=sys.stderr,
        )
        sys.exit(0)

    if not isinstance(games, list):
        print(
            f"Expected 'games' to be a list, got {type(games).__name__}.",
            file=sys.stderr,
        )
        sys.exit(1)

    return games


def output_tsv(games: list[dict]) -> None:
    """Print TSV (appid / tab / game name) to stdout."""
    for game in games:
        appid = game.get("appid", "?")
        name = game.get("name", "(unnamed)")
        print(f"{appid}\t{name}")


def output_csv(games: list[dict], filepath: str | None = None) -> None:
    """Write CSV to stdout or a file, with header."""
    rows = [{"appid": g.get("appid", "?"), "name": g.get("name", "(unnamed)")} for g in games]
    if filepath:
        safe_path = safe_output_path(filepath)
        old_umask = os.umask(0o177)
        try:
            with open(safe_path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["appid", "name"])
                writer.writeheader()
                writer.writerows(rows)
            os.umask(old_umask)
            print(f"CSV written to {safe_path}", file=sys.stderr)
        except OSError as exc:
            print(f"Failed to write CSV: {exc}", file=sys.stderr)
            sys.exit(1)
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=["appid", "name"])
        writer.writeheader()
        writer.writerows(rows)


def output_json(games: list[dict], filepath: str | None = None) -> None:
    """Dump the full games array to a JSON file."""
    path = filepath or "steam_games.json"
    safe_path = safe_output_path(path)
    data = json.dumps(games, indent=2, ensure_ascii=False)
    try:
        write_file_secure(safe_path, data)
    except OSError as exc:
        print(f"Failed to write JSON: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"JSON written to {safe_path}", file=sys.stderr)


def main() -> None:
    # Load default .env before arg parsing so STEAM_API_KEY is seeded
    load_dotenv()
    args = parse_args()
    # If a custom env-file was given, reload and re-resolve api-key
    if args.env_file != ".env":
        load_dotenv(args.env_file)
        if "--api-key" not in " ".join(sys.argv):
            args.api_key = os.environ.get("STEAM_API_KEY")
    payload = fetch_games(args.api_key, args.steam_id)
    games = extract_games(payload)

    if not games:
        print("No owned games found for this account.", file=sys.stderr)
        sys.exit(0)

    if args.as_json:
        output_json(games, args.output)
    elif args.as_csv:
        output_csv(games, args.output)
    else:
        output_tsv(games)


if __name__ == "__main__":
    main()
