"""SQLite storage. All prices are integer copper."""
import sqlite3
from collections import defaultdict

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot(
  id INTEGER PRIMARY KEY,
  market TEXT NOT NULL,
  ts INTEGER NOT NULL,              -- unix seconds when we stored it
  last_modified TEXT,               -- Blizzard's Last-Modified header
  UNIQUE(market, ts)
);
CREATE TABLE IF NOT EXISTS price(
  snapshot_id INTEGER NOT NULL REFERENCES snapshot(id),
  item_id INTEGER NOT NULL,
  min_unit INTEGER NOT NULL,        -- cheapest unit price
  p25_unit INTEGER NOT NULL,        -- quantity-weighted 25th percentile ("cost to buy a real amount")
  median_unit INTEGER NOT NULL,     -- quantity-weighted median
  quantity INTEGER NOT NULL,        -- total units listed
  listings INTEGER NOT NULL,
  PRIMARY KEY(snapshot_id, item_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS price_item ON price(item_id, snapshot_id);
CREATE TABLE IF NOT EXISTS item(
  id INTEGER PRIMARY KEY,
  name TEXT,                        -- NULL if Blizzard had no record
  fetched_at INTEGER
);
CREATE INDEX IF NOT EXISTS item_name ON item(name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS known_recipe(  -- per character, from the profile API, refreshed daily
  character TEXT NOT NULL,                -- profile slug, e.g. char-dizzlington
  recipe_id INTEGER NOT NULL,
  fetched_at INTEGER NOT NULL,
  PRIMARY KEY(character, recipe_id)
) WITHOUT ROWID;
"""


def connect(path):
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # poller writes while server reads
    conn.executescript(SCHEMA)
    return conn


def summarize(auctions):
    """Collapse raw listings to per-item stats: {item_id: (min, p25, median, qty, listings)}.

    Handles both shapes Blizzard uses: commodities carry unit_price; per-realm
    auctions carry buyout for the whole stack. Bid-only listings are skipped.
    """
    by_item = defaultdict(list)
    for a in auctions:
        qty = a.get("quantity", 1) or 1
        if a.get("unit_price"):
            unit = a["unit_price"]
        elif a.get("buyout"):
            unit = a["buyout"] // qty
        else:
            continue
        by_item[a["item"]["id"]].append((unit, qty))

    out = {}
    for item_id, rows in by_item.items():
        rows.sort()
        total = sum(q for _, q in rows)

        def pct(p):
            target, seen = p * total, 0
            for unit, q in rows:
                seen += q
                if seen >= target:
                    return unit
            return rows[-1][0]

        out[item_id] = (rows[0][0], pct(0.25), pct(0.5), total, len(rows))
    return out


def store_snapshot(conn, market, ts, last_modified, stats):
    with conn:
        sid = conn.execute(
            "INSERT INTO snapshot(market, ts, last_modified) VALUES (?,?,?)",
            (market, ts, last_modified),
        ).lastrowid
        conn.executemany(
            "INSERT INTO price VALUES (?,?,?,?,?,?,?)",
            [(sid, iid, *s) for iid, s in stats.items()],
        )
    return sid
