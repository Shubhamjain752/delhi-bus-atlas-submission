"""Exercise the passenger controls on a running Atlas server with Playwright."""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


def check(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def run(action, matches=lambda params: True):
        def wanted(response):
            url = urlsplit(response.url)
            return url.path == "/journeys" and matches(parse_qs(url.query))

        with page.expect_response(wanted, timeout=180000) as pending:
            action()
        response = pending.value
        assert response.ok, response.status
        result = response.json()
        for journey in result["journeys"]:
            total = sum(leg["seconds"] for leg in journey["legs"])
            assert total == journey["duration_seconds"]
            assert total == sum(journey[k + "_seconds"] for k in ("walk", "ride", "wait"))
            for leg in journey["legs"]:
                if leg.get("estimated"):
                    assert leg["warning"] and not leg.get("geometry")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        return result

    def search(start, end, when, estimates=True):
        for field, text in (("origin", start), ("destination", end)):
            box = page.locator("#" + field)
            box.fill(text)
            box.press("Tab")
        page.locator("#depart").fill(when)
        page.locator("#estimated-walks").set_checked(estimates)
        return run(page.locator("#journey-form .submit").click, lambda p:
                   p.get("depart", [""])[0].startswith(when) and
                   p.get("allow_estimated_walks") == [str(estimates).lower()])

    replay = run(lambda: page.goto(base + "/?replay=502"), lambda p: p.get("replay") == ["nov21"])
    assert any(a.get("seconds_before_ready") == 3 and a.get("conditional_itinerary")
               for a in replay["boarding_alerts"])
    page.locator("#boarding-options").wait_for(state="visible")
    page.goto(base + "/")
    assert page.locator("#estimated-walks").is_checked()
    gap = ("28.595918,77.169413", "28.612206,77.216336", "2026-10-25T00:39")
    result = search(*gap)
    stop = next(s for s in result["other_starting_stops"] if s["stop"]["id"] == "4754")
    assert stop["walk_seconds"] == 88 and stop["warning"]
    page.locator("#other-starts summary").click()
    row = page.locator("#other-starts .nearby-stop").filter(has_text="stop 4754")
    assert stop["warning"] in row.inner_text()
    onward = run(row.locator("button").click)
    assert onward["origin"]["id"] == "4754" and onward["departure"] == stop["ready_at"]
    mapped = search(*gap, estimates=False)
    assert not any(s.get("ready_at") for s in mapped["other_starting_stops"])
    assert not any(l.get("estimated") for j in mapped["journeys"] for l in j["legs"])

    def button(text):
        return page.locator("#details button").filter(has_text=text).first

    result = search("28.650133,77.153350", "28.701974,77.164418", "2026-10-25T04:39")
    def select(index):
        choice = page.locator(f'.journey-choice[data-index="{index}"]')
        if not choice.is_visible():
            page.get_by_text("More options (", exact=False).first.click()
        choice.click()

    earlier = next(i for i, j in enumerate(result["journeys"]) if j.get("backup_journey"))
    select(earlier)
    first = result["journeys"][earlier]
    assert first["backup_journey"]
    button("See the later connection").click()
    button("Back to the main journey").click()
    page.set_viewport_size({"width": 1320, "height": 900})
    index = next(i for i, j in enumerate(result["journeys"]) if j.get("earlier_journey"))
    select(index)
    button("See the earlier connection").click()
    button("Back to the main journey").click()
    select(earlier)
    change = [l for l in first["legs"] if l["mode"] == "bus"][1]
    later = run(page.locator("#details .missed-bus").first.click)
    assert later["origin"]["id"] == change["from"]["id"]
    assert datetime.fromisoformat(later["departure"]) == datetime.fromisoformat(change["departure"]) + timedelta(seconds=1)
    for key in ("lat", "lon"):
        assert abs(later["destination"][key] - result["destination"][key]) < .00001
    start, end, when = "28.749233,77.198567", "28.698158,77.207636", "2026-10-28T14:50"
    burari = search(start, end, when)
    first = burari["journeys"][0]
    assert "19:03" in first["selection_note"]
    assert first["selection_note"] in page.locator('.journey-choice[data-index="0"]').inner_text()
    assert any(l.get("route")=="185DOWN" for j in burari["journeys"][1:] for l in j["legs"])
    one = page.request.get(base+"/journeys", params={"from":start,"to":end,"depart":when,
                             "limit":1,"preference":"balanced","max_transfers":3,"max_walk_m":1600})
    assert one.ok and one.json()["journeys"] == [first]
    page.goto(base + "/api-guide")
    page.locator("[name=preference]").select_option("balanced")
    assert run(page.locator("#example button").click)["journeys"]
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    with sync_playwright() as pw:
        options = {} if Path(pw.chromium.executable_path).exists() else {"channel": "chrome"}
        browser = pw.chromium.launch(headless=True, **options)
        try:
            page = browser.new_page(viewport={"width":390, "height":844},is_mobile=True,has_touch=True)
            check(page, args.url.rstrip("/"))
        finally:
            browser.close()
    print("Verified the overnight replay, walking controls, replacement journeys, restart and API example.")


if __name__ == "__main__":
    main()
