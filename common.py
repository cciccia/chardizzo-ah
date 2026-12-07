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
    """[vendor] prices + recipes: recipes_api.toml (generated), overridden by recipes.toml entries
    with the same name and product (names repeat: SoD variants are different products)."""
    with open(cfg["recipes_path"], "rb") as f:
        manual = tomllib.load(f)
    api_path = Path(cfg["recipes_path"]).with_name("recipes_api.toml")
    api = tomllib.loads(api_path.read_text(encoding="utf-8")) if api_path.exists() else {}
    vendor = {int(k): v for k, v in manual.get("vendor", {}).items()}
    by_name = {}
    for rec in api.get("recipe", []) + manual.get("recipe", []):
        by_name[(rec["name"], int(rec["product"]))] = {
            "id": rec.get("id"),             # Blizzard recipe id; manual entries may lack it
            "name": rec["name"],
            "product": int(rec["product"]),
            "makes": rec.get("makes", 1),
            "profession": rec.get("profession", ""),
            "category": rec.get("category", ""),
            "reagents": {int(k): v for k, v in rec["reagents"].items()},
        }
    return vendor, list(by_name.values())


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
