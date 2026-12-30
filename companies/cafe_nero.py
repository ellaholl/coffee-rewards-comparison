"""Cafe Nero: stamp card (N stamps -> one free barista-made drink).

Quirk handled: stamps are converted to a points-like currency using an ASSUMED
average qualifying drink price:
    units_per_dollar = stamps_per_drink / avg_qualifying_drink_price
so the same math as points programs applies. The result is very sensitive to that
assumption - change it in data/cafe_nero.yaml.
Run:  python -m companies.cafe_nero
"""
from .base import build_unit_program, cli, run_company

SLUG = "cafe_nero"


def build(cfg: dict) -> dict:
    earn = cfg["earn"]
    avg = earn["avg_qualifying_drink_price"]
    base = earn["stamps_per_qualifying_drink"] / avg
    scenarios = [{"name": s["name"], "upd": s["stamps_per_qualifying_drink"] / avg, "note": s.get("note", "")}
                 for s in earn.get("scenarios", [])]
    return build_unit_program(cfg, "stamps", base, scenarios,
                              earn_extra={"avg_qualifying_drink_price": avg, "assumption": "stamp->$ conversion"})


def run(**kw):
    return run_company(SLUG, build, **kw)


if __name__ == "__main__":
    cli(SLUG, build)
