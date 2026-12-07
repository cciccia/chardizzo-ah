# forever-ah — project context for Claude Code

## Goal
Maximize in-game gold in **World of Warcraft: Forever** (launched Nov 4, 2026). This repo is a
local MCP server over Blizzard's hourly auction house data so Claude can answer "what should I
sell / buy / craft / farm right now" from real prices instead of guides.

## Player context
- Horde Shaman, ~level 30 as of mid-Nov 2026 ("Jessica" in these notes = the user; ask them, still leveling). Non-PvP realm.
- Professions: Herbalism, Alchemy, Fishing. Currently leveling in Stranglethorn Vale.
- Strategy so far: sell mid-level herbs same day (prices deflating); push Alchemy to 300 once
  Artisan unlocks (Classic gate was char level 35, unconfirmed for Forever); prep raid
  consumables for the **Dec 9 raid unlock**; fishing for Stonescale Eel (→ Stonescale Oil → Flask
  of the Titans / Elixir of Superior Defense in Classic) and Oily Blackmouth (→ Free Action Potion).
- Prefers terse, direct answers; prose over bullet lists; flag risks and confidence.

## Forever economy facts (as of mid-Nov 2026; re-verify)
- Modern commodity AH model: stackables bought by quantity, cheapest fills first.
- Listing deposit minimum was 1 silver; announced to drop to 1 copper.
- Riverglades vendor **Mister Graphed** sells Black Lotus and Arcane Crystal at a fixed price,
  unlimited → hard ceiling on those AH prices.
- Black Market AH exists in Powderfuse Port (Riverglades).
- Blizzard hotfixes gold exploits within days (wand vendor shuffle, vendor-value nerfs). Don't
  build plans on loopholes.
- Prices fell ~40% median in week two; level 40–60 mats fell hardest.

## Architecture
- `poller.py` — `discover` (rulesets + house ids), `poll` (fetch items + commodities for each
  configured market, summarize, store). Logs to stderr; under pythonw (no console) to `poll.log`.
- `server.py` — stdio MCP server (official `mcp` SDK; imports work on 1.x and 2.x). Read-only over
  SQLite. Tools: `list_markets`, `search_items`, `price`, `history`, `margins`, `movers`,
  `time_of_day`. Optional `poll_in_server = true` runs the poller in a background thread hourly.
  **Never print to stdout in server code paths — stdout is the MCP channel.**
- `db.py` — schema + `summarize()`. Stores per-item stats per snapshot (min, quantity-weighted
  p25 and median, total quantity, listing count), integer copper. Raw listings are discarded.
- `blizzard.py` — OAuth client-credentials client; supports If-Modified-Since → 304.
- `common.py` — config/recipe loading, namespace helpers, `gold()` formatter.
- `recipes.toml` — Classic-era recipes + item ids **from memory, unverified for Forever**.
  `[vendor]` prices (vials, Mister Graphed prices) are blank; `margins` flags those recipes
  `partial` (profit overstated by the missing cost).
- `config.toml` (not in repo; copy from `config.example.toml`) — region, namespace, Battle.net
  creds under `[bnet]`, `[[markets]]`, `poll_in_server`. Found next to server.py unless
  `FOREVER_AH_CONFIG` is set.

## Status
- Poll + MCP tools verified against the real API on Dec 7 (one snapshot). Not yet scheduled.
- **API layout confirmed (Dec 7 2026).** Namespace `forever` (`dynamic-forever-us`,
  `static-forever-us`, build 1.60.1). No realms: realm/connected-realm indexes 404 by design.
  Auctions live under rulesets (undocumented; community-mapped):
  - `/data/wow/ruleset/index` → rulesets 1 PvP, 2 Normal, 3 Roleplay, 15 Roleplay PvP.
  - `/data/wow/ruleset/{id}/auctions/` (trailing slash) → same 15 house ids under every ruleset:
    groups (Alliance, Horde, Blackwater) = (110,113,116) (111,114,117) (112,115,118) (119,120,121)
    (123,124,125). The ruleset in the path doesn't matter: house 113 is byte-identical under 1 and 2.
  - `/data/wow/ruleset/{id}/auctions/{house}` → non-commodity listings (`buyout`), ~140k on big
    houses; `/…/{house}/commodities` → stackables (`unit_price`), ~85k. A market needs **both**.
  - US Horde sizes (items/commodities): 113 141k/86k, 114 140k/93k, 120 25k/22k, 124 31k/27k,
    115 empty. **113 = Horde PvP, 114 = Horde Normal (the user's house).** 120/124 unlabelled.
  - Community reports ~40% of AH item ids 404 on `static-forever` item lookups (names missing).
  - timesaver.gg does use this API; its "8 AHs" vs 15 house ids is unexplained.
- DB home: the user's **Windows** machine (decided Dec 7). The Mac copy was setup/testing only;
  don't schedule polling there (two pollers = split databases).

## Next steps
1–3. Done Dec 7: uv venv, Battle.net creds in config.toml, namespace `forever` confirmed.
4. Done: config.toml tracks house 114 (Horde Normal) as market `horde-normal`.
5. Done Dec 7 18:55 UTC: first real snapshot (7,114 items on 114), prices sane, MCP tools work.
   ~27% of item ids have no name in static-forever; non-recipe names fill in 300/hour.
6. `claude mcp add forever-ah -s user -- uv run --directory <abs path> server.py`; set polling
   (cron on Mac, or `poll_in_server = true`).
7. Verify `recipes.toml` against Forever (Wowhead), fill `[vendor]` prices.
8. Later: a skill encoding the analysis procedure (check freshness first, treat partial margins
   as upper bounds, check product depth before calling something profitable, weigh movers
   against time-of-day) plus the user's current character state.
