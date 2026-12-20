"""Screenshots of the hospital app at 1440px and 390px -> docs/screens/:
the placeholder Home, the 4 Forecast cases (UI v4), the 4 Prepare cases (Phase 3) and the data-in flow
(Step 1 with a sample file selected, Step 2 with every step ticked).

    python run.py screenshots            (same as: python scripts/screenshots.py)

Needs Playwright with Chromium (a development tool, not needed to run the app):
    pip install playwright
    python -m playwright install chromium

What it does:
  1. builds three uploads from the committed demo data and saves them in sample workspaces:
       - "Sample Community Clinic": 20 weeks inside one season          -> "Not enough history yet" hero
       - "Sample Test Hospital": a duplicated week, flu-like > total and a negative count
                                                                        -> "Your data needs a fix" hero (3 problems)
       - "Sample City Hospital": a real (non-demo) workspace with the Demo General weeks and NO settings
                                                                        -> Prepare's "Add your numbers" cards
  2. starts the app on a free local port (its own server, stopped at the end)
  3. drives the real app in Chromium like a user (demo buttons, typing the hospital name, the pill nav)
  4. saves a full-content screenshot per case and width, and reports anything wider than the page
  5. removes the two sample workspaces again (demo workspaces are rebuilt on every load anyway)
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
SAMPLES = {"not_enough_history": "Sample Community Clinic", "needs_a_fix": "Sample Test Hospital",
           "prepare_no_settings": "Sample City Hospital"}


# ---------------------------------------------------------------- 1. sample workspaces

def sample_uploads():
    """(name -> CSV bytes) for the two crafted cases, built from the committed demo data."""
    d = pd.read_csv(C.DEMO_DIR / "demo_urgent_care.csv")
    short = d[(d.week_start >= "2025-10-05") & (d.week_start <= "2026-02-15")]      # one season, no earlier one
    bad = d.tail(12).reset_index(drop=True)
    bad.loc[3, "flu_like_visits"] = bad.loc[3, "total_visits"] + 50                 # flu-like > total
    bad.loc[9, "flu_like_visits"] = -4                                              # a negative count
    bad = pd.concat([bad, bad.iloc[[7]]], ignore_index=True)                        # a duplicated week
    return {SAMPLES["not_enough_history"]: short.to_csv(index=False).encode(),
            SAMPLES["needs_a_fix"]: bad.to_csv(index=False).encode(),
            SAMPLES["prepare_no_settings"]: (C.DEMO_DIR / "demo_general_hospital.csv").read_bytes()}


def make_samples():
    for name, data in sample_uploads().items():
        shutil.rmtree(C.HOSPITALS_DIR / H.slugify(name), ignore_errors=True)       # start clean
        rep = H.Workspace.create(name).upload(data, "sample.csv")
        print(f"  {name}: {'blocked by ' + ', '.join(rep.codes()) if not rep.ok else 'checks passed'}")


def remove_samples():
    for name in SAMPLES.values():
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


def open_hospital(page, url, name):
    """As a user would: Your data -> type the hospital name -> Open or create -> Forecast."""
    page.goto(url + "your_data")
    settle(page, "Your hospital")
    page.get_by_placeholder("e.g. City General Hospital").fill(name)
    page.get_by_role("button", name="Open or create").click()
    settle(page, name)
    page.get_by_role("link", name="FluWatch home").click()          # the logo -> Home -> Continue with <name>
    settle(page, "Get started")
    page.get_by_role("button", name=f"Continue with {name}").click()
    settle(page)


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
    page.get_by_role("link", name="See what to prepare").click()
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


def take_all(url):
    from playwright.sync_api import sync_playwright
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in WIDTHS:
            for case in ("home", "data_in_step1_sample", "data_in_step2", "demo_general", "demo_urgent_care",
                         "not_enough_history", "needs_a_fix", "prepare_demo_general", "prepare_demo_urgent_care",
                         "prepare_no_settings", "weekly_brief"):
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
                else:
                    open_hospital(page, url, SAMPLES[case])
                    settle(page, {"not_enough_history": "Not enough history yet", "needs_a_fix": "Your data needs a fix",
                                  "prepare_no_settings": "Why we think so"}[case])
                if case.startswith("prepare") or case == "weekly_brief":
                    go_prepare(page)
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
    print("Sample workspaces:")
    make_samples()
    port = free_port()
    proc = start_app(port)
    print(f"App running on port {port}. Screenshots:")
    try:
        ok = take_all(f"http://localhost:{port}/")
    finally:
        proc.terminate()
        proc.wait(timeout=30)
        remove_samples()
    print("Done: 22 screenshots in docs/screens/." + ("" if ok else " Some pages are wider than the screen: see above."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
