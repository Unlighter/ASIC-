# Copyright (c) 2026 Aditya Bhoj
# SPDX-License-Identifier: Apache-2.0
#
# Signum - Drawing extraction for selected regions of the die.

"""Extract rectilinear Metal1–4 and Via1–3 drawing geometry from Signum GDS."""
from collections import defaultdict

layers = [8,19,10,29,30,49,50]


def rectangles(polygon):
    # Partition an orthogonal polygon into horizontal strips. Pair the
    # vertical edges crossing the middle of each strip using even-odd fill.
    points = [(round(x*1000),round(y*1000)) for x,y in polygon.points]
    ys = sorted({y for x,y in points})
    edges = defaultdict(list)
    for (x,y),(u,v) in zip(points,points[1:]+points[:1]):
        if y == v:
            continue
        if x != u:
            raise ValueError("non-orthogonal boundary")
        for level in ys:
            if min(y,v) <= level < max(y,v):
                edges[level].append(x)
    for y,v in zip(ys,ys[1:]):
        xs = sorted(edges[y])
        assert len(xs)%2==0
        for x,u in zip(xs[::2],xs[1::2]):
            if u>x:
                yield x,y,u,v
