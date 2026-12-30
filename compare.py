"""Compare standard per-company results, rank them, and build the dashboard.

Usage:
    python compare.py --run                      # re-run all company scripts first
    python compare.py                            # use existing output/*_metrics.json

Only points/stamps programs are compared. The Blank Street subscription model
lives in archive/ (move it back into companies/ and data/ to revisit it).
"""
from __future__ import annotations

import argparse
import json
import statistics
from datetime import date
from pathlib import Path

from companies.base import OUT_DIR, ROOT, load_yaml

# key -> (label, higher_is_better)
METRICS = {
    "headline":      ("Median effective return %", True),
    "best_case":     ("Best single redemption %", True),
    "consistency":   ("Variability (CV, lower = steadier)", False),
    "accessibility": ("Spend to first free drink ($)", False),
    "like_for_like": ("Standard-basket return %", True),
}
COMPANY_MODULES = ["starbucks", "dunkin", "cafe_nero"]   # points + stamps programs only


def load_results(out_dir: Path, exclude_types: set[str]) -> list[dict]:
    res = [json.loads(p.read_text()) for p in sorted(out_dir.glob("*_metrics.json"))]
    return [r for r in res if r["program_type"] not in exclude_types]


def common_roles(results: list[dict]) -> list[str]:
    sets = [set(r["basket"]) for r in results]
    return sorted(set.intersection(*sets)) if sets else []


def extract_metrics(r: dict, roles: list[str]) -> dict:
    a, e = r["aggregates"], r["earn"]
    return {
        "headline": a["median"],
        "best_case": a["max"],
        "consistency": a["consistency_cv"],
        "accessibility": e["spend_to_first_drink"] if e["spend_to_first_drink"] is not None else e["spend_to_first_reward"],
        "like_for_like": statistics.fmean(r["basket"][x] for x in roles) if roles else None,
    }


def normalize(metrics: dict[str, dict]) -> dict[str, dict]:
    """Min-max to 0-100 per metric (100 = best). Missing values stay None."""
    scores = {c: {} for c in metrics}
    for key, (_, higher) in METRICS.items():
        vals = {c: m[key] for c, m in metrics.items() if m.get(key) is not None}
        if not vals:
            continue
        lo, hi = min(vals.values()), max(vals.values())
        for c, v in vals.items():
            s = 100.0 if hi == lo else (v - lo) / (hi - lo) * 100
            scores[c][key] = s if higher else 100 - s
    return scores


def expiration_penalty(months, rules) -> float:
    if months is None:
        return 0.0
    for rule in sorted(rules, key=lambda r: r["max_months"]):
        if months <= rule["max_months"]:
            return float(rule["penalty"])
    return 0.0


def composite(scores, weights, results, rules) -> dict[str, float]:
    out = {}
    for r in results:
        c, s = r["company"], scores[r["company"]]
        used = {k: w for k, w in weights.items() if w > 0 and s.get(k) is not None}
        tot = sum(used.values())
        base = sum(s[k] * w / tot for k, w in used.items()) if tot else 0.0
        out[c] = base - expiration_penalty(r["earn"]["expiration_months"], rules)
    return out


def ranks(values: dict[str, float], higher=True) -> dict[str, int]:
    order = sorted((c for c, v in values.items() if v is not None), key=lambda c: values[c], reverse=higher)
    return {c: i + 1 for i, c in enumerate(order)}


def build_comparison(results: list[dict], cfg: dict) -> dict:
    roles = common_roles(results)
    metrics = {r["company"]: extract_metrics(r, roles) for r in results}
    scores = normalize(metrics)
    comp = composite(scores, cfg["weights"], results, cfg["expiration_penalty"])
    overall = ranks(comp)
    per_metric = {k: ranks({c: m[k] for c, m in metrics.items()}, higher) for k, (_, higher) in METRICS.items()}

    sens = {}
    for name, w in cfg["sensitivity_presets"].items():
        sens[name] = ranks(composite(scores, w, results, cfg["expiration_penalty"]))
    sens["default_weights"] = overall

    ranking = []
    for r in sorted(results, key=lambda r: overall[r["company"]]):
        c = r["company"]
        rks = [sens[p][c] for p in sens]
        ranking.append({
            "company": c, "program_type": r["program_type"], "rank": overall[c],
            "composite": comp[c], "metrics": metrics[c], "scores": scores[c],
            "metric_ranks": {k: per_metric[k][c] for k in METRICS},
            "rank_range": [min(rks), max(rks)],
            "expiration_months": r["earn"]["expiration_months"],
            "last_verified": r["last_verified"],
            "low_sample": r["aggregates"]["low_sample"],
            "best_item": r["aggregates"]["best_item"], "worst_item": r["aggregates"]["worst_item"],
        })

    return {
        "generated": date.today().isoformat(),
        "weights": cfg["weights"],
        "metric_labels": {k: v[0] for k, v in METRICS.items()},
        "basket_roles_used": roles,
        "ranking": ranking,
        "sensitivity": sens,
        "scenarios": {r["company"]: r["scenarios"] for r in results},
        "categories": {r["company"]: r["by_category"] for r in results},
        "items": [
            {"company": r["company"], "name": i["name"], "category": i["category"], "cost": i["cost"],
             "cents_per_unit": i["cents_per_unit"], "spend": i["spend_required"], "return_pct": i["return_pct"],
             "in_aggregate": i.get("in_aggregate", True)}
            for r in results for i in r["items"]
        ],
        "notes": [
            "Rewards are valued at typical menu prices, which vary by store.",
            "Cafe Nero stamps are converted to points-style units using an assumed average drink price.",
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="re-run every company script first")
    ap.add_argument("--out-dir", default=OUT_DIR, type=Path)
    ap.add_argument("--weights", default=ROOT / "weights.yaml", type=Path)
    ap.add_argument("--exclude-type", action="append", default=["subscription"], help="program types to drop (default: subscription)")
    ap.add_argument("--no-dashboard", action="store_true")
    a = ap.parse_args()

    if a.run:
        import importlib
        for m in COMPANY_MODULES:
            importlib.import_module(f"companies.{m}").run(out_dir=a.out_dir, quiet=True)

    results = load_results(a.out_dir, set(a.exclude_type))
    if len(results) < 2:
        raise SystemExit("Need at least 2 results in output/. Run with --run.")
    comparison = build_comparison(results, load_yaml(a.weights))
    (a.out_dir / "comparison.json").write_text(json.dumps(comparison, indent=2))

    print(f"\n{'#':>2} {'Company':14s}{'Score':>7s}  " + "".join(f"{k:>14s}" for k in METRICS) + "   rank range")
    for r in comparison["ranking"]:
        m = r["metrics"]
        cells = "".join(f"{(m[k] if m[k] is not None else float('nan')):>14.2f}" for k in METRICS)
        print(f"{r['rank']:>2} {r['company']:14s}{r['composite']:>7.1f}  {cells}   {r['rank_range'][0]}-{r['rank_range'][1]}")
    print(f"\nbasket roles used: {comparison['basket_roles_used']}")

    if not a.no_dashboard:
        from dashboard.build import render
        path = render(comparison)
        print(f"dashboard -> {path}")


if __name__ == "__main__":
    main()
