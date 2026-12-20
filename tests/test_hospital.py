"""Hospital engine tests (Phase 2).

Run:  python run.py test      or      python -m tests.test_hospital
"""
import io
import tempfile

import numpy as np
import pandas as pd

from src import hospital as H
from src import national as N
from src.epiweek import week_start
from src.hospital_checks import check_upload
from src.labels import provisional_lines
from src.load import load_ili
from src.profiles import FLU
from src.simulate import thin_to_hospital


class Skip(Exception):
    """Raised by a test that can't run here (e.g. offline)."""


_CACHE = {}


def _clean_upload(start_season="2022-23", size=1000, seed=3):
    """A realistic clean upload: one source location thinned to hospital size (internal test data)."""
    key = (start_season, size, seed)
    if key not in _CACHE:
        d = load_ili()
        s = d[(d["state"] == "Ohio") & (d["season"] >= start_season)]
        h = thin_to_hospital(s, size, seed=seed)
        _CACHE[key] = pd.DataFrame({"week_start": [week_start(y, w).isoformat() for y, w in zip(h["year"], h["week"])],
                                    "flu_like_visits": h["hosp_ili_visits"].astype(int),
                                    "total_visits": h["hosp_total"].astype(int)}).reset_index(drop=True)
    return _CACHE[key].copy()


def _check(df, **kw):
    return check_upload(df.to_csv(index=False).encode(), "upload.csv", latest_national_yw=None,
                        today="2026-11-30", **kw)


def _blocks(df):
    return [i.code for i in _check(df)[2].blocking]


# ---------------------------------------------------------------- blocking rules

def test_each_blocking_rule():
    good = _clean_upload().tail(30).reset_index(drop=True)
    assert _check(good)[2].ok, _check(good)[2].lines()

    bad = good.copy(); bad.loc[3, "week_start"] = "not a date"
    assert "unreadable_dates" in _blocks(bad)
    bad = pd.concat([good, good.iloc[[5]]], ignore_index=True)
    assert "duplicate_weeks" in _blocks(bad)
    bad = good.copy(); bad.loc[4, "flu_like_visits"] = bad.loc[4, "total_visits"] + 1
    assert "flu_above_total" in _blocks(bad)
    bad = good.copy(); bad.loc[6, "flu_like_visits"] = -2
    assert "negative" in _blocks(bad)
    bad = good.copy(); bad.loc[7, "total_visits"] = 0; bad.loc[7, "flu_like_visits"] = 0
    assert "zero_total" in _blocks(bad)
    bad = good.tail(4)
    assert "too_few_recent_weeks" in _blocks(bad)
    bad = good.drop(index=[26, 27, 28]).reset_index(drop=True)          # 3-week gap just before the last week
    assert "too_few_recent_weeks" in _blocks(bad)
    bad = good.drop(columns="total_visits")
    assert "missing_columns" in _blocks(bad)


def test_patient_level_file_is_rejected():
    """Many rows per week (a line list) or personal-data columns -> rejected with the 'weekly totals' message."""
    good = _clean_upload().tail(10).reset_index(drop=True)
    line_list = pd.DataFrame({"week_start": np.repeat(good["week_start"].values, 5),
                              "flu_like_visits": 1, "total_visits": 1})
    _, _, rep = _check(line_list)
    assert [i.code for i in rep.blocking] == ["patient_level"] and "weekly totals" in rep.blocking[0].message
    for col in ["patient_name", "DOB", "MRN", "Phone Number", "home address", "age", "Sex", "gender"]:
        _, _, rep = _check(good.assign(**{col: "x"}))
        assert [i.code for i in rep.blocking] == ["patient_level"], col


def test_allowed_id_columns():
    """hospital_id / site_id / facility_id are fine when constant; several values = several sites -> blocked."""
    good = _clean_upload().tail(10).reset_index(drop=True)
    for col in ["hospital_id", "site_id", "facility_id", "Facility ID"]:
        _, _, rep = _check(good.assign(**{col: "H-001"}))
        assert rep.ok and not rep.warnings, (col, rep.lines())
    _, _, rep = _check(good.assign(site_id=["A", "B"] * 5))
    assert [i.code for i in rep.blocking] == ["several_sites"]


def test_gap_filling_only_fills_short_gaps():
    good = _clean_upload().tail(40).reset_index(drop=True)
    # weeks 10-11 missing (a 2-week gap: filled), weeks 20-22 missing (a 3-week gap: left empty)
    _, s, rep = _check(good.drop(index=[10, 11, 20, 21, 22]))
    filled = s[s["imputed"]]["week_start_date"].tolist()
    assert filled == [good.loc[10, "week_start"], good.loc[11, "week_start"]], filled
    empty = s[s["signal"].isna()]["week_start_date"].tolist()
    assert empty == [good.loc[i, "week_start"] for i in (20, 21, 22)], empty
    assert {"filled_gaps", "long_gap"} <= set(rep.codes())
    # the filled %ILI lies on the straight line between its neighbours
    sig = s.set_index("week_start_date")["signal"]
    a, b = sig[good.loc[9, "week_start"]], sig[good.loc[12, "week_start"]]
    assert np.isclose(sig[good.loc[10, "week_start"]], a + (b - a) / 3)


def test_reupload_replaces_overlapping_weeks():
    good = _clean_upload().tail(20).reset_index(drop=True)
    obs, _, _ = _check(good)
    fix = good.tail(3).assign(flu_like_visits=lambda x: x["flu_like_visits"] + 1)
    obs2, s2, rep = _check(fix, existing=obs)
    assert "replaced_weeks" in rep.codes() and len(obs2) == 20
    assert (s2.tail(3)["flu_like_visits"].to_numpy() == fix["flu_like_visits"].to_numpy()).all()


# ---------------------------------------------------------------- provisional lines

def test_provisional_lines_by_hand():
    """1 season of history: E = mean + 2 SD of its quiet weeks; H = E x typical gap (and >= 1.25 E)."""
    rng = np.random.default_rng(0)
    weeks = [(2025, w) for w in range(40, 53)] + [(2026, w) for w in range(1, 40)] + [(2026, w) for w in range(40, 45)]
    s = pd.DataFrame({"year": [y for y, _ in weeks], "week": [w for _, w in weeks]})
    s["season"] = np.where(s["week"] >= 40, s["year"].astype(str) + "-" + (s["year"] + 1).astype(str).str[-2:],
                           (s["year"] - 1).astype(str) + "-" + s["year"].astype(str).str[-2:])
    s["signal"] = rng.uniform(0.5, 4, len(s))
    quiet = pd.Series(False, index=s.index)
    quiet[(s["season"] == "2025-26") & s["week"].between(18, 35)] = True          # 18 quiet weeks
    epi, high, why, nq = provisional_lines(s, quiet, "2026-27")
    vals = s.loc[quiet, "signal"]
    assert nq == 18 and np.isclose(epi, vals.mean() + 2 * vals.std())
    assert np.isclose(high, epi * FLU.typical_line_gap) and high >= 1.25 * epi
    quiet[(s["season"] == "2025-26") & s["week"].between(24, 35)] = False          # only 6 quiet weeks left
    epi, high, why, nq = provisional_lines(s, quiet, "2026-27")
    assert np.isnan(epi) and "need 12" in why


def test_typical_line_gap_matches_data():
    from src import phase1 as P1
    _, _, frame = P1.build_state_frame()
    _, excluded = P1.modelling_rows(frame)
    gap, n = P1.typical_line_gap(frame, excluded)
    assert abs(gap - FLU.typical_line_gap) < 0.0005, (gap, FLU.typical_line_gap)


# ---------------------------------------------------------------- causality

def test_forecast_and_backtest_are_causal():
    """Changing the hospital's values AFTER week t must not change the forecast made at week t, nor the
    backtest's forecasts made at week t."""
    up = _clean_upload()
    with tempfile.TemporaryDirectory() as tmp:
        nat = N.get_national(allow_fetch=False)
        models = H.load_models()
        _, s, _ = _check(up)
        t = len(s) - 30                                      # a week in the middle of the last season
        fake = up.copy()
        fake.loc[t + 1:, "flu_like_visits"] = (fake.loc[t + 1:, "total_visits"] * 0.2).astype(int)   # huge flu wave
        _, s_fake, _ = _check(fake)
        f1 = H.forecast_from_series("A", s.iloc[:t + 1], nat, models)
        f2 = H.forecast_from_series("A", s_fake.iloc[:t + 1], nat, models)
        assert f1.status == "forecast" and [h.probabilities for h in f1.horizons] == [h.probabilities for h in f2.horizons]

        def made_at_t(series):
            feat, _ = H.prepare(series, nat)
            return {h: models[h].predict_proba(feat.loc[[t], H.FEATS])[0] for h in FLU.horizons}

        a, b = made_at_t(s), made_at_t(s_fake)
        assert all(np.allclose(a[h], b[h]) for h in FLU.horizons), "backtest row for week t used later values"
        bt_a = H.backtest_from_series(s, nat, models).timeline.set_index("week_start_date")
        bt_b = H.backtest_from_series(s_fake, nat, models).timeline.set_index("week_start_date")
        wk = s.loc[t + 1, "week_start_date"]                 # its 1-week forecast was made at week t
        assert bt_a.loc[wk, "forecast_1wk_before"] == bt_b.loc[wk, "forecast_1wk_before"]


# ---------------------------------------------------------------- national data

def test_national_matches_bundle_when_online():
    """Fetched country-level values for finalised weeks match the bundled (training) values."""
    try:
        loc, lab = N.fetch_weeks(202301, 202310)
    except Exception as e:
        raise Skip(f"offline or source unavailable ({type(e).__name__})")
    fetched = N.finish_table(N.derive_national(loc, lab)).set_index("yw")
    bundled = N.finish_table(N._bundled()).set_index("yw")
    j = fetched.join(bundled, rsuffix="_b", how="inner")
    assert len(j) == 10
    assert (j["nat_ili"] - j["nat_ili_b"]).abs().max() < 0.05
    assert (j["nat_pct_pos"] - j["nat_pct_pos_b"]).abs().max() < 0.05


# ---------------------------------------------------------------- demo hospitals

def test_demo_backtest_model_never_saw_source():
    """The demos' backtest model: no training row from the demo's source region, and only seasons before the
    backtest seasons (the leave-states-out fold that holds out the source)."""
    from src import demo
    from src import config as C
    for h in FLU.horizons:
        train, k, _ = demo.demo_backtest_training_rows(h)
        assert demo.DEMO_SOURCE not in set(train["state"]), "LEAK: source region in the demo backtest model"
        assert (train["season"] < C.FINAL_TEST[0]).all()
        card = __import__("json").loads((C.MODEL_DIR / "flu" / "backtest_demo_card.json").read_text())
        assert card["training"][f"h{h}"]["rows"] == len(train) and card["training"][f"h{h}"]["phase1_fold"] == k


def test_demo_hospitals_end_to_end_offline():
    """Demo General: own lines, High confidence. Demo Urgent Care: provisional lines, Reduced, with the note.
    Pinned to their snapshots, so this holds on any day and with no internet."""
    from src import demo
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        g = demo.load_demo("general", root=Path(tmp))
        f = H.forecast_hospital(g, allow_fetch=False)
        assert (f.status, f.confidence, f.lines_kind) == ("forecast", "High", "own"), (f.confidence, f.notes)
        assert H.backtest_hospital(g, allow_fetch=False).weeks_right[1][1] > 100
        u = demo.load_demo("urgent", root=Path(tmp))
        f = H.forecast_hospital(u, allow_fetch=False)
        assert (f.status, f.confidence, f.lines_kind) == ("forecast", "Reduced", "provisional")
        assert any("estimated" in n for n in f.notes)


def test_stale_country_level_warning():
    """A hospital whose latest week is 2+ weeks after the country-level data gets exactly the agreed message and
    one step lower confidence (own lines: High -> Reduced)."""
    nat = N.get_national(allow_fetch=False)
    up = _clean_upload()
    up["week_start"] = (pd.to_datetime(up["week_start"]) + pd.Timedelta(weeks=4)).dt.date.astype(str)
    _, s, rep = check_upload(up.to_csv(index=False).encode(), "u.csv", today="2026-12-20")
    assert rep.ok and N.weeks_behind(int(s["yw"].iloc[-1]), nat) == 4
    f = H.forecast_from_series("A", s, nat, H.load_models())
    end = N.data_end_date(nat).strftime("%d %b %Y").lstrip("0")
    assert f.confidence == "Reduced" and f.lines_kind == "own"
    assert f"Country-level data ends {end}. Add newer CDC files to refresh." in f.notes, f.notes


# ---------------------------------------------------------------- presentation rule: no place names

def _place_names():
    """Every ILINet location name (US states, territories, cities) - none may appear in the hospital flow."""
    return sorted(set(N.LOCATION_CODES) | {"Commonwealth of the Northern Mariana Islands", "Northern Mariana"})


def _find_places(texts):
    import re
    hits = set()
    for t in texts:
        for name in _place_names():
            if re.search(rf"\b{re.escape(name)}\b", str(t)):
                hits.add((name, str(t)[:80]))
    return hits


def test_no_place_names_in_hospital_flow():
    """No state or region name in any hospital output, message, demo display name, or hospital UI string
    (checked on the page source AND on the rendered app for both demos, chart data included)."""
    import ast
    from pathlib import Path
    from src import config as C
    from src import demo
    texts = [d["name"] for d in demo.DEMOS.values()] + [demo.DEMO_UI_NOTE]

    # every check message: run the crafted bad files from the tests above and a clean one
    good = _clean_upload().tail(30).reset_index(drop=True)
    variants = [good, good.tail(4), pd.concat([good, good.iloc[[5]]]), good.assign(patient_name="x"),
                good.assign(site_id=["A", "B"] * 15), good.drop(index=[10, 11, 20, 21, 22]),
                good.assign(week_start=["bad"] * 30), good.assign(flu_like_visits=-1)]
    for v in variants:
        texts += [i.message for i in _check(v)[2].blocking + _check(v)[2].warnings]

    # engine outputs for both demos (forecast, notes, backtest, stored workspace files)
    with tempfile.TemporaryDirectory() as tmp:
        for key in demo.DEMOS:
            ws = demo.load_demo(key, root=Path(tmp))
            f = H.forecast_hospital(ws, allow_fetch=False)
            b = H.backtest_hospital(ws, allow_fetch=False)
            texts += f.text_fields() + [b.headline, b.model_note, b.timeline.to_csv()]
            texts += [(ws.path / n).read_text() for n in ("profile.json", "checks.json")]

    # string constants in the hospital-flow UI source (UI v4 pages + building blocks) and the short prep items
    for src in ["app/pages/home.py", "app/pages/data_in.py", "app/pages/forecast.py", "app/pages/prepare.py",
                "app/pages/how_it_works.py", "app/data_in.py", "app/components.py", "app/theme.py",
                "app/workspace_state.py", "src/prepare.py"]:
        tree = ast.parse((C.ROOT / src).read_text(encoding="utf-8"))
        texts += [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    import sys
    sys.path.insert(0, str(C.ROOT / "app"))
    import guidance as G
    texts += [t for items in G.PREP_SHORT.values() for t in items] + [v["title"] for v in G.HEALTH_TEAM.values()]
    from src import prepare as PR
    texts += [x for st_ in PR.SETTINGS for x in (st_.label, st_.hint, st_.group, st_.unit)]
    texts += [x for q in PR.QUESTIONS for x in (q.text, q.hint, q.unit)]          # the form's questions
    with tempfile.TemporaryDirectory() as tmp:                     # Prepare plans + weekly brief for both demos
        import components as K
        for key in demo.DEMOS:
            ws = demo.load_demo(key, root=Path(tmp))
            f, plans = PR.prepare_hospital(ws, allow_fetch=False)
            for p in plans.values():
                texts += p.text_fields() + list(K.prepare_hero_text(p))
            items = G.PREP_SHORT["watch"]
            nums = [K.checklist_number(G.PREP_RESOURCE.get(t), plans[1]) for t in items]
            brief = K.weekly_brief(ws, f, plans, "Prepare", list(zip(items, nums)), "2026-10-25")
            texts += [brief.split("</style>")[1]]                 # the visible part (skip the embedded fonts)

    # the rendered hospital flow: Home, then each demo loaded as a sample file in Step 1 -> Step 2, its Forecast
    # (+ Full history dialog), Prepare, Step 1 again, How it works, Home - every HTML block, chart spec, button,
    # checkbox and link label
    from streamlit.testing.v1 import AppTest

    def collect(at):
        assert not at.exception, [e.value for e in at.exception]
        out = []
        for kind in ("markdown", "caption", "info", "warning", "error", "success", "html", "plotly_chart"):
            out += [str(el.proto) for el in at.get(kind)]
        return out + [str(b.proto) for b in at.button] + [str(c.proto) for c in at.checkbox]

    at = AppTest.from_file(str(C.ROOT / "app" / "dashboard.py"), default_timeout=180)
    at.run()
    texts += collect(at)                                           # Home
    for key in demo.DEMOS:
        at = AppTest.from_file(str(C.ROOT / "app" / "dashboard.py"), default_timeout=180)
        at.run()
        at.switch_page("pages/data_in.py").run()                   # (AppTest doesn't follow st.switch_page)
        [b for b in at.button if b.key == f"din_chip_{key}"][0].click().run()
        texts += collect(at)                                       # Step 1 with the sample's preview
        [b for b in at.button if b.key == "din_go_upload"][0].click().run()
        texts += collect(at)                                       # Step 2
        at.switch_page("pages/forecast.py").run()
        texts += collect(at)
        [b for b in at.button if b.label.startswith("Full history")][0].click().run()
        texts += collect(at)
        at.session_state["din_step"] = 1
        for page in ("pages/prepare.py", "pages/data_in.py", "pages/how_it_works.py", "pages/home.py"):
            at.switch_page(page).run()
            texts += collect(at)
    hits = _find_places(texts)
    assert not hits, f"place names found in the hospital flow: {sorted(hits)[:5]}"


def test_all_blocking_problems_reported_at_once():
    """A file with 3 different blocking problems (a duplicate week, flu-like > total, a negative count) gets
    ALL 3 reported in one pass, with their weeks; nothing is saved and no forecast is made."""
    good = _clean_upload().tail(30).reset_index(drop=True)
    bad = good.copy()
    bad.loc[5, "flu_like_visits"] = bad.loc[5, "total_visits"] + 50           # flu-like > total
    bad.loc[12, "flu_like_visits"] = -3                                      # negative count
    bad = pd.concat([bad, bad.iloc[[20]]], ignore_index=True)                 # a duplicated week
    obs, series, rep = _check(bad)
    codes = [i.code for i in rep.blocking]
    assert {"duplicate_weeks", "flu_above_total", "negative"} <= set(codes), codes
    assert len(codes) == len(set(codes)) == 3, codes                         # each once, nothing spurious
    weeks = {i.code: i.weeks for i in rep.blocking}
    assert weeks["flu_above_total"] == [good.loc[5, "week_start"]], weeks
    assert weeks["negative"] == [good.loc[12, "week_start"]], weeks
    assert weeks["duplicate_weeks"] == [good.loc[20, "week_start"]], weeks
    assert obs is None and series is None and not rep.ok

    with tempfile.TemporaryDirectory() as tmp:                               # through a workspace: nothing saved
        ws = H.Workspace.create("Check Test", root=tmp)
        ws.upload(bad.to_csv(index=False).encode(), "bad.csv", today="2026-11-30", allow_fetch=False)
        assert ws.series() is None and len(ws.checks().blocking) == 3
        f = H.forecast_hospital(ws, allow_fetch=False)
        assert f.status == "not_enough_data" and not f.horizons


def test_hero_line_agrees_with_outlook():
    """UI rule: the hero line talks about the NEXT weeks and agrees with the in-2-weeks arrow (both come from the
    same outlook), so it can never contradict the 'this week' chip (e.g. 'Dipped a little this week')."""
    import sys
    from types import SimpleNamespace as NS
    from src import config as C
    sys.path.insert(0, str(C.ROOT / "app"))
    import components as K

    def fc(p1, p2):
        hz = [NS(probabilities=dict(zip(("Normal", "Elevated", "High"), p))) for p in (p1, p2)]
        return NS(horizons=hz)
    cases = {"up": fc((0.02, 0.89, 0.09), (0.01, 0.56, 0.43)), "down": fc((0.0, 0.5, 0.5), (0.3, 0.7, 0.0)),
             "flat": fc((0.1, 0.8, 0.1), (0.1, 0.8, 0.1))}
    for want, f in cases.items():
        got = K.outlook(f)
        assert got == want, (want, got)
        line = K.hero_line("Elevated", got)
        assert "this week" not in line and K.ARROW[got] in "↗↘→"
        assert ("climb" in line) == (got == "up") and ("ease" in line) == (got == "down"), line
    assert K.hero_line("Elevated", "up") == "Flu is set to climb at your hospital. Time to get ready."


ALL_TESTS = [
    ("H1 each blocking rule triggers", test_each_blocking_rule),
    ("H2 patient-level file rejected", test_patient_level_file_is_rejected),
    ("H3 harmless id columns allowed", test_allowed_id_columns),
    ("H4 gap filling only fills gaps <= 2 weeks", test_gap_filling_only_fills_short_gaps),
    ("H5 re-upload replaces overlapping weeks", test_reupload_replaces_overlapping_weeks),
    ("H6 provisional lines match a hand calculation", test_provisional_lines_by_hand),
    ("H7 typical line gap matches the data", test_typical_line_gap_matches_data),
    ("H8 forecast and backtest are causal", test_forecast_and_backtest_are_causal),
    ("H9 country-level data matches bundle (online)", test_national_matches_bundle_when_online),
    ("H10 demo backtest model never saw the source region", test_demo_backtest_model_never_saw_source),
    ("H11 demo hospitals end to end (offline, pinned)", test_demo_hospitals_end_to_end_offline),
    ("H12 no place names in the hospital flow", test_no_place_names_in_hospital_flow),
    ("H13 stale country-level data: agreed message, one step lower", test_stale_country_level_warning),
    ("H14 hero line agrees with the 2-week outlook", test_hero_line_agrees_with_outlook),
    ("H15 all blocking problems reported in one pass", test_all_blocking_problems_reported_at_once),
]


def run_all():
    for name, fn in ALL_TESTS:
        try:
            fn()
            print(f"Test {name}: PASS")
        except Skip as e:
            print(f"Test {name}: SKIPPED ({e})")


if __name__ == "__main__":
    run_all()
