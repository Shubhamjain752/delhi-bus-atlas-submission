import unittest
from transit.connections import order_for_pickup


def trip(route, duration, usual, walk=0, barrier=False):
    bus = dict(mode="bus", route=route, departure="2026-10-28T14:59:00+05:30",
               source="timetable", **{"from":dict(name="School")})
    if usual:
        bus["first_bus_forecast"] = dict(at="2026-10-28T"+usual+":00+05:30",
                                         sighted_days=10, days=12)
    return dict(duration_seconds=duration,walk_seconds=walk,transfers=0,
                legs=[dict(mode="walk",possible_barrier=barrier),bus])


class PickupOrder(unittest.TestCase):
    def test_pickup_after_advertised_finish_cannot_beat_a_supported_direct_bus(self):
        a,b=trip("slow",2100,"19:03"),trip("regular",2400,"15:01")
        result=order_for_pickup([a,b])
        self.assertEqual([p["legs"][1]["route"] for p in result],["regular","slow"])
        self.assertIn("19:03",result[0]["selection_note"])
        self.assertEqual(result[0]["duration_seconds"],2400)

    def test_accounts_for_the_delay_on_both_options_and_preserves_live_evidence(self):
        a,b=trip("a",2400,"15:35"),trip("b",2600,"16:10")
        self.assertIs(order_for_pickup([a,b])[0],a)
        a["legs"][1]["source"]="live"
        b=trip("b",2600,"15:00")
        self.assertIs(order_for_pickup([a,b])[0],a)

    def test_missing_history_or_barrier_does_not_make_a_challenger_reliable(self):
        a=trip("a",2400,"15:35")
        for b in [trip("b",2600,None),trip("b",2600,"15:00",barrier=True)]:
            self.assertIs(order_for_pickup([a,b])[0],a)

    def test_prices_the_backup_without_erasing_the_earlier_connection(self):
        a,b=trip("a",2400,"15:02"),trip("b",2600,"14:59")
        a.update(connection_update=dict(status="backup"),backup_journey=trip("late",4000,None))
        result=order_for_pickup([a,b])
        self.assertEqual(result[0]["legs"][1]["route"],"b")
        self.assertIs(result[1]["backup_journey"],a["backup_journey"])

    def test_no_long_walk_for_a_small_saving(self):
        a,b=trip("a",2400,"15:04"),trip("b",2500,"14:59",walk=940)
        self.assertIs(order_for_pickup([a,b])[0],a)
