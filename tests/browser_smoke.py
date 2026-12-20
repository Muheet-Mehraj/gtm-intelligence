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
        assert page.locator("h1").inner_text().split() == (
            "Public-company directory search with cited outreach questions".split())
        assert "Cold start may take 30–50 s" in page.locator("#cold-start").inner_text()
        field.fill("Microsoft software")
        page.locator(".run-btn").click()
        card = page.locator(".co-card").filter(has_text="Microsoft").first
        card.wait_for(timeout=90000)
        print("Microsoft result visible", flush=True)
        assert "Campaign fit (demo rubric)" in card.inner_text()
        assert "ICP" not in page.locator("body").inner_text()
        assert "Name match" in card.locator(".why").inner_text()
        assert page.locator(".co-card").count() == page.locator(".why").count()
        assert page.locator(".co-name").filter(has_text="Microsoft").count() == 1
        assert page.locator(".co-card").count() == 1
        card.click()
        page.get_by_role("button", name="EVIDENCE", exact=True).click()
        page.locator(".detail-panel").get_by_text("MSFT", exact=False).first.wait_for()
        page.get_by_role("button", name="FIT", exact=True).click()
        page.locator(".detail-panel").get_by_text("SHAP", exact=False).first.wait_for()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.locator(".search-input").is_visible()
        field.fill("Alphabet")
        page.locator(".run-btn").click()
        alphabet = page.locator(".co-name").filter(has_text="Alphabet")
        alphabet.first.wait_for(timeout=90000)
        assert alphabet.count() == 1
        assert page.locator("#cold-start").is_visible()
        field.fill("Payment processing")
        page.locator(".run-btn").click()
        cards = page.locator(".co-card")
        cards.nth(4).wait_for(state="attached", timeout=90000)
        for width, height in [(1514, 720), (390, 844)]:
            page.set_viewport_size({"width": width, "height": height})
            assert cards.count() == 5
            for item in cards.all():
                assert item.locator(".mpill").count() == 5
                assert item.locator(".why").inner_text().strip()
                assert item.evaluate("""card =>
                    card.scrollHeight <= card.clientHeight + 1 &&
                    card.scrollWidth <= card.clientWidth + 1
                """), f"Clipped card at {width}px"
            last = cards.last.locator(".why")
            last.scroll_into_view_if_needed()
            assert last.evaluate("""reason => {
                const list = reason.closest('.companies-list').getBoundingClientRect();
                const box = reason.getBoundingClientRect();
                return box.top >= list.top && box.bottom <= list.bottom + 1;
            }""")
        assert not errors, errors
        print("Evidence, SHAP and mobile search visible. No page errors.", flush=True)
        browser.close()


if __name__ == "__main__":
    smoke(sys.argv[1])
