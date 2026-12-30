"""Dunkin' Rewards: 10 pts/$ base, 12 pts/$ Boosted, 8 fixed redemption tiers.

Quirk handled: no value cap - the reward is the actual item, so value = menu price
range. Points expire 12 months after earn month (penalised in compare.py).
Run:  python -m companies.dunkin
"""
from .base import build_unit_program, cli, run_company

SLUG = "dunkin"


def build(cfg: dict) -> dict:
    earn = cfg["earn"]
    scenarios = [{"name": s["name"], "upd": s["points_per_dollar"], "note": s.get("note", "")}
                 for s in earn.get("scenarios", [])]
    return build_unit_program(cfg, "points", earn["points_per_dollar"], scenarios)


def run(**kw):
    return run_company(SLUG, build, **kw)


if __name__ == "__main__":
    cli(SLUG, build)
