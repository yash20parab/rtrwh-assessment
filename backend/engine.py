"""RTRWH / artificial-recharge assessment engine.

Pure Python, no web or database imports, so it can be tested directly and
checked against hand calculations.

Core relation (slides, NWM 2020):
    available runoff = rainfall x roof area x runoff coefficient

Everything else (first flush, design storm, structure sizing, tank sizing)
reads its numbers from rules.json so the norms stay editable data.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

RULES_PATH = Path(__file__).with_name("rules.json")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

SOILS = {
    "permeable": "permeable soil / shallow permeable rock",
    "impervious_top": "impervious top layer with permeable strata below",
    "hard_rock": "hard / massive rock (little shallow storage)",
}
WELLS = ("none", "dugwell", "tubewell")
PURPOSES = ("auto", "recharge", "storage", "both")
PRIORITY = ["dugwell", "pit", "trench", "trench_with_well", "tubewell"]


def load_rules(path: Path | str | None = None) -> dict:
    with open(path or RULES_PATH, encoding="utf-8") as fh:
        return json.load(fh)


@dataclass
class SiteInput:
    roof_area_m2: float
    rainfall: dict                      # annual_mm, monthly_mm[12], rain_days, ...
    roof_type: str = "rcc"
    runoff_coefficient: Optional[float] = None
    open_space_m2: float = 0.0
    persons: int = 0
    lpcd: float = 120.0
    soil: str = "permeable"
    depth_to_permeable_m: Optional[float] = None
    water_level_m: Optional[float] = None
    existing_well: str = "none"
    purpose: str = "auto"
    plot_area_m2: Optional[float] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    design_intensity_mm_hr: Optional[float] = None


# ----------------------------------------------------------------- basics
def runoff_volume_m3(rainfall_mm: float, area_m2: float, coeff: float) -> float:
    """Runoff = rainfall x area x coefficient (rainfall converted mm -> m)."""
    return rainfall_mm / 1000.0 * area_m2 * coeff


def annual_demand_m3(persons: float, lpcd: float) -> float:
    return persons * lpcd * 365.0 / 1000.0


def _r(x: float, n: int = 2) -> float:
    return round(float(x), n)


def _ceil_to(x: float, step: float) -> float:
    return math.ceil(x / step - 1e-9) * step


def _validate(site: SiteInput, rules: dict) -> None:
    if site.roof_area_m2 <= 0:
        raise ValueError("Roof area must be greater than zero")
    if site.soil not in SOILS:
        raise ValueError(f"soil must be one of {list(SOILS)}")
    if site.existing_well not in WELLS:
        raise ValueError(f"existing_well must be one of {list(WELLS)}")
    if site.purpose not in PURPOSES:
        raise ValueError(f"purpose must be one of {list(PURPOSES)}")
    if site.rainfall.get("annual_mm", 0) <= 0:
        raise ValueError("Annual rainfall must be greater than zero")
    if site.persons < 0 or site.lpcd < 0 or site.open_space_m2 < 0:
        raise ValueError("persons, lpcd and open space cannot be negative")


def runoff_coefficient(site: SiteInput, rules: dict) -> tuple[float, str]:
    rc = rules["runoff_coefficients"]
    if site.runoff_coefficient is not None:
        lo, hi = rc["override_range"]
        if not lo <= site.runoff_coefficient <= hi:
            raise ValueError(f"Runoff coefficient must be between {lo} and {hi}")
        return float(site.runoff_coefficient), "user-entered value"
    entry = rc["roof_types"].get(site.roof_type)
    if entry is None:
        raise ValueError(f"roof_type must be one of {list(rc['roof_types'])}")
    return float(entry["value"]), entry["label"]


def normalised_monthly(rain: dict) -> list[float]:
    """Monthly rainfall scaled so that it sums exactly to the annual figure."""
    annual = float(rain["annual_mm"])
    m = list(rain.get("monthly_mm") or [])
    if len(m) != 12 or sum(m) <= 0:
        m = [1.0] * 12
    s = float(sum(m))
    return [annual * x / s for x in m]


def design_intensity(site: SiteInput, rules: dict) -> tuple[float, str]:
    if site.design_intensity_mm_hr:
        return float(site.design_intensity_mm_hr), "user-entered"
    annual = float(site.rainfall["annual_mm"])
    for band in rules["design"]["design_intensity_mm_hr"]:
        if annual <= band["max_annual_mm"]:
            return float(band["value"]), "default by annual rainfall (assumption)"
    return float(rules["design"]["design_intensity_mm_hr"][-1]["value"]), "default"


# ------------------------------------------------------------ recharge side
def _size_prismatic(gross_m3: float, w: float, d: float, lmin: float, lmax: float) -> tuple[int, float]:
    """Number of identical units and length of each so that n*w*d*L >= gross volume."""
    n = max(1, math.ceil(gross_m3 / (w * d * lmax) - 1e-9))
    while True:
        length = max(lmin, gross_m3 / n / (w * d))
        length = math.ceil(length * 10 - 1e-9) / 10
        if length <= lmax + 1e-9:
            return n, length
        n += 1


def _space_reason(footprint: float, site: SiteInput) -> Optional[str]:
    if site.open_space_m2 <= 0:
        return "No open space reported for a ground-level structure"
    if footprint > site.open_space_m2:
        return f"Needs about {footprint:.1f} m2 but only {site.open_space_m2:.1f} m2 open space is available"
    return None


def _in_band(key: str, roof_area: float, rules: dict) -> bool:
    band = rules["structures"][key].get("preferred_roof_m2")
    return True if not band else band[0] <= roof_area <= band[1]


def _well_option(key: str, site: SiteInput, rules: dict, v_req: float, q_peak: float, wl_block: Optional[str]) -> dict:
    d = rules["design"]
    label = rules["structures"][key]["label"]
    reasons: list[str] = []
    if site.existing_well != key:
        reasons.append(f"No existing {'dugwell' if key == 'dugwell' else 'tubewell'} reported")
    tank_m3 = max(1.0, v_req)
    tank_area = tank_m3 / d["settling_tank_depth_m"]
    filter_area = max(1.0, q_peak / d["filter_rate_m_per_hr"])
    footprint = tank_area + filter_area
    space = _space_reason(footprint, site)
    if space and site.existing_well == key:
        reasons.append(space)
    spec = [
        f"Settling / desilting tank: {tank_m3:.1f} m3 ({tank_area:.1f} m2 plan area x {d['settling_tank_depth_m']} m deep)",
        f"Filter chamber: about {filter_area:.1f} m2 filter area (sand / gravel media)",
        "Pipe the filtered water into the existing " + ("dugwell" if key == "dugwell" else "tubewell") + " below the water level",
    ]
    notes = []
    if key == "dugwell":
        notes.append("Suits a shallow aquifer. Keep the pipe outlet below the water level to avoid disturbing the well bottom.")
    else:
        notes.append("Targets deeper aquifers. Water entering a tubewell must be well filtered and kept free of contamination.")
    return {
        "key": key, "name": label, "feasible": not reasons,
        "in_preferred_band": True, "reasons": reasons, "notes": notes,
        "dimensions": {"settling_tank_m3": _r(tank_m3), "settling_depth_m": d["settling_tank_depth_m"],
                       "filter_area_m2": _r(filter_area), "units": 1},
        "units": 1, "gross_volume_m3": _r(tank_m3), "footprint_m2": _r(footprint, 1), "spec": spec,
    }


def evaluate_structures(site: SiteInput, rules: dict, v_req: float, gross_m3: float, q_peak: float) -> list[dict]:
    d, S = rules["design"], rules["structures"]
    A = site.roof_area_m2
    wl_block = None
    if site.water_level_m is not None and site.water_level_m < d["min_water_level_m"]:
        wl_block = (f"Water table is only {site.water_level_m:g} m below ground "
                    f"(minimum {d['min_water_level_m']:g} m): recharge risks waterlogging and contamination")
    out: list[dict] = []

    # --- recharge pit
    p = S["pit"]
    w, dep = p["default"]["width_m"], p["default"]["depth_m"]
    n, length = _size_prismatic(gross_m3, w, dep, p["length_m"][0], p["length_m"][1])
    foot = n * w * length
    reasons = []
    if site.soil != "permeable":
        reasons.append(f"Needs permeable soil / shallow permeable rock; site has {SOILS[site.soil]}")
    if n > p["max_units"]:
        reasons.append(f"Would need {n} pits (practical maximum {p['max_units']}); a trench is more suitable")
    if wl_block:
        reasons.append(wl_block)
    elif site.water_level_m is not None and dep + d["pit_clearance_above_water_m"] > site.water_level_m:
        reasons.append("Pit base would be too close to the water table")
    sp = _space_reason(foot, site)
    if sp:
        reasons.append(sp)
    out.append({
        "key": "pit", "name": p["label"], "feasible": not reasons, "reasons": reasons,
        "in_preferred_band": _in_band("pit", A, rules),
        "notes": ["Fill with boulders / gravel / coarse sand layers; keep a settling chamber and filter upstream."],
        "dimensions": {"unit_width_m": w, "unit_depth_m": dep, "unit_length_m": length, "units": n},
        "units": n, "gross_volume_m3": _r(n * w * dep * length), "footprint_m2": _r(foot, 1),
        "spec": [f"{n} pit(s), each {w:g} m wide x {dep:g} m deep x {length:g} m long",
                 f"Total filled volume {n * w * dep * length:.1f} m3 (needed {gross_m3:.1f} m3 at {d['void_ratio']:.0%} voids)"],
    })

    # --- recharge trench
    t = S["trench"]
    w, dep = t["default"]["width_m"], t["default"]["depth_m"]
    n, length = _size_prismatic(gross_m3, w, dep, t["length_m"][0], t["length_m"][1])
    foot = n * w * length
    reasons = []
    if site.soil != "permeable":
        reasons.append(f"Needs permeable soil / shallow permeable rock; site has {SOILS[site.soil]}")
    if wl_block:
        reasons.append(wl_block)
    elif site.water_level_m is not None and dep + d["pit_clearance_above_water_m"] > site.water_level_m:
        reasons.append("Trench base would be too close to the water table")
    sp = _space_reason(foot, site)
    if sp:
        reasons.append(sp)
    out.append({
        "key": "trench", "name": t["label"], "feasible": not reasons, "reasons": reasons,
        "in_preferred_band": _in_band("trench", A, rules),
        "notes": ["Long, narrow, filled with filter media; can follow a boundary wall."],
        "dimensions": {"unit_width_m": w, "unit_depth_m": dep, "unit_length_m": length, "units": n},
        "units": n, "gross_volume_m3": _r(n * w * dep * length), "footprint_m2": _r(foot, 1),
        "spec": [f"{n} trench(es), each {w:g} m wide x {dep:g} m deep x {length:g} m long",
                 f"Total filled volume {n * w * dep * length:.1f} m3 (needed {gross_m3:.1f} m3 at {d['void_ratio']:.0%} voids)"],
    })

    # --- trench with recharge well
    tw = S["trench_with_well"]
    w, dep = tw["default"]["width_m"], tw["default"]["depth_m"]
    n, length = _size_prismatic(gross_m3, w, dep, tw["length_m"][0], tw["length_m"][1])
    foot = n * w * length
    reasons = []
    if site.soil != "impervious_top":
        reasons.append("Meant for sites with an impervious top layer over permeable strata")
    elif site.depth_to_permeable_m is None:
        reasons.append("Depth to the permeable strata is needed to size the recharge well")
    elif site.depth_to_permeable_m > tw["max_depth_to_permeable_m"]:
        reasons.append(f"Permeable strata at {site.depth_to_permeable_m:g} m is deeper than the "
                       f"{tw['max_depth_to_permeable_m']} m limit")
    if wl_block:
        reasons.append(wl_block)
    sp = _space_reason(foot, site)
    if sp:
        reasons.append(sp)
    well_depth = site.depth_to_permeable_m
    spec = [f"{n} trench(es), each {w:g} m wide x {dep:g} m deep x {length:g} m long",
            f"Total filled volume {n * w * dep * length:.1f} m3 (needed {gross_m3:.1f} m3 at {d['void_ratio']:.0%} voids)",
            "Shallow recharge well at the centre of each trench" + (f", taken down to the permeable strata at about {well_depth:g} m" if well_depth else "")]
    out.append({
        "key": "trench_with_well", "name": tw["label"], "feasible": not reasons, "reasons": reasons,
        "in_preferred_band": True,
        "notes": ["The well carries water through the impervious layer into the permeable strata."],
        "dimensions": {"unit_width_m": w, "unit_depth_m": dep, "unit_length_m": length, "units": n,
                       "well_depth_m": well_depth},
        "units": n, "gross_volume_m3": _r(n * w * dep * length), "footprint_m2": _r(foot, 1), "spec": spec,
    })

    # --- existing wells
    out.insert(0, _well_option("dugwell", site, rules, v_req, q_peak, wl_block))
    out.append(_well_option("tubewell", site, rules, v_req, q_peak, wl_block))
    return out


def choose_primary(structures: list[dict]) -> Optional[dict]:
    feasible = [s for s in structures if s["feasible"]]
    if not feasible:
        return None
    pool = [s for s in feasible if s["in_preferred_band"]] or feasible
    return min(pool, key=lambda s: PRIORITY.index(s["key"]))


# ------------------------------------------------------------- storage side
def simulate_tank(capacity: float, net_m: list[float], demand_m: list[float], cycles: int = 3) -> dict:
    """Monthly water balance of a tank, run for several years to reach steady state."""
    s = 0.0
    served_m = [0.0] * 12
    spill_m = [0.0] * 12
    end_m = [0.0] * 12
    for _ in range(cycles):
        for i in range(12):
            avail = s + net_m[i]
            supply = min(demand_m[i], avail)
            s = avail - supply
            spill = 0.0
            if s > capacity:
                spill = s - capacity
                s = capacity
            served_m[i], spill_m[i], end_m[i] = supply, spill, s
    return {"served": sum(served_m), "spill": sum(spill_m), "served_m": served_m, "spill_m": spill_m, "end_m": end_m}


def minimal_tank(net_m: list[float], demand_m: list[float], target: float) -> float:
    """Smallest capacity that delivers `target` x the supply a very large tank would."""
    total = sum(net_m)
    best = simulate_tank(total, net_m, demand_m)["served"]
    if best <= 1e-9 or total <= 0:
        return 0.0
    lo, hi = 0.0, total
    for _ in range(60):
        mid = (lo + hi) / 2
        if simulate_tank(mid, net_m, demand_m)["served"] >= target * best - 1e-9:
            hi = mid
        else:
            lo = mid
    return hi


def storage_analysis(site: SiteInput, rules: dict, net_m: list[float], daily_demand: float) -> dict:
    tk = rules["design"]["tank"]
    demand_m = [daily_demand * n for n in DAYS_IN_MONTH]
    if daily_demand <= 0 or sum(net_m) <= 0:
        return {"applicable": False, "reason": "No household demand entered" if daily_demand <= 0 else "No harvestable water",
                "recommended_m3": 0.0}
    full = minimal_tank(net_m, demand_m, tk["reliability_target"])
    cap = tk["practical_days_cap"] * daily_demand
    raw = min(full, cap)
    rec = _ceil_to(raw * tk["safety_factor"], tk["round_to_m3"]) if raw > 0 else 0.0
    sim_rec = simulate_tank(rec, net_m, demand_m)
    sim_full = simulate_tank(full, net_m, demand_m)
    area = rec / tk["depth_m"]
    return {
        "applicable": True,
        "recommended_m3": _r(rec),
        "recommended_days_of_demand": _r(rec / daily_demand, 1),
        "footprint_m2": _r(area, 1),
        "side_m": _r(math.sqrt(area), 1) if area > 0 else 0.0,
        "depth_m": tk["depth_m"],
        "served_m3_per_year": _r(sim_rec["served"]),
        "served_pct_of_demand": _r(100 * sim_rec["served"] / (daily_demand * 365)),
        "full_reliability_tank_m3": _r(full),
        "full_reliability_days_of_demand": _r(full / daily_demand, 1),
        "full_reliability_served_m3": _r(sim_full["served"]),
        "practical_cap_days": tk["practical_days_cap"],
        "sim": sim_rec,
        "basis": ("Monthly water balance over a repeating year. The recommended tank is the smaller of the size that reaches "
                  f"{tk['reliability_target']:.0%} of the achievable supply and {tk['practical_days_cap']} days of demand, "
                  f"plus a {tk['safety_factor'] - 1:.0%} margin. Monthly steps smooth out storms, so confirm with daily data."),
    }


# ---------------------------------------------------------------- regulation
def regulation_notes(site: SiteInput, rules: dict) -> list[dict]:
    notes: list[dict] = []
    m = rules["regulation"]["mumbai"]
    if site.lat is None or site.lon is None:
        return notes
    s, w, n, e = m["bbox_south_west_north_east"]
    if not (s <= site.lat <= n and w <= site.lon <= e):
        return notes
    area = site.plot_area_m2
    if area is None:
        notes.append({"level": "info", "text": f"{m['label']}: rainwater harvesting becomes mandatory from 500 m2 of developed area. "
                                              "Enter the developed area to check whether this site is covered."})
    else:
        for r in sorted(m["rules"], key=lambda r: r["min_area_m2"]):
            if area >= r["min_area_m2"]:
                notes.append({"level": "required", "text": f"{r['text']} (site developed area {area:g} m2)"})
        if not notes:
            notes.append({"level": "info", "text": f"Developed area {area:g} m2 is below the 500 m2 threshold, so harvesting is voluntary here."})
    notes.append({"level": "info", "text": m["maintenance_text"]})
    notes.append({"level": "verify", "text": m["status"]})
    return notes


# ----------------------------------------------------------------- main API
def assess(site: SiteInput, rules: dict | None = None) -> dict:
    rules = rules or load_rules()
    _validate(site, rules)
    d = rules["design"]
    rain = site.rainfall
    annual = float(rain["annual_mm"])
    A = site.roof_area_m2
    C, basis = runoff_coefficient(site, rules)

    mm = normalised_monthly(rain)
    events = rain.get("rain_days") or d["default_rain_events_per_year"]
    gross_m, loss_m, net_m = [], [], []
    for x in mm:
        g = runoff_volume_m3(x, A, C)
        ev = events * (x / annual)
        loss = min(g, ev * d["first_flush_mm"] / 1000.0 * A * C)
        gross_m.append(g)
        loss_m.append(loss)
        net_m.append(g - loss)
    gross = runoff_volume_m3(annual, A, C)
    first_flush = sum(loss_m)
    net = sum(net_m)

    intensity, intensity_basis = design_intensity(site, rules)
    v_req = runoff_volume_m3(intensity * d["retention_minutes"] / 60.0, A, C)
    gross_pit = v_req / d["void_ratio"]
    q_peak = runoff_volume_m3(intensity, A, C)

    daily = site.persons * site.lpcd / 1000.0
    ann_demand = annual_demand_m3(site.persons, site.lpcd)
    cov_gross = 100 * gross / ann_demand if ann_demand > 0 else None
    cov_net = 100 * net / ann_demand if ann_demand > 0 else None
    if cov_gross is None:
        rating = "n/a (no demand entered)"
    elif cov_gross >= 75:
        rating = "high"
    elif cov_gross >= 25:
        rating = "moderate"
    else:
        rating = "low"

    structures = evaluate_structures(site, rules, v_req, gross_pit, q_peak)
    primary = choose_primary(structures)
    storage = storage_analysis(site, rules, net_m, daily)

    # ---- decide what to recommend
    purpose = site.purpose
    if purpose == "auto":
        resolved = "recharge" if primary else ("storage" if storage["applicable"] else "none")
    else:
        resolved = purpose
    use_recharge = resolved in ("recharge", "both") and primary is not None
    use_storage = resolved in ("storage", "both") and storage["applicable"]

    warnings: list[str] = []
    if resolved in ("recharge", "both") and primary is None:
        warnings.append("No recharge structure is feasible with the site details given: "
                        + "; ".join(f"{s['name']}: {s['reasons'][0]}" for s in structures if s["reasons"]))
    if resolved in ("storage", "both") and not storage["applicable"]:
        warnings.append("Storage was requested but no household demand was entered, so no tank can be sized.")
    if resolved == "none":
        warnings.append("Neither a recharge structure nor a storage tank can be recommended from the inputs given.")
    if site.water_level_m is not None and site.water_level_m < d["min_water_level_m"]:
        warnings.append(f"Water table is only {site.water_level_m:g} m below ground (minimum {d['min_water_level_m']:g} m "
                        "for recharge), so ground recharge is not advised here; storage and reuse are safer.")
    if A < 10:
        warnings.append("Roof area is very small; confirm it was entered in square metres.")
    if annual < 400:
        warnings.append("Annual rainfall is low; harvesting yield will be limited.")
    if site.soil == "hard_rock" and site.existing_well == "none":
        warnings.append("Hard rock without an existing well leaves little scope for shallow recharge; consider storage.")
    warnings.append("Harvested water is meant for non-potable use unless it is properly treated and tested.")

    served = storage["served_m3_per_year"] if use_storage else 0.0
    recharged = max(0.0, net - served) if use_recharge else 0.0
    spilled = max(0.0, net - served - recharged)

    comps = []
    if use_recharge:
        comps.append({"type": "recharge", **{k: primary[k] for k in ("key", "name", "units", "gross_volume_m3", "footprint_m2", "spec", "notes", "dimensions")}})
    if use_storage:
        comps.append({"type": "storage", "name": "Rainwater storage tank", "size_m3": storage["recommended_m3"],
                      "dimensions": {"capacity_m3": storage["recommended_m3"], "side_m": storage["side_m"],
                                     "depth_m": storage["depth_m"], "days_of_demand": storage["recommended_days_of_demand"]},
                      "spec": [f"Tank capacity {storage['recommended_m3']:g} m3 (about {storage['recommended_days_of_demand']:g} days of demand)",
                               f"Roughly {storage['side_m']:g} m x {storage['side_m']:g} m x {storage['depth_m']:g} m deep, or an equivalent underground / terrace tank",
                               "Overflow from the tank should lead to the recharge structure or a drain"]})

    if comps:
        parts = []
        for c in comps:
            parts.append(f"{c['name']}" + (f" ({c['size_m3']:g} m3)" if c["type"] == "storage" else ""))
        summary = " + ".join(parts)
    else:
        summary = "No structure recommended"

    sim = storage.get("sim")
    monthly = []
    for i in range(12):
        if use_storage and sim:
            served_i, over_i = sim["served_m"][i], sim["spill_m"][i]
        else:
            served_i, over_i = 0.0, net_m[i]
        monthly.append({
            "month": MONTHS[i], "rain_mm": _r(mm[i], 1), "gross_m3": _r(gross_m[i]),
            "first_flush_m3": _r(loss_m[i]), "net_m3": _r(net_m[i]),
            "demand_m3": _r(daily * DAYS_IN_MONTH[i]), "served_by_tank_m3": _r(served_i),
            "overflow_m3": _r(over_i),
        })

    storage_out = {k: v for k, v in storage.items() if k != "sim"}
    return {
        "rules_version": rules["version"],
        "inputs": {
            "roof_area_m2": A, "roof_type": site.roof_type, "open_space_m2": site.open_space_m2,
            "persons": site.persons, "lpcd": site.lpcd, "soil": site.soil,
            "depth_to_permeable_m": site.depth_to_permeable_m, "water_level_m": site.water_level_m,
            "existing_well": site.existing_well, "purpose": site.purpose,
            "plot_area_m2": site.plot_area_m2, "lat": site.lat, "lon": site.lon,
        },
        "rainfall": {
            "annual_mm": _r(annual, 1), "rain_days": events, "max_daily_mm": rain.get("max_daily_mm"),
            "source": rain.get("source"), "source_note": rain.get("source_note"),
            "design_intensity_mm_hr": intensity, "design_intensity_basis": intensity_basis,
        },
        "runoff": {
            "coefficient": C, "coefficient_basis": basis,
            "gross_m3_per_year": _r(gross), "gross_litres_per_year": _r(gross * 1000, 0),
            "first_flush_loss_m3": _r(first_flush), "net_m3_per_year": _r(net),
            "peak_day_runoff_m3": _r(runoff_volume_m3(rain["max_daily_mm"], A, C)) if rain.get("max_daily_mm") else None,
        },
        "demand": {
            "daily_m3": _r(daily, 3), "annual_m3": _r(ann_demand),
            "coverage_gross_pct": None if cov_gross is None else _r(cov_gross, 1),
            "coverage_net_pct": None if cov_net is None else _r(cov_net, 1),
            "rating": rating,
        },
        "design_storm": {
            "intensity_mm_hr": intensity, "retention_min": d["retention_minutes"],
            "runoff_volume_m3": _r(v_req, 3), "void_ratio": d["void_ratio"],
            "required_filled_volume_m3": _r(gross_pit, 2), "peak_flow_m3_per_hr": _r(q_peak, 2),
        },
        "recharge": {"structures": structures, "primary": primary["key"] if primary else None},
        "storage": storage_out,
        "recommendation": {
            "mode": resolved, "summary": summary, "components": comps,
            "common_parts": rules["common_parts"] if use_recharge else [],
            "annual_flow_m3": {"gross": _r(gross), "first_flush_loss": _r(first_flush), "net": _r(net),
                               "used_from_tank": _r(served), "to_recharge": _r(recharged), "spilled": _r(spilled)},
        },
        "monthly": monthly,
        "regulation": regulation_notes(site, rules),
        "warnings": warnings,
    }


def reference_case(rules: dict | None = None) -> dict:
    """The worked example from the slides: 100 m2 roof, 1,200 mm rain, 80% collection,
    family of 5 at 120 L/person/day -> 96 m3/yr, demand 219 m3/yr, about 44%."""
    rules = rules or load_rules()
    site = SiteInput(roof_area_m2=100, rainfall={"annual_mm": 1200, "monthly_mm": [1] * 12},
                     runoff_coefficient=0.80, persons=5, lpcd=120)
    res = assess(site, rules)
    got = {"gross_m3": res["runoff"]["gross_m3_per_year"], "demand_m3": res["demand"]["annual_m3"],
           "coverage_pct": res["demand"]["coverage_gross_pct"]}
    expected = {"gross_m3": 96.0, "demand_m3": 219.0, "coverage_pct": 44.0}
    ok = (abs(got["gross_m3"] - 96.0) < 0.01 and abs(got["demand_m3"] - 219.0) < 0.01
          and abs(got["coverage_pct"] - 44.0) < 0.5)
    return {"source": "National Water Mission orientation material (2020), as on the presentation slides",
            "expected": expected, "computed": got, "pass": ok}
