# 04_audit.py
"""
Step 4: collect network requests, cookies and screenshots for each site.

Usage:
    uv run 04_audit.py            # all sample sites (S01-S40) that are not done yet
    uv run 04_audit.py S11 R02    # only the given SiteIDs (pilot, repeat, reserve)

For every site a fresh, empty browser context is opened:
  before        page is loaded and recorded for 30 s -> screenshot + cookies
  after_reject  you reject cookies (shortest path) and press Enter in the terminal;
                recording continues 5 s more -> screenshot + cookies
  after_reload  start URL is loaded again and recorded for 30 s -> screenshot + cookies

Outputs (data/collection/):
  requests.csv   every network request, labelled with its phase
  cookies.csv    all cookies at the end of each phase
  errors.csv     sites that failed and why
  run_info.json  browser and OS version, settings, start and end of each run
  <SiteID>/      before.png, after_reject.png, after_reload.png, session.har, DONE

Sites with a DONE file are skipped, so the script can be stopped (Ctrl+C) and
started again. Only sites with DONE are complete and may be analysed.
"""

import csv
import json
import platform
import shutil
import sys
import threading
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from playwright.sync_api import sync_playwright

SAMPLE = Path("data/processed/sample.csv")
OUT = Path("data/collection")

WAIT_BEFORE = 30        # seconds recorded after the first page load
WAIT_AFTER_REJECT = 5   # seconds recorded after you press Enter
WAIT_AFTER_RELOAD = 30  # seconds recorded after the reload (as in Rasaii et al., 2025)
VIEWPORT = {"width": 1366, "height": 768}
SCALE = 2               # screenshots in double resolution (for contrast measurement)
LOCALE = "cs-CZ"
TIMEZONE = "Europe/Prague"

# Columns of the output CSV files
FIELDS = {
    "requests": ["SiteID", "phase", "time", "url", "host", "resource_type", "method"],
    "cookies": ["SiteID", "phase", "name", "domain", "path", "expires",
                "http_only", "secure", "same_site"],
    "errors": ["SiteID", "time", "phase", "error"],
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def remove_rows(site_ids):
    """Delete rows of unfinished sites (e.g. from an interrupted run) before re-measuring them."""
    for name in ("requests", "cookies"):
        path = OUT / f"{name}.csv"
        if not path.exists():
            continue
        with open(path, encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["SiteID"] not in site_ids]
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS[name])
            writer.writeheader()
            writer.writerows(rows)


def open_writers():
    """Open the output CSVs for appending; write the header only for a new file."""
    files, writers = {}, {}
    for name, fields in FIELDS.items():
        path = OUT / f"{name}.csv"
        is_new = not path.exists()
        files[name] = open(path, "a", encoding="utf-8", newline="")
        writers[name] = csv.DictWriter(files[name], fieldnames=fields)
        if is_new:
            writers[name].writeheader()
    return files, writers


def wait_for_enter(page, prompt):
    """Wait for Enter in the terminal while the browser keeps working,
    so requests made during your clicks are still recorded."""
    pressed = threading.Event()

    def reader():
        input(prompt)
        pressed.set()

    threading.Thread(target=reader, daemon=True).start()
    while not pressed.is_set():
        page.wait_for_timeout(250)  # lets Playwright process browser events


def audit_site(browser, site, w):
    sid = site["SiteID"]
    url = "https://" + site["AuditURL"]
    site_dir = OUT / sid
    if site_dir.exists():           # leftovers of an unfinished attempt
        shutil.rmtree(site_dir)
    site_dir.mkdir(parents=True)

    context = browser.new_context(
        viewport=VIEWPORT,
        device_scale_factor=SCALE,
        locale=LOCALE,
        timezone_id=TIMEZONE,
        record_har_path=str(site_dir / "session.har"),
    )
    phase = {"name": "before"}      # dict, so the inner functions can change it

    def on_request(req):
        if phase["name"] is None:   # closing: ignore
            return
        w["requests"].writerow({
            "SiteID": sid, "phase": phase["name"], "time": now(), "url": req.url,
            "host": urlparse(req.url).hostname or "",
            "resource_type": req.resource_type, "method": req.method,
        })

    context.on("request", on_request)   # whole context: also catches pop-ups
    page = context.new_page()

    def snapshot(name, seconds):
        page.wait_for_timeout(seconds * 1000)
        page.screenshot(path=str(site_dir / f"{name}.png"))
        for c in context.cookies():
            w["cookies"].writerow({
                "SiteID": sid, "phase": name, "name": c["name"], "domain": c["domain"],
                "path": c.get("path"), "expires": c.get("expires"),
                "http_only": c.get("httpOnly"), "secure": c.get("secure"),
                "same_site": c.get("sameSite"),
            })

    ok = False
    try:
        # Phase 1: before any interaction
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        snapshot("before", WAIT_BEFORE)

        # Phase 2: you reject
        phase["name"] = "after_reject"
        wait_for_enter(page,
                       "   Reject cookies by the shortest path and count your clicks\n"
                       "   (no reject option / pay-or-consent / no banner: click nothing).\n"
                       "   Then press Enter here... ")
        snapshot("after_reject", WAIT_AFTER_REJECT)

        # Phase 3: load the start URL again (cookies kept) - is the refusal respected?
        # goto instead of reload: if the banner navigated to another page
        # (e.g. a consent-settings page), we still measure the homepage.
        phase["name"] = "after_reload"
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        snapshot("after_reload", WAIT_AFTER_RELOAD)
        ok = True
    except Exception as e:
        message = str(e).splitlines()[0][:300]
        w["errors"].writerow({"SiteID": sid, "time": now(),
                              "phase": phase["name"], "error": message})
        print(f"   ERROR in phase {phase['name']}: {message}")
    finally:
        phase["name"] = None        # requests fired while closing are not recorded
        context.close()             # also writes session.har

    if ok:
        (site_dir / "DONE").write_text(now())
        print("   Done. Write V4 (clicks to reject) and notes into banner_codes.xlsx.")


def save_run_info(run):
    path = OUT / "run_info.json"
    runs = json.loads(path.read_text()) if path.exists() else []
    runs.append(run)
    path.write_text(json.dumps(runs, indent=2))


def main():
    sample = pd.read_csv(SAMPLE, encoding="utf-8-sig")
    if len(sys.argv) > 1:
        wanted = sys.argv[1:]
        sites = sample[sample["SiteID"].isin(wanted)]
        unknown = set(wanted) - set(sites["SiteID"])
        if unknown:
            sys.exit(f"Unknown SiteID: {', '.join(sorted(unknown))}")
    else:
        sites = sample[sample["Role"] == "sample"]

    todo = [s for s in sites.to_dict("records") if not (OUT / s["SiteID"] / "DONE").exists()]
    if not todo:
        print("Nothing to do - all selected sites are done.")
        return

    OUT.mkdir(parents=True, exist_ok=True)
    remove_rows({s["SiteID"] for s in todo})
    files, w = open_writers()
    run = {"started": now(), "sites": [s["SiteID"] for s in todo]}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="chrome",
                headless=False,
                # behave like a regular user's browser: hide the automation flag
                args=["--disable-blink-features=AutomationControlled"],
                ignore_default_args=["--enable-automation"],
            )
            run.update({
                "browser": f"Google Chrome {browser.version}",
                "os": f"macOS {platform.mac_ver()[0]}",
                "playwright": version("playwright"),
                "viewport": f"{VIEWPORT['width']}x{VIEWPORT['height']} @{SCALE}x",
                "locale": LOCALE, "timezone": TIMEZONE,
                "automation_flag_hidden": True,
                "wait_seconds": {"before": WAIT_BEFORE, "after_reject": WAIT_AFTER_REJECT,
                                 "after_reload": WAIT_AFTER_RELOAD},
            })
            for i, site in enumerate(todo, 1):
                print(f"\n[{i}/{len(todo)}] {site['SiteID']}  {site['Sector']}  {site['AuditURL']}")
                audit_site(browser, site, w)
                for f in files.values():
                    f.flush()       # save after every site
            browser.close()
    finally:
        run["finished"] = now()
        for f in files.values():
            f.close()
        save_run_info(run)
    print("\nFinished. Check errors.csv; next step: 05_classify.py")


if __name__ == "__main__":
    main()