import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import tempfile

import numpy as np
from numba import types
from numba.typed import Dict

from tools.fleet_gps import FIX
from tools.index_journey_gps import identify, platform_grid
from tools.score_heldout_journeys import Visit, follow


def fixture(transfer=False):
    legs = [{'route_id': '1', 'board': '10', 'alight': '11'}]
    if transfer:
        legs.append({'route_id': '2', 'board': '12', 'alight': '13'})
    return {'legs': legs, 'access_walk_seconds': 60, 'transfer_walk_seconds': 40,
            'egress_walk_seconds': 30,
            'arrival': datetime.fromtimestamp(1600, timezone.utc).isoformat()}


def seen(track, lower, upper):
    return Visit(track, lower, upper, -1)


class HeldoutJourneys(unittest.TestCase):
    def test_each_change_uses_its_own_walk_and_the_final_line_uses_its_own_exit(self):
        journey = fixture(True)
        journey.update(transfer_walks=[10, 80], transfer_walk_seconds=90)
        journey["legs"].append(dict(route_id="3", board="14", alight="15",
                                    exit_by_route={"4": dict(alight="16", walk=100)}))
        visits = {(1, 10): [seen(1, 1100, 1110)], (1, 11): [seen(1, 1200, 1210)],
                  (2, 12): [seen(2, 1320, 1330)], (2, 13): [seen(2, 1400, 1410)],
                  (4, 14): [seen(3, 1590, 1600)], (4, 16): [seen(3, 1700, 1710)]}
        hit = follow(journey, visits, 1000, 2000, lambda *_: "serves")
        self.assertEqual([l["ready_upper"] for l in hit["legs"]], [1060, 1310, 1580])
        self.assertEqual((hit["arrival_lower"], hit["arrival_upper"]), (1800, 1810))

    def test_follow_first_line_to_its_own_exit_and_include_its_walk(self):
        journey = fixture()
        journey["legs"][0]["exit_by_route"] = {"3": {"alight": "14", "walk": 120}}
        visits = {(1, 10): [seen(5, 1100, 1120)], (1, 11): [seen(5, 1400, 1410)],
                  (3, 10): [seen(6, 1070, 1080)], (3, 14): [seen(6, 1200, 1210)]}
        check = lambda route, board, exit_id, *_: "serves" if (route, exit_id) in {(1,11),(3,14)} else "cannot_board"
        result = follow(journey, visits, 1000, 2000, check)
        self.assertEqual(result["legs"][0]["alight"], "14")
        self.assertEqual(result["arrival_lower"], 1320)
        del visits[3,14]
        self.assertEqual(follow(journey, visits, 1000, 2000, check)["status"], "same_bus_exit_unobserved")

    def group(self, visits):
        journey = fixture()
        journey["legs"][0]["boarding_routes"] = [{"route_id": "1"}, {"route_id": "3"}]
        return follow(journey, visits, 1000, 10000, lambda *_: "serves")

    def test_group_uses_first_eligible_line_and_its_own_exit(self):
        visits = {(1, 10): [seen(5, 1100, 1120)], (1, 11): [seen(5, 1400, 1410)],
                  (3, 10): [seen(6, 1070, 1080)], (3, 11): [seen(6, 1200, 1210)],
                  (4, 10): [seen(7, 1060, 1068)]}
        result = self.group(visits)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["legs"][0]["route_id"], "3")
        self.assertEqual(result["arrival_upper"], 1240)
        del visits[(3, 11)]
        self.assertEqual(self.group(visits)["status"], "same_bus_exit_unobserved")

    def test_overlapping_group_has_no_proven_first_bus(self):
        visits = {(1, 10): [seen(5, 1070, 1090)], (3, 10): [seen(6, 1080, 1100)]}
        self.assertEqual(self.group(visits)["status"], "first_bus_order_uncertain")

    def replay(self, visits, transfer=False):
        return follow(fixture(transfer), visits, 1000, 10000, lambda *_: 'serves')

    def test_two_legs_carry_walking_and_boarding_allowance(self):
        visits = {(1, 10): [seen(1, 1070, 1080)], (1, 11): [seen(1, 1200, 1210)],
                  (2, 12): [seen(2, 1260, 1270), seen(3, 1350, 1360)],
                  (2, 13): [seen(2, 1490, 1500), seen(3, 1550, 1560)]}
        outcome = self.replay(visits, True)
        self.assertEqual(outcome['status'], 'complete')
        self.assertEqual(outcome['legs'][1]['ready_upper'], 1340)
        self.assertEqual(outcome['legs'][1]['board_upper'], 1360)
        self.assertEqual((outcome['arrival_lower'], outcome['arrival_upper']), (1580, 1590))
        self.assertEqual(outcome['forecast_error_seconds'], 15)

    def test_first_witness_does_not_get_replaced_if_exit_is_missing(self):
        visits = {(1, 10): [seen(1, 1070, 1080), seen(2, 1110, 1120)],
                  (1, 11): [seen(2, 1240, 1250)]}
        outcome = self.replay(visits)
        self.assertEqual(outcome['status'], 'same_bus_exit_unobserved')
        self.assertEqual(outcome['legs'][0]['board_upper'], 1080)
        self.assertNotIn('arrival_midpoint', outcome)

    def test_overlapping_arrivals_and_readiness_are_censored(self):
        self.assertEqual(self.replay({(1, 10): [seen(1, 1050, 1070)]})['status'],
                         'readiness_overlaps_pickup_interval')
        self.assertEqual(self.replay({(1, 10): [seen(1, 1070, 1090), seen(2, 1080, 1100)]})['status'],
                         'first_bus_order_uncertain')

    def test_different_run_cannot_supply_exit(self):
        self.assertEqual(self.replay({(1, 10): [seen(1, 1070, 1080)],
                                      (1, 11): [seen(2, 1110, 1120)]})['status'],
                         'same_bus_exit_unobserved')

    def test_partial_run_seen_at_stop_lacks_entry_bracket(self):
        self.assertEqual(self.replay({(1, 10): [seen(1, 0, 1090)]})['status'],
                         'pickup_seen_without_approach')

    def test_branch_sensitivity_requires_the_same_first_bus(self):
        branches = lambda *_: 'ambiguous'
        visits = {(1, 10): [seen(1, 1070, 1080), seen(2, 1150, 1160)],
                  (1, 11): [seen(2, 1400, 1410)]}
        self.assertEqual(follow(fixture(), visits, 1000, 10000, branches)['status'], 'first_bus_branch_uncertain')
        self.assertEqual(follow(fixture(), visits, 1000, 10000, branches, allow_traced_branch=True)['status'],
                         'same_bus_exit_unobserved')
        visits[(1, 11)].append(seen(1, 1410, 1420))
        result = follow(fixture(), visits, 1000, 10000, branches, allow_traced_branch=True)
        self.assertEqual(result['status'], 'complete')
        self.assertTrue(result['legs'][0]['branch_resolved_by_same_track_exit'])


class PassageIndex(unittest.TestCase):
    def test_brackets_conflicts_and_track_changes(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'schedule.sqlite'
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE metadata(name, value)')
                db.execute('CREATE TABLE patterns(route, stops)')
                db.execute('INSERT INTO metadata VALUES (?,?)', ('stops', json.dumps([
                    ['10', 'A', 28.6, 77.0], ['11', 'B', 28.6, 77.002]])))
                db.execute("INSERT INTO patterns VALUES ('1','[10,11]')")
            grid = platform_grid(path)
        def fix(t, lon, trip=94):
            return (67, trip, 1, -1, t, t + 2, 28.6, lon)
        rows = np.array([fix(1000, 76.999), fix(1020, 77.0), fix(1020, 77.0),
                         fix(1040, 77.001), fix(1060, 77.002),
                         fix(1070, 77.002), fix(1070, 77.002, 95),
                         fix(1090, 77.0), fix(1240, 77.002)], dtype=FIX)
        states = Dict.empty(types.uint64, types.UniTuple(types.int64, 7))
        found = identify(rows, grid, states, np.zeros(1, dtype='i8')).tolist()
        self.assertEqual([r[1] for r in found], [10, 11, 10, 11])
        self.assertEqual([r[3:5] for r in found], [[1000, 1020], [1040, 1060], [0, 1090], [0, 1240]])
        self.assertEqual(found[0][2], found[1][2])
        self.assertNotEqual(found[1][2], found[2][2])
        self.assertNotEqual(found[2][2], found[3][2])

        # The second fix is roughly 46 m from A. Widening an audit must
        # leave the registered 45 m result reproducible.
        near = np.array([fix(1500, 76.999), fix(1520, 77.00047)], dtype=FIX)
        for radius, expected in [(50, [10]), (45, [])]:
            empty = Dict.empty(types.uint64, types.UniTuple(types.int64, 7))
            entries = identify(near, grid, empty, np.zeros(1, dtype="i8"), radius)
            self.assertEqual(entries[:, 1].tolist(), expected)
