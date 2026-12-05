"""Printable HTML report for one assessment (save as PDF from the browser)."""
from __future__ import annotations

from html import escape as e


def _rows(pairs) -> str:
    return "".join(f"<tr><th>{e(str(k))}</th><td>{e(str(v))}</td></tr>" for k, v in pairs)


def render_report(rec: dict) -> str:
    res = rec["result"]
    inp, rain, run, dem = res["inputs"], res["rainfall"], res["runoff"], res["demand"]
    rec_ = res["recommendation"]
    flow = rec_["annual_flow_m3"]

    comps = ""
    for c in rec_["components"]:
        lines = "".join(f"<li>{e(s)}</li>" for s in c["spec"])
        comps += f"<h3>{e(c['name'])}</h3><ul>{lines}</ul>"
    if not comps:
        comps = "<p>No structure could be recommended from the inputs given.</p>"
    parts = "".join(f"<li>{e(p)}</li>" for p in rec_["common_parts"])
    parts = f"<h3>Common parts</h3><ul>{parts}</ul>" if parts else ""

    alts = ""
    for s in res["recharge"]["structures"]:
        verdict = "Feasible" if s["feasible"] else "Not feasible: " + "; ".join(s["reasons"])
        alts += f"<tr><th>{e(s['name'])}</th><td>{e(verdict)}</td></tr>"

    months = "".join(
        f"<tr><td>{e(m['month'])}</td><td>{m['rain_mm']}</td><td>{m['gross_m3']}</td><td>{m['net_m3']}</td>"
        f"<td>{m['demand_m3']}</td><td>{m['served_by_tank_m3']}</td><td>{m['overflow_m3']}</td></tr>"
        for m in res["monthly"]
    )
    notes = "".join(f"<li>{e(w)}</li>" for w in res["warnings"])
    regs = "".join(f"<li>{e(r['text'])}</li>" for r in res["regulation"])
    regs = f"<h2>Regulatory notes</h2><ul>{regs}</ul>" if regs else ""

    cov = "n/a" if dem["coverage_gross_pct"] is None else f"{dem['coverage_gross_pct']}%"
    name = rec["site_name"] or f"Assessment {rec['id']}"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RTRWH assessment - {e(name)}</title>
<style>
body{{font:14px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:#16313a;max-width:820px;margin:24px auto;padding:0 16px}}
h1{{font-size:22px;margin:0}} h2{{font-size:16px;border-bottom:2px solid #0e7490;padding-bottom:4px;margin-top:26px}}
h3{{font-size:14px;margin:14px 0 4px}} table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #cfe3e8;padding:5px 8px;text-align:left;vertical-align:top}} th{{background:#eef7f9;width:38%}}
.m th,.m td{{width:auto;text-align:right}} .m th:first-child,.m td:first-child{{text-align:left}}
.big{{background:#0e7490;color:#fff;border-radius:8px;padding:12px 16px;margin:14px 0}}
.muted{{color:#5b7780;font-size:12px}} @media print{{body{{margin:0}}.noprint{{display:none}}}}
</style></head><body>
<p class="noprint"><a href="#" onclick="window.print();return false">Print / save as PDF</a></p>
<h1>Roof top rainwater harvesting and recharge assessment</h1>
<p class="muted">{e(name)} · assessment #{rec['id']} · {e(rec['created_at'])} · rules v{e(res['rules_version'])}</p>
<div class="big"><strong>Recommendation:</strong> {e(rec_['summary'])}<br>
Harvestable: {run['gross_m3_per_year']} m³/year ({run['gross_litres_per_year']:,.0f} L) · covers {cov} of stated demand</div>
<h2>Site inputs</h2><table>{_rows([
    ("Roof area", f"{inp['roof_area_m2']} m²"), ("Roof type / coefficient", f"{run['coefficient_basis']} / {run['coefficient']}"),
    ("Open space", f"{inp['open_space_m2']} m²"), ("Soil", inp['soil']), ("Water level", inp['water_level_m'] if inp['water_level_m'] is not None else "not given"),
    ("Existing well", inp['existing_well']), ("Household", f"{inp['persons']} persons × {inp['lpcd']} L/day"),
    ("Annual rainfall", f"{rain['annual_mm']} mm ({rain['source']})"),
])}</table>
<h2>Water balance (per year)</h2><table>{_rows([
    ("Gross harvest (rain × area × coefficient)", f"{flow['gross']} m³"), ("First-flush loss", f"{flow['first_flush_loss']} m³"),
    ("Net harvest", f"{flow['net']} m³"), ("Used from tank", f"{flow['used_from_tank']} m³"),
    ("To recharge", f"{flow['to_recharge']} m³"), ("Overflow / spill", f"{flow['spilled']} m³"),
    ("Annual demand", f"{dem['annual_m3']} m³"),
])}</table>
<h2>Recommended structure and size</h2>{comps}{parts}
<h2>Design basis</h2><table>{_rows([
    ("Design storm", f"{res['design_storm']['intensity_mm_hr']} mm/h for {res['design_storm']['retention_min']} min ({rain['design_intensity_basis']})"),
    ("Runoff to hold", f"{res['design_storm']['runoff_volume_m3']} m³"),
    ("Filled volume needed", f"{res['design_storm']['required_filled_volume_m3']} m³ at {res['design_storm']['void_ratio']:.0%} voids"),
])}</table>
<h2>Options considered</h2><table>{alts}</table>
<h2>Monthly balance (m³)</h2><table class="m"><tr><th>Month</th><th>Rain mm</th><th>Gross</th><th>Net</th><th>Demand</th><th>From tank</th><th>Overflow</th></tr>{months}</table>
{regs}
<h2>Notes</h2><ul>{notes}</ul>
<p class="muted">Indicative planning estimate from the project rules (NWM 2020 guidance plus stated assumptions). Confirm with a hydrogeologist or the local authority before construction.</p>
</body></html>"""
