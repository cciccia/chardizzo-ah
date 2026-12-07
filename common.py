"""Config loading shared by poller and server."""
import os
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_config():
    path = Path(os.environ.get("FOREVER_AH_CONFIG", HERE / "config.toml"))
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_dir"] = path.parent
    db = Path(cfg.get("db_path", "forever_ah.sqlite3"))
    cfg["db_path"] = str(db if db.is_absolute() else path.parent / db)
    rec = Path(cfg.get("recipes_path", "recipes.toml"))
    cfg["recipes_path"] = str(rec if rec.is_absolute() else path.parent / rec)
    return cfg


def load_recipes(cfg):
    with open(cfg["recipes_path"], "rb") as f:
        r = tomllib.load(f)
    vendor = {int(k): v for k, v in r.get("vendor", {}).items()}
    recipes = []
    for rec in r.get("recipe", []):
        recipes.append({
            "name": rec["name"],
            "product": int(rec["product"]),
            "makes": rec.get("makes", 1),
            "reagents": {int(k): v for k, v in rec["reagents"].items()},
        })
    return vendor, recipes


def namespaces(cfg):
    ns, region = cfg["namespace"], cfg["region"]
    return f"dynamic-{ns}-{region}", f"static-{ns}-{region}"


def gold(copper):
    if copper is None:
        return None
    sign = "-" if copper < 0 else ""
    c = abs(int(round(copper)))
    g, s, c = c // 10000, (c // 100) % 100, c % 100
    parts = [f"{g}g"] if g else []
    if s or g:
        parts.append(f"{s}s")
    parts.append(f"{c}c")
    return sign + " ".join(parts)
