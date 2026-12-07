import unittest
from types import SimpleNamespace
import numpy as np

from test_boarding_history import history
from transit.platform_comparison import Replay, pick, retain
from transit.boarding_history import BoardingForecast


class PlatformComparisonTest(unittest.TestCase):
    def test_report_keeps_unanswered_queries_out_of_paired_error(self):
        from tools.boarding_stop_panel import paired, requests
        self.assertEqual(len(requests()), 168)
        a = {1:dict(planned=True,error=-60), 2:dict(planned=True,error=None)}
        b = {1:dict(planned=True,error=120), 2:dict(planned=True,error=3600)}
        result = paired(a,b,"error")
        self.assertEqual(result["paired"], 1)
        self.assertEqual(result["a"]["closer"], 1)
        self.assertEqual(result["b"]["scored"], 2)
        self.assertEqual(result["b"]["mean_minutes"], 2)

    def test_sparse_first_bus_is_kept_beside_a_better_supported_journey(self):
        f = BoardingForecast.__new__(BoardingForecast)
        f.days = np.arange(17)
        f.q = SimpleNamespace(start=0, limit=3)
        f.protected = lambda *args: False
        rare = ({"seconds":78}, [(SimpleNamespace(departures=[360]),0,1)], None, {})
        frequent = ({"seconds":78}, [(SimpleNamespace(departures=[600]),0,1)], None, {})
        a, b = ((1057,78),rare), ((1536,78),frequent)
        f.comparisons = {id(frequent): dict(median_seconds=1480)}
        counts = {id(rare):0, id(frequent):17}
        def render(item):
            return {"legs":[dict(mode="bus", pickup_history=dict(days=counts[id(item)], eligible_days=17, window_seconds=1800))]}
        self.assertEqual(f.prefer_regular([a], [a,b], render), [b,a])
        counts[id(rare)] = 9
        self.assertEqual(f.prefer_regular([a], [a,b], render), [a])
        counts[id(rare)] = 0
        f.protected = lambda *args: True
        self.assertEqual(f.prefer_regular([a], [a,b], render), [a])
        f.protected = lambda *args: False
        f.comparisons[id(frequent)]["median_seconds"] = 4000
        self.assertEqual(f.prefer_regular([a], [a,b], render), [a])

    def test_extra_walk_is_worth_it_when_it_catches_a_frequent_bus(self):
        # Five seconds of walking separates these platforms. The last exit walk
        # reverses the winner when the second line ends farther away.
        costs = [(1800, 60), (1300, 65), (1800, 0)]
        self.assertEqual(pick(costs), 1)
        self.assertEqual(pick([(1800, 60), (1900, 665)]), 0)
        self.assertEqual(pick([(1800, 60), (1620, 300)]), 1)
        self.assertEqual(pick([(1800, 60), (1621, 300)]), 0)

    def test_promoting_a_stop_outside_the_five_keeps_the_fastest(self):
        rows = [((n, 0), object()) for n in range(7)]
        result = retain(rows[6], rows[0], rows[1:6], 5)
        self.assertEqual(result, [rows[6], rows[0], *rows[1:4]])
        self.assertEqual(retain(rows[6], rows[0], rows[1:6], 1), [rows[6]])

    def test_shifted_starts_preserve_the_same_day_and_transfer_buffer(self):
        model = history({(1,11):{d:[490] for d in range(4)},
                         (2,12):{d:[495,510] for d in range(4)},
                         (3,12):{d:[510] for d in range(4,8)}})
        q = SimpleNamespace(start=480*60, horizon=720*60, buffer=90)
        replay = Replay(model, np.arange(8), 8, q)
        # Arrive 08:13:30, walk one minute and allow 90s. The 08:15:30 is too early.
        first = ('11', [('1', [(0,86400)], 180, 0)])
        second = ('12', [('2', [(0,86400)], 120, 60)])
        score = replay.evaluate(0, [(0,first), (60,second)])
        self.assertEqual(score['days'], 4)
        self.assertEqual(score['median_seconds'], 33*60+30)
        # The other line runs on disjoint days. Also exclude observations after the cut.
        self.assertIsNone(replay.evaluate(0, [(0,first), (60,('12',[('3',[(0,86400)],120,60)]))]))
        self.assertIsNone(Replay(model, np.arange(4), 4, q).evaluate(0, [(0,('12',[('3',[(0,86400)],120,60)]))]))
        self.assertIsNone(replay.evaluate(0, [(0,('11',[('1',[(0,200)],180,0)]))]))
