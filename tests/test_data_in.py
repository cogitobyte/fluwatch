"""Tests for the data-in flow (app/pages/data_in.py, app/data_in.py): 1 Upload -> 2 Check & learn -> 3 Forecast.

D1  a sample chip gives exactly what the old demo loading gave (files, forecast, backtest, Prepare plans);
    Forecast / Prepare with no hospital open send you to Step 1; a downloaded sample re-uploaded through
    the drop box is a normal (non-demo) hospital
D2  the preview shows the file's last 5 rows, the latest highlighted, plus weeks and date range
D3  a file with blocking problems stops at Step 1: the problems are listed and nothing is saved
D4  every revealed step shows the engine's own numbers; the animation plays once per upload and has a
    reduced-motion fallback; a short history says "not yet" instead of "Done"
D5  no place names in the new flow (source strings and the rendered pages)
D6  cloud mode: the whole flow writes nothing to disk
D7  a dropped file never merges into a demo workspace (name box starts empty, demo names refused),
    and still merges into an open non-demo hospital
D8  the placeholder Home: Get started -> Step 1; Continue with <hospital> -> Forecast when one is open
D9  the step bar is the only navigation: steps unlock as they are reached and are clickable; too little
    history keeps Forecast/Prepare locked and Step 2 offers "Add more weeks"; no Your data page, no legacy link
D10 "Add one week" (Step 1 tab): adds a week to your own hospital; a blocked week saves nothing; demos read-only

All app runs use cloud mode (each run gets its own in-memory store), so nothing here touches data/hospitals/.
Note: Streamlit's AppTest doesn't follow st.switch_page between runs, so the tests pin the page they act on.
"""
import io
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from src import config as C              # noqa: E402
from src import demo as DM               # noqa: E402
from src import hospital as H            # noqa: E402
from src import prepare as PR            # noqa: E402
from src import storage as S             # noqa: E402
from src.hospital_checks import check_upload   # noqa: E402
from tests.test_hospital import _find_places   # noqa: E402
from tests.test_storage import changed, cloud, repo_files   # noqa: E402

PAGE = "pages/data_in.py"


def _di():
    import data_in
    return data_in


def _app(page=PAGE):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app" / "dashboard.py"), default_timeout=300)
    at.run()
    if page:
        at.switch_page(page).run()
    return at


def _ok(at):
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def _html(at):
    return " ".join(str(h.proto) for h in at.get("html")).replace("\\'", "'")


def _button(at, key):
    found = [b for b in at.button if b.key == key]
    return found[0] if found else None


def _upload_sample(at, key):
    _button(at, f"din_chip_{key}").click().run()
    _button(at, "din_go_upload").click().run()
    _ok(at)


def _drop(at, data, filename, name=None):
    """What the drop box does with a file (AppTest has no file uploader): set it as the pending file."""
    at.session_state["din_pending"] = {"kind": "file", "name": filename, "data": data}
    at.run()
    if name is not None:
        at.text_input(key="din_name").set_value(name)
    return at


def _bad_file():
    d = pd.read_csv(C.DEMO_DIR / "demo_urgent_care.csv").tail(12).reset_index(drop=True)
    d.loc[3, "flu_like_visits"] = d.loc[3, "total_visits"] + 50          # flu-like > total
    d.loc[9, "flu_like_visits"] = -4                                     # a negative count
    d = pd.concat([d, d.iloc[[7]]], ignore_index=True)                   # a duplicated week
    return d.to_csv(index=False).encode()


def _same_results(a, b):
    """Two workspaces give the same stored files and the same engine results."""
    for n in ("weekly.csv", "checks.json", "settings.json"):
        assert a.read_bytes(n) == b.read_bytes(n), n
    pa, pb = dict(a.profile), dict(b.profile)
    pa.pop("created"), pb.pop("created")
    assert pa == pb, (pa, pb)
    fa, fb = H.forecast_hospital(a, allow_fetch=False), H.forecast_hospital(b, allow_fetch=False)
    assert fa.to_dict() == fb.to_dict()
    ba, bb = H.backtest_hospital(a, allow_fetch=False), H.backtest_hospital(b, allow_fetch=False)
    assert (ba.headline, ba.weeks_right, ba.rises_caught, ba.false_alarms) == \
           (bb.headline, bb.weeks_right, bb.rises_caught, bb.false_alarms)
    assert ba.timeline.equals(bb.timeline)
    _, plans_a = PR.prepare_hospital(a, allow_fetch=False)
    _, plans_b = PR.prepare_hospital(b, allow_fetch=False)
    assert [p.text_fields() for p in plans_a.values()] == [p.text_fields() for p in plans_b.values()]


# ---------------------------------------------------------------- D1

def test_sample_chip_same_as_demo_loading():
    with cloud():
        for key in DM.DEMOS:
            at = _app()
            _upload_sample(at, key)
            assert at.session_state["din_step"] == 2
            store = at.session_state["_fluwatch_store"]
            slug = H.slugify(DM.DEMOS[key]["name"])
            assert at.session_state["hospital_slug"] == slug
            ws = H.Workspace.open(slug, store=store)
            ref = DM.load_demo(key, store=S.MemoryStore())                 # the old demo loading
            assert ws.is_demo and ws.profile["national_snapshot"] == ref.profile["national_snapshot"]
            assert PR.load_settings(ws).demo
            _same_results(ws, ref)

        # Forecast / Prepare with no hospital open (a link, a bookmark, a refresh): one card -> Step 1
        for page, key in (("pages/forecast.py", "start_to_step1"), ("pages/prepare.py", "p_start_to_step1")):
            at = _app(page=page)
            _ok(at)
            assert "No hospital open" in _html(at)
            assert not [b for b in at.button if "Demo" in b.label]          # no demo shortcuts any more
            _button(at, key).click().run()
            _ok(at)
            assert at.session_state["din_step"] == 1 and at.session_state["din_pending"] is None
            assert "Drop your CSV or Excel file here" in _html(at)
            assert "hospital_slug" not in at.session_state                   # nothing loaded

        # a downloaded sample, dropped back in, is a normal user file (no demo snapshot, settings or model)
        at = _app()
        _drop(at, _di().sample_bytes("general"), DM.DEMOS["general"]["file"], "Riverside Clinic")
        _button(at, "din_go_upload").click().run()
        _ok(at)
        ws = H.Workspace.open("riverside-clinic", store=at.session_state["_fluwatch_store"])
        assert not ws.is_demo and "national_snapshot" not in ws.profile and not ws.exists("settings.json")
        assert at.session_state["din_step"] == 2


# ---------------------------------------------------------------- D2

def test_preview_shows_last_five_rows():
    DI = _di()
    for key in DM.DEMOS:
        raw = pd.read_csv(C.DEMO_DIR / DM.DEMOS[key]["file"])
        p = DI.preview(DI.sample_bytes(key), DM.DEMOS[key]["file"])
        assert p.ok and p.weeks == len(raw)
        assert (p.first, p.last) == (raw["week_start"].iloc[0], raw["week_start"].iloc[-1])
        assert len(p.rows) == 5
        assert p.rows["week"].tolist() == raw["week_start"].tail(5).tolist()
        assert p.rows["flu_like_visits"].tolist() == raw["flu_like_visits"].tail(5).tolist()
        assert p.rows["total_visits"].tolist() == raw["total_visits"].tail(5).tolist()
        html = DI.preview_html(p)
        assert html.count("class='din-row'") == 4 and html.count("class='din-latest'") == 1
        latest = html.split("class='din-latest'")[1]
        assert DI._date(raw["week_start"].iloc[-1]) in latest and str(raw["flu_like_visits"].iloc[-1]) in latest
        assert f"{len(raw)} weeks" in html

    # a short file: fewer than 5 rows shows them all; the rendered app shows the same table
    short = pd.read_csv(C.DEMO_DIR / "demo_general_hospital.csv").tail(3).to_csv(index=False).encode()
    assert len(DI.preview(short, "x.csv").rows) == 3
    with cloud():
        at = _app()
        _button(at, "din_chip_general").click().run()
        html = _html(at)
        assert "din-latest" in html and "25 Oct 2026" in html and "Last 5 rows" in html


# ---------------------------------------------------------------- D3

def test_blocking_file_stops_at_step_one():
    bad = _bad_file()
    _, _, rep = check_upload(bad, "bad.csv", latest_national_yw=None)
    assert {"duplicate_weeks", "negative", "flu_above_total"} <= set(rep.codes())
    with cloud():
        at = _app()
        _drop(at, bad, "bad.csv")
        _ok(at)
        html = _html(at)
        for item in rep.blocking:                                  # the engine's own messages, all of them
            assert item.message.replace("'", "&#x27;") in html or item.message in html, item.message
        assert "Nothing was saved" in html
        assert "din-latest" not in html and "as written" in html      # unsorted rows: no "latest" claim
        assert _button(at, "din_go_upload") is None                # no way forward
        assert len(at.text_input) == 0                             # not even a name to fill in
        assert at.session_state["din_step"] == 1
        store = at.session_state["_fluwatch_store"] if "_fluwatch_store" in at.session_state else None
        assert store is None or not store.files                    # nothing saved anywhere


# ---------------------------------------------------------------- D4

def test_reveal_shows_engine_numbers():
    DI = _di()
    with cloud():
        for key in DM.DEMOS:
            ws = DM.load_demo(key, store=S.MemoryStore())
            f = H.forecast_hospital(ws, allow_fetch=False)
            series, report = ws.series(), ws.checks()
            feat, _ = H.prepare(series, ws.national(int(series["yw"].iloc[-1])))
            steps = DI.reveal_steps(f, feat, series, report)
            assert [s.title for s in steps] == ["Reading your data", "Checking the data", "Learning your normal",
                                                f"Reading {len(H.FEATS)} clues", "Forecasting the next 2 weeks"]
            obs = series[series["observed"].astype(bool)]
            assert steps[0].detail == (f"{len(obs)} weeks, {DI._date(obs['week_start_date'].iloc[0])} to "
                                       f"{DI._date(obs['week_start_date'].iloc[-1])}")
            n = len(report.warnings)
            assert steps[1].detail == ("All checks passed" if not n else f"{n} warning{'s' if n != 1 else ''}")
            assert [w.message for w in report.warnings[:4]] == steps[1].small[:min(n, 4)]
            assert steps[2].detail == f"Normal line {f.epi:.1f}% · High line {f.high:.1f}%"
            assert ("Estimated lines" in " ".join(steps[2].small)) == (f.lines_kind == "provisional")
            assert steps[2].visual.startswith("<img")
            assert steps[4].detail == "Done" and f.status == "forecast"
            assert len(H.FEATS) == 21

            # rendered: the same numbers, animated on the first view only, with a reduced-motion fallback
            at = _app()
            _upload_sample(at, key)
            html = _html(at)
            for s in steps:
                assert s.title in html and s.detail in html, s.title
            assert "din-anim" in html and "prefers-reduced-motion" in html
            assert _button(at, "din_see_forecast") is not None
            at.run()                                                # any rerun: all ticked at once
            assert "din-static" in _html(at) and "din-anim'" not in _html(at)

    # a hospital with too little history: honest "not yet", no invented lines
    d = pd.read_csv(C.DEMO_DIR / "demo_urgent_care.csv")
    short = d[(d.week_start >= "2025-10-05") & (d.week_start <= "2026-02-15")].to_csv(index=False).encode()
    ws = H.Workspace.create("Short Clinic", store=S.MemoryStore())
    ws.upload(short, "short.csv", allow_fetch=False)
    f = H.forecast_hospital(ws, allow_fetch=False)
    assert f.status == "not_enough_history"
    steps = DI.reveal_steps(f, None, ws.series(), ws.checks())
    n = H.weeks_until_next_season(int(ws.series()["yw"].iloc[-1]))
    assert steps[2].detail == "Not enough history yet to set your lines"
    feat, _ = H.prepare(ws.series(), ws.national(int(ws.series()["yw"].iloc[-1]), allow_fetch=False))
    svg = DI.history_svg(feat)                                      # no lines yet: none named
    assert "normal" not in svg and "High line" not in svg
    assert steps[4].detail == f"Not yet: add {n} more weeks to unlock forecasts"


# ---------------------------------------------------------------- D5

def test_no_place_names_in_data_in_flow():
    import ast
    texts = []
    for src in ("app/data_in.py", "app/pages/data_in.py", "app/pages/home.py"):
        tree = ast.parse((ROOT / src).read_text(encoding="utf-8"))
        texts += [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def collect(at):
        _ok(at)
        out = [str(el.proto) for kind in ("markdown", "html", "plotly_chart") for el in at.get(kind)]
        return out + [str(b.proto) for b in at.button] + [str(t.proto) for t in at.text_input]

    with cloud():
        at = _app(page=None)
        texts += collect(at)                                        # Home, no hospital open
        for key in DM.DEMOS:
            at = _app()
            _button(at, f"din_chip_{key}").click().run()
            texts += collect(at)                                    # Step 1 with the preview
            _button(at, "din_go_upload").click().run()
            texts += collect(at)                                    # Step 2
            at.switch_page("pages/home.py").run()
            texts += collect(at)                                    # Home with a hospital open
        at = _app()
        texts += collect(_drop(at, _bad_file(), "bad.csv"))         # blocked preview
    hits = _find_places(texts)
    assert not hits, f"place names found in the data-in flow: {sorted(hits)[:5]}"


# ---------------------------------------------------------------- D6

def test_cloud_flow_writes_nothing():
    before = repo_files()
    with cloud():
        at = _app()
        _upload_sample(at, "general")
        at = _app()
        _drop(at, _di().sample_bytes("urgent"), "my_weeks.csv", "Hillside Clinic")
        _button(at, "din_go_upload").click().run()
        _ok(at)
        assert at.session_state["_fluwatch_store"].exists("hillside-clinic", "weekly.csv")
    assert not changed(before, repo_files()), changed(before, repo_files())[:5]


# ---------------------------------------------------------------- D7

def test_dropped_file_never_merges_into_a_demo():
    DI = _di()
    with cloud():
        at = _app()
        _upload_sample(at, "general")                               # a demo hospital is open
        store = at.session_state["_fluwatch_store"]
        demo_slug = H.slugify(DM.DEMOS["general"]["name"])
        demo_ws = H.Workspace.open(demo_slug, store=store)
        demo_bytes = demo_ws.read_bytes("weekly.csv")
        assert DI.default_name(demo_ws) == ""                       # name box starts empty for a demo

        own = pd.read_csv(C.DEMO_DIR / "demo_urgent_care.csv").to_csv(index=False).encode()
        at.switch_page(PAGE)
        at.session_state["din_step"] = 1
        _drop(at, own, "my_weeks.csv")
        assert at.text_input(key="din_name").value in ("", None)
        assert _button(at, "din_go_upload").disabled                # can't upload without a name

        for demo_name in [d["name"] for d in DM.DEMOS.values()] + ["demo general HOSPITAL"]:
            at.text_input(key="din_name").set_value(demo_name)
            _button(at, "din_go_upload").click().run()
            assert "belongs to a demo hospital" in _html(at), demo_name
            assert at.session_state["din_step"] == 1
        assert demo_ws.read_bytes("weekly.csv") == demo_bytes        # the demo is untouched

        at.text_input(key="din_name").set_value("Lakeside Hospital")
        _button(at, "din_go_upload").click().run()
        _ok(at)
        assert at.session_state["hospital_slug"] == "lakeside-hospital"
        new = H.Workspace.open("lakeside-hospital", store=store)
        assert not new.is_demo and len(new.series()) == len(pd.read_csv(io.BytesIO(own)))
        assert demo_ws.read_bytes("weekly.csv") == demo_bytes

        # with a non-demo hospital open, the name box starts with its name and the upload merges into it
        assert DI.default_name(new) == "Lakeside Hospital"
        extra = pd.read_csv(C.DEMO_DIR / "demo_general_hospital.csv").head(20).to_csv(index=False).encode()
        at.session_state["din_step"] = 1
        _drop(at, extra, "older_weeks.csv", "Lakeside Hospital")
        _button(at, "din_go_upload").click().run()
        _ok(at)
        merged = new.series()
        assert merged["week_start_date"].iloc[0] == "2022-10-02"     # older weeks added...
        assert merged["week_start_date"].iloc[-1] == "2026-10-25"    # ...and the existing ones kept


# ---------------------------------------------------------------- D8

def test_home():
    import json
    import home_example as E
    with cloud():
        at = _app(page=None)                                        # "/" is Home
        _ok(at)
        html = _html(at)
        assert ">epitrend</span>" in html and "fluwatch" not in html.lower()
        assert "2 weeks ahead." in html and "Now forecasting flu-like illness. More diseases next." in html
        assert [b.key for b in at.button] == ["home_start"]         # ONE button, no demo shortcuts
        start = _button(at, "home_start")
        assert start.label == "Get started →" and start.proto.type == "primary"

        # the example = Demo General's own weeks, forecast and Prepare plan; the visitor's session is untouched
        ref = DM.load_demo("general", store=S.MemoryStore())
        f, plans = PR.prepare_hospital(ref, allow_fetch=False)
        ex = E.example()
        assert ex["weeks"] == ref.series()["flu_like_visits"].tail(5).tolist()
        assert ex["forecast"] == [hz.visits_mid for hz in f.horizons] and ex["usual"] == plans[1].baseline
        res = plans[1].resources
        extras = [res["staff"].quantities[0], res["beds"].quantities[0], *res["medicines"].quantities]
        for text, q in zip(ex["pills"], extras, strict=True):
            assert text.startswith(f"+{q.extra():g} ") and text in html, text
        assert E.chart_html(ex) in "".join(h.proto.body for h in at.get("html"))
        assert "hospital_slug" not in at.session_state
        store = at.session_state["_fluwatch_store"] if "_fluwatch_store" in at.session_state else None
        assert store is None or not store.exists(H.slugify(DM.DEMOS["general"]["name"]), "profile.json")

        card = json.loads((C.MODEL_DIR / "flu" / "model_card.json").read_text(encoding="utf-8"))
        row = [r for r in card["metrics"]["A_locked_test"]
               if r["horizon"] == 1 and r["model"] == "Location-free " + card["model"]]
        assert len(row) == 1
        assert f"it spotted {row[0]['turns_caught']} of {row[0]['turns_total']} surges a week early." in html

        start.click().run()
        _ok(at)
        assert at.session_state["din_step"] == 1 and at.session_state["din_pending"] is None
        assert "Drop your CSV or Excel file here" in _html(at)       # Step 1

        at.switch_page(PAGE)                                        # (AppTest doesn't follow switch_page)
        _upload_sample(at, "general")                               # a hospital is open now: still one button
        at.switch_page("pages/home.py").run()
        _ok(at)
        assert [b.key for b in at.button] == ["home_start"]


# ---------------------------------------------------------------- D9

def _short_file():
    d = pd.read_csv(C.DEMO_DIR / "demo_urgent_care.csv")
    return d[(d.week_start >= "2025-10-05") & (d.week_start <= "2026-02-15")].to_csv(index=False).encode()


def _steps(at):
    """{step number: (type, disabled)} of the step bar."""
    return {i: (_button(at, f"stepbar_{i}").proto.type, _button(at, f"stepbar_{i}").disabled) for i in range(1, 5)}


def test_step_bar_navigation():
    with cloud():
        at = _app()                                                 # nothing open: only Step 1
        assert _steps(at) == {1: ("primary", False), 2: ("secondary", True), 3: ("secondary", True),
                              4: ("secondary", True)}
        _upload_sample(at, "general")                               # forecast: every step reachable
        assert _steps(at) == {1: ("secondary", False), 2: ("primary", False), 3: ("secondary", False),
                              4: ("secondary", False)}
        _button(at, "stepbar_4").click().run()                      # -> Prepare
        _ok(at)
        assert "Your prep checklist" in _html(at) and _steps(at)[4] == ("primary", False)
        at.switch_page("pages/prepare.py")
        _button(at, "stepbar_3").click().run()                      # -> Forecast
        assert "Why we think so" in _html(at) and _steps(at)[3] == ("primary", False)
        at.switch_page("pages/forecast.py")
        _button(at, "stepbar_2").click().run()                      # -> Step 2, all ticked (no replay)
        assert at.session_state["din_step"] == 2 and "din-static" in _html(at)
        at.switch_page(PAGE)
        _button(at, "stepbar_1").click().run()                      # -> Step 1
        assert at.session_state["din_step"] == 1 and "Drop your CSV or Excel file here" in _html(at)

        # too little history: Step 2 says "not yet" and offers more weeks; Forecast and Prepare stay locked
        at = _app()
        _drop(at, _short_file(), "short.csv", "Small Clinic")
        _button(at, "din_go_upload").click().run()
        _ok(at)
        html = _html(at)
        assert "Not yet: add" in html and _button(at, "din_see_forecast") is None
        assert _steps(at)[3][1] and _steps(at)[4][1]                # locked
        _button(at, "din_add_more").click().run()
        assert at.session_state["din_step"] == 1
        at.switch_page("pages/home.py").run()                       # Get started, then the step bar -> Step 2
        _button(at, "home_start").click().run()
        assert at.session_state["din_step"] == 1
        at.switch_page(PAGE)
        _button(at, "stepbar_2").click().run()
        assert at.session_state["din_step"] == 2 and "Not yet: add" in _html(at)

    # the Your data page and the legacy views are gone from the app (legacy files stay in the repo)
    assert not (ROOT / "app" / "pages" / "your_data.py").exists()
    assert (ROOT / "app" / "pages" / "overview.py").exists()
    dash = (ROOT / "app" / "dashboard.py").read_text(encoding="utf-8")
    assert 'st.navigation(MAIN, position="hidden")' in dash and "your_data" not in dash
    assert "overview.py" not in (ROOT / "app" / "pages" / "how_it_works.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- D10

def test_add_one_week_tab():
    with cloud():
        at = _app()
        _upload_sample(at, "general")                               # a demo is open: read-only
        at.session_state["din_step"] = 1
        at.run()
        assert "Demo hospitals can't be changed" in _html(at) and len(at.date_input) == 0

        at = _app()
        _drop(at, _short_file(), "short.csv", "Small Clinic")
        _button(at, "din_go_upload").click().run()
        ws = H.Workspace.open("small-clinic", store=at.session_state["_fluwatch_store"])
        n, checks = len(ws.series()), ws.read_bytes("checks.json")

        at.session_state["din_step"] = 1                            # a week far after the last: blocked
        at.run()
        at.date_input[0].set_value(pd.Timestamp("2026-06-07").date())
        at.number_input[0].set_value(5)
        at.number_input[1].set_value(500)
        [b for b in at.button if b.label == "Add this week"][0].click().run()
        _ok(at)
        assert "Nothing was saved" in _html(at) and at.session_state["din_step"] == 1
        assert len(ws.series()) == n and ws.read_bytes("checks.json") == checks

        at.date_input[0].set_value(pd.Timestamp("2026-02-22").date())   # the next week: saved -> Step 2
        [b for b in at.button if b.label == "Add this week"][0].click().run()
        _ok(at)
        assert len(ws.series()) == n + 1 and ws.series()["week_start_date"].iloc[-1] == "2026-02-22"
        assert at.session_state["din_step"] == 2


def test_reload_guard():
    """After a redeploy without a restart, a changed src/ module is dropped (with the app/ modules) so the next
    run imports it fresh; unchanged files drop nothing. (21 Dec: ImportError 'PRESET_SHORT' on Prepare.)"""
    import importlib
    import os
    import sys
    import tempfile
    import reload_guard
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "src").mkdir()
        (Path(tmp) / "app").mkdir()
        mod_file = Path(tmp) / "src" / "fw_guard_probe.py"
        mod_file.write_text("NAME = 'old'\n")
        app_file = Path(tmp) / "app" / "fw_guard_page.py"
        app_file.write_text("import fw_guard_probe\n")
        sys.path.insert(0, str(Path(tmp) / "src"))
        sys.path.insert(0, str(Path(tmp) / "app"))
        try:
            importlib.import_module("fw_guard_page")
            assert reload_guard.drop_stale_modules(tmp) == []                 # first look: only notes the times
            assert reload_guard.drop_stale_modules(tmp) == []                 # nothing changed: nothing dropped
            mod_file.write_text("NAME = 'old'\nNEW_NAME = 'new'\n")          # the redeploy
            t = os.stat(mod_file).st_mtime + 5
            os.utime(mod_file, (t, t))
            dropped = reload_guard.drop_stale_modules(tmp)
            assert set(dropped) == {"fw_guard_probe", "fw_guard_page"}, dropped
            assert importlib.import_module("fw_guard_probe").NEW_NAME == "new"     # imported fresh
        finally:
            sys.path.remove(str(Path(tmp) / "src"))
            sys.path.remove(str(Path(tmp) / "app"))
            for name in ("fw_guard_probe", "fw_guard_page"):
                sys.modules.pop(name, None)


ALL_TESTS = [
    ("D1 sample chip = old demo loading; no hospital -> Step 1", test_sample_chip_same_as_demo_loading),
    ("D2 preview shows the last 5 rows", test_preview_shows_last_five_rows),
    ("D3 blocking file stops at Step 1, nothing saved", test_blocking_file_stops_at_step_one),
    ("D4 reveal shows the engine's numbers", test_reveal_shows_engine_numbers),
    ("D5 no place names in the data-in flow", test_no_place_names_in_data_in_flow),
    ("D6 cloud mode: the flow writes nothing to disk", test_cloud_flow_writes_nothing),
    ("D7 a dropped file never merges into a demo", test_dropped_file_never_merges_into_a_demo),
    ("D8 Home: one button, example and facts match their sources", test_home),
    ("D9 step bar: unlocks, navigates, locks without a forecast; no Your data / legacy", test_step_bar_navigation),
    ("D10 Add one week tab: saves, blocks safely, demos read-only", test_add_one_week_tab),
    ("D11 a changed src/ module is reloaded after a redeploy", test_reload_guard),
]


def run_all():
    failed = 0
    for name, fn in ALL_TESTS:
        try:
            fn()
            print(f"Test {name}: PASS")
        except Exception as e:                       # noqa: BLE001
            failed += 1
            print(f"Test {name}: FAIL - {type(e).__name__}: {e}")
    return failed == 0


if __name__ == "__main__":
    sys.exit(0 if run_all() else 1)
