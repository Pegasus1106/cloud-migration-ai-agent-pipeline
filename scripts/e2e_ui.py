"""Browser end-to-end test of the CloMap web app (drives the installed Microsoft Edge / Chrome via Playwright).

    python scripts/e2e_ui.py [--base http://127.0.0.1:8000] [--out results/screenshots/webapp] [--code CODE] [--mobile]

Walks the full visitor path through the planner console (inventory -> constraints chat -> run -> human review ->
plan -> dependency map -> ask -> audit), pokes the Dodo and the theme toggle, fails on any page or console error,
and saves a screenshot per step.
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
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=a.channel, headless=True)
        vp = {"width": 412, "height": 900} if a.mobile else {"width": 1440, "height": 900}
        ctx = browser.new_context(viewport=vp, device_scale_factor=a.scale or (2 if a.mobile else 1))
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: m.type == "error" and "favicon" not in m.text and errors.append(f"console: {m.text}"))
        tag = "m_" if a.mobile else ""

        def shot(name, el=None):
            path = str(out / f"{tag}{name}.png")
            if el is not None:
                page.locator(el).screenshot(path=path)
            else:
                page.screenshot(path=path)
            print(f"  saved {tag}{name}.png")

        page.goto(a.base + (f"/?code={a.code}" if a.code else ""), wait_until="networkidle")
        expect(page.locator("#hero-title")).to_be_visible()
        if a.code and page.locator("#auth-dialog[open]").count():
            page.fill("#auth-code", a.code)
            page.click("#auth-form button[type=submit]")
        expect(page.locator("tr[data-ds='D1']")).to_be_visible(timeout=30000)
        page.wait_for_timeout(600)
        shot("00_hero")

        page.locator(".site-head [data-start]").click()
        page.wait_for_timeout(900)
        page.locator("tr[data-ds='D1'] input").check()
        expect(page.locator("#to-constraints")).to_be_visible(timeout=30000)
        shot("01_inventory", "#console")

        page.click("#to-constraints")
        expect(page.locator("#prompt")).to_be_visible()
        page.fill("#prompt", "Keep each wave under 3 TB, move the CRM and payment gateway apps early, "
                             "and start with a small low-risk pilot wave.")
        page.click("#send")
        expect(page.locator(".msg.sys", has_text="Proposal loaded")).to_be_visible(timeout=120000)
        shot("02_constraints", "#console")

        page.click("#f-confirm")
        expect(page.locator("#start")).to_be_enabled(timeout=10000)
        page.click("#start")
        expect(page.locator(".dodo.busy")).to_be_visible(timeout=30000)
        expect(page.locator("#submit-review")).to_be_visible(timeout=300000)
        shot("03_review", "#console")
        for item in page.locator("[data-item]").all():   # approve exceptions, acknowledge data gaps
            for action in ("approve_exception", "acknowledge"):
                radio = item.locator(f"input[value='{action}']")
                if radio.count():
                    radio.check(force=True)
        page.click("#submit-review")
        expect(page.locator("#open-plan")).to_be_visible(timeout=300000)
        shot("04_run_done", "#console")

        page.click("#open-plan")
        expect(page.locator("#wave-chart svg")).to_be_visible(timeout=30000)
        page.locator("details.wave").first.click()
        page.wait_for_timeout(3500)   # let the toast fade
        shot("05_plan", "#console")

        page.click("[data-go='graph']")
        expect(page.locator("#graph svg")).to_be_visible(timeout=30000)
        shot("06_graph", "#console")

        page.click("[data-go='ask']")
        page.locator("[data-q]").first.click()
        expect(page.locator(".answer .q")).to_be_visible(timeout=120000)
        page.locator(".answer details summary").first.click()
        shot("07_ask", "#console")

        page.click("[data-go='audit']")
        expect(page.locator("text=Event log")).to_be_visible(timeout=30000)
        shot("08_audit", "#console")

        page.locator(".dodo-btn").click()
        expect(page.locator(".dodo-bubble.on")).to_be_visible(timeout=5000)

        page.click("#theme-toggle")
        expect(page.locator("html[data-theme='dark']")).to_have_count(1)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(400)
        shot("09_hero_dark")
        page.click("[data-go='plan']")
        page.wait_for_timeout(300)
        shot("10_plan_dark", "#console")
        page.click("#theme-toggle")
        expect(page.locator("html[data-theme='light']")).to_have_count(1)

        page.locator("#why").scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        shot("11_why", "#why")
        page.locator("[data-detail='agents']").click()
        expect(page.locator("#detail-dialog[open]")).to_be_visible()
        page.wait_for_timeout(500)   # let the 0.3 s pop-in finish
        shot("11b_detail")
        page.locator(".detail-close").click()
        page.locator("#how").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        page.locator("[data-rail='1']").click()
        page.wait_for_timeout(700)
        shot("11c_how", "#how")
        page.locator("#results").scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        shot("11d_results", "#results")
        page.locator("#team").scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        shot("12_team", "#team")
        browser.close()
    if errors:
        print("ERRORS:\n  " + "\n  ".join(errors))
        return 1
    print("UI OK: every step rendered without page or console errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
