"""Small, artificial streets for checking the research diagnostic."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tools.build_walk_access import write_access

from .extract import SOURCE
from .street_estimate import Guard, Streets, unknown


class StreetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.coords = {1: (28.6, 77.2), 2: (28.6, 77.201), 3: (28.6, 77.202), 4: (28.601, 77.201)}
        self.road = {"highway": "secondary", "oneway": "yes"}
        self.a = (28.6001, 77.2001)
        self.b = (28.6001, 77.2019)
        self.opposite = (28.5999, 77.2019)

    def make(self, node_tags=None, branches=(), barriers=()):
        lines = [[*self.coords[a], *self.coords[b]] for a, b in [(1, 2), (2, 3)]]
        np.savez(self.folder / "walk.npz", edges=[], barriers=[*lines, *barriers])
        write_access(self.folder, SOURCE, [], [])
        streets = Streets.__new__(Streets)
        streets.guard = Guard(self.folder)
        ways = [(123, self.road, [1, 2, 3]), *branches]
        streets.store = SimpleNamespace(window=lambda *_: (self.coords, node_tags or {}, ways))
        return streets

    def test_vehicle_direction_is_separate_from_foot_direction(self):
        streets = self.make()
        self.assertEqual(streets.trace(self.a, self.b, 400)["uncertain_ways"], [123])
        self.assertIsNotNone(streets.trace(self.b, self.a, 400))
        self.road["foot:backward"] = "no"
        self.assertIsNone(self.make().trace(self.b, self.a, 400))

    def test_switching_sides_requires_a_marked_crossing_at_the_shared_node(self):
        for t in [{}, {"highway": "traffic_signals"}, {"highway": "crossing", "crossing": "unmarked"}]:
            self.assertIsNone(self.make({2: t}).trace(self.a, self.opposite, 400))
        crossing = {"highway": "crossing", "crossing:markings": "zebra"}
        self.assertEqual(
            self.make({2: crossing}).trace(self.a, self.opposite, 400)["marked_nodes_passed"], [2]
        )
        self.assertIsNone(self.make({99: crossing}).trace(self.a, self.opposite, 400))
        self.assertIsNotNone(self.make().trace(self.a, self.opposite, 400, relax_sides=True))

    def test_side_street_sensitivity(self):
        streets = self.make(branches=[(456, {"highway": "residential"}, [2, 4])])
        self.assertIsNotNone(streets.trace(self.a, self.b, 400))
        self.assertIsNone(streets.trace(self.a, self.b, 400, strict_junctions=True))

    def test_restrictions_and_obstructions(self):
        for tags in [
            {"bridge": "yes"},
            {"tunnel": "yes"},
            {"layer": "1"},
            {"highway": "trunk"},
            {"highway": "motorway"},
            {"motorroad": "yes"},
            {"access": "private"},
            {"foot": "no"},
            {"sidewalk": "separate"},
            {"sidewalk": "both"},
            {"sidewalk": "no"},
            {"foot:conditional": "no @ (Mo-Fr)"},
        ]:
            self.assertFalse(unknown(dict(self.road, **tags)))
        fence = [28.599, 77.2005, 28.601, 77.2005]
        self.assertIsNone(self.make(barriers=[fence]).trace(self.a, self.b, 400))
        self.assertIsNone(self.make().trace(self.a, self.b, 180))
        self.assertIsNone(self.make().trace((28.6, 77.2001), self.b, 400))


if __name__ == "__main__":
    unittest.main()
