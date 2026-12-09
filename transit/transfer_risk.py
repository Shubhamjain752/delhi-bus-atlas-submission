"""Estimate readiness for advertised changes from comparable service days.

Each scenario follows one dated sequence of platform sightings. Ride and walk
durations are estimates. A missing observation ends that scenario. It never
proves that a bus was cancelled or a passenger missed it.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil

import numpy as np

from .connections import buses, priority


WINDOW = 4 * 3600
ABSENT = 10**7


def enough(n, available):
    return n >= max(4, ceil(available / 2))


def protected(plan):
    return any(leg.get("live_run_id") or leg.get("boarding_position")
               or (leg.get("origin_departure") or {}).get("status")
                  in {"at_origin", "seen_in_service", "confirmed_departure"}
               or any("live" in str(leg.get(k, "")) for k in ("source", "departure_source"))
               or any("live" in str(stop.get("source", "")) for stop in leg.get("calls") or ())
               for leg in buses(plan))


def lines(leg):
    # Only alternatives that serve this exit belong in this comparison.
    result = {str(leg["route_id"]): leg["seconds"]}
    for option in leg.get("boarding_routes") or ():
        result.setdefault(str(option["route_id"]), option.get("ride_seconds") or leg["seconds"])
    return result


def board(forecast, dates, ready, leg, end):
    """Take the first listed line seen at this platform on each day.

    Use the ride estimate for the line actually selected. A tie within a
    minute keeps the advertised line first. Do not restart a missing chain.
    """
    found = np.full(len(dates), ABSENT, dtype="i4")
    duration = np.zeros_like(found)
    use = np.flatnonzero(ready <= end)
    if len(use):
        for route, ride in lines(leg).items():
            times = forecast.history.passages([route], leg["from"]["id"], dates[use],
                                              ready[use], forecast.cut, window=WINDOW)
            earlier = (times <= end) & (times < found[use])
            take = use[earlier]
            found[take], duration[take] = times[earlier], ride
    return found, found + duration


@dataclass
class Scenarios:
    # One entry per eligible date. Pair alternatives on the same dates.
    complete: np.ndarray
    missed: np.ndarray
    delay: np.ndarray


def simulate(plan, forecast, dates, midnight, start, buffer):
    end = start + WINDOW
    ready = np.full(len(dates), start + plan["access_walk_seconds"], dtype="i4")
    missed = np.zeros(len(dates), dtype=bool)
    changes = []
    n = 0
    for leg in plan["legs"]:
        if leg["mode"] == "walk" and n:
            ready = ready + leg["seconds"]
        if leg["mode"] != "bus":
            continue
        departure = int((datetime.fromisoformat(leg["departure"]) - midnight).total_seconds())
        if n:
            ready = ready + buffer
        pickup, arrival = board(forecast, dates, ready, leg, end)
        if n:
            # A late-evening change may be fully observable even when the
            # four-hour search would cross the end of the training archive.
            # Count only dates with this deadline inside the archive. The
            # passage lookup also rejects all sightings beyond the cutoff.
            eligible = dates*86400 + departure < forecast.cut*86400
            available = int(eligible.sum())
            known = eligible & (ready < ABSENT)
            late = known & (ready > departure)
            missed |= late
            checked = int(known.sum())
            on_time = checked - int(late.sum())
            recovered = late & (pickup < ABSENT)
            supported = enough(checked, available)
            # Recovery time is conditional on seeing another listed line.
            # With just one late day, show it as an example, never a promise.
            example = (midnight + timedelta(seconds=ceil(float(np.median(ready[late]))))
                       if supported and late.any() else None)
            changes.append(dict(
                change_number=n, stop=leg["from"]["name"], route=leg["route"],
                departure=leg["departure"], eligible_days=available, checked_days=checked,
                on_time_days=on_time, probability=round(on_time / checked, 4) if supported else None,
                recovery_days=int(recovered.sum()),
                recovery_delay_seconds=(round(float(np.mean(pickup[recovered] - departure)))
                                        if recovered.any() else None),
                late_ready_at=example.isoformat() if example else None))
        ready = arrival
        n += 1
    if not n:
        return None
    if changes:
        plan["transfer_risk"] = changes
    # At this point ready includes the final walk. Avoid credit for arriving
    # early on days when the suggested service could have been unavailable.
    delay = np.maximum(0, ready - start - plan["duration_seconds"])
    return Scenarios((pickup < ABSENT) & (dates*86400 + departure < forecast.cut*86400),
                     missed, delay)


def cost(plan, cases, paired):
    """Expected lateness = P(miss) E[delay | miss] + P(ready) E[delay | ready].

    Use the joint event of missing any change. Multiplying per-change rates
    would assume independent waits and could count the same delay twice.
    """
    late = cases.missed[paired]
    delay = cases.delay[paired]
    p = float(late.mean())
    loss = (p * float(delay[late].mean()) if p else 0)
    loss += (1-p) * float(delay[~late].mean()) if p < 1 else 0
    return plan["duration_seconds"] + loss, p


def choose(plans, scenarios):
    lead, base = plans[0], scenarios[0]
    if base is None or not lead.get("transfer_risk"):
        return plans
    count = len(base.complete)
    if not enough(int(base.complete.sum()), count):
        return plans
    choices = []
    for i, (other, alternative) in enumerate(zip(plans[1:], scenarios[1:]), 1):
        if alternative is None or priority(other)[0] or (priority(other)[1] and not priority(lead)[1]):
            continue
        paired = base.complete & alternative.complete
        n = int(paired.sum())
        if not enough(n, count):
            continue
        old, risk = cost(lead, base, paired)
        new, other_risk = cost(other, alternative, paired)
        # Only displace the existing recommendation with evidence of lower
        # connection risk. Respect the passenger's earlier walking preference.
        if other_risk >= risk or new > 1.10 * old:
            continue
        if new > .90 * old and (other["walk_seconds"] > lead["walk_seconds"]
                                or other["transfers"] > lead["transfers"]):
            continue
        choices.append((new / old, other_risk - risk, other["walk_seconds"], i,
                        n, int(base.missed[paired].sum()), int(alternative.missed[paired].sum())))
    if not choices:
        return plans
    quickest = min(row[0] for row in choices)
    _, _, _, index, n, before, after = min(
        (row for row in choices if row[0] <= 1.10*quickest),
        key=lambda v: (v[1], v[2], v[0], v[3]))
    selected = plans[index]
    original = " → ".join(b["route"] for b in buses(lead))
    note = (f"On {before} of {n} comparable days, we estimate you would have reached "
            f"the next stop too late to make the planned change on {original}. ")
    note += (f"That happened on {after} of those days with this option."
             if selected["transfers"] else "This direct bus avoids the change.")
    candidate = scenarios[index]
    paired = base.complete & candidate.complete
    delay = round(float(np.median(candidate.delay[paired])))
    if delay >= 300:
        note += (f" Allow extra time even on this route. On at least half of those days, "
                 f"the estimated arrival was about {round(delay/60)} minutes or more after the time shown.")
    selected["selection_note"] = note
    selected["risk_comparison"] = dict(days=n, previous_late_days=before, late_days=after,
                                       median_delay_seconds=delay)
    for plan in plans:
        plan.pop("recommendation_reason", None)
        if plan is not selected:
            plan.pop("selection_note", None)
    return [selected, *plans[:index], *plans[index+1:]]


def assess(plans, forecast, buffer, *, rank):
    """Annotate both modes. Only Recommended may change its first choice."""
    if not plans or forecast is None or not len(forecast.days):
        return plans
    t = datetime.fromisoformat(plans[0]["departure"])
    midnight = t.replace(hour=0, minute=0, second=0, microsecond=0)
    start = int((t-midnight).total_seconds())
    days = np.asarray(forecast.days, dtype="i4")
    dates = days[(days >= 0) & (days < forecast.cut)]
    if not len(dates):
        return plans

    def run(plan):
        if not plan or protected(plan):
            return None
        return simulate(plan, forecast, dates, midnight, start, buffer)

    scenarios = []
    for plan in plans:
        scenarios.append(run(plan))
        for key in ("earlier_journey", "backup_journey"):
            run(plan.get(key))
    return choose(plans, scenarios) if rank else plans
