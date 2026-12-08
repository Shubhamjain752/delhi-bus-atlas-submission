import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from transit.walking import Walking


class WalkingGapsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        # Two disconnected streets. Only the eastern half has an intervening fence.
        self.a, self.b = (28.6, 77.2), (28.6, 77.202)
        self.c, self.d = (28.601, 77.2), (28.601, 77.202)
        np.savez(self.root / 'walk.npz', coords=[self.a, self.b, self.c, self.d],
                 edges=[[0, 1], [2, 3]], directions=[1, 3], factors=[1., 1.],
                 delays=[0., 0.], barriers=[[28.6005, 77.201, 28.6005, 77.203]])
        self.walk = Walking(self.root)

    def test_distance_hint_has_no_route_line_and_respects_adjusted_limit(self):
        self.assertIsNone(self.walk.route(self.a, self.c))
        hint = self.walk.gap_estimate(self.a, self.c, max_distance_m=145)
        self.assertTrue(hint['estimated'])
        self.assertEqual(hint['source'], 'Straight-line distance estimate')
        self.assertEqual(hint['geometry'], [])
        self.assertEqual(hint['straight_line_m'], 111)
        self.assertEqual(hint['detour_factor'], 1.3)
        self.assertEqual(hint['distance_m'], 145)
        self.assertEqual(hint['assumed_pace_m_s'], 1.25)
        self.assertEqual(hint['seconds'], 116)
        self.assertIn('crossings', hint['warning'])
        self.assertIsNone(self.walk.gap_estimate(self.a, self.c, max_distance_m=144))

    def test_distance_hint_cannot_hide_an_obstacle_or_reverse_a_one_way(self):
        self.assertIsNone(self.walk.gap_estimate(self.b, self.d))
        self.assertIsNone(self.walk.gap_estimate(self.a, self.b))
        self.assertIsNone(self.walk.gap_estimate(self.b, self.a))

    def test_unmapped_approach_is_timed_but_never_drawn_as_a_crossing(self):
        hint = self.walk.planning_estimate(self.b, self.d, max_distance_m=145)
        self.assertEqual((hint["distance_m"], hint["seconds"]), (145, 116))
        self.assertEqual(hint["geometry"], [])
        self.assertTrue(hint["possible_barrier"])
        self.assertIn("barrier", hint["warning"])
        self.assertIsNone(self.walk.planning_estimate(self.b, self.d, max_distance_m=144))
        self.assertIsNone(self.walk.planning_estimate(self.b, self.a, max_distance_m=500))
        self.assertIsNone(self.walk.planning_estimate(self.a, self.b, max_distance_m=500))

    def test_missing_street_attachment_gets_a_time_only(self):
        hint = self.walk.planning_estimate((28.603,77.2), self.c, 500)
        self.assertTrue(hint["estimated"])
        self.assertEqual(hint["geometry"], [])
        self.assertAlmostEqual(hint["seconds"], 231, delta=1)

    def test_distance_hint_needs_distinct_nearby_points_and_local_map_coverage(self):
        for a, b in [(self.a, self.a), (self.a, (28.609, 77.2)),
                     (self.a, (float('nan'), 77.2)), ((19., 72.), (19.001, 72.))]:
            with self.subTest(a=a, b=b):
                self.assertIsNone(self.walk.gap_estimate(a, b))

    def test_distance_hint_rejects_collinear_and_near_endpoint_obstacles(self):
        for barrier in [[28.6002, 77.2, 28.6004, 77.2],
                        [28.6000005, 77.199, 28.6000005, 77.201]]:
            np.savez(self.root / 'walk.npz', coords=[self.a, self.b, self.c, self.d],
                     edges=[[0, 1], [2, 3]], directions=[3, 3], factors=[1., 1.],
                     delays=[0., 0.], barriers=[barrier])
            self.assertIsNone(Walking(self.root).gap_estimate(self.a, self.c))


class AlternateApproachTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        # A disconnected lane beside a continuous public path. A traveller can
        # approach that path without using the lane as a through connection.
        self.start = (28.6, 77.2)
        self.finish = (28.6002, 77.203)
        self.coords = [self.start, (28.6, 77.2002), (28.6002, 77.2), self.finish]
        (self.root / 'walk-meta.json').write_text(json.dumps({'input_md5': 'fixture'}))

    def make_walk(self, *, eligible=(True, True), obstacles=(), barriers=(), directions=(3, 3)):
        from tools.build_walk_access import write_access
        np.savez(self.root / 'walk.npz', coords=self.coords, edges=[[0, 1], [2, 3]],
                 factors=[1., 1.], delays=[0., 0.], directions=directions, barriers=barriers)
        write_access(self.root, 'fixture', eligible, obstacles)
        return Walking(self.root)

    def test_disconnected_nearest_lane_can_use_a_clear_surface_approach_at_either_end(self):
        walk = self.make_walk()
        for start, finish, key in [(self.start, self.finish, 'origin_snap_m'),
                                   (self.finish, self.start, 'destination_snap_m')]:
            with self.subTest(start=start):
                path = walk.route(start, finish, max_distance_m=320)
                self.assertTrue(path['alternate_snap'])
                self.assertEqual(path[key], 22.2)
                self.assertEqual(path['distance_m'], 315)
                self.assertEqual(path['seconds'], 252)
                self.assertIn([28.6002, 77.2], path['geometry'])
                self.assertIsNone(walk.route(start, finish, max_distance_m=310))
                self.assertIsNone(walk.gap_estimate(start, finish))

    def test_approach_cannot_cut_through_a_building_or_wall(self):
        fence = [28.6001, 77.199, 28.6001, 77.201]
        building = [(28.60005, 77.1999), (28.60015, 77.1999),
                    (28.60015, 77.2001), (28.60005, 77.2001), (28.60005, 77.1999)]
        for options in [dict(barriers=[fence]), dict(obstacles=[building])]:
            walk = self.make_walk(**options)
            self.assertIsNone(walk.route(self.start, self.finish))

    def test_obstacle_checks_include_polygon_interiors_without_blocking_the_whole_tile(self):
        outline = [(28.599, 77.199), (28.602, 77.199), (28.602, 77.204),
                   (28.599, 77.204), (28.599, 77.199)]
        walk = self.make_walk(obstacles=[outline])
        self.assertIsNone(walk.route(self.start, self.finish))
        self.assertIsNone(walk.gap_estimate(self.start, self.finish))
        outside = [(28.6001, 77.2003), (28.6001, 77.2004)]
        self.assertIsNotNone(self.make_walk(obstacles=[outside]).route(self.start, self.finish))

    def test_surface_classification_excludes_bridges_stairs_and_other_floors(self):
        from tools.build_walk_access import surface_street
        self.assertTrue(surface_street({'highway': 'residential'}))
        for tags in [{'bridge': 'yes'}, {'tunnel': 'yes'}, {'level': '1'},
                     {'indoor': 'yes'}, {'highway': 'steps'}]:
            self.assertFalse(surface_street({'highway': 'footway', **tags}))

    def test_ineligible_levels_and_unavailable_data_do_not_create_a_link(self):
        for eligible in [(False, True), (True, False)]:
            walk = self.make_walk(eligible=eligible)
            self.assertIsNone(walk.route(self.start, self.finish))
            self.assertIsNone(walk.gap_estimate(self.start, self.finish))
        (self.root / 'walk-approaches.npz').unlink()
        self.assertIsNone(Walking(self.root).route(self.start, self.finish))

    def test_map_version_mismatch_is_rejected(self):
        self.make_walk()
        (self.root / 'walk-meta.json').write_text(json.dumps({'input_md5': 'different'}))
        with self.assertRaisesRegex(ValueError, 'different map extract'):
            Walking(self.root)

    def test_directed_walk_stays_directed(self):
        walk = self.make_walk(directions=(3, 1))
        self.assertIsNotNone(walk.route(self.start, self.finish))
        self.assertIsNone(walk.route(self.finish, self.start))

    def test_already_connected_walk_keeps_its_nearest_approach(self):
        walk = self.make_walk()
        path = walk.route(self.start, self.coords[1])
        self.assertFalse(path.get('alternate_snap'))
        self.assertEqual(path['origin_snap_m'], 0)
        self.assertEqual(path['destination_snap_m'], 0)
