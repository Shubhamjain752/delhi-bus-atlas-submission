"""Recount the public repeat study. No GPS archive or installed planner needed."""
from collections import Counter
import csv
from datetime import datetime
from pathlib import Path
from statistics import mean


DOCS = Path(__file__).resolve().parents[1] / "docs"


def load(name):
    with (DOCS / name).open(encoding="utf8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r.get("cohort", "october") == "october"]
    indexed = {r["pair"]: r for r in rows}
    if len(rows) != 600 or set(indexed) != set(map(str, range(600))):
        raise ValueError(f"Expected one row per October request in {name}")
    return indexed


def check_error(row, forecast, begin, end, error):
    fields = [row[k] for k in (begin, end, error)]
    if not any(fields):
        return
    if not all(fields):
        raise ValueError(f"Incomplete interval at {row['pair']}")
    p, a, b = [datetime.fromisoformat(row[k]) for k in (forecast, begin, end)]
    if b < a or (p-a).total_seconds() - (b-a).total_seconds()/2 != float(row[error]):
        raise ValueError(f"Interval and error disagree at {row['pair']}")


def main():
    old, new = load("promon-joint.csv"), load("promon-recheck.csv")
    for k, r in new.items():
        if old[k]["depart"] != r["depart"]:
            raise ValueError(f"Departure changed at {k}")
        check_error(r, "arrival", "simulated_finish_from", "simulated_finish_until", "strict_error_seconds")
        check_error(r, "predicted_pickup", "pickup_from", "pickup_until", "pickup_error_seconds")
        for status, error in (("gps_status","strict_error_seconds"), ("deadline_status","deadline_error_seconds")):
            if (r[status] == "complete") != bool(r[error]):
                raise ValueError(f"Score and outcome disagree at {k}")
        if r["deadline_error_seconds"] and r["deadline_error_seconds"] != r["strict_error_seconds"]:
            raise ValueError(f"Deadline check changed the forecast at {k}")
    scores = []
    for name, rows, field in (("Earlier",old,"transfers"), ("Revised",new,"changes")):
        errors = {k:abs(float(r["strict_error_seconds"]))/60 for k,r in rows.items() if r["strict_error_seconds"]}
        print(name,"plans by changes",dict(Counter(r[field] or "no plan" for r in rows.values())))
        print(name,"finishes by changes",dict(Counter(rows[k][field] for k in errors)))
        print(name,"outcomes",dict(Counter(r["gps_status"] for r in rows.values())))
        scores.append(errors)
    a,b = scores
    common = a.keys() & b.keys()
    print("Paired finishes",len(common),"mean absolute errors, minutes",*[round(mean(s[k] for k in common),2) for s in scores])
    print("Closer",dict(Counter("earlier version" if a[k]<b[k] else "revision" if a[k]>b[k] else "tie" for k in common)))
    finishes = Counter()
    for k in common:
        earlier, revised = old[k], new[k]
        if datetime.fromisoformat(earlier["simulated_finish_until"]) < datetime.fromisoformat(revised["simulated_finish_from"]):
            finishes["earlier version sooner"] += 1
        elif datetime.fromisoformat(revised["simulated_finish_until"]) < datetime.fromisoformat(earlier["simulated_finish_from"]):
            finishes["revision sooner"] += 1
        else:
            finishes["overlap"] += 1
    print("Simulated finish ranges", dict(finishes))
    print("Revised finishes with deadlines",sum(bool(r["deadline_error_seconds"]) for r in new.values()))
    with (DOCS/"promon-inferred.csv").open(encoding="utf8",newline="") as f:
        inferred=list(csv.DictReader(f))
    wanted={(k,rule) for k in new for rule in ("point","infer_exit","infer_both")}
    if len(inferred)!=len(wanted) or {(r["id"],r["rule"]) for r in inferred}!=wanted:
        raise ValueError("Expected three replay rules per request")
    print("Broader evidence",dict(Counter((r["rule"],r["evidence"]) for r in inferred if r["outcome"]=="complete")))


if __name__=="__main__":
    main()
