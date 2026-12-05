import math

import pytest

from backend import engine
from backend.engine import SiteInput, assess


def site(**kw):
    base = dict(roof_area_m2=100, rainfall={"annual_mm": 1200, "monthly_mm": [1] * 12},
                runoff_coefficient=0.80, persons=5, lpcd=120, open_space_m2=100)
    base.update(kw)
    return SiteInput(**base)


# ---------------------------------------------------- formula checks (slide 16)
def test_slide_worked_example():
    r = assess(site())
    assert r["runoff"]["gross_m3_per_year"] == 96.0            # 100 x 1.2 x 0.80
    assert r["demand"]["annual_m3"] == 219.0                   # 5 x 120 x 365 / 1000
    assert round(r["demand"]["coverage_gross_pct"]) == 44


def test_reference_case_helper_passes():
    assert engine.reference_case()["pass"] is True


@pytest.mark.parametrize("rain,area,c,expected", [(1200, 100, 0.8, 96.0), (2200, 250, 0.75, 412.5), (800, 60, 0.9, 43.2)])
def test_runoff_formula(rain, area, c, expected):
    assert engine.runoff_volume_m3(rain, area, c) == pytest.approx(expected)


def test_roof_coefficients_inside_rooftop_range(rules):
    lo, hi = rules["runoff_coefficients"]["catchment_ranges"]["rooftop"]
    for t in rules["runoff_coefficients"]["roof_types"].values():
        assert lo <= t["value"] <= hi


def test_coefficient_override_validated():
    with pytest.raises(ValueError):
        assess(site(runoff_coefficient=0.99))


def test_monthly_rainfall_is_scaled_to_annual():
    m = engine.normalised_monthly({"annual_mm": 1000, "monthly_mm": [5, 5, 10, 20, 60, 200, 300, 250, 100, 30, 15, 5]})
    assert sum(m) == pytest.approx(1000)


def test_first_flush_loss_reduces_net():
    r = assess(site())
    assert 0 < r["runoff"]["first_flush_loss_m3"] < r["runoff"]["gross_m3_per_year"]
    assert r["runoff"]["net_m3_per_year"] == pytest.approx(r["runoff"]["gross_m3_per_year"] - r["runoff"]["first_flush_loss_m3"], abs=0.02)


# ------------------------------------------------------ structure selection
def test_small_roof_gets_a_pit():
    r = assess(site(roof_area_m2=100))
    assert r["recharge"]["primary"] == "pit"
    assert r["recommendation"]["mode"] == "recharge"


def test_mid_roof_gets_a_trench():
    r = assess(site(roof_area_m2=250))
    assert r["recharge"]["primary"] == "trench"


def test_pit_size_within_slide_ranges(rules):
    r = assess(site(roof_area_m2=100))
    pit = next(s for s in r["recharge"]["structures"] if s["key"] == "pit")
    assert pit["feasible"] and pit["units"] == 1
    # spec line carries 1.5 x 2.5 x L with L in 2-3 m
    length = float(pit["spec"][0].split("x")[-1].split("m")[0])
    assert 2 <= length <= 3


def test_trench_length_within_slide_range():
    r = assess(site(roof_area_m2=250))
    tr = next(s for s in r["recharge"]["structures"] if s["key"] == "trench")
    length = float(tr["spec"][0].split("x")[-1].split("m")[0])
    assert 10 <= length <= 20


def test_designed_volume_covers_requirement():
    r = assess(site(roof_area_m2=250))
    need = r["design_storm"]["required_filled_volume_m3"]
    for s in r["recharge"]["structures"]:
        if s["key"] in ("pit", "trench", "trench_with_well"):
            assert s["gross_volume_m3"] >= need - 0.01


def test_impervious_top_gets_trench_with_well():
    r = assess(site(roof_area_m2=300, soil="impervious_top", depth_to_permeable_m=12))
    assert r["recharge"]["primary"] == "trench_with_well"
    comp = r["recommendation"]["components"][0]
    assert any("12" in line for line in comp["spec"])


def test_impervious_top_needs_depth():
    r = assess(site(soil="impervious_top"))
    tw = next(s for s in r["recharge"]["structures"] if s["key"] == "trench_with_well")
    assert not tw["feasible"] and "Depth" in tw["reasons"][0]


def test_permeable_strata_deeper_than_20m_rejected():
    r = assess(site(soil="impervious_top", depth_to_permeable_m=25))
    assert r["recharge"]["primary"] is None


def test_hard_rock_falls_back_to_storage():
    r = assess(site(soil="hard_rock"))
    assert r["recharge"]["primary"] is None
    assert r["recommendation"]["mode"] == "storage"
    assert r["recommendation"]["components"][0]["type"] == "storage"


def test_shallow_water_table_blocks_recharge():
    r = assess(site(water_level_m=1.5))
    assert r["recharge"]["primary"] is None
    assert any("Water table" in w for w in r["warnings"])


def test_existing_dugwell_is_preferred():
    r = assess(site(existing_well="dugwell"))
    assert r["recharge"]["primary"] == "dugwell"


def test_existing_tubewell_used_when_ground_unsuitable():
    r = assess(site(soil="hard_rock", existing_well="tubewell"))
    assert r["recharge"]["primary"] == "tubewell"


def test_no_open_space_blocks_ground_structures():
    r = assess(site(open_space_m2=0))
    assert r["recharge"]["primary"] is None


def test_large_roof_needs_multiple_units_or_trench():
    r = assess(site(roof_area_m2=2000, open_space_m2=2000))
    assert r["recharge"]["primary"] in ("trench", "trench_with_well")
    tr = next(s for s in r["recharge"]["structures"] if s["key"] == "trench")
    assert tr["units"] >= 2


# ---------------------------------------------------------- tank sizing
def test_tank_never_supplies_more_than_demand():
    r = assess(site(purpose="storage", rainfall={"annual_mm": 2200, "monthly_mm": [2, 1, 1, 3, 10, 220, 380, 240, 120, 20, 2, 1]}))
    st = r["storage"]
    assert st["served_m3_per_year"] <= r["demand"]["annual_m3"] + 0.01
    assert st["served_m3_per_year"] <= r["runoff"]["net_m3_per_year"] + 0.01


def test_bigger_tank_never_serves_less():
    net = [0, 0, 0, 0, 5, 40, 60, 50, 30, 8, 0, 0]
    dem = [10] * 12
    served = [engine.simulate_tank(c, net, dem)["served"] for c in (0, 5, 20, 60, 200)]
    assert served == sorted(served)


def test_practical_tank_capped_at_days_of_demand(rules):
    r = assess(site(purpose="storage", rainfall={"annual_mm": 2200, "monthly_mm": [2, 1, 1, 3, 10, 220, 380, 240, 120, 20, 2, 1]}))
    st = r["storage"]
    cap_days = rules["design"]["tank"]["practical_days_cap"]
    daily = 5 * 120 / 1000
    assert st["recommended_m3"] <= math.ceil(cap_days * daily * rules["design"]["tank"]["safety_factor"] / 0.5) * 0.5 + 1e-6
    assert st["full_reliability_tank_m3"] > st["recommended_m3"]      # monsoon climate: bridging the dry season is huge


def test_no_demand_means_no_tank():
    r = assess(site(persons=0, purpose="storage"))
    assert r["storage"]["applicable"] is False
    assert r["recommendation"]["mode"] == "storage" and r["recommendation"]["components"] == []
    assert any("no household demand" in w.lower() for w in r["warnings"])


def test_both_mode_returns_tank_and_recharge():
    r = assess(site(purpose="both", rainfall={"annual_mm": 2200, "monthly_mm": [2, 1, 1, 3, 10, 220, 380, 240, 120, 20, 2, 1]}))
    types = {c["type"] for c in r["recommendation"]["components"]}
    assert types == {"storage", "recharge"}


def test_annual_flows_balance():
    r = assess(site(purpose="both", rainfall={"annual_mm": 2200, "monthly_mm": [2, 1, 1, 3, 10, 220, 380, 240, 120, 20, 2, 1]}))
    f = r["recommendation"]["annual_flow_m3"]
    assert f["used_from_tank"] + f["to_recharge"] + f["spilled"] == pytest.approx(f["net"], abs=0.05)


# ---------------------------------------------------------- regulation
def test_mumbai_threshold_flagged():
    r = assess(site(lat=19.076, lon=72.878, plot_area_m2=600))
    assert any(n["level"] == "required" for n in r["regulation"])


def test_mumbai_below_threshold_is_voluntary():
    r = assess(site(lat=19.076, lon=72.878, plot_area_m2=300))
    assert not any(n["level"] == "required" for n in r["regulation"])


def test_outside_mumbai_has_no_notes():
    assert assess(site(lat=28.6, lon=77.2, plot_area_m2=900))["regulation"] == []


# ----------------------------------------------------------- validation
@pytest.mark.parametrize("kw", [dict(roof_area_m2=0), dict(soil="clay"), dict(existing_well="spring"), dict(purpose="sell")])
def test_bad_inputs_rejected(kw):
    with pytest.raises(ValueError):
        assess(site(**kw))


# ------------------------------------------- dimensions used by the 3D view
def test_components_carry_dimensions_for_3d():
    r = assess(site(purpose="both", rainfall={"annual_mm": 2200, "monthly_mm": [2, 1, 1, 3, 10, 220, 380, 240, 120, 20, 2, 1]}))
    rech = next(c for c in r["recommendation"]["components"] if c["type"] == "recharge")
    stor = next(c for c in r["recommendation"]["components"] if c["type"] == "storage")
    assert rech["dimensions"]["unit_length_m"] > 0 and rech["dimensions"]["units"] >= 1
    assert stor["dimensions"]["capacity_m3"] == stor["size_m3"]


def test_well_options_carry_tank_and_filter_sizes():
    r = assess(site(existing_well="dugwell"))
    d = r["recommendation"]["components"][0]["dimensions"]
    assert d["settling_tank_m3"] > 0 and d["filter_area_m2"] > 0


def test_trench_with_well_reports_well_depth():
    r = assess(site(roof_area_m2=300, soil="impervious_top", depth_to_permeable_m=12))
    assert r["recommendation"]["components"][0]["dimensions"]["well_depth_m"] == 12
