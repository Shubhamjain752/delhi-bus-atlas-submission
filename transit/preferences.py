"""Choose a small set of practical journeys for the passenger map."""

MAX_LATER_SECONDS = 15 * 60
EXTRA_WALK_SECONDS = 5 * 60
MIN_SAVING_SECONDS = 2 * 60
MODERATE_WALK_SECONDS = 15 * 60


def shorter_walk_choices(choices, eligible):
    cutoff = min(choices[i][1] for i in eligible) + EXTRA_WALK_SECONDS
    return [i for i in eligible if choices[i][1] < cutoff], cutoff


def show_alternatives(plans, policy):
    """Keep the recommendation. Use the other two visible cards for useful trade-offs."""
    if policy is None or len(plans) < 3 or not any(p["transfers"] >= 2 for p in plans):
        return
    # A distant backup should not jump forward just because it uses fewer buses.
    pool = [i for i,p in enumerate(plans)
            if i < 3 or 10*p["duration_seconds"] <= 11*plans[0]["duration_seconds"]]
    costs = [(p["duration_seconds"], p["walk_seconds"], p["transfers"],
              any(leg.get("estimated") for leg in p["legs"])) for p in plans]
    lines = [tuple(leg["route"] for leg in p["legs"] if leg["mode"] == "bus") for p in plans]
    # A journey loses priority if another is at least as good on every
    # measure and strictly better on one. Still keep it among the alternatives.
    dominated = {i for i in pool if any(
        costs[j] != costs[i] and all(a <= b for a,b in zip(costs[j],costs[i]))
        for j in pool)}
    order = [0]
    while len(order) < 3:
        seen = {lines[i] for i in order}
        order.append(min((i for i in pool if i not in order),
                         key=lambda i:(i in dominated, lines[i] in seen, i)))
    order += [i for i in range(len(plans)) if i not in order]
    plans[:] = [plans[i] for i in order]
    for key in ("faster_index", "less_walking_index"):
        if policy.get(key) is not None:
            policy[key] = order.index(policy[key])


def balanced_selection(choices, limit):
    """Input is sorted by arrival, then walking. Times are seconds from departure."""
    selected, policy = _select(choices, limit)
    if not selected or choices[selected[0]][2] < 2:
        return selected, policy
    # An extra connection can cost a full service interval. If a simpler
    # journey needs no more walking and arrives almost as soon, lead with it.
    # The earliest-arrival view remains ordered by the actual forecast.
    first = selected[0]
    duration, walk, changes = choices[first]
    simpler = [i for i, (t, w, n) in enumerate(choices)
               if n < changes and w <= walk and 10 * duration > 9 * t]
    if simpler:
        best = min(simpler, key=lambda i:(choices[i][2], sum(choices[i][:2]), i))
        order = [best] + [i for i in selected if i != best]
        for label in ("less_walking_index", "faster_index"):
            if label in policy:
                item = selected[policy.pop(label)]
                if item in order[:limit]:
                    policy[label] = order.index(item)
        selected = order[:limit]
        policy["primary_count"] = min(len(selected), 3)
    return selected, policy


def _select(choices, limit):
    if not choices:
        return [], {"primary_count": 0}

    fastest = choices[0][0]
    latest = fastest + MAX_LATER_SECONDS
    fallback_latest = fastest + min(45 * 60, max(30 * 60, fastest // 2))
    nearby_in_time = [i for i, (duration, _, _) in enumerate(choices) if duration <= latest]
    short, walk_cutoff = shorter_walk_choices(choices, nearby_in_time)
    if len(short) < 3:
        # Infrequent routes may have few departures in the first 15 minutes.
        later = [i for i, (duration, walk, _) in enumerate(choices)
                 if latest < duration <= fallback_latest and walk < walk_cutoff]
        if later:
            short, _ = shorter_walk_choices(choices, [*short, *later])
    # Compare longer walks to the quickest short-walk journey, even if
    # another member of that group ranks higher for its easier walk.
    quickest_short = short[0]
    short_duration = choices[quickest_short][0]
    def walking_preference(i):
        duration, walk, _ = choices[i]
        # Extra walking must buy at least as many seconds of earlier arrival.
        return duration + walk, duration
    short.sort(key=walking_preference)
    # Nearby stops can fall in the same walking group. Do not charge the
    # walk twice when the quicker journey already saves a tenth overall.
    preferred_duration = choices[short[0]][0]
    if short_duration < preferred_duration and 10 * short_duration <= 9 * preferred_duration:
        short.remove(quickest_short)
        short.insert(0, quickest_short)

    # A longer walk needs to buy time. A second one must offer something
    # different from the fastest one, such as fewer changes or less walking.
    earlier = []
    for i in nearby_in_time:
        if i >= quickest_short:
            break
        duration, walk, changes = choices[i]
        gain = short_duration - duration
        if gain <= 0 or (gain < MIN_SAVING_SECONDS and 10 * gain < short_duration):
            continue
        if earlier:
            _, first_walk, first_changes = choices[earlier[0]]
            if first_walk - walk < EXTRA_WALK_SECONDS and changes >= first_changes:
                continue
        earlier.append(i)
        if len(earlier) == 2:
            break

    fast_first = bool(earlier and 10 * (short_duration - choices[earlier[0]][0]) >= short_duration)
    head = short[:2 if fast_first else 3]
    direct = next((i for i in short if choices[i][0] <= latest and choices[i][2] == 0), None)
    if direct is not None and all(choices[i][2] for i in head):
        head[-1] = direct

    rest = [i for i in short if i not in head]
    if fast_first:
        # Keep room for three shorter-walk services across the whole list.
        order = [earlier[0], *head, *rest[:1], *earlier[1:], *rest[1:]]
    else:
        order = [*head, *earlier, *rest]

    # A middle ground can be useful with very few short options. It must
    # arrive within the initial window and walk less than a faster choice.
    if len(short) < 3 and earlier:
        moderate = [i for i in nearby_in_time if i > quickest_short and i not in short
                    and choices[i][1] <= MODERATE_WALK_SECONDS
                    and any(choices[i][1] < choices[j][1] for j in earlier)]
        moderate.sort(key=walking_preference)
        order.extend(moderate[:3-len(short)])

    if len(order) < 3:
        # On sparse services, a later bus with an ordinary walk can still
        # help. Use it only to fill an empty place among the first three.
        backups = [i for i, (duration, walk, _) in enumerate(choices)
                   if i not in order and duration <= fallback_latest and walk <= MODERATE_WALK_SECONDS]
        backups.sort(key=walking_preference)
        order.extend(backups[:3-len(order)])

    # Keep the earliest eligible short-walk service available in More options
    # if five other routes outrank it and none arrives equally soon.
    if quickest_short == 0 and all(choices[i][0] > fastest for i in order[:5]):
        order.remove(quickest_short)
        order.insert(4, quickest_short)
    selected = order[:min(limit, 5)]
    policy = {"primary_count": min(len(selected), 3)}
    # The cutoff uses the minimum walk in the whole group. Label the two
    # displayed options only if their own walking times differ meaningfully.
    reference = short[0]
    ref_duration, ref_walk, _ = choices[reference]
    if earlier and choices[earlier[0]][1] - ref_walk >= EXTRA_WALK_SECONDS:
        faster = earlier[0]
        duration, walk, _ = choices[faster]
        policy.update(time_saved_seconds=ref_duration-duration, extra_walk_seconds=walk-ref_walk)
        if faster in selected:
            policy["faster_index"] = selected.index(faster)
        if reference in selected:
            policy["less_walking_index"] = selected.index(reference)
    return selected, policy
