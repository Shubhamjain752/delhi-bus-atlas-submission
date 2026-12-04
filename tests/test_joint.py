import unittest
import numpy as np

from transit.joint import Line, choose, MISSING


class JointSearchTest(unittest.TestCase):
    def line(self, route, stop, tail, times, walk=60):
        return Line(route, stop, tail, walk, np.array(times), None)

    def test_two_exits_can_beat_either_exit_alone(self):
        a = self.line("a", "east", 300, [60, 1800, 60, 1800, 1800])
        b = self.line("b", "west", 360, [1800, 90, 1800, 90, 90])
        result = choose([a,b], 4000)
        self.assertEqual(result.finish.tolist(), [360,450,360,450,450])
        self.assertEqual([r.route for r in result.lines], ["a","b"])

    def test_do_not_use_tomorrows_bus_to_decide_whether_to_board_today(self):
        # One rule must apply on all days. The first bus wins even on the
        # day that waiting for a faster line would have worked better.
        a = self.line("a","east",300,[60,60,1800,1800,1800])
        b = self.line("b","west",360,[30,1800,30,30,1800])
        result = choose([a,b],4000)
        self.assertEqual(result.finish[0],390)
        self.assertEqual(result.finish[1],360)

    def test_skip_a_slow_bus_and_choose_one_exit_per_line(self):
        a=self.line("a","east",300,[100]*5)
        worse=self.line("a","west",450,[100]*5)
        slow=self.line("b","west",900,[10]*5)
        result=choose([worse,slow,a],4000)
        self.assertEqual([line.stop for line in result.lines],["east"])

    def test_do_not_count_missing_or_impossible_days_as_fast(self):
        rare=self.line("a","east",100,[5,5,MISSING,MISSING,990])
        self.assertIsNone(choose([rare],1000))

    def test_pickup_order_does_not_depend_on_input_order(self):
        a=self.line("a","east",300,[10]*5)
        b=self.line("b","west",360,[10]*5)
        self.assertEqual(choose([b,a],1000).lines[0].route,"a")
