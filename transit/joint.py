"""Compare boarding instructions a passenger can follow without knowing the next bus.

At a platform, choose an exit for each line, then test successively wider sets of
lines ordered by remaining ride plus walk. Each historical day takes the first
eligible line in that set. Looking up the best bus *after* seeing the entire day
would give the passenger information they did not have.
"""
from dataclasses import dataclass
from math import ceil

import numpy as np

MISSING = 10**7


@dataclass
class Line:
    route: str
    stop: str
    tail: int
    walk: int
    times: np.ndarray
    template: object


@dataclass
class Policy:
    lines: list
    winner: np.ndarray
    finish: np.ndarray


def choose(candidates, horizon):
    """Return one fixed set of acceptable lines for this boarding platform."""
    lines = {}
    for line in sorted(candidates, key=lambda r: (r.tail, r.walk, r.stop, r.route)):
        lines.setdefault(line.route, line)
    if not lines:
        return None
    n = len(next(iter(lines.values())).times)
    minimum = max(3, ceil(n / 2))
    pickup = np.full(n, MISSING, dtype="i4")
    finish = pickup.copy()
    winner = np.full(n, -1, dtype="i4")
    accepted = []
    best = result = None
    for line in lines.values():
        take = line.times < pickup
        if not take.any():
            continue
        pickup[take] = line.times[take]
        finish[take] = pickup[take] + line.tail
        winner[take] = len(accepted)
        accepted.append(line)
        valid = finish <= horizon
        count = int(valid.sum())
        if count < minimum:
            continue
        # Missing days sort last. A sparse line cannot win by having only
        # its quickest days recorded. Use coverage and typical delay to break ties.
        ordered = np.sort(finish[valid])
        score = (int(ordered[(n-1)//2]), -count, int(ordered[ceil(.8*count)-1]))
        if best is None or score < best:
            best = score
            result = Policy(accepted.copy(), np.where(valid, winner, -1),
                            np.where(valid, finish, MISSING))
    return result
