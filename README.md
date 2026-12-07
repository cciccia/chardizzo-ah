# forever-ah

Local MCP server for WoW Forever auction house data. Two pieces share one SQLite file:

- `poller.py`: pulls Blizzard's hourly AH snapshot and stores per-item stats (min, p25, median, quantity).
- `server.py`: stdio MCP server Claude Code / Claude Desktop launches. Tools: `list_markets`,
  `search_items`, `price`, `history`, `margins`, `movers`, `time_of_day`.

Python 3.11+, managed by [uv](https://docs.astral.sh/uv/): `uv sync` fetches a suitable Python and
creates `.venv`; your system Python is never touched.

## Setup

```bash
uv sync                                   # Python 3.11+ and deps into .venv
cp config.example.toml config.toml        # fill in region, namespace, credentials
uv run poller.py discover                 # list auction house ids for [[markets]]
uv run poller.py poll                     # first snapshot
```

Get a client id/secret at https://develop.battle.net/access/clients. Namespace is `forever`.
Forever has no realms in the API: auction houses are reached through rulesets
(`/data/wow/ruleset/{id}/auctions/{house}` plus `/commodities`), undocumented by Blizzard.

## Polling: pick one

**Windows Task Scheduler** (put credentials in config.toml's `[bnet]`; scheduled tasks don't see
your shell's env vars). Output goes to `poll.log` next to poller.py:
```
schtasks /Create /SC HOURLY /ST 00:05 /TN "Forever AH Poll" /TR "\"C:\path\to\forever_ah\.venv\Scripts\pythonw.exe\" \"C:\path\to\forever_ah\poller.py\" poll"
```
Schedulers call the `.venv` interpreter `uv sync` created directly (no uv on the scheduler's PATH
needed). On Windows use `.venv\Scripts\python.exe` wherever the commands below say `.venv/bin/python`.
In JSON configs, write paths with forward slashes or doubled backslashes.

**Cron / launchd** (Mac/Linux):
```
0 * * * * cd /path/to/forever_ah && .venv/bin/python poller.py poll >> poll.log 2>&1
```

**In-server** (`poll_in_server = true` in config.toml): the MCP server polls hourly by itself
whenever Claude Desktop or Claude Code has it running. No cron, but no data while the app is
closed or the laptop sleeps.

Blizzard only serves the current snapshot, so any hour you miss is gone for good.

## Connect it

**Claude Code**
```bash
claude mcp add forever-ah -s user \
  -e FOREVER_AH_CONFIG=/abs/path/forever_ah/config.toml \
  -- uv run --directory /abs/path/forever_ah server.py
```

**Claude Desktop** (uses the `.venv` python directly; GUI apps often don't have uv on PATH): edit `claude_desktop_config.json`
(macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`), then restart Desktop:
```json
{
  "mcpServers": {
    "forever-ah": {
      "command": "/abs/path/forever_ah/.venv/bin/python",
      "args": ["/abs/path/forever_ah/server.py"],
      "env": { "FOREVER_AH_CONFIG": "/abs/path/forever_ah/config.toml" }
    }
  }
}
```

## Recipes

`uv run poller.py recipes Alchemy Leatherworking` writes `recipes_api.toml` from Blizzard's recipe
data for Forever (exact reagents and yields). Rerun after patches. `recipes.toml` is yours: fill
in `[vendor]` prices (vials, Mister Graphed's fixed Black Lotus / Arcane Crystal prices) and add
`[[recipe]]` overrides. Recipes in a "SEASON OF DISCOVERY" category may not exist in Forever.

List your characters in config.toml (`characters = ["first-surname", ...]`) and `poll` stores
their known recipes once a day; `margins(known_only=true)` or `margins(character="izzy")` then
ranks only what you can craft.

Reagents you gather yourself are valued at market price on purpose: crafting them costs you the
sale you didn't make.
