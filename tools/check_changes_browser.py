"""Exercise the released map, guide and API. Install Playwright and Chromium first."""
import csv, hashlib, json, sys, time
from urllib.parse import parse_qs, urlparse
from pathlib import Path
from playwright.sync_api import sync_playwright
url=sys.argv[1].rstrip("/")
folder=Path(sys.argv[2]) if len(sys.argv)>2 else None
if folder: folder.mkdir(parents=True,exist_ok=True)
root=Path(__file__).resolve().parents[1]
with (root/"docs/december-requests.csv").open(encoding="utf8") as f:
    inputs={r["id"]:(r["origin"],r["destination"],r["depart"]) for r in csv.DictReader(f)}
cases={name:inputs[key] for name,key in {
    "multi":"2026-10-31-joint-50", "three":"fresh-2026-10-25-12",
    "partial":"2026-10-31-joint-42", "estimated":"2026-10-28-joint-47"
}.items()}
def digest(b):return hashlib.sha256(b).hexdigest()
def check(j):
    total=sum(l["seconds"] for l in j["legs"])
    assert total==j["duration_seconds"]==sum(j[k+"_seconds"] for k in ("walk","wait","ride"))
    assert all(l["seconds"]>=0 for l in j["legs"])
    assert all(a["arrival"]==b["departure"] for a,b in zip(j["legs"],j["legs"][1:]))
    assert sum(l["mode"]=="bus" for l in j["legs"])==j["transfers"]+1
    assert sum(l["seconds"]>=90 and l["mode"]=="wait" and l.get("transfer_buffer_seconds")==90 for l in j["legs"])==j["transfers"]
    for branch in j.get("boarding_options",[]):check(branch)
with sync_playwright() as pw:
    options={} if Path(pw.chromium.executable_path).exists() else {"channel":"chrome"}
    browser=pw.chromium.launch(headless=True,**options)
    page=browser.new_page(viewport=dict(width=390,height=844))
    page.set_default_timeout(160000)
    page.add_init_script("window.__openedMaps=[]; window.open=(url)=>window.__openedMaps.push(url)")
    errors=[]
    def on_error(e):
        print("Page error",e.stack,flush=True)
        errors.append(str(e))
    page.on("pageerror",on_error)
    page.on("request",lambda r:print("Searching",r.url,flush=True) if "/journeys?" in r.url else None)
    assert page.goto(url+"/api-guide").ok
    for name in ("01-proposal","02-technical-note","05-validation"):
        path="submission/"+name+".pdf"
        r=page.request.get(url+"/"+path)
        assert r.ok and r.body()==(root/path).read_bytes(),name
        print(name,digest(r.body()))
    spec=page.request.get(url+"/openapi.json").json()
    params={x["name"]:x["schema"] for x in spec["paths"]["/journeys"]["get"]["parameters"]}
    assert params["max_transfers"]["maximum"]==params["max_transfers"]["default"]==3
    assert params["allow_estimated_walks"]["default"] is True
    a,b,t=cases["multi"]
    for name,value in [("from",a),("to",b),("depart",t[:16])]:
        page.locator('#example [name="'+name+'"]').fill(value)
    with page.expect_response(lambda r:"/journeys?" in r.url and r.request.method=="GET") as res:
        page.locator("#example button").first.click()
    assert res.value.ok
    example=res.value.json()
    assert example["journeys"]
    for j in example["journeys"]:check(j)
    print("API guide",example["limits"])
    assert page.request.get(url+"/journeys",params=dict([("from",a),("to",b),("depart",t),("max_transfers",4)])).status==422
    with page.expect_response(lambda r:"/journeys?" in r.url and "replay=nov21" in r.url,timeout=300000) as res:
        page.goto(url+"/?replay=502")
    assert any(x.get("conditional_itinerary") and x["seconds_before_ready"]==3 for x in res.value.json()["boarding_alerts"])
    print("After midnight 502 passed")
    with page.expect_response(lambda r:"/journeys?" in r.url and r.request.method=="GET") as res:
        page.goto(url+"/?example=akshardham")
    route=res.value.json()["journeys"][0]
    assert route["transfers"]==2 and route["arrival"][11:16]=="13:46"
    check(route)
    print("Published example",route["arrival"])
    assert page.locator("#max-transfers").input_value()=="3"
    assert page.locator("#estimated-walks").is_checked()
    with page.expect_response(lambda r:"/journeys?" in r.url and r.request.method=="GET") as res:
        page.goto(url+"/?example=ghitorni")
    # With walking estimates enabled, a shorter one-change trip is possible.
    # The mapped-only search below still exercises all three changes.
    short=res.value.json()["journeys"][0]
    assert short["transfers"]==1 and short["arrival"][11:16]=="10:46"
    assert any(l.get("estimated") for l in short["legs"])
    check(short)
    print("Ghitorni with estimated walks",short["arrival"])
    for name,cap in [("multi",3),("multi",2),("multi",1),("multi",0),("three",3),("partial",3),("estimated",3)]:
        if name not in cases:continue
        a,b,t=cases[name]
        page.locator("#origin").fill(a)
        page.locator("#destination").fill(b)
        page.locator("#depart").fill(t[:16])
        page.locator("#max-transfers").select_option(str(cap))
        page.locator("#estimated-walks").set_checked(name=="estimated")
        start=time.monotonic()
        with page.expect_response(lambda r:"/journeys?" in r.url and "max_transfers="+str(cap) in r.url) as res:
            page.locator("button.submit").click()
        assert res.value.ok,(res.value.status,res.value.url)
        data=res.value.json()
        page.locator('#options:not([aria-busy="true"])').wait_for(state="attached")
        assert data["limits"]["max_transfers"]==cap
        for j in data["journeys"]:
            check(j)
            assert j["transfers"]<=cap
            if name!="estimated":assert not any(l.get("estimated") for l in j["legs"])
        if name=="multi" and cap==3:assert any(j["transfers"]>=2 for j in data["journeys"])
        if name=="multi" and cap==2:assert any(j["transfers"]==2 for j in data["journeys"])
        if name=="multi" and cap==3:
            assert [j["transfers"] for j in data["journeys"][:2]]==[2,1]
        if name=="three":
            assert any(j["transfers"]==3 and j["arrival"][11:16]=="11:09" for j in data["journeys"])
        if name=="partial":
            assert not data["journeys"] and data["nearby_stop_service"]
            assert page.locator("#stop-service").is_visible()
            assert data["nearby_stop_service"]["ready_at"][11:16]=="00:56"
            first,last=(data["nearby_stop_service"]["legs"][i] for i in (0,-1))
            links=page.locator("#stop-service .check-walk")
            assert links.count()==2 and not page.evaluate("__openedMaps")
            for i,(start_point,end_point) in enumerate(((data["origin"],first["from"]),(last["to"],data["destination"]))):
                links.nth(i).click()
                link=urlparse(page.evaluate("__openedMaps.at(-1)"))
                assert link.netloc=="www.google.com" and link.path=="/maps/dir/"
                params=parse_qs(link.query)
                assert params["travelmode"]==["walking"]
                for key,point in [("origin",start_point),("destination",end_point)]:
                    assert list(map(float,params[key][0].split(",")))==[point["lat"],point["lon"]]
        if name=="estimated":
            assert page.locator(".unmapped-walk").count()
            assert page.locator(".check-walk").count()
        print(name,cap,round(time.monotonic()-start,2),res.value.url,[(j["transfers"],j["arrival"],[l["route"] for l in j["legs"] if l["mode"]=="bus"]) for j in data["journeys"]],flush=True)
        if folder: (folder/f"checked-{name}-{cap}.json").write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
        for w in (390,1280):
            page.set_viewport_size(dict(width=w,height=850))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(name,w)
            if folder and cap==3:
                page.locator("#options").scroll_into_view_if_needed()
                page.screenshot(path=folder/f"checked-{name}-{w}.png")
    assert not errors,errors
    browser.close()
