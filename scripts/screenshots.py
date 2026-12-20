"""Screenshots of the hospital app at 1440px and 390px -> docs/screens/, driving the real app like a user:
Home -> 1 Upload -> 2 Check & learn -> 3 Forecast -> 4 Prepare.

    python run.py screenshots            (same as: python scripts/screenshots.py)
    python run.py screenshots prepare    only the cases whose name contains "prepare" (any words: any match)

Needs Playwright with Chromium (a development tool, not needed to run the app):
    pip install playwright
    python -m playwright install chromium

Cases (each at both widths):
  home                          the placeholder Home
  data_in_step1_sample          Step 1 with the Demo General sample selected (preview)
  data_in_step2                 Step 2 with every step ticked
  demo_general, demo_urgent_care            the Forecast page for each sample file
  data_in_blocked               a file with a duplicated week, flu-like > total and a negative count:
                                stopped at Step 1, all 3 problems listed, nothing saved
  data_in_step2_short           20 weeks inside one season: Step 2 says "not yet", Forecast/Prepare locked
  prepare_demo_general, prepare_demo_urgent_care, weekly_brief      Prepare (and its downloaded brief)
  prepare_no_settings           a real (non-demo) hospital with the Demo General weeks and NO settings
                                -> Prepare's four hospital-type options
  prepare_preset_district       the same kind of hospital after one click on "District Hospital"
                                -> results with the "Example values · District" pill
  prepare_card_edit             ... with the Beds card's "Details" open (ranges, how we got this, its own boxes)
The crafted files are written to a temporary folder and uploaded through the real drop box. The app runs in
local mode on a free port (its own server, stopped at the end); the hospitals it saves are removed again.
"""
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import config as C          # noqa: E402
from src import hospital as H        # noqa: E402

OUT = ROOT / "docs" / "screens"
WIDTHS = (1440, 390)
UPLOADS = {"data_in_blocked": ("sample_bad.csv", None),                       # (file name, hospital name)
           "data_in_step2_short": ("sample_short.csv", "Sample Community Clinic"),
           "prepare_no_settings": ("sample_city.csv", "Sample City Hospital"),
           "prepare_preset_district": ("sample_district.csv", "Sample District Hospital"),
           "prepare_card_edit": ("sample_edit.csv", "Sample Edit Hospital")}


# ---------------------------------------------------------------- 1. crafted upload files

def sample_uploads():
    """(case -> CSV bytes) for the crafted cases, built from the committed demo data."""
    d = pd.read_csv(C.DEMO_DIR / "demo_urgent_care.csv")
    short = d[(d.week_start >= "2025-10-05") & (d.week_start <= "2026-02-15")]      # one season, no earlier one
    bad = d.tail(12).reset_index(drop=True)
    bad.loc[3, "flu_like_visits"] = bad.loc[3, "total_visits"] + 50                 # flu-like > total
    bad.loc[9, "flu_like_visits"] = -4                                              # a negative count
    bad = pd.concat([bad, bad.iloc[[7]]], ignore_index=True)                        # a duplicated week
    return {"data_in_blocked": bad.to_csv(index=False).encode(),
            "data_in_step2_short": short.to_csv(index=False).encode(),
            "prepare_no_settings": (C.DEMO_DIR / "demo_general_hospital.csv").read_bytes(),
            "prepare_preset_district": (C.DEMO_DIR / "demo_general_hospital.csv").read_bytes(),
            "prepare_card_edit": (C.DEMO_DIR / "demo_general_hospital.csv").read_bytes()}


def write_uploads(folder):
    """The crafted files on disk, ready for the drop box. Returns {case: path}."""
    out = {}
    for case, data in sample_uploads().items():
        out[case] = Path(folder) / UPLOADS[case][0]
        out[case].write_bytes(data)
    return out


def remove_samples():
    """The hospitals the app saved for the crafted uploads (local mode -> data/hospitals/)."""
    for _, name in UPLOADS.values():
        if name:
            shutil.rmtree(C.HOSPITALS_DIR / H.slugify(name), ignore_errors=True)


# ---------------------------------------------------------------- 2. the app server

def free_port():
    with socket.socket() as s:
        s.bind(("localhost", 0))
        return s.getsockname()[1]


def start_app(port):
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "dashboard.py"),
                             "--server.headless", "true", "--server.port", str(port)],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            if urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=2).read() == b"ok":
                return proc
        except OSError:
            time.sleep(1)
    proc.terminate()
    raise RuntimeError("The app did not start within 60 seconds.")


# ---------------------------------------------------------------- 3-4. drive the app and shoot

def settle(page, text=None):
    """Wait for `text` to appear and for Streamlit to finish running the page."""
    page.wait_for_timeout(600)
    if text:
        page.get_by_text(text, exact=False).first.wait_for(timeout=120_000)
    page.wait_for_function("() => !document.querySelector('[data-testid=\"stStatusWidget\"] *')", timeout=120_000)
    page.wait_for_timeout(1500)


OVERFLOW_JS = """() => { const W = document.documentElement.clientWidth; const hits = [];
  document.querySelectorAll('[data-testid="stMainBlockContainer"] *').forEach(e => {
    const r = e.getBoundingClientRect(); let a = e.parentElement, clipped = false;
    while (a) { if (getComputedStyle(a).overflow === 'hidden' && a.getBoundingClientRect().right <= W + 1)
                  { clipped = true; break; } a = a.parentElement; }
    if (!clipped && r.width > 0 && r.right > W + 1) hits.push(e.tagName); });
  return hits.slice(0, 5); }"""


def shoot(page, path):
    """Full-content screenshot. Streamlit scrolls inside its main section, so grow the viewport to fit first."""
    width = page.viewport_size["width"]
    height = page.evaluate("() => document.querySelector('[data-testid=\"stMainBlockContainer\"]').scrollHeight") + 40
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_timeout(800)
    page.screenshot(path=str(path), full_page=True)
    over = page.evaluate(OVERFLOW_JS)
    print(f"  {path.relative_to(ROOT)}  ({width}x{height})" + (f"  WIDER THAN PAGE: {over}" if over else ""))
    return not over


def upload_file(page, path, name=None):
    """Home -> Get started -> Step 1: drop a file, type the hospital name, Upload this file."""
    page.get_by_role("button", name="Get started").click()
    settle(page, "Drop your CSV or Excel file here")
    page.locator("input[type=file]").first.set_input_files(str(path))
    settle(page, "Last 5 rows")
    if name:
        page.get_by_placeholder("e.g. City General Hospital").fill(name)
        page.keyboard.press("Enter")
        settle(page)
        page.get_by_role("button", name="Upload this file").click()
        settle(page, "Reading your data")


SAMPLE_CHIP = {"general": "demo_general_hospital.csv", "urgent": "demo_urgent_care.csv"}


def pick_sample(page, key):
    """Home -> Get started -> Step 1 -> the sample chip (preview shown)."""
    page.get_by_role("button", name="Get started").click()
    settle(page, "Drop your CSV or Excel file here")
    page.get_by_role("button", name=SAMPLE_CHIP[key]).click()
    settle(page, "Last 5 rows")


def load_sample(page, key, then_forecast=True):
    """Home -> Step 1 (sample chip) -> Upload this file -> Step 2 -> See your forecast -> Forecast."""
    pick_sample(page, key)
    page.get_by_role("button", name="Upload this file").click()
    settle(page, "Reading your data")
    page.get_by_role("button", name="See your forecast").wait_for(state="visible", timeout=30_000)
    if then_forecast:
        page.wait_for_timeout(4500)                       # let the reveal finish, as a user would
        page.get_by_role("button", name="See your forecast").click()
        settle(page, "Why we think so")


def go_prepare(page):
    page.get_by_role("button", name="4 Prepare").click()          # the step bar
    settle(page, "Your prep checklist")


def shoot_brief(page, browser, width, path):
    """Download the weekly brief through the real button, open the file and screenshot it."""
    with page.expect_download() as dl:
        page.get_by_role("button", name="Download weekly brief").click()
    file = OUT / "_brief.html"
    dl.value.save_as(str(file))
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    brief = ctx.new_page()
    brief.goto(file.as_uri())
    brief.wait_for_timeout(1200)
    brief.screenshot(path=str(path), full_page=True)
    print(f"  {path.relative_to(ROOT)}  (downloaded brief)")
    ctx.close()
    file.unlink()


CASES = ("home", "data_in_step1_sample", "data_in_step2", "demo_general", "demo_urgent_care", "data_in_blocked",
         "data_in_step2_short", "prepare_demo_general", "prepare_demo_urgent_care", "prepare_no_settings",
         "prepare_preset_district", "prepare_card_edit", "weekly_brief")


def take_all(url, files, only=()):
    from playwright.sync_api import sync_playwright
    ok = True
    cases = [c for c in CASES if not only or any(w in c for w in only)]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in WIDTHS:
            for case in cases:
                remove_samples()                                # each case starts from a fresh hospital
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                page.goto(url)
                settle(page, "Get started")                     # "/" is the Home page
                if case == "home":
                    pass
                elif case == "data_in_step1_sample":
                    pick_sample(page, "general")
                elif case == "data_in_step2":
                    load_sample(page, "general", then_forecast=False)
                    page.wait_for_timeout(4500)                 # every step revealed and ticked
                elif case in ("demo_general", "prepare_demo_general", "weekly_brief"):
                    load_sample(page, "general")
                elif case in ("demo_urgent_care", "prepare_demo_urgent_care"):
                    load_sample(page, "urgent")
                elif case == "data_in_blocked":
                    upload_file(page, files[case])
                    settle(page, "Nothing was saved")
                elif case == "data_in_step2_short":
                    upload_file(page, files[case], UPLOADS[case][1])
                    page.wait_for_timeout(4500)                 # every step revealed and ticked
                else:                                           # prepare_no_settings / _preset_district / _card_edit
                    upload_file(page, files[case], UPLOADS[case][1])
                    page.wait_for_timeout(4500)
                    page.get_by_role("button", name="See your forecast").click()
                    settle(page, "Why we think so")
                if case.startswith("prepare") or case == "weekly_brief":
                    go_prepare(page)
                if case in ("prepare_preset_district", "prepare_card_edit"):
                    page.get_by_role("button", name="District Hospital").click()
                    settle(page, "Example values · District")
                if case == "prepare_card_edit":
                    page.locator(".st-key-wcard_res_beds summary").first.click()     # the Beds card's Details
                    page.get_by_text("Your numbers for this card").first.wait_for(state="visible", timeout=30_000)
                    settle(page)
                if case == "weekly_brief":
                    shoot_brief(page, browser, width, OUT / f"{case}_{width}.png")
                else:
                    ok &= shoot(page, OUT / f"{case}_{width}.png")
                ctx.close()
        browser.close()
    return ok


def main():
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("Playwright is not installed. Run:\n  pip install playwright\n  python -m playwright install chromium")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    import tempfile
    remove_samples()                                            # start clean
    port = free_port()
    proc = start_app(port)
    print(f"App running on port {port}. Screenshots:")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            only = [a for a in sys.argv[1:] if a != "screenshots"]
            ok = take_all(f"http://localhost:{port}/", write_uploads(tmp), only)
    finally:
        proc.terminate()
        proc.wait(timeout=30)
        remove_samples()
    print("Done: screenshots in docs/screens/." + ("" if ok else " Some pages are wider than the screen: see above."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
