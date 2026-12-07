# forever-ah — project context for Claude Code

## Goal
Maximize in-game gold in **World of Warcraft: Forever** (launched Nov 4, 2026). This repo is a
local MCP server over Blizzard's hourly auction house data so Claude can answer "what should I
sell / buy / craft / farm right now" from real prices instead of guides.

## Player context
"Jessica" in these notes = the user. Two Horde characters, ruleset Normal (AH house 114).
From the profile API, Dec 7 2026 (`/profile/wow/character/{first}-{surname}`, namespace
`profile-forever-us`, app token works; refresh rather than trusting this):
- **Char Dizzlington**: level 43 Windshaper Skyborne Shaman. Alchemy 243/300 (36 recipes known),
  Herbalism 266/300, Cooking 266/300, Fishing 179/225, First Aid 58/75.
- **Izzy Decharma**: level 30 Undead Rogue. Leatherworking 151/225 (38 known), Skinning 206/300,
  First Aid 128/150, Cooking 20, Fishing 1.
- Same AH, so mats mail between them: Char's herbs/fish feed Char's Alchemy; Izzy's skins
  feed Izzy's Leatherworking. Self-gathered mats are valued at market (opportunity cost).
- Fishing mechanics (user, Dec 7): zone does NOT affect skill-up rate; any successful catch can
  skill up. Zone only decides whether you can land fish at all (vs. "got away"). So: fish the most
  valuable water Char can reliably catch in. Fish prices on 114 Dec 7: Large Raw Mightfish 18s70c,
  Darkclaw Lobster 6s50c, Whitescale Salmon 6s28c, Stonescale Eel 2s10c; most low fish < 1s.
- Non-PvP. Last noted leveling zone: Stranglethorn Vale (mid-Nov; probably stale).
- Strategy so far: sell mid-level herbs same day (prices deflating); push Alchemy to 300 once
  Artisan unlocks (Classic gate was char level 35, unconfirmed for Forever); prep raid
  consumables for the **Dec 9 raid unlock**; fishing for Stonescale Eel (→ Stonescale Oil → Flask
  of the Titans / Elixir of Superior Defense in Classic) and Oily Blackmouth (→ Free Action Potion).
- Prefers terse, direct answers; prose over bullet lists; flag risks and confidence.

## Calendar (demand drivers; fan-site sourced Dec 7 2026, re-verify on Blizzard's site)
- **Dec 9 2026, 3 pm PST: first raids unlock**: Barrow Deeps (10), Hyjal Summit (20), Onyxia's
  Lair (40). Level 60 only. Expect a raid-consumable demand spike (potions, elixirs, flasks;
  fire resistance for Onyxia if it plays like Classic; Barrow Deeps/Hyjal needs unknown).
  First NA weekly reset: Tue Dec 15, 7 am PST; then every Tuesday (consumable demand by raid night).
- **Forever-only "Flask of Natural ___" (Accuracy/Aggression/Precision/Swiftness, 274273–6):**
  +30 Stam, plus 2% hit/crit/haste/anti-dodge **only in Mount Hyjal, Hyjal Summit, Barrow Deeps**.
  2 h, persists through death. Req level 55. Recipe items 274277–80: Rare, **BoP, Alchemy 300**,
  source unknown (item lists 20g purchase price; may be a vendor). Dec 7: zero flasks and zero
  recipes on house 114. Reagents: 1 **Death Lotus** 248822 (~7g, only 180 listed: chokepoint),
  12–18 Demonsage 248821 (~31s) or Marefoil 248823 (~44s), 6–9 classic herb, 1 Imbued Vial 18256.
  Mat cost ~13–17g. Classic flasks (Titans/Wisdom/Supreme Power) margin only ~2.5g on ~30g today.
  Recipe source unconfirmed (guides disagree: "Dala Fairmaw, Mount Hyjal" vs no source in data).
  User's hunch (Dec 7): the writ / Merchant's Favor system. Craftsman's Writs = deliver crafted
  items to NPCs → Favor + rep with Durotar Supply and Logistics (Horde); Favor buys ~29 Alchemy
  recipes (45–240 Favor). Fits "BoP + purchase price" but unverified.
- **Alchemy 243→300 route** (timesaver's, repriced on house 114 Dec 7 at p25): Lesser
  Stoneshield ×~8, Stonescale Oil ×30, Elixir of Greater Agility ×7, Elixir of Greater Defense ×43
  ≈ **17g mats** + ~4g training/recipes. Char knows none of these yet. Buying Stonescale Oil
  (1s45c) beats crafting it (2s55c) for the Greater Defense step.
- Hardcore servers: "winter 2026–27", no date. Separate economy, doesn't affect house 114.
- Spring 2027: 2 raids, 2 dungeons, new zone, legendary questline. Summer 2027: revamped raid,
  new raid, **profession updates** (could reprice recipes/mats). Major update ~every 4 months.
- Hotfixes land almost daily; class tuning Dec 7.
- Neither character is 60 (Char 43, Izzy 30): the play is supplying raiders, not raiding.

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
- `poller.py` — `discover` (rulesets + house ids), `recipes <Prof>...` (regenerate recipes_api.toml),
  `poll` (also refreshes `characters`' known recipes daily; fetch items + commodities for each
  configured market, summarize, store). Logs to stderr; under pythonw (no console) to `poll.log`.
- `server.py` — stdio MCP server (official `mcp` SDK; imports work on 1.x and 2.x). Read-only over
  SQLite. Tools: `list_markets`, `search_items`, `price`, `history`, `margins`, `movers`,
  `time_of_day`. Optional `poll_in_server = true` runs the poller in a background thread hourly.
  **Never print to stdout in server code paths — stdout is the MCP channel.**
- `db.py` — schema + `summarize()`. Stores per-item stats per snapshot (min, quantity-weighted
  p25 and median, total quantity, listing count), integer copper. Raw listings are discarded.
- `blizzard.py` — OAuth client-credentials client; supports If-Modified-Since → 304.
- `common.py` — config/recipe loading, namespace helpers, `gold()` formatter.
- `recipes_api.toml` — generated by `poller.py recipes Alchemy Leatherworking` from the
  static-forever profession/recipe API (789 recipes Dec 7: exact reagents, yields, category).
  Includes a "SEASON OF DISCOVERY" category per profession that may not exist in Forever. Forever
  does change recipes (e.g. new Lesser Arcane Elixir 250342 = 4 Kingsblood + Leaded Vial).
- `recipes.toml` — hand-maintained: `[vendor]` prices (blank so far) and `[[recipe]]` overrides,
  keyed by name + product. `margins(profession=, character=, known_only=, limit=)` filters;
  `known_by` comes from the `known_recipe` table (profile API, matched on recipe id).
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
7. Recipes now from the API, known recipes per character from the profile API. Still to do:
   fill `[vendor]` prices. Gear margins with 1–2 listings are one seller's ask, not a price.
8. Later: a skill encoding the analysis procedure (check freshness first, treat partial margins
   as upper bounds, check product depth before calling something profitable, weigh movers
   against time-of-day) plus the user's current character state.
