"""Read the November case ledger and compare errors only on jointly witnessed cases."""
import argparse
import csv
from pathlib import Path
from statistics import mean


def compare(path):
    groups = {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            kind = "busy" if row["sample"] == "busy_platform_corridor" else "general"
            cases = groups.setdefault((row["information"], kind), {})
            planners = cases.setdefault(row["case"], {})
            if row["planner"] in planners:
                raise ValueError(f"Duplicate {row['case']} for {row['planner']}")
            planners[row["planner"]] = row
    for (mode, kind), cases in sorted(groups.items()):
        planners = sorted(set.union(*(set(rows) for rows in cases.values())))
        if any(set(rows) != set(planners) for rows in cases.values()):
            raise ValueError(f"Incomplete arm in {mode}, {kind}")
        for metric in ("first_board", "first_ride", "arrival"):
            field = f"{metric}_error_minutes"
            common = [rows for rows in cases.values() if all(rows[p][field] != "" for p in planners)]
            print(f"{mode} | {kind} | {metric} | {len(common)} of {len(cases)} comparable")
            for planner in planners:
                errors = [abs(float(rows[planner][field])) for rows in common]
                if errors:
                    print(f"  {planner:20s} {mean(errors):5.2f} min mean absolute error,"
                          f" {sum(e <= 10 for e in errors)} within ten minutes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    compare(parser.parse_args().ledger)
