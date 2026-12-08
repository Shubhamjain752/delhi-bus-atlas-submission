import hashlib
import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import pickup_comparison as study
from tools import overnight_pickups as overnight


class FixedPanelTest(unittest.TestCase):
    def test_single_line_sample_is_fixed_and_uses_the_recorded_stop(self):
        panel = study.ROOT / "docs" / "overnight-pickup-requests.csv"
        self.assertEqual(hashlib.sha256(panel.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                         "4c15a33e55ef45c823dfb35d23649be294f3266fb59115b4c6dbdd05af4ca72f")
        rows = overnight.load(panel)
        self.assertEqual(len(rows), 2520)
        self.assertEqual(len({(r["route"], r["stop"]) for r in rows}), 2217)

    def test_single_line_score_leaves_ambiguous_or_late_passages_blank(self):
        when = "2026-10-26T00:45:00+05:30"
        start = datetime.fromisoformat(when).timestamp()
        def hit(a, b):
            return SimpleNamespace(lower=start+a, upper=start+b)
        visits = {(1,1): [hit(-1, 1), hit(180, 200)], (1,2): [hit(60, 120)],
                  (1,3): [hit(28799, 28801)], (1,4): []}
        with TemporaryDirectory() as tmp:
            args = SimpleNamespace(predictions=Path(tmp)/"forecasts.csv", passages=Path(tmp),
                                   output=Path(tmp)/"results.csv")
            overnight.save(args.predictions, [dict(route=1, stop=i, depart=when) for i in range(1,5)])
            with patch("tools.score_heldout_journeys.read_visits", return_value=visits):
                overnight.score(args)
            self.assertEqual([x["observed_s"] for x in overnight.load(args.output)], ["","90.0","",""])

    def test_panel_counts_and_protection_against_substitution(self):
        rows = study.requests()
        self.assertEqual(len(study.requests(True)), 108)
        self.assertEqual(sum(x["depart"].startswith("2026-11-") for x in rows), 36)
        self.assertEqual(sum(x["depart"].startswith("2026-12-") for x in rows), 24)
        with TemporaryDirectory() as tmp:
            panel = Path(tmp) / "panel.csv"
            panel.write_bytes(study.PANEL.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            with patch.object(study, "PANEL", panel):
                self.assertEqual(study.requests(), rows)
                panel.write_bytes(panel.read_bytes().replace(b"00:45:", b"00:46:"))
                with self.assertRaisesRegex(ValueError, "fixed test panel"):
                    study.requests()

    def test_short_recordings_have_a_hard_cutoff_and_a_checksum(self):
        day = "2026-11-24"
        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            index = parent / (day + ".npz")
            index.write_bytes(b"test")
            index.with_suffix(".json").write_text(json.dumps(dict(
                day=day, from_receipt=1795520398, to_receipt=1795529099,
                index_sha256=hashlib.sha256(index.read_bytes()).hexdigest())))
            cases = [{"depart": day + "T17:30:00+05:30"}]
            self.assertEqual(study.evidence_file(parent, day, cases), (index, 1795529099))
            with self.assertRaisesRegex(ValueError, "outside"):
                study.evidence_file(parent, day, [{"depart": day + "T10:57:00+05:30"}])
            index.write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "checksum"):
                study.evidence_file(parent, day, cases)
