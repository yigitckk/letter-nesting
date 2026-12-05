"""True-shape nesting with sparrow (via the `spyrrow` Python bindings).

sparrow solves *strip* packing: fixed strip height, minimise length.  To get
sheets out of it: nest everything in a strip as high as the usable sheet,
keep every part that ends inside the first sheet length as sheet 1, and
re-nest the rest; repeat.  sparrow does not support holes, so nothing is
placed inside a letter's counter.
"""
from __future__ import annotations

import time

from shapely import affinity

from .core import Placement, Problem, Result


def sparrow(prob: Problem, time_per_round: int = 20, seed: int = 0) -> Result:
    import spyrrow

    t0 = time.perf_counter()
    S, m, s = prob.sheet, prob.margin, prob.spacing
    UW, UH = S.W - 2 * m, S.H - 2 * m
    remaining = list(prob.parts)
    out, sheet, rounds = [], 0, 0
    while remaining:
        rounds += 1
        items = [spyrrow.Item(p.id, list(p.poly.exterior.coords), demand=1,
                              allowed_orientations=[0, 90, 180, 270]) for p in remaining]
        inst = spyrrow.StripPackingInstance("sheet", strip_height=UH, items=items)
        cfg = spyrrow.StripPackingConfig(total_computation_time=time_per_round,
                                         min_items_separation=s, seed=seed,
                                         num_workers=4, early_termination=True)
        sol = inst.solve(cfg)
        byid = {p.id: p for p in remaining}
        keep, rest = [], []
        for it in sol.placed_items:
            p = byid[it.id]
            g = affinity.rotate(p.poly, it.rotation, origin=(0, 0))
            g = affinity.translate(g, *it.translation)
            minx, miny, maxx, maxy = g.bounds
            (keep if maxx <= UW + 1e-6 else rest).append((p, it.rotation, minx, miny))
        if not keep:
            raise RuntimeError("sparrow placed nothing inside one sheet length")
        for p, rot, minx, miny in keep:
            r = int(round(rot)) % 360
            out.append(Placement(p, sheet, r, m + minx, m + miny))
        remaining = [p for p, *_ in rest]
        sheet += 1
    return Result("sparrow_trueshape", out, time.perf_counter() - t0, {"rounds": rounds})
