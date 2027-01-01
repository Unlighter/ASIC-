# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Lossless geometry checks for the HTML and GLB viewers.

"""Reconstruct every drawing rectangle from the browser map and the GLB."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import struct
import zlib

import numpy as np


def check(work, name):
    digest = sha256((work/"chip.gds").read_bytes()).hexdigest()
    arrays = np.load(work/"layers.npz")
    page = (work/(name+"-Layout.html")).read_text()
    payload, _ = json.JSONDecoder().raw_decode(page.split("const archive=",1)[1])
    assert payload["sha"] == digest
    encoded = np.frombuffer(zlib.decompress(b64decode(payload["boxes"])), dtype="<i4")
    model = (work/(name+".glb")).read_bytes()
    magic, version, size, n, kind = struct.unpack_from("<4sIIII", model)
    assert (magic, version, size, kind) == (b"glTF", 2, len(model), 0x4e4f534a)
    doc = json.loads(model[20:20+n])
    assert doc["asset"]["extras"]["sha256"] == digest
    assert struct.unpack_from("<I4s", model, 20+n) == (size-28-n, b"BIN\0")

    def vectors(index):
        entry = doc["accessors"][index]
        view = doc["bufferViews"][entry["bufferView"]]
        assert entry["componentType"] == 5126 and entry["type"] == "VEC3"
        return np.frombuffer(model, dtype="<f4", count=3*entry["count"],
                             offset=28+n+view["byteOffset"]).reshape(-1,3)

    assert len(doc["nodes"]) == len(arrays.files) == len(payload["count"]) == 7
    pos = 0
    for i, node in enumerate(doc["nodes"]):
        count = payload["count"][i]
        ref = arrays[f"arr_{i}"]
        boxes = encoded[pos:pos+4*count].copy().reshape(-1,4)
        pos += 4*count
        boxes[:,:2] = np.cumsum(boxes[:,:2], axis=0)
        boxes[:,2:] += boxes[:,:2]
        assert np.array_equal(boxes,ref), node["name"]
        attrs = node["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]
        offsets = vectors(attrs["TRANSLATION"])
        scales = vectors(attrs["SCALE"])
        assert len(offsets) == len(scales) == count
        # Invert the X/-Z placement in chunks to keep peak memory bounded.
        for a in range(0,count,50000):
            b = a+50000
            center = offsets[a:b, ::2].astype(float)*[1e6,-1e6] + [862080,355320]
            half = scales[a:b, ::2].astype(float)*500000
            decoded = np.rint(np.hstack([center-half,center+half]))
            assert np.array_equal(decoded,ref[a:b]), node["name"]
    assert pos == len(encoded)
    print(name, f"{pos//4:,} rectangles reproduced to nearest nm in both formats")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    build = cli.add_mutually_exclusive_group()
    build.add_argument("--portrait", action="store_true")
    build.add_argument("--65mhz", dest="faster", action="store_true")
    build.add_argument("--clean65", action="store_true")
    build.add_argument("--plain65", action="store_true")
    args = cli.parse_args()
    if args.plain65:
        check(Path("build/layout/signum65"), "Signum65")
    elif args.clean65:
        check(Path("build/layout/clean65"), "Portrait65-Clean")
    elif args.faster:
        check(Path("build/layout/portrait65"), "Portrait65")
    elif args.portrait:
        check(Path("build/layout/portrait"), "Portrait")
    else:
        check(Path("build/layout/signum"), "Signum")
