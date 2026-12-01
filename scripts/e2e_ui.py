"""Browser end-to-end test of the web app (drives the installed Microsoft Edge / Chrome via Playwright).

    python scripts/e2e_ui.py [--base http://127.0.0.1:8000] [--out results/screenshots/webapp] [--code CODE] [--mobile]

Clicks through every step a visitor would, fails on any page error, and saves a screenshot per step.
"""

import argparse
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default="results/screenshots/webapp")
    ap.add_argument("--code", default="")
    ap.add_argument("--mobile", action="store_true")
    ap.add_argument("--channel", default="msedge")
    ap.add_argument("--scale", type=float, default=None, help="device scale factor (2 = print-quality screenshots)")
    ap.add_argument("--viewport-only", action="store_true", help="screenshot the visible viewport, not the full page")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=a.channel, headless=True)
        vp = {"width": 412, "height": 900} if a.mobile else {"width": 1440, "height": 960}
        page = browser.new_page(viewport=vp, device_scale_factor=a.scale or (2 if a.mobile else 1))
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
        tag = "m_" if a.mobile else ""

        def shot(name):
            page.screenshot(path=str(out / f"{tag}{name}.png"), full_page=not (a.mobile or a.viewport_only))
            print(f"  saved {tag}{name}.png")

        page.goto(a.base + (f"/?code={a.code}" if a.code else ""), wait_until="networkidle")
        if a.code and page.locator("#auth-dialog[open]").count():
            page.fill("#auth-code", a.code)
            page.click("#auth-form button")
        expect(page.locator(".ds").first).to_be_visible(timeout=20000)
        page.click("[data-ds='D1']")
        expect(page.locator("text=Continue → describe constraints")).to_be_visible(timeout=20000)
        shot("01_inventory")

        page.click("text=Continue → describe constraints")
        expect(page.locator("#prompt")).to_be_visible()
        page.fill("#prompt", "Keep each wave under 3 TB, move the CRM and payment gateway apps early, "
                             "and start with a small low-risk pilot wave.")
        page.click("#send")
        expect(page.locator(".msg.sys", has_text="Proposal loaded")).to_be_visible(timeout=120000)
        shot("02_constraints")

        page.click("#f-confirm")
        expect(page.locator("#start")).to_be_visible()
        page.click("#start")
        expect(page.locator("#submit-review")).to_be_visible(timeout=300000)
        shot("03_review")
        page.click("#accept-all")
        expect(page.locator("text=Open the plan →")).to_be_visible(timeout=300000)
        shot("04_run_done")

        page.click("text=Open the plan →")
        expect(page.locator("#wave-chart svg")).to_be_visible(timeout=30000)
        page.locator("details.wave").first.click()
        shot("05_plan")

        page.click("[data-go='graph']")
        expect(page.locator("#graph svg")).to_be_visible(timeout=30000)
        shot("06_graph")

        page.click("[data-go='ask']")
        page.locator("[data-q]").first.click()
        expect(page.locator(".answer .q")).to_be_visible(timeout=120000)
        page.locator(".answer details summary").first.click()
        shot("07_ask")

        page.click("[data-go='audit']")
        expect(page.locator("text=Event log")).to_be_visible(timeout=30000)
        shot("08_audit")
        browser.close()
    if errors:
        print("ERRORS:\n  " + "\n  ".join(errors))
        return 1
    print("UI OK: every step rendered without page errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
