"""Optional real Chromium smoke test; run from repository root."""
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Handler, ThreadingHTTPServer

if __name__ == "__main__":
    if "--vercel" in sys.argv:
        from vercel_preview import VercelPreviewHandler
        request_handler = VercelPreviewHandler
    else:
        request_handler = Handler
    with ThreadingHTTPServer(("127.0.0.1", 0), request_handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                try:
                    page = browser.new_page(viewport={"width": 1365, "height": 900})
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(f"http://127.0.0.1:{server.server_port}", wait_until="networkidle")
                    expect(page.get_by_role("heading", name="Would you ship it?")).to_be_visible()
                    for scenario, title, weight, reason, row_count in (
                        ("healthy", "Promoted", "100%", "Within guardrails", 4),
                        ("errors", "Rolled back", "0%", "Error limit exceeded", 2),
                        ("slow", "Rolled back", "0%", "p95 ratio exceeded", 3),
                        ("sparse", "Paused", "5%", "Too few requests", 1),
                    ):
                        page.get_by_label("Scenario").select_option(scenario)
                        page.get_by_role("button", name="Run rollout").click()
                        expect(page.locator("#result-title")).to_have_text(title)
                        expect(page.locator("#weight")).to_have_text(weight)
                        expect(page.locator("#measurements tr")).to_have_count(row_count)
                        expect(page.locator("#measurements tr").last).to_contain_text(reason)
                    expect(page.locator("#stage-guards")).to_contain_text("Not evaluated")
                    page.get_by_label("Scenario").select_option("healthy")
                    page.get_by_role("button", name="Run rollout").click()
                    expect(page.locator("#result-title")).to_have_text("Promoted")
                    chart = page.get_by_role("img", name="p95 latency by traffic stage")
                    expect(chart).to_be_visible()
                    expect(chart.get_by_text("90%", exact=True)).to_be_visible()
                    page.get_by_role("button", name="Error rate").click()
                    expect(page.get_by_role("img", name="Error rate by traffic stage")).to_be_visible()
                    page.get_by_role("button", name="Inspect 25% stage", exact=True).click()
                    expect(page.get_by_role("heading", name="At 25% canary traffic")).to_be_visible()
                    expect(page.locator("#stage-guards")).to_contain_text("750 / 100 required")
                    page.get_by_role("button", name="Pin this run").click()
                    page.get_by_label("Min. requests per cohort").fill("151")
                    page.get_by_role("button", name="Run rollout").click()
                    expect(page.locator("#result-title")).to_have_text("Paused")
                    expect(page.locator("#measurements tr")).to_have_count(1)
                    expect(page.locator("#comparison")).to_contain_text("Promote at 100% traffic")
                    expect(page.locator("#comparison")).to_contain_text("Pause at 5% traffic")
                    expect(page.locator("#comparison")).to_contain_text("Same scenario and seed")
                    page.get_by_role("button", name="Clear pin").click()
                    expect(page.locator("#comparison")).to_be_hidden()
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.locator("body").evaluate("(b) => b.scrollWidth <= window.innerWidth"), "Mobile page overflows"
                    assert not errors, errors
                    print("Browser smoke passed: 4 scenarios, cohort chart, stage details, policy replay, mobile layout.")
                    if os.getenv("ROLLOUTLAB_SCREENSHOT"):
                        page.set_viewport_size({"width": 1365, "height": 900})
                        page.get_by_label("Min. requests per cohort").fill("100")
                        page.get_by_label("Scenario").select_option("slow")
                        page.get_by_role("button", name="Run rollout").click()
                        expect(page.locator("#result-title")).to_have_text("Rolled back")
                        page.get_by_role("button", name="p95 latency").click()
                        page.screenshot(path=os.environ["ROLLOUTLAB_SCREENSHOT"], full_page=True)
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join()
