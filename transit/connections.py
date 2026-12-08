"""Rebuild a journey when the usual pickup would miss the following bus.

A historical time is a reason to search again. Only a dated service can
supply a replacement ride. Never move the clock on an existing vehicle.
"""
from collections import defaultdict
from datetime import datetime
from math import ceil

from .changes import continuations, recheck, Path, total_walk, walks
from .common_lines import first_bus_forecast


def buses(plan):
    return [leg for leg in plan["legs"] if leg["mode"] == "bus"]


def conflict(q, item, plan, start=0):
    """Return the first change broken by a later typical pickup, including at intermediate stops."""
    history = q.boarding_forecast
    access, rides, transfer, _ = item
    if not history or not len(history.days):
        return
    legs = buses(plan)
    for n in range(start, len(rides)-1):
        ride, i, j = rides[n]
        if history.protected(ride, i, j):
            continue
        leg = legs[n]
        lines = {leg["route_id"], *(r["route_id"] for r in leg.get("boarding_routes", []))}
        if n == 0:
            ready = q.start + access["seconds"]
            forecast = leg.get("first_bus_forecast")
        else:
            before, _, exit_at = rides[n-1]
            ready = before.arrivals[exit_at] + walks(transfer)[n-1]["seconds"] + q.buffer
            forecast = first_bus_forecast(history.history, history.days, history.cut,
                                          leg["from"]["id"], sorted(lines), ready)
        if not forecast:
            continue
        typical = ready + forecast["wait_seconds"]
        onward, board, _ = rides[n+1]
        change = walks(transfer)[n]["seconds"] + q.buffer
        latest = onward.departures[board] - change - (ride.arrivals[j] - ride.departures[i])
        if typical <= latest:
            continue
        # The smoothed clock includes people arriving up to ten minutes later.
        # At a regular stop they may consistently miss a bus that this rider
        # could catch. Count earlier dates at the requested minute separately.
        exact = history.history.passages(sorted(lines), leg["from"]["id"], history.days,
                                         ready, history.cut, window=max(0, latest-ready))
        caught = int((exact <= latest).sum())
        return n, typical, lines, dict(
            change_number=n+1, delayed_stop=leg["from"]["name"], typical_pickup=q.stamp(typical),
            board_by=q.stamp(latest), missed_stop=legs[n+1]["from"]["name"],
            missed_route=legs[n+1]["route"], missed_departure=legs[n+1]["departure"],
            earlier_arrival=plan["arrival"], sighted_checks=forecast["sighted_checks"],
            samples=forecast["samples"], on_time_days=caught, eligible_days=len(history.days))


def candidates(q, item, n, floor, lines, destinations):
    """Keep completed rides. Try the original chain and search other changes and exits."""
    access, rides, transfer, end = item
    old, i, j = rides[n]
    board = q.r.patterns[old.pid].stops[i]
    prefix = tuple(walks(transfer)[:n])
    first = defaultdict(list)
    cache = {}
    for pid, k in q.r.at[board]:
        pattern = q.r.patterns[pid]
        if pattern.route not in lines or pattern.pickups[k]:
            continue
        for ride in q.next_rides(pid, k, floor):
            if not ride.serves(k) or ride.departures[k] < floor:
                continue
            # Keep a known chain even when the bounded search favours other stops.
            if pid == old.pid and k == i and ride.serves(j):
                onward = tuple((walk, r.pid, a, b) for walk, (r,a,b)
                               in zip(walks(transfer)[n:], rides[n+1:]))
                path = Path(ride.arrivals[j], 0, access, (ride,k,j), onward, ())
                same = recheck(q, path, end, cache)
                if same:
                    yield access, rides[:n]+same[1], prefix+same[2], end
            exits = dict(destinations.get(pid, ()))
            for stop in range(k+1, len(pattern.stops)):
                if pattern.drops[stop] or not ride.serves(stop) or ride.arrivals[stop] > q.horizon:
                    continue
                if stop in exits and ride.arrivals[stop]+exits[stop]["seconds"] <= q.horizon:
                    yield access, rides[:n]+[(ride,k,stop)], prefix, exits[stop]
                first[pattern.stops[stop]].append((ride.arrivals[stop],pid,access,ride,k,stop))
    for _, tail, changes, exit_walk in continuations(q, first, destinations, q.transfers-n):
        yield access, rides[:n]+tail, prefix+changes, exit_walk


def cost(item):
    access, rides, transfer, end = item
    last, _, j = rides[-1]
    walking = (access, *walks(transfer), end)
    return (any(w.get("possible_barrier") for w in walking),
            last.arrivals[j]+end["seconds"], len(rides),
            access["seconds"]+total_walk(transfer)+end["seconds"])


def recover(q, item, plan, destinations):
    """At most three forward repairs. A partial repair cannot certify arrival."""
    problem = conflict(q, item, plan)
    if not problem:
        return plan
    original = plan
    info = dict(problem[3], status="no_replacement", changes_rechecked=0)
    keep_early = info["on_time_days"] >= max(3, ceil(info["eligible_days"]/2))
    while problem:
        n, floor, lines, _ = problem
        replacement = min(candidates(q, item, n, floor, lines, destinations), key=cost, default=None)
        if not replacement:
            return dict(original, connection_update=info)
        revised = q.render(replacement)
        # Earlier historical boardings retain their source. Avoid carrying
        # branch advice or reliability claims about the superseded connection.
        for before, after in zip(buses(plan)[:n], buses(revised)[:n]):
            if before.get("boarding_estimate"):
                after.pop("origin_departure", None)
                after.pop("boarding_position", None)
                after["boarding_estimate"] = before["boarding_estimate"]
            for key in ("first_bus_forecast", "pickup_history", "pickup_outlook"):
                if key in before:
                    after[key] = before[key]
        info["changes_rechecked"] += 1
        item, plan = replacement, revised
        problem = conflict(q, item, plan, n+1)
    if keep_early:
        return dict(original, connection_update=dict(info, status="backup"), backup_journey=plan)
    return dict(plan, connection_update=dict(info, status="replanned"), earlier_journey=original)


def priority(plan):
    """Do not let an unverified crossing or broken change displace a usable option."""
    return (plan.get("connection_update", {}).get("status") == "no_replacement",
            any(leg.get("possible_barrier") for leg in plan["legs"]))


def pickup_cost(plan):
    """Stress-test the printed time without changing the departure of a dated bus."""
    first = buses(plan)[0]
    forecast = first.get("first_bus_forecast") or {}
    delay = 0
    if forecast.get("at") and 2*forecast["sighted_days"] >= forecast["days"]:
        typical = datetime.fromisoformat(forecast["at"])
        planned = datetime.fromisoformat(first["departure"])
        delay = max(0, int((typical-planned).total_seconds()))
    backup = plan.get("backup_journey") or {}
    return max(plan["duration_seconds"] + delay, backup.get("duration_seconds", 0))


def order_for_pickup(plans):
    """Compare the fallback and the usual pickup before recommending a tight journey.

    The adjusted duration is only a comparison. The passenger still gets real
    services with their original times, including the option that moved down.
    """
    if len(plans) < 2:
        return plans
    lead = plans[0]
    first = buses(lead)[0]
    if any(l.get("live_run_id") or l.get("boarding_position")
           or any("live" in str(l.get(k,"")) for k in ("source","departure_source"))
           for l in buses(lead)):
        return plans
    cost = pickup_cost(lead)
    if cost - lead["duration_seconds"] < 300 and not lead.get("backup_journey"):
        return plans
    eligible = []
    for i, plan in enumerate(plans[1:],1):
        if priority(plan)[0] or (priority(plan)[1] and not priority(lead)[1]):
            continue
        bus = buses(plan)[0]
        history = bus.get("first_bus_forecast") or {}
        revised = (plan.get("connection_update") or {}).get("status") == "replanned"
        if not (revised or bus.get("live_run_id") or
                (history.get("at") and 2*history["sighted_days"] >= history["days"])):
            continue
        alternative = pickup_cost(plan)
        if alternative >= cost:
            continue
        if 10*alternative > 9*cost and (plan["walk_seconds"] > lead["walk_seconds"]
                or plan["transfers"] > lead["transfers"] or plan.get("backup_journey")):
            continue
        eligible.append((alternative, plan["walk_seconds"], plan["transfers"], i))
    if not eligible:
        return plans
    fastest = min(t for t, *_ in eligible)
    close = [v for v in eligible if 10*fastest > 9*v[0]]
    _, _, _, index = min(close,key=lambda v:(v[1],v[2],v[0],v[3]))
    if lead.get("backup_journey"):
        note = ("We recommend this journey because the change after " + first["route"] +
                " is tight. If you miss it, the backup would get you there later.")
    else:
        typical = datetime.fromisoformat(first["first_bus_forecast"]["at"])
        planned = datetime.fromisoformat(first["departure"])
        when = typical.strftime("%H:%M") + (" the next day" if typical.date()>planned.date() else "")
        note = (f"We put this journey first because the {first['route']} option needs a bus at "
                f"{first['from']['name']} around {planned:%H:%M}. On similar days GPS usually "
                f"saw one around {when}.")
    chosen = dict(plans[index], selection_note=note)
    # A former winner's comparison text refers to a different first option.
    return [chosen, dict(lead, recommendation_reason=None), *plans[1:index], *plans[index+1:]]


def update_choices(q, plans, selected, destinations, policy):
    """Keep the normal preference order unless a replacement changes the comparison."""
    result = [recover(q, item, plan, destinations) if plan["transfers"] else plan
              for plan, (_, item) in zip(plans, selected)]
    if not any(a is not b for a,b in zip(result,plans)) and not any(priority(p)[1] for p in result):
        return plans
    # Preserve the previous order among unaffected options. Insert replacement
    # journeys by their new arrival. A similar arrival favours the shorter walk.
    ordered = [p for p in result if p.get("connection_update",{}).get("status") != "replanned"]
    for p in result:
        if p.get("connection_update",{}).get("status") != "replanned":
            continue
        def ahead(other):
            a, b = p["duration_seconds"], other["duration_seconds"]
            if policy is not None and min(a,b)*10 > max(a,b)*9:
                return (a+p["walk_seconds"], a) < (b+other["walk_seconds"], b)
            return a < b
        pos = next((i for i, other in enumerate(ordered) if ahead(other)), len(ordered))
        ordered.insert(pos,p)
    ordered.sort(key=priority)
    # Alternative original plans can converge on precisely the same backup.
    # Keep one set of directions and retain the earlier option when available.
    unique = {}
    for p in ordered:
        key = tuple((l["route_id"], l["from"]["id"], l["to"]["id"], l["departure"])
                    for l in buses(p))
        if key not in unique or (p.get("earlier_journey") and not unique[key].get("earlier_journey")
                                 and priority(p) <= priority(unique[key])):
            unique[key] = p
    ordered = list(unique.values())
    if policy is not None:
        policy.clear()
        policy["primary_count"] = min(3,len(ordered),q.limit)
    return ordered
