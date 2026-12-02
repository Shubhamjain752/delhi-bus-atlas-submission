"""Smoke test the real local API and its rider interface on the same offline server."""
import json
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

base = sys.argv[1].rstrip("/")
params = {"from": "2383", "to": "2386", "depart": "2026-10-25T01:15", "preference": "balanced", "limit": 5}
with urlopen(base + "/journeys?" + urlencode(params), timeout=150) as response:
    actual = json.load(response)
first = actual["journeys"][0]
assert first["duration_seconds"] == sum(first[k] for k in ("walk_seconds", "ride_seconds", "wait_seconds"))
group_index = next(i for i, journey in enumerate(actual["journeys"])
                   if any(len(leg.get("boarding_routes", [])) > 1 for leg in journey["legs"]))
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    for width in (390, 1280):
        page = browser.new_page(viewport={"width": width, "height": 820})
        failures = []
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.goto(base, wait_until="networkidle", timeout=120000)
        page.locator("#origin").fill(params["from"])
        page.locator("#destination").fill(params["to"])
        page.locator("#depart").fill(params["depart"])
        with page.expect_response(lambda r: "/journeys?" in r.url and params["depart"][:10] in r.url,
                                  timeout=120000) as result:
            page.get_by_role("button", name="Find journeys").click()
        assert result.value.ok, result.value.status
        choice = page.locator(f'.journey-choice[data-index="{group_index}"]')
        if not choice.is_visible():
            page.get_by_text("More options", exact=False).last.click()
        choice.click()
        page.get_by_text("Take the first", exact=False).first.wait_for(state="attached")
        assert page.locator(".legs").get_by_text("The boarding estimate uses past buses", exact=False).count()
        assert page.locator(".legs").get_by_text("The map shows the path", exact=False).count()
        page.locator(".legs").get_by_text("Which buses can I take?", exact=True).first.click()
        assert page.locator(".legs details[open] li").count() >= 2
        assert not failures, failures
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
        print(width, "px: selected grouped choice", group_index + 1, "and read the first-bus instruction", flush=True)
        page.close()
    browser.close()
print(json.dumps(first.get("reliability"), indent=2))
