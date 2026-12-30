"""Starbucks Rewards: tiered Star redemptions with a fixed 'up to $X' value cap.

Quirk handled: each reward is worth min(item price, cap), so a $9 latte redeemed
at the 200-Star level still counts as $9, but a $12 drink would count as $10.
Status-tier earn rates (Gold/Reserve/reload strategy) become extra scenarios.
Run:  python -m companies.starbucks
"""
from .base import build_unit_program, cli, run_company

SLUG = "starbucks"


def build(cfg: dict) -> dict:
    earn = cfg["earn"]
    scenarios = [{"name": s["name"], "upd": s["points_per_dollar"], "note": s.get("note", "")}
                 for s in earn.get("scenarios", [])]
    return build_unit_program(cfg, "points", earn["points_per_dollar"], scenarios)


def run(**kw):
    return run_company(SLUG, build, **kw)


if __name__ == "__main__":
    cli(SLUG, build)
