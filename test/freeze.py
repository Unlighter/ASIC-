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
from frozen import RELEASE_PROGRAMS, current_path, original_input, released_bytes


class FrozenInputs(unittest.TestCase):
    hashes = json.loads(Path("evidence/receipt.json").read_bytes())["source"]

    def test_all_inputs(self):
        for name, digest in self.hashes.items():
            with self.subTest(name=name):
                original = released_bytes(name)
                self.assertEqual(sha256(original).hexdigest(), digest)

    def test_renames_are_unambiguous(self):
        self.assertEqual(len({current_path(p) for p in self.hashes}), len(self.hashes))
        raw = Path("boot/slots.py").read_bytes()
        with self.assertRaises(ValueError):
            original_input("boot/slots.py", raw.replace(b"from lane", b"from unexpected"))

    def test_changes_survive_header_removal(self):
        for name, old, new in [
            ("src/config.json", b"15.384", b"20.000"),
            ("info.yaml", b"65000000", b"60000000"),
            ("docs/info.md", b"MSB first", b"LSB first"),
            ("src/top.v", b"bits == 32", b"bits == 31"),
            ("src/top.v", b" * Pins", b" */\nwire injected;\n/* Pins"),
            ("boot/slots.py", b"else 2", b"else 3"),
            ("test/Makefile", b"peers,bus,links", b"peers,bus"),
            (RELEASE_PROGRAMS+"asm.py", b"len(rows) <= 256", b"len(rows) <= 257"),
            (RELEASE_PROGRAMS+"examples/uart.w", b"delay 59", b"delay 60"),
        ]:
            with self.subTest(name=name, mutation=old):
                raw = Path(current_path(name)).read_bytes()
                self.assertIn(old, raw)
                try:
                    changed = original_input(name, raw.replace(old, new, 1))
                except ValueError:
                    # An unrecognized configuration or spelling is rejected.
                    continue
                self.assertNotEqual(sha256(changed).hexdigest(), self.hashes[name])


if __name__ == "__main__":
    unittest.main()
