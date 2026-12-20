"""Phase 3 tests: the Prepare page engine (src/prepare.py).  Run with `python run.py test`."""
import json
import math
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import prepare as PR      # noqa: E402

HAND = {"admit_pct": 10, "stay_days": 7, "beds_available": 10, "patients_per_nurse": 5, "shifts_per_day": 3,
        "minutes_per_visit": 12, "tested_pct": 40, "antiviral_pct": 20, "staff_total": 200,
        "staff_vaccinated_pct": 60, "offered_pct": 10, "accept_pct": 50, "doses_in_stock": 180}


def hz(h=1, low=40, mid=50, high=60, band="Elevated", probs=None):
    return NS(h=h, week_start="2026-11-01", band=band, visits_low=low, visits_mid=mid, visits_high=high,
              probabilities=probs or {"Normal": 0.1, "Elevated": 0.8, "High": 0.1})


def week(settings=HAND, baseline=20.0, total=1000, urgency=("Push vaccination now", "warn"), **kw):
    return PR.plan_week(hz(**kw), total, baseline, "note", PR.Settings(dict(settings)), urgency)


def test_formulas_hand_worked():
    """V = 50 likely (40-60), V0 = 20, admit 10%, stay 7 days, 5 patients/nurse, 3 shifts, 12 min, 40% tested,
    20% antivirals; vaccines 200 staff, 60% done, 1,000 visits, 10% offered, 50% accept, 180 doses."""
    p = week()
    beds = p.resources["beds"].quantities[0]
    assert math.isclose(beds.likely, 50 * 0.10 * 7 / 7) and math.isclose(beds.normal, 2.0)          # 5 vs 2
    assert beds.extra() == 3 and math.isclose(beds.high, 6.0) and math.isclose(beds.low, 4.0)
    nurse, clin = p.resources["staff"].quantities
    assert math.isclose(nurse.likely, 5 * 24 / 5) and math.isclose(nurse.normal, 2 * 24 / 5)          # 24 vs 9.6 h
    assert nurse.extra() == 14.5                                                                     # 14.4 -> 14.5
    assert p.resources["staff"].extra_info == {"shifts": 1.8, "hours_per_shift": 8.0}                # 14.4 / 8
    assert math.isclose(clin.likely, 10) and math.isclose(clin.normal, 4) and clin.extra() == 6
    kits, av = p.resources["medicines"].quantities
    assert (kits.total(), kits.extra(), av.total(), av.extra()) == (20, 12, 10, 6)
    v = p.resources["vaccines"].extra_info
    assert v["staff_doses"] == 80 and v["patient_doses_week"] == 50
    assert math.isclose(v["weeks_of_stock"], 180 / (50 + 80 / 2))                                   # = 2.0
    assert p.extra_visits == 30 and p.multiple == 2.5
    # the "how we got this" text carries the hospital's own numbers
    assert "50 visits × 10% admitted × 7 days ÷ 7 = 5 beds" in p.resources["beds"].how[0]


def test_extra_clamps_at_about_normal():
    """A week at or below the normal week is never shown as a need."""
    p = week(baseline=60.0)                      # likely 50 < normal 60
    for r in ("beds", "staff", "medicines"):
        res = p.resources[r]
        assert all(q.about_normal() for q in res.quantities), r
        assert res.status in ("About normal", "Fits"), res.status
    assert p.extra_visits < 0                    # the UI shows "About a normal week" for this
    assert PR.Quantity("x", 1, 1.2, 2, 1.0).about_normal()          # +0.2 rounds to 0 -> about normal


def test_bed_fit_thresholds():
    """B(high) = 60 x 10% x 7 / 7 = 6 beds: Fits up to 85% use, then Tight, then Short by N (rounded up)."""
    def fit(avail):
        return week(settings={**HAND, "beds_available": avail}).resources["beds"].status
    assert fit(10) == "Fits"                     # 6 <= 8.5
    assert fit(7) == "Tight"                     # 6 > 5.95 (85% of 7)
    assert fit(8) == "Fits"                      # 6 <= 6.8
    assert fit(6) == "Tight"                     # exactly full: not short, but tight
    assert fit(5) == "Short by 1"
    assert fit(4) == "Short by 2"


def test_missing_settings_not_set():
    """No settings -> every card is 'not set' with the settings it needs; nothing crashes, nothing is zero."""
    p = week(settings={})
    for key, res in p.resources.items():
        assert not res.ready and res.quantities == [] and res.missing == PR.NEEDS[key], key
    only_meds = week(settings={"tested_pct": 50, "antiviral_pct": 10})
    assert only_meds.resources["medicines"].ready
    assert not only_meds.resources["beds"].ready and not only_meds.resources["vaccines"].ready
    assert only_meds.resources["staff"].missing == ["admit_pct", "stay_days", "patients_per_nurse",
                                                    "shifts_per_day", "minutes_per_visit"]


def test_vaccines_independent_of_band():
    """Vaccine numbers don't move with the forecast band; only the urgency does."""
    def plan(band, probs):
        f = NS(status="forecast", epi=2.0, expected_total_visits=1000,
               horizons=[hz(1, band=band, probs=probs), hz(2, band=band, probs=probs)])
        feat = pd.DataFrame({"imputed": [False] * 10, "label": ["Low"] * 10, "flu_like_visits": [20] * 10,
                             "signal": [1.0] * 10})
        return PR.plan_from(f, feat, PR.Settings(dict(HAND)))[1].resources["vaccines"]
    quiet = plan("Normal", {"Normal": 0.9, "Elevated": 0.1, "High": 0.0})
    busy = plan("High", {"Normal": 0.0, "Elevated": 0.2, "High": 0.8})
    assert quiet.extra_info == busy.extra_info
    assert quiet.status == "Keep offering" and busy.status == "Push vaccination now"


def test_vaccine_urgency_rising_normal():
    """Normal both weeks but rising -> push now."""
    up = NS(horizons=[NS(band="Normal", probabilities={"Normal": 0.9, "Elevated": 0.1, "High": 0.0}),
                      NS(band="Normal", probabilities={"Normal": 0.6, "Elevated": 0.4, "High": 0.0})])
    assert PR.vaccine_urgency(up)[0] == "Push vaccination now"


def test_demo_settings_never_load_for_real_workspace():
    """settings.json marked demo is ignored in a non-demo workspace; a demo workspace gets its example values."""
    from src import demo
    from src.hospital import Workspace
    with tempfile.TemporaryDirectory() as tmp:
        real = Workspace.create("Real Clinic", root=Path(tmp))
        (real.path / "settings.json").write_text(json.dumps({"demo": True, "values": demo.DEMO_SETTINGS["general"]}))
        s = PR.load_settings(real)
        assert not s.demo and s.values == {"shifts_per_day": PR.SHIFTS_PER_DAY_DEFAULT}
        fresh = PR.load_settings(Workspace.create("Fresh Clinic", root=Path(tmp)))
        assert fresh.values == {"shifts_per_day": 3} and not fresh.demo
        d = demo.load_demo("general", root=Path(tmp))
        ds = PR.load_settings(d)
        assert ds.demo and ds.values == demo.DEMO_SETTINGS["general"]
        assert PR.save_settings(d, {**demo.DEMO_SETTINGS["general"], "doses_in_stock": 300}) == {}
        assert not PR.load_settings(d).demo                         # saving your own numbers clears the demo flag


def test_settings_validation():
    clean, errors = PR.validate({"admit_pct": "120", "stay_days": "4", "staff_total": 10.5, "tested_pct": "",
                                 "antiviral_pct": "abc"})
    assert set(errors) == {"admit_pct", "staff_total", "antiviral_pct"} and clean == {"stay_days": 4.0}
    with tempfile.TemporaryDirectory() as tmp:
        from src.hospital import Workspace
        ws = Workspace.create("Val Clinic", root=Path(tmp))
        assert PR.save_settings(ws, {"admit_pct": 500}) and not (ws.path / "settings.json").exists()


def test_baseline_rule_and_fallback():
    """>= 8 Normal weeks in the last 52 -> their median; fewer -> median of observed weeks below the current
    normal line. Estimated (gap-filled) weeks never count."""
    n = 60
    feat = pd.DataFrame({"imputed": [False] * n, "label": ["Medium"] * n, "flu_like_visits": range(n),
                         "signal": [3.0] * n})
    feat.loc[50:57, "label"] = "Low"                                 # 8 Normal weeks: visits 50..57
    v, note = PR.baseline_visits(feat, 2.0)
    assert v == 53.5 and "8 Normal weeks" in note
    feat.loc[57, "imputed"] = True                                   # now only 7 observed Normal weeks
    feat.loc[:9, "signal"] = 1.0                                     # 10 weeks below the line: visits 0..9
    v, note = PR.baseline_visits(feat, 2.0)
    assert v == 4.5 and "below your normal line" in note


def test_round_step_and_range_order():
    assert PR.round_step(5.75, 0.5) == 6.0 and PR.round_step(5.05, 0.5) == 5.0 and PR.round_step(2.5) == 3
    p = week(low=40, mid=65, high=60)                               # likely above the band's high
    assert p.visits == {"low": 40, "likely": 65, "high": 65}


def test_demo_general_hand_check():
    """The numbers in reports/phase3_notes.md, from the pinned Demo General Hospital (next week)."""
    from src import demo
    with tempfile.TemporaryDirectory() as tmp:
        f, plans = PR.prepare_hospital(demo.load_demo("general", root=Path(tmp)), allow_fetch=False)
    p = plans[1]
    assert p.visits == {"low": 29, "likely": 40, "high": 49} and p.baseline == 17
    assert p.extra_visits == 23 and p.multiple == 2.4
    beds = p.resources["beds"]
    assert beds.quantities[0].extra() == 1 and beds.status == "Fits"
    nurse, clin = p.resources["staff"].quantities
    assert nurse.extra() == 5.0 and p.resources["staff"].extra_info["shifts"] == 0.6 and clin.extra() == 6.0
    kits, av = p.resources["medicines"].quantities
    assert (kits.extra(), av.extra()) == (14, 7)
    v = p.resources["vaccines"]
    assert (v.extra_info["staff_doses"], v.extra_info["patient_doses_week"]) == (180, 40)
    assert round(v.extra_info["weeks_of_stock"], 1) == 1.2 and v.status == "Push vaccination now"


def test_answers_convert_to_rates():
    """The form asks in counts; settings.json keeps rates (so every formula above is unchanged)."""
    v, err = PR.from_answers({"admit_pct": 8, "staff_total": 400, "staff_vaccinated": 220, "accept_pct": 40})
    assert not err and v["admit_pct"] == 8 and v["accept_pct"] == 40          # 8 of 100 -> 8%
    assert math.isclose(v["staff_vaccinated_pct"], 55.0) and "staff_vaccinated" not in v   # 220 of 400 -> 55%
    assert PR.to_answers({"staff_total": 400, "staff_vaccinated_pct": 55})["staff_vaccinated"] == 220
    from src import demo
    for key, d in demo.DEMO_SETTINGS.items():                                    # round trip, both demos
        back, err = PR.from_answers(PR.to_answers(d))
        assert not err and back.keys() == d.keys(), key
        assert all(math.isclose(back[k], d[k]) for k in d), key
    _, err = PR.from_answers({"staff_total": 100, "staff_vaccinated": 150})
    assert "staff_vaccinated" in err                                            # can't exceed total staff
    _, err = PR.from_answers({"staff_vaccinated": 10})
    assert "staff_vaccinated" in err                                            # needs total staff
    assert PR.from_answers({"admit_pct": None, "stay_days": ""}) == ({}, {})   # empty = not set


def test_example_values_marker():
    """'Fill with demo values' saved unedited keeps the 'example values' label in ANY workspace; own numbers
    clear it. The old demo flag still never loads in a real workspace (P7)."""
    from src import demo
    from src.hospital import Workspace
    with tempfile.TemporaryDirectory() as tmp:
        real = Workspace.create("Example Clinic", root=Path(tmp))
        assert PR.save_settings(real, demo.DEMO_SETTINGS["general"], example=True) == {}
        s = PR.load_settings(real)
        assert s.example and not s.demo and s.values == demo.DEMO_SETTINGS["general"]
        PR.save_settings(real, {**demo.DEMO_SETTINGS["general"], "beds_available": 9})
        assert not PR.load_settings(real).example


ALL_TESTS = [
    ("P1 formulas on a hand-worked example", test_formulas_hand_worked),
    ("P2 extra clamps at 'about normal'", test_extra_clamps_at_about_normal),
    ("P3 bed-fit thresholds", test_bed_fit_thresholds),
    ("P4 missing settings give 'not set'", test_missing_settings_not_set),
    ("P5 vaccine numbers ignore the band, urgency doesn't", test_vaccines_independent_of_band),
    ("P6 vaccine urgency when Normal but rising", test_vaccine_urgency_rising_normal),
    ("P7 demo settings never load for a real workspace", test_demo_settings_never_load_for_real_workspace),
    ("P8 settings validation", test_settings_validation),
    ("P9 normal-week baseline and fallback", test_baseline_rule_and_fallback),
    ("P10 rounding and likely inside the range", test_round_step_and_range_order),
    ("P11 Demo General hand-check numbers", test_demo_general_hand_check),
    ("P12 form answers (counts) convert to stored rates", test_answers_convert_to_rates),
    ("P13 'example values' marker", test_example_values_marker),
]


def run_all():
    ok = True
    for name, fn in ALL_TESTS:
        try:
            fn()
            print(f"Test {name}: PASS")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"Test {name}: FAIL  {type(e).__name__}: {e}")
    return ok
