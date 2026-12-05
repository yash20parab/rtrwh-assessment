"""Compare app output with hand calculations for the sample sites (hypothesis H1).

Usage:  python scripts/validate_manual.py [--tolerance 0.5] [--csv validation/sample_sites.csv]

The manual_* columns were worked out by hand (see manual_note). The script prints the
percentage deviation per site, writes validation/validation_report.csv and exits 1 if
any site is outside the tolerance (percent). Replace the sample rows with your own
surveyed buildings for the real comparison.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import engine  # noqa: E402


def pct_dev(app: float, manual: float) -> float:
    if manual == 0:
        return 0.0 if abs(app) < 1e-9 else float("inf")
    return abs(app - manual) / abs(manual) * 100.0


def run(csv_path: Path, tolerance: float) -> tuple[list[dict], bool]:
    rules = engine.load_rules()
    rows, all_ok = [], True
    with open(csv_path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            site = engine.SiteInput(
                roof_area_m2=float(r["roof_area_m2"]),
                rainfall={"annual_mm": float(r["annual_rainfall_mm"]), "monthly_mm": [1] * 12},
                runoff_coefficient=float(r["runoff_coefficient"]),
                persons=int(r["persons"]), lpcd=float(r["lpcd"]),
            )
            res = engine.assess(site, rules)
            g_app, d_app = res["runoff"]["gross_m3_per_year"], res["demand"]["annual_m3"]
            g_dev = pct_dev(g_app, float(r["manual_gross_m3"]))
            d_dev = pct_dev(d_app, float(r["manual_demand_m3"]))
            ok = g_dev <= tolerance and d_dev <= tolerance
            all_ok &= ok
            rows.append({"site": r["site"], "manual_gross_m3": r["manual_gross_m3"], "app_gross_m3": g_app,
                         "gross_dev_pct": round(g_dev, 3), "manual_demand_m3": r["manual_demand_m3"],
                         "app_demand_m3": d_app, "demand_dev_pct": round(d_dev, 3), "within_tolerance": ok})
    return rows, all_ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=ROOT / "validation" / "sample_sites.csv")
    ap.add_argument("--tolerance", type=float, default=0.5, help="allowed deviation in percent")
    a = ap.parse_args()
    rows, ok = run(a.csv, a.tolerance)
    out = ROOT / "validation" / "validation_report.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['site']:<32} gross {r['manual_gross_m3']:>7} vs {r['app_gross_m3']:>8}  ({r['gross_dev_pct']}%)   "
              f"demand {r['manual_demand_m3']:>8} vs {r['app_demand_m3']:>8}  ({r['demand_dev_pct']}%)  "
              f"{'OK' if r['within_tolerance'] else 'OUT'}")
    print(f"\nTolerance {a.tolerance}% -> {'ALL WITHIN TOLERANCE' if ok else 'SOME OUTSIDE TOLERANCE'}. Report: {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
