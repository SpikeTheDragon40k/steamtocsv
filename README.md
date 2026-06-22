# Steam Library to CSV

Fetch a Steam user's complete game library via the official Steam Web API and export it as TSV, CSV, or JSON.

Zero external dependencies — uses only Python 3 stdlib.

## Requirements

- Python 3.8+
- A [Steam Web API key](https://steamcommunity.com/dev/apikey) (free)
- The target user's 64-bit Steam ID

## Setup

```bash
# Clone or download the script, then:
cp .env.template .env
```

Edit `.env` and set your API key:

```
STEAM_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

## Usage

```bash
# TSV to stdout (default)
./steamgames.py --steam-id 76561197960287930

# CSV to stdout
./steamgames.py --steam-id 76561197960287930 --csv

# CSV to file
./steamgames.py --steam-id 76561197960287930 --csv -o steam_games.csv

# JSON export
./steamgames.py --steam-id 76561197960287930 --json -o steam_games.json

# Custom env-file path
./steamgames.py --steam-id 76561197960287930 --env-file /path/to/.env

# Explicit API key (not recommended — visible in process list)
./steamgames.py --api-key XXXX --steam-id 76561197960287930
```

## API Key Priority

1. `--api-key` CLI argument (highest priority)
2. `.env` file (auto-loaded from current directory)
3. `STEAM_API_KEY` environment variable (lowest priority)

Using `.env` or an environment variable is **strongly recommended** to avoid exposing your key in the system process list.

## Output Formats

| Flag    | Description                              |
|---------|------------------------------------------|
| *(none)*| Tab-separated values to stdout           |
| `--csv` | Comma-separated with header row          |
| `--json`| Full games array as a JSON file          |

## Security

- API key is redacted from all error messages and logs
- File output is written with owner-only permissions (`0o600`)
- Path traversal in `--output` is rejected
- HTTPS certificate verification is always enforced (never disabled)
- Request timeout of 15 seconds prevents hanging

## License

GPL-3.0
