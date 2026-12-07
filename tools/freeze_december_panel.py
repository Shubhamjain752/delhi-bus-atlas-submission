"""Freeze first choices on registered requests without reading GPS outcomes."""
import argparse
from datetime import datetime, timedelta
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FEED = "delhi_buses_static_gtfs_v1.zip"
ARMS = ("previous", "current", "raftaar", "opt_in")
LOCK = "d5174ed9d30c6e949563e4feaf6b47098eb67ab462bf0c73b1f2c17f36e53b6a"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def dumps(obj):
    return json.dumps(obj, separators=(",",":"), sort_keys=True, allow_nan=False)


def requests(path):
    # A Windows checkout can change line endings.
    if hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest() != LOCK:
        raise ValueError("Registered requests changed")
    with path.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def line(r):
    return {k:str(r[k]) for k in ("route_id","route","board_by_for_connection") if r.get(k) is not None}


def describe_walk(step):
    return {k:step[k] for k in ("source","seconds","distance_m","origin_snap_m","destination_snap_m",
             "includes_arterial_without_mapped_sidewalk","inferred_crossing_access_m",
             "estimated","unverified","warning","straight_line_m","detour_factor","assumed_pace_m_s",
             "alternate_snap") if k in step}


def preceding_choices(legs):
    # Representative times and line order can vary with the historical day for each exit.
    return [(l["board"],l["alight"],sorted((x["route_id"],x.get("board_by_for_connection"))
            for x in l["boarding_routes"] or [l])) for l in legs[:-1]]


def atlas_plan(j, when):
    """Keep exactly the printed groups of buses, with a distinct walk for each change."""
    if not j:
        return None
    legs, walks = [], [[]]
    for step in j["legs"]:
        if step["mode"] == "walk":
            walks[-1].append(describe_walk(step))
        elif step["mode"] == "bus":
            legs.append(dict(board=str(step["from"]["id"]),alight=str(step["to"]["id"]),
                             board_name=step["from"]["name"],alight_name=step["to"]["name"],
                             route=str(step["route"]),route_id=str(step["route_id"]),
                             boarding_routes=[line(x) for x in step.get("boarding_routes",[])],
                             departure=step["departure"],arrival=step["arrival"],source=step["source"]))
            walks.append([])
        elif step["mode"] != "wait":
            raise ValueError("Unknown mode")
    if not legs:
        return None
    seconds = [sum(s["seconds"] for s in w) for w in walks]
    if (seconds[0],sum(seconds[1:-1]),seconds[-1],sum(seconds)) != tuple(j[k] for k in
            ("access_walk_seconds","transfer_walk_seconds","egress_walk_seconds","walk_seconds")):
        raise ValueError("Issued walk totals disagree with the separate walks")
    if j["duration_seconds"] != j["walk_seconds"]+j["wait_seconds"]+j["ride_seconds"]:
        raise ValueError("Issued times do not add up")
    for option in j.get("boarding_options",[]):
        other = atlas_plan(option,when)
        b, last = other["legs"][-1],legs[-1]
        if (b["board"] != last["board"] or preceding_choices(other["legs"]) != preceding_choices(legs)
                or other["transfer_walks"] != seconds[1:-1] or other["access_walk_seconds"] != seconds[0]):
            raise ValueError("An alternative changes the approach or an earlier ride")
        exits = last.setdefault("exit_by_route",{})
        for route in b["boarding_routes"] or [b]:
            rid = route["route_id"]
            if rid in exits or rid == last["route_id"] or any(x["route_id"] == rid for x in last["boarding_routes"]):
                raise ValueError("An alternative overlaps the main boarding group")
            exits[rid] = dict(alight=b["alight"],name=b["alight_name"],walk=other["egress_walk_seconds"],
                              walk_detail=other["walks"][-1], **line(route))
    pickup = int((datetime.fromisoformat(legs[0]["departure"])-when).total_seconds())
    return dict(legs=legs,walks=walks,transfer_walks=seconds[1:-1],access_walk_seconds=seconds[0],
                egress_walk_seconds=seconds[-1],walk_seconds=sum(seconds),arrival=j["arrival"],
                pickup_prediction_s=pickup,wait_seconds=j["wait_seconds"],ride_seconds=j["ride_seconds"])


def raftaar_plan(option,when,ids,penalty):
    if not option or not any(s["mode"]=="bus" for s in option["legs"]):
        return None
    legs, walks = [], [[]]
    last_index = len(option["legs"])-1
    for i,step in enumerate(option["legs"]):
        if step["mode"] == "walk":
            # The displayed intermediate walk includes a connection allowance. Replay supplies its own.
            seconds = round(60*step["minutes"]) - (int(penalty) if i not in (0,last_index) else 0)
            if seconds < 0:
                raise ValueError("Negative transfer walk")
            walks[-1].append(dict(source="Raftaar distance estimate",seconds=seconds,
                                   distance_m=step["distance_m"],estimated=True))
        elif step["mode"] == "bus":
            routes = [dict(route_id=str(ids[r["route"]]),route=r["route"]) for r in step["lines"]]
            a,b = step["board"],step["alight"]
            legs.append(dict(board=str(a["id"]),alight=str(b["id"]),board_name=a["name"],alight_name=b["name"],
                             boarding_routes=routes,wait_s=round(60*step["wait_min"]),
                             ride_s=round(60*step["ride_min"]),**routes[0]))
            walks.append([])
        else:
            raise ValueError("Unknown mode")
    seconds = [sum(s["seconds"] for s in w) for w in walks]
    arrival = when+timedelta(seconds=round(60*option["duration_min"]))
    return dict(legs=legs,walks=walks,transfer_walks=seconds[1:-1],access_walk_seconds=seconds[0],
                egress_walk_seconds=seconds[-1],walk_seconds=sum(seconds),arrival=arrival.isoformat(),
                pickup_prediction_s=seconds[0]+legs[0]["wait_s"],wait_seconds=sum(l["wait_s"] for l in legs),
                ride_seconds=sum(l["ride_s"] for l in legs))


def hashes(base,paths):
    return {p.relative_to(base).as_posix():digest(p) for p in sorted(paths) if p.is_file()}


def build(arm,checkout,feed,options):
    sys.path.insert(0,str(checkout))
    if arm == "raftaar":
        from raftaar.config import ART
        from raftaar.planner.journeys import Planner
        from raftaar.planner.build import TRANSFER_PENALTY_S
        with ZipFile(feed) as z:
            with io.TextIOWrapper(z.open("routes.txt"),encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
                ids = {r["route_short_name"]:r["route_id"] for r in rows}
                if len(ids) != len(rows):
                    raise ValueError("Ambiguous route names")
        meta = dict(commit="46acff687c4e3da8068da7354db809bb56bdaf30",
                    source=hashes(checkout,(checkout/"raftaar").rglob("*.py")),
                    assets=hashes(ART,(p for p in ART.rglob("*") if p.suffix not in (".pyc",".nbc",".nbi"))))
        planner = Planner()

        def predict(r,t):
            xy = [tuple(map(float,r[k].split(","))) for k in ("origin","destination")]
            raw = planner.plan(*xy,t.timestamp())
            first = next(iter(raw["options"]),None)
            return dict(plan=raftaar_plan(first,t,ids,TRANSFER_PENALTY_S),other_exits=0,
                        option_count=len(raw["options"]),walk_only=bool(first and not first["buses"]))
        return meta,predict

    from transit.endpoints import plan_with_stop_names
    from transit.eta import EtaModel
    from transit.router import Router
    from transit.walking import Walking
    data = checkout/"data"
    assets = [p for p in data.glob("*") if p.name.startswith("walk") or
              p.name in ("boarding-history.npz","metro-entrances.json","platform-walk-times.json.gz")]
    assets += list(data.rglob("eta_model.json.gz"))
    meta = dict(source=hashes(checkout,(checkout/"transit").glob("*.py")),assets=hashes(data,assets))
    if arm == "previous":
        meta["commit"] = "fa1ae07cfd966430c7a702f0fc1634eb0bbe9871"
    model = EtaModel.load(data,include_forward=True)
    router = Router(feed,data,Walking(data,use_crossing_access=True),model)
    if router.boarding_history is None:
        raise ValueError("No boarding history loaded")
    if arm!="previous":
        if not router.transfer_index:
            raise ValueError("The revised walk index is missing or does not match the map")
        print("Indexed platforms",len(router.transfer_index),flush=True)
    settings = dict(max_transfers=1 if arm=="previous" else 3,limit=5,preference="balanced",
                    transfer_buffer_seconds=90,**options)
    if arm!="previous":
        settings["transfer_walk_m"]=400
    meta.update(settings=settings)

    def predict(r,t,**overrides):
        # Share immutable assets across the two revised arms. Each call starts a new query.
        query = {**settings,**overrides}
        result = plan_with_stop_names(router,r["origin"],r["destination"],t,asof=t,eta=model,**query)
        plans = result["journeys"]
        first = next(iter(plans),None)
        plan = atlas_plan(first,t)
        if r["sample"]=="diagnostic" and not plans and arm!="previous" and not overrides:
            def leads():
                from transit.endpoints import nearby_alighting_option
                options=dict(query,asof=t,eta=model)
                exit_hint=nearby_alighting_option(router,result,t,**options) or result.get("nearby_alighting_option")
                example=None if exit_hint else router.between_nearby_stops(
                    result["origin"],result["destination"],t,**options)
                return dict(id=r["id"],nearby_alighting_option=exit_hint,nearby_stop_service=example)
            predict.leads=leads
        else:
            predict.leads=None
        return dict(plan=plan,other_exits=len(result.get("other_exits",[])),
                    option_count=len(plans),walk_only=bool(first and not plan))
    return meta,predict


def prepare(output,arm,meta,rows):
    inputs=output/(arm+".inputs.json")
    if inputs.exists() and json.loads(inputs.read_bytes()) != meta:
        raise ValueError("Inputs changed. Freeze into a separate directory.")
    if not inputs.exists():
        inputs.write_text(json.dumps(meta,indent=2,sort_keys=True)+"\n",encoding="utf8",newline="\n")
    ledger=output/(arm+".jsonl")
    done=list(map(json.loads,ledger.read_bytes().splitlines())) if ledger.exists() else []
    cases={r["id"]:r for r in rows}
    seen=set()
    for old in done:
        key=old["id"]
        if key in seen or key not in cases or old["arm"]!=arm or any(old[k]!=v for k,v in cases[key].items()):
            raise ValueError("Existing forecasts differ from registration")
        seen.add(key)
    return ledger,seen


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("arm",choices=(*ARMS,"both"),help="both runs current and opt_in with one loaded map")
    p.add_argument("checkout",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--requests",type=Path,default=ROOT/"docs/december-requests.csv")
    p.add_argument("--gtfs",type=Path,default=ROOT/FEED)
    p.add_argument("--diagnostic-leads",type=Path,
                   help="Optionally save unscored partial directions on the earlier 21 misses in a separate file")
    a=p.parse_args()
    rows=requests(a.requests)
    a.output.mkdir(parents=True,exist_ok=True)
    arms=("current","opt_in") if a.arm=="both" else (a.arm,)
    meta,predict=build(arms[0],a.checkout.resolve(),a.gtfs.resolve(),{})
    meta.update(gtfs=digest(a.gtfs),requests=LOCK,live=False)
    pending={}
    for arm in arms:
        extra=dict(allow_estimated_walks=True) if arm=="opt_in" else {}
        inputs=dict(meta,arm=arm)
        if extra:
            inputs["settings"]={**meta["settings"],**extra}
        ledger,done=prepare(a.output,arm,inputs,rows)
        pending[arm]=(ledger,done,extra)
    # Finish the known diagnostics first. Canonical ledger order always follows registration.
    order=sorted(rows,key=lambda r:r["sample"]!="diagnostic") if a.arm=="both" else rows
    for i,r in enumerate(order,1):
        for arm,(ledger,done,extra) in pending.items():
            if r["id"] in done:
                continue
            forecast=predict(r,datetime.fromisoformat(r["depart"]),**extra)
            with ledger.open("a",encoding="utf8",newline="\n") as out:
                out.write(dumps(dict(r,arm=arm,**forecast))+"\n")
            if a.diagnostic_leads and arm=="current" and predict.leads:
                with a.diagnostic_leads.open("a",encoding="utf8",newline="\n") as out:
                    out.write(dumps(predict.leads())+"\n")
        if i==1 or i%5==0 or i==len(rows):
            print(a.arm,i,datetime.now().astimezone().isoformat(),flush=True)
    for arm,(ledger,_,_) in pending.items():
        frozen={r["id"]:r for r in map(json.loads,ledger.read_bytes().splitlines())}
        temp=ledger.with_suffix(".ordered")
        temp.write_text("".join(dumps(frozen[r["id"]])+"\n" for r in rows),encoding="utf8",newline="\n")
        temp.replace(ledger)
        print("Frozen",arm,digest(ledger))


if __name__=="__main__":
    main()
