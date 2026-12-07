"""MCP server (stdio) over the poller's SQLite DB. Read-only; no Blizzard credentials needed."""
import statistics
import time

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

from common import gold, load_config, load_recipes
from db import connect

cfg = load_config()
conn = connect(cfg["db_path"])
mcp = FastMCP("forever-ah")
AH_CUT = cfg.get("ah_cut", 0.05)


def _market(market):
    return market or cfg["markets"][0]["name"]


def _item_id(item):
    s = str(item).strip()
    if s.isdigit():
        return int(s)
    row = conn.execute("SELECT id FROM item WHERE name = ? COLLATE NOCASE", (s,)).fetchone()
    if row:
        return row["id"]
    rows = conn.execute(
        "SELECT id, name FROM item WHERE name LIKE ? COLLATE NOCASE LIMIT 10", (f"%{s}%",)
    ).fetchall()
    if len(rows) == 1:
        return rows[0]["id"]
    if not rows:
        raise ValueError(f"No item named like {s!r}. Try search_items, or pass the item id.")
    raise ValueError(f"Ambiguous {s!r}: " + "; ".join(f"{r['id']}={r['name']}" for r in rows))


def _name(item_id):
    row = conn.execute("SELECT name FROM item WHERE id=?", (item_id,)).fetchone()
    return row["name"] if row and row["name"] else f"item {item_id}"


def _latest(market):
    return conn.execute(
        "SELECT id, ts FROM snapshot WHERE market=? ORDER BY ts DESC LIMIT 1", (market,)
    ).fetchone()


def _row(snapshot_id, item_id):
    return conn.execute(
        "SELECT * FROM price WHERE snapshot_id=? AND item_id=?", (snapshot_id, item_id)
    ).fetchone()


def _avg_median(market, item_id, since):
    r = conn.execute(
        "SELECT avg(p.median_unit) a FROM price p JOIN snapshot s ON s.id=p.snapshot_id "
        "WHERE s.market=? AND p.item_id=? AND s.ts>=?",
        (market, item_id, since),
    ).fetchone()
    return r["a"]


def _age(ts):
    return f"{(time.time() - ts) / 60:.0f} min ago"


@mcp.tool()
def list_markets() -> list[dict]:
    """Configured markets and when each was last snapshotted."""
    out = []
    for m in cfg["markets"]:
        snap = _latest(m["name"])
        n = conn.execute("SELECT count(*) c FROM snapshot WHERE market=?", (m["name"],)).fetchone()["c"]
        out.append({"market": m["name"], "snapshots": n,
                    "latest": _age(snap["ts"]) if snap else "never"})
    return out


@mcp.tool()
def search_items(query: str, limit: int = 20) -> list[dict]:
    """Find item ids by (partial) name. Only items the poller has seen and named are searchable."""
    rows = conn.execute(
        "SELECT id, name FROM item WHERE name LIKE ? COLLATE NOCASE ORDER BY length(name) LIMIT ?",
        (f"%{query}%", limit),
    ).fetchall()
    return [dict(r) for r in rows]


@mcp.tool()
def price(item: str, market: str | None = None) -> dict:
    """Current price of an item (name or id) plus 24h / 3d / 7d averages of the hourly median."""
    market, iid = _market(market), _item_id(item)
    snap = _latest(market)
    if not snap:
        return {"error": f"No snapshots yet for {market}"}
    r = _row(snap["id"], iid)
    now = time.time()
    out = {"item": _name(iid), "item_id": iid, "market": market, "snapshot": _age(snap["ts"])}
    if r:
        out.update(min=gold(r["min_unit"]), p25=gold(r["p25_unit"]), median=gold(r["median_unit"]),
                   quantity=r["quantity"], listings=r["listings"])
    else:
        out["listed"] = "none in latest snapshot"
    for label, secs in (("avg_median_24h", 86400), ("avg_median_3d", 3 * 86400), ("avg_median_7d", 7 * 86400)):
        out[label] = gold(_avg_median(market, iid, now - secs))
    return out


@mcp.tool()
def history(item: str, days: int = 7, bucket_hours: int = 6, market: str | None = None) -> dict:
    """Price history for an item, bucketed. Each bucket: avg median, lowest min, avg quantity listed."""
    market, iid = _market(market), _item_id(item)
    since, b = time.time() - days * 86400, bucket_hours * 3600
    rows = conn.execute(
        "SELECT (s.ts / ?) * ? AS bucket, avg(p.median_unit) med, min(p.min_unit) mn, "
        "avg(p.quantity) qty, count(*) n "
        "FROM price p JOIN snapshot s ON s.id=p.snapshot_id "
        "WHERE s.market=? AND p.item_id=? AND s.ts>=? GROUP BY bucket ORDER BY bucket",
        (b, b, market, iid, since),
    ).fetchall()
    return {
        "item": _name(iid), "market": market,
        "buckets": [{"start": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["bucket"])),
                     "median": gold(r["med"]), "min": gold(r["mn"]),
                     "quantity": int(r["qty"]), "snapshots": r["n"]} for r in rows],
    }


@mcp.tool()
def margins(market: str | None = None, recipe: str | None = None, profession: str | None = None,
            character: str | None = None, known_only: bool = False,
            reagent_basis: str = "p25", sell_basis: str = "min", limit: int = 30) -> list[dict]:
    """Craft profit per recipe (Blizzard's recipe data + recipes.toml overrides), best first.

    Filter by recipe name substring and/or profession. category comes from Blizzard; recipes in
    a "SEASON OF DISCOVERY" category may not exist in Forever. known_by lists the configured
    characters who know the recipe; known_only keeps only those, character keeps one character's
    (start of the profile slug, e.g. "izzy").

    Reagent cost uses reagent_basis ('min', 'p25', 'median') from the latest snapshot, capped by
    any [vendor] price. Recipes with unpriced reagents are flagged partial (real profit is
    lower) and ranked after fully-priced ones. Self-gathered reagents are still valued at market: that is what you give
    up by crafting instead of selling them. Sale is at sell_basis minus the AH cut.
    """
    market = _market(market)
    snap = _latest(market)
    if not snap:
        return [{"error": f"No snapshots yet for {market}"}]
    vendor, recipes = load_recipes(cfg)
    known = {}
    for r in conn.execute("SELECT character, recipe_id FROM known_recipe"):
        known.setdefault(r["recipe_id"], []).append(r["character"])
    col = {"min": "min_unit", "p25": "p25_unit", "median": "median_unit"}

    def unit_cost(iid, basis):
        r = _row(snap["id"], iid)
        ah = r[col[basis]] if r else None
        v = vendor.get(iid)
        if ah is None and v is None:
            return None
        return min(x for x in (ah, v) if x is not None)

    out = []
    for rec in recipes:
        if recipe and recipe.lower() not in rec["name"].lower():
            continue
        if profession and profession.lower() != rec["profession"].lower():
            continue
        known_by = known.get(rec["id"], [])
        if (known_only or character) and not known_by:
            continue
        if character and not any(c.startswith(character.lower()) for c in known_by):
            continue
        cost, missing, parts = 0, [], []
        for iid, n in rec["reagents"].items():
            c = unit_cost(iid, reagent_basis)
            if c is None:
                missing.append(_name(iid))
            else:
                cost += c * n
                parts.append(f"{n}x {_name(iid)} @ {gold(c)}")
        prow = _row(snap["id"], rec["product"])
        sale = prow[col[sell_basis]] * rec["makes"] if prow else None
        net = sale * (1 - AH_CUT) if sale is not None else None
        profit = net - cost if net is not None else None
        out.append({
            "recipe": rec["name"], "profession": rec["profession"], "category": rec["category"],
            "known_by": known_by,
            "cost": gold(cost), "sells_for": gold(sale), "net_after_cut": gold(net),
            "profit": gold(profit),
            "margin_pct": round(100 * profit / cost, 1) if profit is not None and cost else None,
            # partial: some reagents have no AH or [vendor] price, so true profit is LOWER than shown
            "partial": bool(missing),
            "product_listed": prow["quantity"] if prow else 0,
            "reagents": parts,
            "unpriced": missing,
            "_sort": (profit is None, not parts, bool(missing), -(profit or 0)),
        })
    out.sort(key=lambda d: d["_sort"])
    for d in out:
        del d["_sort"]
    return out[:limit]


@mcp.tool()
def movers(hours: int = 24, min_quantity: int = 20, limit: int = 25, market: str | None = None) -> dict:
    """Biggest median price changes: latest snapshot vs the snapshot nearest `hours` ago.
    Items with fewer than min_quantity units listed in either snapshot are ignored (noise)."""
    market = _market(market)
    snap = _latest(market)
    if not snap:
        return {"error": f"No snapshots yet for {market}"}
    old = conn.execute(
        "SELECT id, ts FROM snapshot WHERE market=? AND id<>? ORDER BY abs(ts - ?) LIMIT 1",
        (market, snap["id"], snap["ts"] - hours * 3600),
    ).fetchone()
    if not old:
        return {"error": "Need at least two snapshots"}
    rows = conn.execute(
        "SELECT n.item_id, o.median_unit om, n.median_unit nm, o.quantity oq, n.quantity nq "
        "FROM price n JOIN price o ON o.item_id=n.item_id AND o.snapshot_id=? "
        "WHERE n.snapshot_id=? AND n.quantity>=? AND o.quantity>=? AND o.median_unit>0",
        (old["id"], snap["id"], min_quantity, min_quantity),
    ).fetchall()
    ranked = sorted(rows, key=lambda r: (r["nm"] - r["om"]) / r["om"])

    def fmt(r):
        return {"item": _name(r["item_id"]), "item_id": r["item_id"],
                "change_pct": round(100 * (r["nm"] - r["om"]) / r["om"], 1),
                "was": gold(r["om"]), "now": gold(r["nm"]),
                "qty_was": r["oq"], "qty_now": r["nq"]}

    span = (snap["ts"] - old["ts"]) / 3600
    return {"market": market, "compared_hours": round(span, 1),
            "fallers": [fmt(r) for r in ranked[:limit]],
            "risers": [fmt(r) for r in reversed(ranked[-limit:])]}


@mcp.tool()
def time_of_day(item: str, days: int = 7, market: str | None = None) -> list[dict]:
    """Median price by local hour of day over the last `days` — shows when to buy and when to sell."""
    market, iid = _market(market), _item_id(item)
    rows = conn.execute(
        "SELECT s.ts, p.median_unit FROM price p JOIN snapshot s ON s.id=p.snapshot_id "
        "WHERE s.market=? AND p.item_id=? AND s.ts>=?",
        (market, iid, time.time() - days * 86400),
    ).fetchall()
    by_hour = {}
    for r in rows:
        by_hour.setdefault(time.localtime(r["ts"]).tm_hour, []).append(r["median_unit"])
    return [{"hour": h, "median": gold(statistics.median(v)), "samples": len(v)}
            for h, v in sorted(by_hour.items())]


def _poll_loop():
    """Optional in-process poller (poll_in_server = true). Polls when the newest snapshot is
    older than ~55 min, so several clients running this server won't multiply API calls much,
    and If-Modified-Since turns duplicate fetches into cheap 304s anyway."""
    import sys
    import traceback

    import poller
    pconn = connect(cfg["db_path"])
    while True:
        try:
            newest = pconn.execute("SELECT max(ts) t FROM snapshot").fetchone()["t"] or 0
            if time.time() - newest > 55 * 60:
                poller.poll(cfg, pconn)
        except (Exception, SystemExit):  # SystemExit: missing creds
            traceback.print_exc(file=sys.stderr)  # never stdout: that's the MCP channel
        time.sleep(600)


if __name__ == "__main__":
    if cfg.get("poll_in_server"):
        import threading
        threading.Thread(target=_poll_loop, daemon=True).start()
    mcp.run()
