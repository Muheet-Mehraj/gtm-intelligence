"""Run against a local app or the public demo with Playwright Chromium."""
import sys
from playwright.sync_api import sync_playwright


def smoke(url):
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(error.name))
        response = page.goto(url, wait_until="domcontentloaded", timeout=120000)
        print("GET", url, response.status, flush=True)
        assert response.ok
        field = page.locator(".search-input")
        field.fill("Microsoft software")
        page.locator(".run-btn").click()
        card = page.locator(".co-card").filter(has_text="Microsoft").first
        card.wait_for(timeout=90000)
        print("Microsoft result visible", flush=True)
        card.click()
        page.get_by_role("button", name="EVIDENCE", exact=True).click()
        page.locator(".detail-panel").get_by_text("MSFT", exact=False).first.wait_for()
        page.get_by_role("button", name="FIT", exact=True).click()
        page.locator(".detail-panel").get_by_text("SHAP", exact=False).first.wait_for()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.locator(".search-input").is_visible()
        assert not errors, errors
        print("Evidence, SHAP and mobile search visible. No page errors.", flush=True)
        browser.close()


if __name__ == "__main__":
    smoke(sys.argv[1])
