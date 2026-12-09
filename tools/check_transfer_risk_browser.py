"""Check the four earlier misses on the map and compare them with the frozen choices."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def rows(name):
    with (ROOT/"docs"/name).open(encoding="utf8") as fp:
        return list(csv.DictReader(fp))


def check(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(180000)
    expected = {r["id"]:r for r in rows("transfer-rechecks.csv") if r["planner"]=="new"}
    assert len(expected)==4

    def run(action, depart=None, origin=None):
        def match(response):
            url = urlsplit(response.url)
            params = parse_qs(url.query)
            return (url.path == "/journeys" and response.request.method == "GET"
                    and (depart is None or params.get("depart", [""])[0].startswith(depart))
                    and (origin is None or params.get("from") == [origin]))

        with page.expect_response(match) as event:
            action()
        response=event.value
        assert response.ok,(response.status,response.url)
        return response.json()

    run(lambda: page.goto(base+"/"))
    page.locator(".journey-choice").first.wait_for()
    for c in rows("connection-follow-up.csv"):
        if c["id"] not in expected:
            continue
        target=expected[c["id"]]
        for key in ("origin","destination"):
            field=page.locator("#"+key)
            field.fill(c[key])
            field.press("Tab")
        page.locator("#depart").fill(c["depart"][:16])
        page.locator("#estimated-walks").set_checked(True)
        data=run(page.locator("#journey-form .submit").click,c["depart"][:16],c["origin"])
        first=data["journeys"][0]
        route=" / ".join(l["route"] for l in first["legs"] if l["mode"]=="bus")
        assert (route,first["arrival"])==(target["buses"],target["predicted_arrival"]),(
            c["id"],route,first["arrival"],target["buses"],target["predicted_arrival"])
        card=page.locator('.journey-choice[data-index="0"]')
        if target["switched"]=="1":
            assert first["risk_comparison"]["previous_late_days"]>first["risk_comparison"]["late_days"]
            card.filter(has_text=first["selection_note"]).wait_for()
        else:
            risk=first["transfer_risk"][0]
            assert risk["probability"]==float(target["probability"])
            assert str(risk["checked_days"]) in card.locator(".transfer-chance").inner_text()
            page.locator("#details .transfer-history").first.wait_for()
        for width in (390,1280):
            page.set_viewport_size(dict(width=width,height=844))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        print(c["id"],route,first["arrival"],flush=True)
        if c["id"]=="order-012":
            next_bus=[l for l in first["legs"] if l["mode"]=="bus"][1]
            late=run(page.locator("#details .late-search").first.click)
            assert late["origin"]["id"]==next_bus["from"]["id"]
            assert datetime.fromisoformat(late["departure"])==datetime.fromisoformat(risk["late_ready_at"])
            for k in ("lat","lon"):
                assert abs(late["destination"][k]-data["destination"][k])<.00001
            run(lambda: page.goto(base+"/"))
            page.locator(".journey-choice").first.wait_for()
        if c["id"]=="order-048":
            result=page.request.get(base+"/journeys",params={"from":c["origin"],"to":c["destination"],
                "depart":c["depart"],"preference":"balanced","limit":1,"max_transfers":3,"max_walk_m":1600})
            assert result.ok and result.json()["journeys"]==[first]
    assert not errors,errors


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url",default="http://127.0.0.1:8765")
    args=parser.parse_args()
    with sync_playwright() as pw:
        options={} if Path(pw.chromium.executable_path).exists() else {"channel":"chrome"}
        browser=pw.chromium.launch(headless=True,**options)
        try:
            check(browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True),
                  args.url.rstrip("/"))
        finally:
            browser.close()
