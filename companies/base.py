"""Shared metric math + the standard result contract for every company script.

Every company script ends up producing the same JSON shape (see `assemble`),
which is all compare.py reads. Three program types are supported:

  points / stamps  -> build_unit_program()   (stamps are converted to $-per-unit)
  subscription     -> built in blank_street.py using the same helpers

Core metric:
  effective return % = retail value of the reward / spend needed to earn it * 100
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "output"
SCHEMA_VERSION = 1


# ---------------------------------------------------------------- helpers
def load_yaml(path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def tri(low, mid, high) -> dict:
    return {"low": low, "mid": mid, "high": high}


def validate_redeemables(cfg: dict, cost_key: str) -> None:
    need = ("name", cost_key, "price_low", "price_high", "category")
    for item in cfg["redeemables"]:
        missing = [k for k in need if k not in item]
        if missing:
            raise ValueError(f"{cfg['company']}: '{item.get('name', '?')}' missing {missing}")
        if item["price_low"] > item["price_high"]:
            raise ValueError(f"{cfg['company']}: '{item['name']}' price_low > price_high")
        if item[cost_key] <= 0:
            raise ValueError(f"{cfg['company']}: '{item['name']}' cost must be > 0")


def value_range(item: dict):
    """Retail value of the reward after applying any value cap (e.g. Starbucks 'up to $6')."""
    lo, hi, cap = item["price_low"], item["price_high"], item.get("value_cap")
    if cap is not None:
        lo, hi = min(lo, cap), min(hi, cap)
    return lo, hi


# ---------------------------------------------------------------- per-item math
def make_unit_item(item: dict, cost_key: str, units_per_dollar: float) -> dict:
    cost = item[cost_key]
    lo, hi = value_range(item)
    mid = (lo + hi) / 2
    spend = cost / units_per_dollar          # $ of spend needed to earn this reward
    cap = item.get("value_cap")
    return {
        "name": item["name"],
        "category": item["category"],
        "basket_roles": item.get("basket_roles", []),
        "cost": cost,
        "value": tri(lo, mid, hi),
        "cents_per_unit": tri(*(v / cost * 100 for v in (lo, mid, hi))),
        "spend_required": spend,
        "return_pct": tri(*(v / spend * 100 for v in (lo, mid, hi))),
        "price_capped": bool(cap is not None and item["price_high"] > cap),
        "in_aggregate": True,
    }


# ---------------------------------------------------------------- aggregates
def aggregate(items: list[dict]) -> dict:
    rows = [i for i in items if i.get("in_aggregate", True)]
    mids = [i["return_pct"]["mid"] for i in rows]
    lows = [i["return_pct"]["low"] for i in rows]
    highs = [i["return_pct"]["high"] for i in rows]
    pooled = lows + highs                       # captures price-range variation even when n is tiny
    pooled_mean = statistics.fmean(pooled)
    best = max(rows, key=lambda i: i["return_pct"]["mid"])
    worst = min(rows, key=lambda i: i["return_pct"]["mid"])
    cpus = [i["cents_per_unit"]["mid"] for i in rows if i.get("cents_per_unit")]
    return {
        "n": len(rows),
        "mean": statistics.fmean(mids),
        "median": statistics.median(mids),
        "median_low": statistics.median(lows),
        "median_high": statistics.median(highs),
        "min": min(mids),
        "max": max(mids),
        "stdev": statistics.stdev(mids) if len(mids) > 1 else 0.0,
        "spread_ratio": (max(mids) / min(mids)) if min(mids) > 0 else None,
        "consistency_cv": (statistics.pstdev(pooled) / pooled_mean) if pooled_mean > 0 else None,
        "best_item": best["name"],
        "worst_item": worst["name"],
        "median_cents_per_unit": statistics.median(cpus) if cpus else None,
        "low_sample": len(rows) < 3,
    }


def by_category(items: list[dict]) -> dict:
    cats: dict[str, list[float]] = {}
    for i in items:
        if i.get("in_aggregate", True):
            cats.setdefault(i["category"], []).append(i["return_pct"]["mid"])
    return {c: {"n": len(v), "mean_return_pct": statistics.fmean(v)} for c, v in cats.items()}


def basket(items: list[dict]) -> dict:
    roles: dict[str, list[float]] = {}
    for i in items:
        if i.get("in_aggregate", True):
            for r in i.get("basket_roles", []):
                roles.setdefault(r, []).append(i["return_pct"]["mid"])
    return {r: statistics.fmean(v) for r, v in roles.items()}


def spend_metrics(items: list[dict]) -> dict:
    rows = [i for i in items if i.get("in_aggregate", True)]
    drink = [i["spend_required"] for i in rows if "drip_coffee" in i.get("basket_roles", [])]
    return {
        "spend_to_first_reward": min(i["spend_required"] for i in rows),
        "spend_to_first_drink": min(drink) if drink else None,
    }


# ---------------------------------------------------------------- result contract
def assemble(cfg: dict, items: list[dict], earn: dict, scenarios: dict, flags: dict, extra=None) -> dict:
    result = {
        "schema_version": SCHEMA_VERSION,
        "company": cfg["company"],
        "program_name": cfg["program_name"],
        "program_type": cfg["program_type"],
        "currency": cfg["currency"],
        "last_verified": str(cfg["last_verified"]),
        "source_urls": cfg.get("source_urls", []),
        "region_note": cfg.get("region_note"),
        "headline_scenario": "base",
        "earn": {**earn, **spend_metrics(items)},
        "items": items,
        "aggregates": aggregate(items),
        "by_category": by_category(items),
        "basket": basket(items),
        "scenarios": scenarios,
        "flags": flags,
    }
    if extra:
        result.update(extra)
    return result


def build_unit_program(cfg: dict, cost_key: str, base_upd: float, scenario_upd: list[dict],
                       earn_extra: dict | None = None) -> dict:
    """Points or stamps program. `*_upd` = units earned per dollar of spend."""
    validate_redeemables(cfg, cost_key)
    items = [make_unit_item(r, cost_key, base_upd) for r in cfg["redeemables"]]

    scenarios = {}
    for name, upd, note in [("base", base_upd, "Entry-level earn rate")] + [
        (s["name"], s["upd"], s.get("note", "")) for s in scenario_upd
    ]:
        alt = [make_unit_item(r, cost_key, upd) for r in cfg["redeemables"]]
        agg, sp = aggregate(alt), spend_metrics(alt)
        scenarios[name] = {
            "units_per_dollar": upd, "note": note,
            "median_return_pct": agg["median"], "max_return_pct": agg["max"],
            "spend_to_first_drink": sp["spend_to_first_drink"],
        }

    earn_cfg = cfg["earn"]
    earn = {
        "units_per_dollar": base_upd,
        "dollars_per_100_units": 100 / base_upd,
        "expiration_months": earn_cfg.get("expiration_months"),
        "expiration_note": earn_cfg.get("expiration_note"),
        **(earn_extra or {}),
    }
    flags = {
        "n_redemption_levels": len({i["cost"] for i in items}),
        "has_status_tiers": bool(earn_cfg.get("status_tiers")),
        "has_expiration": earn_cfg.get("expiration_months") is not None,
        "value_model": "capped_fixed_value" if any(i["price_capped"] for i in items) or
                       any(r.get("value_cap") for r in cfg["redeemables"]) else "item_price",
    }
    return assemble(cfg, items, earn, scenarios, flags)


# ---------------------------------------------------------------- IO / CLI
def write_result(result: dict, out_dir=OUT_DIR) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = result["company"].lower().replace(" ", "_")
    path = out_dir / f"{slug}_metrics.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return path


def print_summary(result: dict) -> None:
    a, e = result["aggregates"], result["earn"]
    print(f"\n=== {result['company']} - {result['program_name']} ({result['program_type']}) ===")
    print(f"{'item':44s}{'cost':>6s}{'c/unit':>8s}{'spend$':>8s}{'ret% lo':>9s}{'mid':>7s}{'hi':>7s}")
    for i in result["items"]:
        if not i.get("in_aggregate", True):
            continue
        cpu = f"{i['cents_per_unit']['mid']:.2f}" if i.get("cents_per_unit") else "-"
        cost = f"{i['cost']:g}" if i.get("cost") is not None else "-"
        r = i["return_pct"]
        print(f"{i['name'][:43]:44s}{cost:>6s}{cpu:>8s}{i['spend_required']:>8.1f}"
              f"{r['low']:>9.1f}{r['mid']:>7.1f}{r['high']:>7.1f}")
    print(f"median return {a['median']:.1f}% | best {a['max']:.1f}% ({a['best_item']}) | "
          f"worst {a['min']:.1f}% ({a['worst_item']}) | n={a['n']}")
    print(f"spend to first drink: ${e['spend_to_first_drink']}" if e["spend_to_first_drink"] else "")


def run_company(slug: str, build, yaml_path=None, out_dir=OUT_DIR, quiet=False) -> dict:
    cfg = load_yaml(yaml_path or DATA_DIR / f"{slug}.yaml")
    result = build(cfg)
    path = write_result(result, out_dir)
    if not quiet:
        print_summary(result)
        print(f"-> wrote {path}")
    return result


def cli(slug: str, build) -> None:
    ap = argparse.ArgumentParser(description=f"Compute standard reward metrics for {slug}")
    ap.add_argument("--yaml", default=None, help="override input YAML path")
    ap.add_argument("--out-dir", default=OUT_DIR)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    run_company(slug, build, a.yaml, a.out_dir, a.quiet)
