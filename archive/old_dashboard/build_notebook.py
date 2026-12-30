"""Render the comparison dict into ONE static HTML file.

Everything (tables AND charts) is written by Python as plain HTML + inline SVG, so the
page needs no JavaScript and no network access to show data.
"""
from __future__ import annotations

import html
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAL = {"tangerine": "#F08C21", "butter": "#F2D88F", "blush": "#E36888", "sea": "#6698CC", "matcha": "#B4B534"}
BY_NAME = {"Starbucks": PAL["matcha"], "Dunkin": PAL["tangerine"], "Cafe Nero": PAL["sea"]}
SPARE = [PAL["blush"], PAL["butter"]]
INK, LINE = "#2B2420", "#EBE3D0"


def e(x) -> str:
    return html.escape(str(x))


def f(v, d=1) -> str:
    return "–" if v is None else f"{v:.{d}f}"


def nice_axis(vmax: float):
    """Return (top, step) for a 0-based axis with ~4 gridlines."""
    vmax = max(vmax, 1e-9)
    raw = vmax / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if raw <= m * mag)
    top = math.ceil(vmax / step - 1e-9) * step
    return top, step


def fmt_tick(v: float) -> str:
    return f"{v:g}" if abs(v - round(v)) > 1e-9 else str(int(round(v)))


class Chart:
    """Tiny SVG frame with a y axis (and optional x value axis)."""

    def __init__(self, w=520, h=300, l=48, r=14, t=14, b=40, ytop=1.0, ystep=0.25, xtop=None, xstep=None, ylabel=""):
        self.w, self.h, self.l, self.r, self.t, self.b = w, h, l, r, t, b
        self.ytop, self.xtop = ytop, xtop
        self.parts: list[str] = []
        for i in range(int(round(ytop / ystep)) + 1):
            v = i * ystep
            y = self.y(v)
            self.parts.append(f'<line x1="{l}" x2="{w - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{LINE}"/>'
                              f'<text x="{l - 8}" y="{y + 4:.1f}" text-anchor="end">{fmt_tick(v)}</text>')
        if xtop:
            for i in range(int(round(xtop / xstep)) + 1):
                v = i * xstep
                x = self.x(v)
                self.parts.append(f'<line y1="{t}" y2="{h - b}" x1="{x:.1f}" x2="{x:.1f}" stroke="{LINE}"/>'
                                  f'<text x="{x:.1f}" y="{h - b + 16}" text-anchor="middle">{fmt_tick(v)}</text>')
        if ylabel:
            self.parts.append(f'<text x="12" y="{t + 4}" text-anchor="start" style="font-size:10px">{e(ylabel)}</text>')

    def y(self, v):
        return self.t + (self.h - self.t - self.b) * (1 - v / self.ytop)

    def x(self, v):
        return self.l + (self.w - self.l - self.r) * v / self.xtop

    def add(self, s: str):
        self.parts.append(s)

    def svg(self) -> str:
        return f'<svg viewBox="0 0 {self.w} {self.h}" role="img">' + "".join(self.parts) + "</svg>"


def render(comparison: dict, out_path: Path | None = None) -> Path:
    D = comparison
    rank = D["ranking"]
    names = [r["company"] for r in rank]
    spare = iter(SPARE * 5)
    COL = {n: BY_NAME.get(n) or next(spare) for n in names}
    dot = lambda n: f'<span class="dot" style="background:{COL[n]}"></span>'
    agg_items = {n: [i for i in D["items"] if i["company"] == n and i["in_aggregate"]] for n in names}
    med = lambda n, k: statistics.median(i["return_pct"][k] for i in agg_items[n])

    top, last = rank[0], rank[-1]
    lead = (f"<b>{e(top['company'])}</b> returns the most per dollar spent, with a median of "
            f"<b>{f(top['metrics']['headline'])}%</b>; {e(last['company'])} returns the least at "
            f"{f(last['metrics']['headline'])}%. Return is the reward’s retail value divided by the spend needed "
            f"to earn it. <span class=\"sm\">Generated {e(D['generated'])}.</span>")

    tiles = "".join(
        f'<div class="tile" style="background:{COL[r["company"]]}"><div><div class="rk">#{r["rank"]} · score {f(r["composite"], 0)}</div>'
        f'<div class="nm">{e(r["company"])}</div></div><div><div class="big">{f(r["metrics"]["headline"])}%</div>'
        f'<div class="cap">median return<br>best: {e(r["best_item"])}</div></div></div>' for r in rank)

    # ---- ranking table
    mk = list(D["metric_labels"])
    rank_tbl = ('<tr><th>#</th><th class="l">Company</th><th class="l">Type</th><th>Score</th>'
                + "".join(f"<th>{e(D['metric_labels'][k])}</th>" for k in mk) + "<th>Rank range*</th></tr>"
                + "".join(
                    f'<tr><td><b>{r["rank"]}</b></td><td class="l">{dot(r["company"])}<b>{e(r["company"])}</b></td>'
                    f'<td class="l">{e(r["program_type"])}</td><td><b>{f(r["composite"])}</b></td>'
                    + "".join(f'<td>{f(r["metrics"][k], 2 if k == "consistency" else 1)} <span class="sm">#{r["metric_ranks"][k]}</span></td>' for k in mk)
                    + f'<td>{r["rank_range"][0]}–{r["rank_range"][1]}</td></tr>' for r in rank))
    rank_note = "*Best-to-worst rank across all weight presets. " + " ".join(D["notes"])

    legend = '<div class="legend">' + "".join(f"<span>{dot(n)}{e(n)}</span>" for n in names) + "</div>"

    # ---- chart 1: median return bars + price-range whiskers
    vmax = max(med(n, "high") for n in names) * 1.15
    ytop, ystep = nice_axis(vmax)
    c = Chart(ytop=ytop, ystep=ystep)
    slot = (c.w - c.l - c.r) / len(names)
    bw = min(slot * 0.5, 90)
    for i, n in enumerate(names):
        cx = c.l + slot * (i + .5)
        v, lo, hi = rank[i]["metrics"]["headline"], med(n, "low"), med(n, "high")
        c.add(f'<rect x="{cx - bw / 2:.1f}" y="{c.y(v):.1f}" width="{bw:.1f}" height="{c.y(0) - c.y(v):.1f}" rx="5" fill="{COL[n]}">'
              f'<title>{e(n)}: {f(v)}% (price range {f(lo)}–{f(hi)}%)</title></rect>'
              f'<line x1="{cx}" x2="{cx}" y1="{c.y(lo):.1f}" y2="{c.y(hi):.1f}" stroke="{INK}" stroke-width="1.5"/>'
              f'<line x1="{cx - 6}" x2="{cx + 6}" y1="{c.y(lo):.1f}" y2="{c.y(lo):.1f}" stroke="{INK}" stroke-width="1.5"/>'
              f'<line x1="{cx - 6}" x2="{cx + 6}" y1="{c.y(hi):.1f}" y2="{c.y(hi):.1f}" stroke="{INK}" stroke-width="1.5"/>'
              f'<text class="v" x="{cx}" y="{c.y(hi) - 7:.1f}" text-anchor="middle">{f(v)}%</text>'
              f'<text class="nm" x="{cx}" y="{c.h - c.b + 20}" text-anchor="middle">{e(n)}</text>')
    chart_bar = c.svg()

    # ---- chart 2: every reward as a dot (strip plot) with median tick
    vmax = max(i["return_pct"]["mid"] for n in names for i in agg_items[n]) * 1.15
    ytop, ystep = nice_axis(vmax)
    c = Chart(ytop=ytop, ystep=ystep)
    for k, n in enumerate(names):
        cx = c.l + slot * (k + .5)
        rows = sorted(agg_items[n], key=lambda i: i["return_pct"]["mid"])
        for j, it in enumerate(rows):
            dx = ((j % 3) - 1) * 14
            c.add(f'<circle cx="{cx + dx:.1f}" cy="{c.y(it["return_pct"]["mid"]):.1f}" r="6" fill="{COL[n]}" stroke="{INK}" stroke-width="1">'
                  f'<title>{e(it["name"])}: {f(it["return_pct"]["mid"])}%</title></circle>')
        m = statistics.median(i["return_pct"]["mid"] for i in rows)
        c.add(f'<line x1="{cx - 34}" x2="{cx + 34}" y1="{c.y(m):.1f}" y2="{c.y(m):.1f}" stroke="{INK}" stroke-width="2"/>'
              f'<text class="nm" x="{cx}" y="{c.h - c.b + 20}" text-anchor="middle">{e(n)}</text>')
    chart_strip = c.svg()

    # ---- chart 3: category heatmap (HTML table)
    cats = sorted({k for n in names for k in D["categories"][n]})
    allv = [D["categories"][n][k]["mean_return_pct"] for n in names for k in D["categories"][n]]
    lo_v, hi_v = min(allv), max(allv)

    def shade(v):
        t = 0 if hi_v == lo_v else (v - lo_v) / (hi_v - lo_v)
        a, b = (0xFB, 0xEF, 0xD0), (0xE3, 0x68, 0x88)
        return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))

    heat = ('<table class="hm"><tr><th class="l"></th>' + "".join(f"<th>{e(n)}</th>" for n in names) + "</tr>"
            + "".join(f'<tr><td class="l">{e(k.replace("_", " "))}</td>' + "".join(
                (f'<td style="background:{shade(D["categories"][n][k]["mean_return_pct"])}">{f(D["categories"][n][k]["mean_return_pct"])}%</td>'
                 if k in D["categories"][n] else '<td style="background:#F6F1E4;color:#B8AE9C">–</td>') for n in names) + "</tr>"
                for k in cats) + "</table>")

    # ---- chart 4: accessibility vs return scatter
    xs = [r["metrics"]["accessibility"] for r in rank]
    ys = [r["metrics"]["headline"] for r in rank]
    xtop, xstep = nice_axis(max(xs) * 1.15)
    ytop, ystep = nice_axis(max(ys) * 1.2)
    c = Chart(ytop=ytop, ystep=ystep, xtop=xtop, xstep=xstep, b=48)
    for n, x, y in zip(names, xs, ys):
        c.add(f'<circle cx="{c.x(x):.1f}" cy="{c.y(y):.1f}" r="12" fill="{COL[n]}" stroke="{INK}" stroke-width="1">'
              f'<title>{e(n)}: ${f(x)} to first free drink, {f(y)}% return</title></circle>'
              f'<text class="nm" x="{c.x(x):.1f}" y="{c.y(y) - 18:.1f}" text-anchor="middle">{e(n)}</text>')
    c.add(f'<text x="{c.w / 2}" y="{c.h - 6}" text-anchor="middle">$ spend to first free drink →</text>')
    chart_scatter = c.svg()

    # ---- chart 5: earn scenarios, grouped by scenario, colored by company
    scn = list(dict.fromkeys(s for n in names for s in D["scenarios"][n] if D["scenarios"][n][s]))
    vmax = max(D["scenarios"][n][s]["median_return_pct"] for n in names for s in scn if D["scenarios"][n].get(s)) * 1.15
    ytop, ystep = nice_axis(vmax)
    c = Chart(w=1040, h=300, ytop=ytop, ystep=ystep)
    gslot = (c.w - c.l - c.r) / len(scn)
    bw = min(gslot / (len(names) + 1), 46)
    for g, s in enumerate(scn):
        gx = c.l + gslot * g
        present = [n for n in names if D["scenarios"][n].get(s)]
        start = gx + (gslot - bw * len(present)) / 2
        for j, n in enumerate(present):
            v = D["scenarios"][n][s]["median_return_pct"]
            x = start + j * bw
            c.add(f'<rect x="{x:.1f}" y="{c.y(v):.1f}" width="{bw - 3:.1f}" height="{c.y(0) - c.y(v):.1f}" rx="4" fill="{COL[n]}">'
                  f'<title>{e(n)} – {e(s)}: {f(v)}%</title></rect>'
                  f'<text class="v" x="{x + (bw - 3) / 2:.1f}" y="{c.y(v) - 5:.1f}" text-anchor="middle">{f(v)}</text>')
        c.add(f'<text class="nm" x="{gx + gslot / 2:.1f}" y="{c.h - c.b + 20}" text-anchor="middle">{e(s.replace("_", " "))}</text>')
    chart_scen = c.svg()

    # ---- tables
    presets = list(D["sensitivity"])
    sens = ('<tr><th class="l">Company</th>' + "".join(f"<th>{e(p.replace('_', ' '))}</th>" for p in presets) + "</tr>"
            + "".join(f'<tr><td class="l">{dot(n)}{e(n)}</td>' + "".join(f"<td>{D['sensitivity'][p].get(n, '–')}</td>" for p in presets) + "</tr>" for n in names))
    items = ('<tr><th class="l">Company</th><th class="l">Reward</th><th>Cost</th><th>¢ / unit</th><th>Spend $</th><th>Return % (low / mid / high)</th></tr>'
             + "".join(
                 f'<tr><td class="l">{dot(i["company"])}{e(i["company"])}</td><td class="l">{e(i["name"])}</td><td>{i["cost"] if i["cost"] is not None else "–"}</td>'
                 f'<td>{f(i["cents_per_unit"]["mid"], 2) if i["cents_per_unit"] else "–"}</td><td>{f(i["spend"])}</td>'
                 f'<td>{f(i["return_pct"]["low"])} / <b>{f(i["return_pct"]["mid"])}</b> / {f(i["return_pct"]["high"])}</td></tr>' for i in D["items"]))
    fresh = "".join(
        f'<div>{dot(r["company"])}<b>{e(r["company"])}</b><span class="chip">verified {e(r["last_verified"])}</span>'
        + ('<span class="chip warn">small sample</span>' if r["low_sample"] else "")
        + (f'<ul class="todo">{"".join(f"<li>{e(x)}</li>" for x in r["needs_verification"])}</ul>' if r["needs_verification"] else '<div style="height:14px"></div>')
        + "</div>" for r in rank)

    body = f"""
<div class="hero"><h1>Coffee rewards, compared</h1><p>{lead}</p></div>
<div class="tiles">{tiles}</div>

<h2 id="ranking">Ranking</h2>
<div class="card"><table>{rank_tbl}</table><p class="note">{e(rank_note)}</p></div>

<h2 id="returns">Returns</h2>
{legend}
<div class="grid">
  <div class="card"><h3>Median return % <span class="sm">(whiskers = price range)</span></h3>{chart_bar}</div>
  <div class="card"><h3>Return by reward <span class="sm">(dot = one reward, line = median)</span></h3>{chart_strip}</div>
  <div class="card"><h3>Mean return by category</h3>{heat}</div>
  <div class="card"><h3>Time to a free drink vs return</h3>{chart_scatter}</div>
</div>
<div class="card"><h3>Median return % by earn scenario <span class="sm">(status tiers, boosts, reload)</span></h3>{chart_scen}</div>

<h2 id="weights">Rank under different weightings</h2>
<div class="card"><table>{sens}</table></div>

<h2 id="rewards">All rewards</h2>
<div class="card"><table>{items}</table></div>

<h2 id="checks">Data checks</h2>
<div class="card">{fresh}</div>
"""
    template = (HERE / "template.html").read_text(encoding="utf-8")
    out_path = out_path or HERE / "index.html"
    announce = f"{' · '.join(names)} · New England edition · menu prices are estimates"
    page = template.replace("<!--ANNOUNCE-->", e(announce)).replace("<!--BODY-->", body)
    out_path.write_text(page, encoding="utf-8")
    return out_path
