"""Separate pickup timing misses from choosing a different platform.

Use the published 86 common pickups. Never feed later sightings into a forecast.
"""
import argparse
import csv
import json
from pathlib import Path
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from transit.walking import Walking
from transit.schedule import cache_schedule


def sight(row):
    trace=json.loads(row["trace"])[0]
    bus=json.loads(row["plan"])["legs"][0]
    return bus["board"],trace["route_id"],row["pickup_lo"],row["pickup_hi"]


def gap(a,r,walk,stops):
    x,y=sight(a),sight(r)
    group="same passage" if x==y else "same stop" if x[0]==y[0] else "different stops"
    result=dict(id=a["id"],group=group)
    for label,row in (("atlas",a),("raftaar",r)):
        plan=json.loads(row["plan"])
        bus=plan["legs"][0]
        result[label+"_stop"]=bus["board_name"]
        result[label+"_lines"]=len(set([bus["route_id"]]+[v["route_id"] for v in bus["boarding_routes"]]+list(bus.get("exit_by_route",{}))))
        result[label+"_pickup_prediction_s"]=row["pickup_prediction_s"]
        result[label+"_pickup_lo_s"]=row["pickup_lo"]
        result[label+"_pickup_hi_s"]=row["pickup_hi"]
        result[label+"_error_s"]=row["pickup_error_s"]
    result["atlas_first_ride_source"]=json.loads(a["plan"])["legs"][0]["source"]
    result["raftaar_walk_s"]=json.loads(r["plan"])["access_walk_seconds"]
    start=tuple(map(float,a["origin"].split(",")))
    end=stops[y[0]]
    approach=dict(distance_m=0,seconds=0) if start==end else walk.route(start,end,max_distance_m=1600)
    result["atlas_walk_to_raftaar_m"]=approach["distance_m"] if approach else ""
    result["atlas_walk_to_raftaar_s"]=approach["seconds"] if approach else ""
    lo,hi=int(r["pickup_lo"]),int(r["pickup_hi"])
    result["at_raftaar_stop"]=("unmapped within 1600 m" if not approach else
        "by lower bound" if approach["seconds"]<=lo else
        "after upper bound" if approach["seconds"]>hi else "inside interval")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    with (ROOT/"docs/december-cases.csv").open(encoding="utf8",newline="") as f:
        rows={(r["id"],r["arm"]):r for r in csv.DictReader(f)
              if r["sample"]=="fresh" and r["pickup_error_s"]!=""}
    ids=sorted(i for i,arm in rows if arm=="current" and (i,"raftaar") in rows)
    db=cache_schedule(ROOT/"delhi_buses_static_gtfs_v1.zip",ROOT/"data")
    with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as c:
        data=json.loads(c.execute("SELECT value FROM metadata WHERE name='stops'").fetchone()[0])
    stops={str(s):(lat,lon) for s,_,lat,lon in data}
    walk=Walking(ROOT/"data",use_crossing_access=True)
    results=[gap(rows[i,"current"],rows[i,"raftaar"],walk,stops) for i in ids]
    with args.output.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,list(results[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(results)
    print(len(results),"paired pickups")


if __name__=="__main__":
    main()
