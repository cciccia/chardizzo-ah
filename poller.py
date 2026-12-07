"""Hourly AH poller.

  python poller.py discover   # list rulesets + auction house ids
  python poller.py poll       # fetch each configured market once and store stats

Run `poll` from cron/launchd every hour. Credentials come from BNET_ID / BNET_SECRET
env vars, falling back to [bnet] in config.toml.
"""
import os
import sys
import time

import requests

from blizzard import Blizzard
from common import load_config, load_recipes, namespaces
from db import connect, store_snapshot, summarize


def client(cfg):
    b = cfg.get("bnet", {})
    cid = os.environ.get("BNET_ID") or b.get("client_id")
    secret = os.environ.get("BNET_SECRET") or b.get("client_secret")
    if not cid or not secret:
        sys.exit("Set BNET_ID/BNET_SECRET or [bnet] client_id/client_secret in config.toml")
    return Blizzard(cid, secret, cfg["region"])


# Forever has no realms in the API; auction houses hang off rulesets. Every ruleset lists the same
# houses with identical data, so the ruleset in the path is arbitrary (2 = Normal).
HOUSE_PATH = "/data/wow/ruleset/2/auctions/{}"


def discover(cfg):
    b, (dyn, _) = client(cfg), namespaces(cfg)
    idx, _ = b.get("/data/wow/ruleset/index", dyn)
    for ref in idx["rulesets"]:
        rs, _ = b.get(f"/data/wow/ruleset/{ref['id']}", dyn, locale="en_US")
        print(f"ruleset {rs['id']}: {rs['name']} ({rs['status']['name']})")
    ahs, _ = b.get(HOUSE_PATH.format(""), dyn, locale="en_US")  # trailing slash required
    for a in ahs["auctions"]:
        print(f"house = {a['id']}  {a['name']}")


def fetch_house(b, dyn, house, headers):
    """Items + commodities listings for one house, or (None, headers) if unchanged."""
    items, h = b.get(HOUSE_PATH.format(house), dyn, headers=headers)
    if items is None:
        return None, h
    comm, _ = b.get(HOUSE_PATH.format(house) + "/commodities", dyn)
    return items.get("auctions", []) + comm.get("auctions", []), h


def poll(cfg, conn):
    b, (dyn, static) = client(cfg), namespaces(cfg)
    for m in cfg["markets"]:
        last = conn.execute(
            "SELECT last_modified FROM snapshot WHERE market=? ORDER BY ts DESC LIMIT 1",
            (m["name"],),
        ).fetchone()
        hdr = {"If-Modified-Since": last["last_modified"]} if last and last["last_modified"] else {}
        try:
            auctions, h = fetch_house(b, dyn, m["house"], hdr)
        except requests.HTTPError as e:
            print(f"[{m['name']}] fetch failed: {e}", file=sys.stderr)
            continue
        if auctions is None:
            print(f"[{m['name']}] unchanged since last snapshot", file=sys.stderr)
            continue
        stats = summarize(auctions)
        store_snapshot(conn, m["name"], int(time.time()), h.get("Last-Modified"), stats)
        print(f"[{m['name']}] stored {len(stats)} items", file=sys.stderr)
    resolve_names(cfg, b, conn, static, cfg.get("name_lookups_per_run", 300))


def resolve_names(cfg, b, conn, static, limit):
    """Look up names for items we've seen but not named. Recipe items first."""
    _, recipes = load_recipes(cfg)
    wanted = {r["product"] for r in recipes} | {i for r in recipes for i in r["reagents"]}
    seen = [row[0] for row in conn.execute(
        "SELECT item_id FROM price WHERE snapshot_id IN "
        "(SELECT max(id) FROM snapshot GROUP BY market)")]
    known = {row[0] for row in conn.execute("SELECT id FROM item")}
    todo = [i for i in sorted(wanted) if i not in known]
    todo += [i for i in seen if i not in known and i not in wanted]
    for item_id in todo[:limit]:
        try:
            j, _ = b.get(f"/data/wow/item/{item_id}", static, locale="en_US")
            name = j.get("name")
        except requests.HTTPError as e:
            if e.response.status_code != 404:
                print(f"item {item_id}: {e}", file=sys.stderr)
                continue
            name = None
        with conn:
            conn.execute("INSERT OR REPLACE INTO item VALUES (?,?,?)", (item_id, name, int(time.time())))
        time.sleep(0.02)  # stay well under 100 req/s


def main():
    if sys.stderr is None:  # pythonw.exe (Task Scheduler): no console, so log to a file
        sys.stdout = sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poll.log"),
                                       "a", buffering=1, encoding="utf-8")
        print(time.strftime("--- %Y-%m-%d %H:%M"), file=sys.stderr)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "poll"
    cfg = load_config()
    if cmd == "discover":
        discover(cfg)
    elif cmd == "poll":
        poll(cfg, connect(cfg["db_path"]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
