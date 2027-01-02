"""Reject a substituted repeater, crossed connection and false all-clear."""
import csv
import gzip
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from accept65 import violations
from clean65 import verify_buffers
from plain65 import ARCHIVE, ROOT, TOP, archived_body, check_gate_inputs


class FinalRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(ARCHIVE) as z:
            cls.netlist = z.read("tt_submission/"+TOP+".v").decode()
            cls.targets = json.loads(z.read("src/config.json"))["INSERT_ECO_BUFFERS"]
            cls.stats = dict(csv.reader(z.read("tt_submission/stats/metrics.csv").decode().splitlines()))
        cls.before = gzip.decompress((ROOT/"before.v.gz").read_bytes())

    def test_banner_cleanup(self):
        with ZipFile(ARCHIVE) as z:
            archived = z.read("src/top.v")
            body = archived_body("src/top.v", archived)
            self.assertEqual(body, Path("src/top.v").read_bytes())
            changed = archived.replace(b" */\n\n", b" */\n\nwire injected;\n", 1)
            self.assertNotEqual(archived_body("src/top.v", changed), body)
            inputs = json.loads((ROOT / "origin.json").read_text())["test_inputs"]
            read = Path.read_bytes
            for path in inputs:
                def modified(p):
                    return (b"extra\n" if str(p) == path else b"") + read(p)
                with self.subTest(path=path), patch.object(Path, "read_bytes", modified):
                    with self.assertRaises(ValueError):
                        check_gate_inputs(z, inputs)

    def test_connections(self):
        verify_buffers(self.netlist, self.before, self.targets, [8, 4, 4, 4])
        for old, new in [
            ("sg13cmos5l_buf_8 eco_buffer_0", "sg13cmos5l_inv_8 eco_buffer_0"),
            (".A(eco_buffer_0_net)", ".A(eco_buffer_1_net)"),
            (".A(eco_buffer_2_net)", ".A(eco_buffer_3_net)"),
        ]:
            with self.subTest(old=old):
                self.assertEqual(self.netlist.count(old), 1)
                with self.assertRaises(ValueError):
                    verify_buffers(self.netlist.replace(old, new), self.before, self.targets, [8, 4, 4, 4])

    def test_timing_and_load(self):
        corner = "fast_1p32V_m40C"
        for key, value in (("timing__hold__ws", "-0.001"),
                           ("design__max_slew_violation__count", "1")):
            name = key+"__corner:nom_"+corner
            self.assertIn(name, self.stats)
            _, failures = violations({**self.stats, name: value})
            self.assertIn(corner, failures)


if __name__ == "__main__":
    unittest.main()
