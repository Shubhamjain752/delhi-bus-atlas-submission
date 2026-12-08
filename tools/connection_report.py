"""Build a self-contained reader for the public journey comparison."""
import argparse
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile

from tools.connection_study import ROOT, FEED, requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    scores = []
    for name in ("connection-results.csv","connection-follow-up-results.csv"):
        with (ROOT / "docs" / name).open(encoding="utf-8-sig") as fp:
            scores.extend(csv.DictReader(fp))
    with ZipFile(ROOT / FEED) as z:
        name = next(s for s in z.namelist() if s.endswith("stops.txt"))
        with io.TextIOWrapper(z.open(name), encoding="utf-8-sig") as fp:
            stops = {r["stop_id"]:r["stop_name"] for r in csv.DictReader(fp)}
    cases = {r["id"]:dict(**r, plans={}) for r in requests(True)+requests()}
    used = {r[k] for r in cases.values() for k in ("anchor_from","anchor_to")}
    for row in scores:
        table = cases[row["id"]]["plans"]
        assert row["planner"] not in table
        table[row["planner"]] = row
        used.update(row["platforms"].replace(" / ","-").split("-"))
    assert all(set(c["plans"]) >= {"new","old","raftaar","promon"} for c in cases.values())
    data = json.dumps([list(cases.values()),{k:stops[k] for k in used if k in stops}],separators=(",",":"))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(template.replace("/*DATA*/null",data.replace("<",r"\u003c")),encoding="utf8")


if __name__ == "__main__":
    main()
