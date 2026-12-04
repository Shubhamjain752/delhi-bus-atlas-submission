"""Check both the journey API and the passenger's exit selector on a running Atlas site."""
import argparse
from playwright.sync_api import sync_playwright


def check(page, url):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.locator("#origin").fill("28.695213,77.214096")
    page.locator("#destination").fill("28.682082,77.197945")
    page.locator("#depart").fill("2026-10-26T08:35")
    with page.expect_response(lambda r: "/journeys?" in r.url and "2026-10-26" in r.url) as response:
        page.locator("button.submit").click()
    assert response.value.ok
    first = response.value.json()["journeys"][0]
    trips = [first, *first["boarding_options"]]
    assert len(trips) >= 2
    platform = None
    routes = set()
    for trip in trips:
        assert sum(leg["seconds"] for leg in trip["legs"]) == trip["duration_seconds"]
        bus = [leg for leg in trip["legs"] if leg["mode"] == "bus"][-1]
        platform = platform or bus["from"]["id"]
        assert bus["from"]["id"] == platform
        for line in bus["boarding_routes"]:
            assert line["route_id"] not in routes
            routes.add(line["route_id"])
    buttons = page.locator(".joint-line")
    buttons.first.wait_for()
    assert buttons.count() == len(trips)
    for width in (390, 1280):
        page.set_viewport_size({"width": width, "height": 850})
        for i in [*range(1, len(trips)), 0]:
            buttons.nth(i).click()
            assert buttons.nth(i).get_attribute("aria-pressed") == "true"
            assert page.locator('.joint-line[aria-pressed="true"]').count() == 1
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if trips[i]["egress_walk_seconds"] == 0:
                assert "Destination at this stop" in buttons.nth(i).inner_text()
    page.locator("#origin").fill("28.705913,77.138568")
    page.locator("#destination").fill("28.700093,77.151621")
    page.locator("#depart").fill("2026-10-28T12:41")
    with page.expect_response(lambda r: "/journeys?" in r.url and "2026-10-28" in r.url):
        page.locator("button.submit").click()
    notice = page.locator(".before-walk")
    notice.wait_for()
    assert "971DOWN" in notice.inner_text()
    notice.get_by_role("button").click()
    assert "Pitampura CD Block" in page.locator("#details").inner_text()
    assert not notice.count()
    assert not errors, errors
    print("Checked", len(routes), "lines and", len(trips), "exits at two screen widths")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_default_timeout(120000)
        check(page, args.url)
        browser.close()
