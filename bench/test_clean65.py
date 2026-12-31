# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Negative tests for physical signoff.

"""Negative controls for the routed netlist and electrical acceptance checks."""
import json
import unittest
from zipfile import ZipFile

import accept65
from clean65 import ARCHIVE, check_buffers, project


class PhysicalChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(ARCHIVE) as z:
            cls.netlist = z.read("tt_submission/"+project+".v").decode()
            cls.targets = json.loads(z.read("src/config.json"))["INSERT_ECO_BUFFERS"]
            cls.stats = accept65.signoff(z)

    def test_eco_mutations(self):
        check_buffers(self.netlist, self.targets)
        edits = [
            ("sg13cmos5l_buf_4 eco_buffer_0", "sg13cmos5l_inv_4 eco_buffer_0"),
            (".X(_08880_)", ".X(_05267_)"),
            (".A(eco_buffer_3_net)", ".A(eco_buffer_2_net)"),
            ("sg13cmos5l_nor4_1 _17297_", "sg13cmos5l_nand4_1 _17297_"),
        ]
        for old, new in edits:
            with self.subTest(edit=new):
                self.assertEqual(self.netlist.count(old), 1)
                with self.assertRaises(ValueError):
                    check_buffers(self.netlist.replace(old, new), self.targets)

    def test_each_corner_is_mandatory(self):
        self.assertEqual(accept65.violations(self.stats)[1], [])
        fields = {f"design__max_{v}_violation__count": "1" for v in accept65.LIMITS}
        fields.update({"timing__hold__ws": "0", "timing__setup__ws": "-0.001"})
        for corner in accept65.corners:
            for field, bad in fields.items():
                key = field+"__corner:nom_"+corner
                with self.subTest(key=key):
                    self.assertEqual(accept65.violations({**self.stats, key: bad})[1], [corner])


if __name__ == "__main__":
    unittest.main()
