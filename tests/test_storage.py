"""Storage tests: local mode keeps workspaces on disk; cloud mode keeps them only in the visitor's memory.

Run:  python run.py test   (or: python -m tests.test_storage)

S1  local mode: a workspace, an upload and settings are files under the store's folder
S2  cloud mode: the same steps write NOTHING to disk (every file under the repo is unchanged)
S3  two cloud visitors never see each other's workspaces
S4  a demo loads the same in both modes, and data/demo/ is only read
S5  cloud-mode switch: FLUWATCH_CLOUD=1 / 0, and off by default on this machine
S6  the app in cloud mode, through the data-in flow (Step 1 Upload): a sample file, a new hospital from an
    uploaded file, one added week, Prepare + saved settings, all with nothing written to disk.
    In local mode the app still saves to data/hospitals/.
S7  fonts: embedded in the CSS in cloud mode, static-served locally
"""
import hashlib
from datetime import date
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import config as C            # noqa: E402
from src import demo                   # noqa: E402
from src import prepare as PR          # noqa: E402
from src import storage as S           # noqa: E402
from src.hospital import Workspace     # noqa: E402

DEMO_CSV = C.DEMO_DIR / demo.DEMOS["general"]["file"]


@contextmanager
def cloud(flag="1"):
    """Temporarily switch cloud mode on (or off) through the environment variable."""
    old = os.environ.get("FLUWATCH_CLOUD")
    os.environ["FLUWATCH_CLOUD"] = flag
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("FLUWATCH_CLOUD", None)
        else:
            os.environ["FLUWATCH_CLOUD"] = old


def repo_files():
    """{path: (size, mtime)} for every file in the repo except .git and Python caches."""
    out = {}
    for p in ROOT.rglob("*"):
        parts = set(p.relative_to(ROOT).parts)
        if p.is_file() and not parts & {".git", "__pycache__", ".pytest_cache"}:
            st_ = p.stat()
            out[str(p.relative_to(ROOT))] = (st_.st_size, st_.st_mtime_ns)
    return out


def changed(before, after):
    return sorted(set(after) - set(before)) + sorted(k for k in before if after.get(k) != before[k])


def digest(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).glob("*")) if p.is_file()}


def _fill(ws):
    """The same steps a visitor takes: upload a file, add one week, save settings."""
    rep = ws.upload(DEMO_CSV, "upload.csv", allow_fetch=False)
    assert rep.ok, rep
    last = ws.series()["week_start_date"].iloc[-1]
    ws.add_week(last, 30, 1000, allow_fetch=False)                    # a correction of the last week
    assert PR.save_settings(ws, demo.DEMO_SETTINGS["general"]) == {}


def test_local_mode_writes_to_disk():
    with tempfile.TemporaryDirectory() as tmp:
        store = S.DiskStore(tmp)
        ws = Workspace.create("Local Clinic", store=store)
        _fill(ws)
        folder = Path(tmp) / "local-clinic"
        names = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
        assert {"profile.json", "weekly.csv", "checks.json", "settings.json"} <= names, names
        assert any(n.startswith("uploads/") for n in names), names
        again = Workspace.open("local-clinic", root=tmp)                 # reopened from disk
        assert len(again.series()) == len(ws.series()) and PR.load_settings(again).values["admit_pct"] == 8


def test_cloud_mode_writes_nothing():
    before = repo_files()
    with cloud():
        store = S.MemoryStore()
        ws = Workspace.create("Cloud Clinic", store=store)
        _fill(ws)
        d = demo.load_demo("general", store=store)
        PR.prepare_hospital(d, allow_fetch=True)                        # cloud mode refuses to fetch anyway
        PR.prepare_hospital(ws, allow_fetch=True)
    assert not changed(before, repo_files()), changed(before, repo_files())[:5]
    assert store.exists("cloud-clinic", "weekly.csv") and store.exists("cloud-clinic", "settings.json")
    assert not (C.HOSPITALS_DIR / "cloud-clinic").exists()


def test_visitors_are_isolated():
    a, b = S.MemoryStore(), S.MemoryStore()
    Workspace.create("Shared Name Hospital", store=a).upload(DEMO_CSV, "x.csv", allow_fetch=False)
    assert not b.exists("shared-name-hospital", "profile.json")
    wb = Workspace.create("Shared Name Hospital", store=b)                  # same name, other visitor
    assert wb.series() is None and a.id != b.id
    assert len(Workspace.open("shared-name-hospital", store=a).series()) > 0


def test_demo_same_in_both_modes_and_read_only():
    before = digest(C.DEMO_DIR)
    with tempfile.TemporaryDirectory() as tmp:
        disk = demo.load_demo("general", root=Path(tmp))
        mem = demo.load_demo("general", store=S.MemoryStore())
        f1, p1 = PR.prepare_hospital(disk, allow_fetch=False)
        f2, p2 = PR.prepare_hospital(mem, allow_fetch=False)
        assert [h.band for h in f1.horizons] == [h.band for h in f2.horizons]
        assert p1[1].text_fields() == p2[1].text_fields()
        assert PR.load_settings(mem).demo and mem.is_demo
    assert digest(C.DEMO_DIR) == before                                     # data/demo/ untouched


def test_cloud_switch():
    with cloud("1"):
        assert S.cloud_mode()
    with cloud("0"):
        assert not S.cloud_mode()
    old = os.environ.pop("FLUWATCH_CLOUD", None)
    try:
        assert S.cloud_mode() == Path(S.__file__).resolve().as_posix().startswith("/mount/src/")
    finally:
        if old is not None:
            os.environ["FLUWATCH_CLOUD"] = old


def _app():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app" / "dashboard.py"), default_timeout=300)
    at.run()
    at.switch_page("pages/data_in.py").run()       # Step 1 (AppTest doesn't follow st.switch_page: pin it)
    return at


def _ok(at):
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def test_app_in_both_modes():
    before = repo_files()
    with cloud():
        at = _app()
        [b for b in at.button if b.key == "din_chip_general"][0].click().run()       # the sample file
        [b for b in at.button if b.key == "din_go_upload"][0].click().run()
        for page in ("pages/forecast.py", "pages/prepare.py"):
            at.switch_page(page).run()
            _ok(at)
        at.switch_page("pages/data_in.py")                              # Step 1: a file of our own
        at.session_state["din_step"] = 1
        at.session_state["din_pending"] = {"kind": "file", "name": "upload.csv", "data": DEMO_CSV.read_bytes()}
        at.run()
        at.text_input(key="din_name").set_value("Cloud Test Hospital")
        [b for b in at.button if b.key == "din_go_upload"][0].click().run()
        _ok(at)
        store = at.session_state["_fluwatch_store"]
        assert store.kind == "memory" and store.exists("cloud-test-hospital", "weekly.csv")
        ws = Workspace.open("cloud-test-hospital", store=store)
        n = len(ws.series())
        at.session_state["din_step"] = 1                                # Step 1, "Add one week" tab
        at.run()
        at.date_input[0].set_value(date(2026, 11, 2))
        at.number_input[0].set_value(30)
        at.number_input[1].set_value(1000)
        [b for b in at.button if b.label == "Add this week"][0].click().run()
        _ok(at)
        assert len(ws.series()) == n + 1 and ws.series()["week_start_date"].iloc[-1] == "2026-11-01"
        at.switch_page("pages/prepare.py").run()
        _ok(at)
        [b for b in at.button if b.key == "preset_district"][0].click().run()     # a hospital-type preset
        _ok(at)
        assert PR.load_settings(ws).example and PR.load_settings(ws).preset == "district"
    assert not changed(before, repo_files()), changed(before, repo_files())[:5]

    with cloud("0"):                                                    # local mode: saved on disk as before
        at = _app()
        [b for b in at.button if b.key == "din_chip_urgent"][0].click().run()
        [b for b in at.button if b.key == "din_go_upload"][0].click().run()
        _ok(at)
        assert "_fluwatch_store" not in at.session_state
        assert (C.HOSPITALS_DIR / "demo-urgent-care" / "settings.json").exists()
        at.switch_page("pages/forecast.py").run()
        _ok(at)


def test_fonts_per_mode():
    """Cloud: both bundled fonts embedded in the CSS (load whatever URL the app is served at).
    Local: static-served files, as before."""
    sys.path.insert(0, str(ROOT / "app"))
    import theme
    with cloud():
        css = theme._fonts()
        assert css.count("data:font/woff2;base64,") == 2 and "Unbounded" in css and "Outfit" in css
    with cloud("0"):
        css = theme._fonts()
        assert "app/static/fonts/unbounded-latin.woff2" in css and "base64" not in css


ALL_TESTS = [
    ("S1 local mode saves workspaces to disk", test_local_mode_writes_to_disk),
    ("S2 cloud mode writes nothing to disk", test_cloud_mode_writes_nothing),
    ("S3 cloud visitors are isolated", test_visitors_are_isolated),
    ("S4 demo same in both modes; data/demo read-only", test_demo_same_in_both_modes_and_read_only),
    ("S5 cloud-mode switch", test_cloud_switch),
    ("S6 the app in cloud and local mode", test_app_in_both_modes),
    ("S7 fonts: embedded on the cloud, static-served locally", test_fonts_per_mode),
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
