"""Rider decisions at one platform, made before the next bus is known."""

import numpy as np


def _observations(history, days, cut, stop, routes, ready, window):
    """Sample first sightings at comparable times, retaining gaps in the record."""
    clocks = ready + np.arange(-600, 601, 120, dtype="i4")
    # Keep the same civil day relative to the search (including a walk that
    # takes the rider past midnight). Exclude truncated training nights.
    clocks = clocks[clocks // 86400 == ready // 86400]
    days = np.asarray(days, dtype="i4")
    days = days[(days >= 0) & (days*86400 + clocks[-1] + window < cut*86400)]
    if len(days) < 3:
        return None
    times = np.tile(clocks, len(days))
    first = history.passages(routes, stop, np.repeat(days, len(clocks)), times, cut, window=window)
    return (first - times).reshape(len(days), -1)


def pickup_outlook(history, days, cut, stop, routes, ready):
    """Short-window evidence used for ranking. Count misses in the denominator."""
    window = 10800
    sample = _observations(history, days, cut, stop, routes, ready, window)
    if sample is None:
        return None
    waits = sample.ravel()
    seen = waits <= window
    if not seen.any():
        return None
    median = int(np.partition(waits, (len(waits)-1)//2)[(len(waits)-1)//2])
    sighted_days = int(seen.reshape(sample.shape).any(axis=1).sum())
    # When coverage is too thin for a typical pickup, describe only the
    # observed subset. This example never sets a departure or changes a rank.
    observed = round(float(np.median(waits[seen]))) if median > window and sighted_days >= 3 else None
    return dict(days=len(sample), samples=len(waits),
                sighted_days=sighted_days, sighted_checks=int(seen.sum()), observed_wait_s=observed,
                within_30_pct=round(100*float((waits <= 1800).mean())),
                within_hour_pct=round(100*float((waits <= 3600).mean())),
                median_wait_s=median if median <= window else None,
                first_hour_wait_s=round(float(np.minimum(waits, 3600).mean())))


def first_bus_forecast(history, days, cut, stop, routes, ready):
    """Typical wait when GPS recorded a bus. Keep missing coverage explicit.

    Eight hours covers the overnight gap without using the following night's
    service. If this pickup breaks a change, the router searches dated services again.
    """
    window = 8 * 3600
    waits = _observations(history, days, cut, stop, routes, ready, window)
    if waits is None:
        return None
    seen = waits <= window
    dates = int(seen.any(axis=1).sum())
    if dates < 3:
        return None
    return dict(wait_seconds=round(float(np.median(waits[seen]))), window_seconds=window,
                days=len(waits), samples=waits.size, sighted_days=dates,
                sighted_checks=int(seen.sum()))


def choose_lines(ride_seconds, waits):
    """Expand the set of acceptable lines while a slower ride can save time.

    Like a frequency-based common-lines search, compare the next ride against
    the time remaining if we wait. Use the first actual sighting on each past
    day. Two lines that came together therefore do not halve the expected wait.
    The 90-minute observation window bounds the influence of missing packets.
    """
    if not ride_seconds:
        return set()
    ordered = sorted(ride_seconds, key=lambda r: (ride_seconds[r], r))
    first = np.full(len(waits[ordered[0]]), 5400, dtype="i4")
    # If nothing was recorded, the fastest ride starts after the observation
    # window. This is only a comparison cost, never a quoted departure time.
    finish = first + ride_seconds[ordered[0]]
    result = set()
    for route in ordered:
        ride = ride_seconds[route]
        if result and ride > finish.mean():
            break
        seen = np.asarray(waits[route])
        take = seen < first
        first[take] = seen[take]
        finish[take] = seen[take] + ride
        result.add(route)
    return result


def prefer_supported(options):
    """Keep longer quoted waits. Change plans only for a useful gain with better coverage."""
    def adjusted(option):
        total, wait, _, evidence = option
        return total + max(0, evidence["first_hour_wait_s"] - wait)

    base = options[0]
    evidence = base[3]
    if evidence["days"] < 3:
        return 0
    eligible = [i for i, item in enumerate(options[1:], 1)
                if item[3]["days"] >= 3
                and item[3]["within_30_pct"] > evidence["within_30_pct"]
                and item[3]["within_30_pct"] >= 50
                and 10 * adjusted(item) <= 9 * adjusted(base)]
    if not eligible:
        return 0
    best = min(adjusted(options[i]) for i in eligible)
    close = [i for i in eligible if 10*best > 9*adjusted(options[i]) or adjusted(options[i]) == best]
    return min(close, key=lambda i: (options[i][2], adjusted(options[i]), i))
