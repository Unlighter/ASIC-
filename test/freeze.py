# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Negative tests for the release input comparison.

"""Make sure a comment prefix cannot hide a functional change."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, "tools")
from frozen import original_input


class FrozenInputs(unittest.TestCase):
    hashes = json.loads(Path("evidence/receipt.json").read_bytes())["source"]

    def test_all_inputs(self):
        for name, digest in self.hashes.items():
            with self.subTest(name=name):
                original = original_input(name, Path(name).read_bytes())
                self.assertEqual(sha256(original).hexdigest(), digest)

    def test_changes_survive_header_removal(self):
        for name, old, new in [
            ("info.yaml", b"50000000", b"65000000"),
            ("docs/info.md", b"MSB first", b"LSB first"),
            ("src/top.v", b"bits == 32", b"bits == 31"),
            ("src/top.v", b" * Pins", b" */\nwire injected;\n/* Pins"),
            ("weave/asm.py", b"len(rows) <= 256", b"len(rows) <= 257"),
            ("weave/examples/uart.w", b"delay 59", b"delay 60"),
        ]:
            with self.subTest(name=name, mutation=old):
                raw = Path(name).read_bytes()
                self.assertIn(old, raw)
                changed = original_input(name, raw.replace(old, new, 1))
                self.assertNotEqual(sha256(changed).hexdigest(), self.hashes[name])


if __name__ == "__main__":
    unittest.main()
