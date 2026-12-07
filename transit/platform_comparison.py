"""Compare complete journeys before the map truncates the list.

A minute of bad luck can make one stop look much better than its neighbours.
Replay nearby departure minutes on each earlier day, preserving connections.
The replay changes the order only. The displayed trip still uses the requested
time and the ordinary feasibility, service and evidence checks.
"""
import numpy as np


def pick(costs):
    """Prefer less walking unless the fastest saves at least a tenth overall."""
    fastest = min(t for t, _ in costs)
    close = [i for i, (t, _) in enumerate(costs) if t == fastest or 10*fastest > 9*t]
    return min(close, key=lambda i: (costs[i][1], costs[i][0], i))


def retain(winner, fastest, selected, limit):
    result, seen = [], set()
    for entry in (winner, fastest, *selected):
        if id(entry[1]) not in seen:
            seen.add(id(entry[1]))
            result.append(entry)
    return result[:limit]


class Replay:
    def __init__(self, history, days, cut, query):
        self.history, self.cut = history, cut
        offsets = np.arange(-600, 601, 120, dtype="i4")
        # Do not replace the requested weekday with the preceding/following
        # day's class near midnight. A ride can still continue past midnight.
        times = query.start + offsets
        times = times[(times >= 0) & (times < 86400)]
        self.width = len(times)
        self.days = np.repeat(days, self.width)
        self.starts = np.tile(times, len(days))
        self.horizon = query.horizon - query.start
        self.buffer = query.buffer
        self.cache = {}

    def evaluate(self, access, stages):
        """Each stage supplies a transfer walk, a platform and its usable lines."""
        ready = self.starts + access
        valid = np.ones(len(ready), dtype=bool)
        for number, (walk, (stop, lines)) in enumerate(stages):
            if number:
                ready = ready + walk + self.buffer
            earliest = np.full_like(ready, 10**7)
            finish = np.zeros_like(ready)
            clock = ready.tobytes()
            for route, windows, ride, exit_walk in lines:
                key = stop, route, tuple(windows), clock
                if key not in self.cache:
                    if len(self.cache) >= 2048:
                        self.cache.clear()
                    self.cache[key] = self.history.passages(
                        [route], stop, self.days, ready, self.cut, {route: windows}, window=10800)
                when = self.cache[key]
                take = when < earliest
                earliest[take] = when[take]
                finish[take] = when[take] + ride + exit_walk
            valid &= (earliest >= ready) & (earliest < 10**7) & (finish <= self.starts + self.horizon)
            ready = finish
        # Ten neighbouring minutes on one date are still just one day of evidence.
        mask = valid.reshape(-1, self.width)
        usable = mask.sum(axis=1)*2 >= self.width
        n = int(usable.sum())
        if n < 3 or 2*n < len(usable):
            return None
        durations = (ready - self.starts).reshape(-1, self.width)
        daily = np.nanmedian(np.where(mask[usable], durations[usable], np.nan), axis=1)
        return dict(days=n, eligible_days=len(usable), median_seconds=round(float(np.median(daily))))
