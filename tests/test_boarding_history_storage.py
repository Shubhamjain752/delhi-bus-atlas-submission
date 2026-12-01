from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from tools.fit_boarding_history import epoch, fit
from transit.boarding_history import BoardingHistory


class BoardingStorageTest(unittest.TestCase):
    def test_decodes_in_place_and_preserves_platform_resets_and_queries(self):
        raw = np.array([900, 901, 43001, 1, 225, 850, 2, 460], dtype="<u2")
        keys = np.array([1 << 32, 2 << 32, 3 << 32], dtype="i8")
        offsets = np.array([0, 3, 6, 8], dtype="i4")
        meta = dict(gtfs_sha256="feed", start="2026-10-01", split="2026-10-25", end="2026-11-01")
        old = BoardingHistory(dict(metadata=json.dumps({**meta, "version":1}), keys=keys,
                                  offsets=offsets, minutes=raw))
        deltas = np.diff(raw, prepend=np.array([0],dtype="<u2"))
        meta.update(version=2, minute_encoding="delta16", minutes_sha256=hashlib.sha256(raw).hexdigest())
        archive = dict(metadata=json.dumps(meta), keys=keys, offsets=offsets, minute_deltas=deltas)
        current = BoardingHistory(archive)
        self.assertIs(current.minutes, deltas)
        np.testing.assert_array_equal(old.minutes, current.minutes)
        ready = np.array([0],dtype="i4")
        self.assertEqual(current.passages(["2"],"0",np.array([0]),ready,24).tolist(), [90])
        np.testing.assert_array_equal(old.passages(["2"],"0",np.array([0]),ready,24),
                                      current.passages(["2"],"0",np.array([0]),ready,24))

    def test_rebuild_new_archive_and_fallback_on_wrong_checksum_or_invalid_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            start, split, end = (date(2026,10,i) for i in (1,2,3))
            gtfs=directory/"tiny.zip"
            gtfs.write_bytes(b"fixture")
            digest=hashlib.sha256(gtfs.read_bytes()).hexdigest()
            method="delhi-directed-traversals-v1"
            (directory/"protocol.json").write_text(json.dumps(dict(official_gtfs_sha256=digest, method=method)))
            for day in (start,split):
                times=np.array([epoch(day)+30,epoch(day)+7200],dtype="i4")
                np.savez(directory/(str(day)+".npz"),route=np.array([1,1],dtype="i4"),
                         from_stop=np.array([100,100]),to_stop=np.array([2000000,2000000]),
                         start=times,end=times+80,received=times+90)
                (directory/(str(day)+".json")).write_text(json.dumps(dict(day=str(day),method=method,labels=2)))
            file=directory/"boarding-history.npz"
            fit(directory,gtfs,file,start,split,end)
            cache=directory/("router-v2-sha256-"+digest+".sqlite")
            model=BoardingHistory.load(directory,cache)
            self.assertEqual(len(model.minutes),8)
            with np.load(file,allow_pickle=False) as bank:
                original={k:bank[k] for k in bank.files}
            self.assertIn("minute_deltas",original)
            for key in ("minute_deltas","offsets"):
                patched=original[key].copy()
                patched[-1]+=1
                np.savez(file,**{**original,key:patched})
                with self.assertLogs("transit.boarding_history",level="WARNING"):
                    self.assertIsNone(BoardingHistory.load(directory,cache))
