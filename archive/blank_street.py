"""Blank Street Regulars: a weekly SUBSCRIPTION, not points.

Quirk handled: there is no 'cost per point'. We model each plan at several usage
levels (drinks/week). To stay comparable with points programs:
    effective return % = savings / retail value = (n * price - weekly_fee) / (n * price)
i.e. the fraction of your retail spend the program gives back. It can be negative
at low usage (you overpay) - that is a real feature of subscriptions.
Headline aggregates use only `reference_usage_per_week`; other usage levels are
reported as scenarios. Taxes and the 20% pastry/merch discount are ignored.
Run:  python -m companies.blank_street
"""
import statistics

from .base import aggregate, assemble, cli, run_company, tri

SLUG = "blank_street"


def build(cfg: dict) -> dict:
    cap = cfg["max_drinks_per_week"]
    ref = cfg["reference_usage_per_week"]
    usages = cfg["usage_scenarios"]

    def ret(n, price, fee):
        retail = n * price
        return (retail - fee) / retail * 100

    items, breakevens = [], []
    for plan in cfg["plans"]:
        lo, hi = plan["drink_price_low"], plan["drink_price_high"]
        mid, fee = (lo + hi) / 2, plan["weekly_fee"]
        breakevens.append({"plan": plan["name"], "weekly_fee": fee,
                           "breakeven_drinks_per_week": tri(fee / hi, fee / mid, fee / lo)})
        for u in usages:
            n = min(u, cap)
            items.append({
                "name": f"{plan['name']} @ {n}/wk",
                "category": plan["category"],
                "basket_roles": plan.get("basket_roles", []),
                "usage_per_week": n,
                "cost": None,
                "value": tri(n * lo, n * mid, n * hi),                # weekly retail value received
                "cents_per_unit": None,
                "spend_required": fee,                                 # you pay the weekly fee
                "return_pct": tri(ret(n, lo, fee), ret(n, mid, fee), ret(n, hi, fee)),
                "price_capped": False,
                "in_aggregate": n == ref,
            })

    scenarios = {"base": None}
    for u in usages:
        rows = [i for i in items if i["usage_per_week"] == min(u, cap)]
        mids = [i["return_pct"]["mid"] for i in rows]
        scenarios[f"{u}_drinks_per_week"] = {
            "units_per_dollar": None, "note": f"{u} drinks/week",
            "median_return_pct": statistics.median(mids), "max_return_pct": max(mids),
            "spend_to_first_drink": min(p["weekly_fee"] for p in cfg["plans"]),
        }
    scenarios["base"] = scenarios[f"{ref}_drinks_per_week"] | {"note": f"Reference usage: {ref} drinks/week"}

    earn = {"units_per_dollar": None, "dollars_per_100_units": None,
            "expiration_months": cfg["earn"].get("expiration_months"),
            "expiration_note": cfg["earn"].get("expiration_note"),
            "reference_usage_per_week": ref}
    flags = {"n_redemption_levels": len(cfg["plans"]), "has_status_tiers": False,
             "has_expiration": False, "value_model": "subscription"}
    return assemble(cfg, items, earn, scenarios, flags, extra={"plans": breakevens})


def run(**kw):
    return run_company(SLUG, build, **kw)


if __name__ == "__main__":
    cli(SLUG, build)
