# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Public draw for the post-release protocol trial.

"""Deterministically choose four wire formats and their data from one public round."""
from hashlib import sha256
import json
from pathlib import Path

ROUND = 6771776
POOL = ("ps2", "dali", "ir_nec", "ir_rc5", "rgb_led_ws281x",
        "dmx512", "qi", "cec", "mdio", "i2s")


def draw(beacon):
    if beacon["round"] != ROUND:
        raise ValueError("wrong round")
    seed = bytes.fromhex(beacon["randomness"])
    if len(seed) != 32 or sha256(bytes.fromhex(beacon["signature"])).digest() != seed:
        raise ValueError("inconsistent beacon bytes")
    ranks = {p: sha256(seed + p.encode("ascii")).digest() for p in POOL}
    return {p: ranks[p][8:11].hex() for p in sorted(POOL, key=ranks.get)[:4]}


if __name__ == "__main__":
    print(json.dumps(draw(json.loads(Path("evidence/round.json").read_bytes())), indent=2))
