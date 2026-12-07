import unittest

from tools.promon_verification_audit import replay, stamp


class InferredReplay(unittest.TestCase):
    def setUp(self):
        self.plan=dict(options=1, depart="2026-10-28T10:00:00+05:30",
                       arrival="2026-10-28T10:12:00+05:30",access_walk_seconds=0,
                       egress_walk_seconds=10,transfer_walks=[10,100],
                       legs=[dict(route_id=k,from_id="a",to_id="b",boarding_routes=[]) for k in "123"])
        t=stamp(self.plan["depart"])
        self.events={("1","a","b"):[(t,t+80,False)],
                     ("2","a","b"):[(t+180,t+240,True)],
                     ("3","a","b"):[(t+429,t+620,False),(t+430,t+710,False)]}

    def test_separate_transfer_walks_and_inference_label(self):
        self.assertEqual(replay(self.plan,self.events),("complete",0,"inferred_stop"))

    def test_missing_first_exit_cannot_be_replaced_by_later_service(self):
        t=stamp(self.plan["depart"])
        self.events[("2","a","b")]=[(t+180,None,False),(t+181,t+240,False)]
        self.assertEqual(replay(self.plan,self.events),("missing_exit",None,""))

    def test_reject_ambiguous_transfer_total(self):
        self.plan.pop("transfer_walks")
        self.plan["transfer_walk_seconds"]=110
        with self.assertRaises(ValueError):
            replay(self.plan,self.events)
