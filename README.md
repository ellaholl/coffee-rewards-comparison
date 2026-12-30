# New England coffee rewards comparison

**Dashboard:** https://ellaholl.com/coffee-rewards-comparison/ · **Write-up:** https://ellaholl.com/projects/coffee-rewards-comparison/

Compares Starbucks, Dunkin' and Cafe Nero (stamps are treated as a form of points) on one metric:

    effective return % = retail value of the reward / spend needed to earn it x 100

## Run
    pip install -r requirements.txt
    python compare.py --run        # runs all company scripts, ranks, builds dashboard
    python -m companies.dunkin     # one company -> output/dunkin_metrics.json
    open docs/index.html      # plain HTML + inline SVG, no JavaScript or internet needed (font falls back offline)

## Layout
    data/*.yaml          known point tables + price ranges (edit these)
    weights.yaml         composite weights, expiration penalty, sensitivity presets
    companies/base.py    shared math + the standard result JSON contract
    companies/<name>.py  one script per company (handles that program's quirks)
    compare.py           ranks companies, writes output/comparison.json
    dashboard/           template.html + build.py, which writes docs/index.html
    docs/                the finished dashboard; GitHub Pages serves this folder
    archive/             Blank Street subscription model (excluded: not a points system), older data and older dashboards

## Adding a company
Copy data/dunkin.yaml, edit it, copy companies/dunkin.py, add the module name to COMPANY_MODULES in compare.py.

## Sources and prices
Program rules were checked on 2026-12-29; each YAML lists its sources. Menu prices are estimated ranges, because they
vary by store. The Cafe Nero stamp-to-dollar conversion depends on `avg_qualifying_drink_price`.
The data from 2026-10-25 is kept in archive/data-2026-10-25/.

## Publishing
Settings > Pages > Deploy from a branch > `main`, `/docs`. Then each push updates the live dashboard.

Built with AI coding tools, which wrote most of the code.
