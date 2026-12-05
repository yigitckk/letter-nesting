"""True-shape bottom-left fill on a raster (the "smarter heuristic").

The sheet is a grid of `cell`-mm squares.  Each part, in each of the four
90-degree orientations, is rasterised *conservatively*: a cell is marked if
it might touch the part grown by spacing/2.  Two parts whose masks share no
cell are therefore guaranteed to be >= spacing apart (checked exactly
afterwards by core.validate).  Letter counters (the hole in an O) stay empty,
so small parts may drop into them.

Placement rule (first-fit decreasing, left-most then bottom-most):
parts are taken largest bounding-box area first; for each part, every open
sheet is tried in order and the left-most feasible position over all
orientations wins (ties -> lower y).  If no open sheet has room a new sheet is
opened.  "Left-most" (rather than lowest) keeps the used material in one end
of the sheet so the rest can be cut off as an offcut.

Feasible positions for a whole sheet are found at once with an FFT
cross-correlation of the occupancy grid and the part mask.
"""
from __future__ import annotations

import math
import time

import numpy as np
import shapely
from scipy.signal import fftconvolve

from .core import Placement, Problem, Result

ROTS = (0, 90, 180, 270)


def _mask(poly, grow: float, cell: float):
    """Boolean mask (rows=y, cols=x) of cells possibly touching poly.buffer(grow).
    Mask origin = (-grow, -grow) relative to the part's bbox min corner."""
    g = poly.buffer(grow + cell * math.sqrt(0.5), join_style="round")
    minx, miny, maxx, maxy = poly.bounds
    nx = int(math.ceil((maxx - minx + 2 * grow) / cell))
    ny = int(math.ceil((maxy - miny + 2 * grow) / cell))
    xs = minx - grow + (np.arange(nx) + 0.5) * cell
    ys = miny - grow + (np.arange(ny) + 0.5) * cell
    XX, YY = np.meshgrid(xs, ys)
    return shapely.contains_xy(g, XX, YY)


def raster_bl(prob: Problem, cell: float = 2.5, rots=ROTS) -> Result:
    t0 = time.perf_counter()
    S, m, s = prob.sheet, prob.margin, prob.spacing
    grow = s / 2
    # grid spans the usable area grown by spacing/2 on every side
    ox, oy = m - grow, m - grow
    GW = int(math.floor((S.W - 2 * m + 2 * grow) / cell))
    GH = int(math.floor((S.H - 2 * m + 2 * grow) / cell))
    order = sorted(prob.parts, key=lambda p: -(p.bbox(0)[0] * p.bbox(0)[1]))
    masks = {}
    for p in order:
        for r in rots:
            masks[(p.id, r)] = _mask(p.rotated(r), grow, cell)
    sheets: list[np.ndarray] = []
    out = []
    for p in order:
        placed = False
        for si in range(len(sheets) + 1):
            if si == len(sheets):
                sheets.append(np.zeros((GH, GW), dtype=bool))
            occ = sheets[si].astype(np.float32)
            best = None
            for r in rots:
                mk = masks[(p.id, r)]
                mh, mw = mk.shape
                if mh > GH or mw > GW:
                    continue
                # overlap count for every top-left offset (valid region only)
                corr = fftconvolve(occ, mk[::-1, ::-1].astype(np.float32), mode="valid")
                free = corr < 0.5
                if not free.any():
                    continue
                cols = np.flatnonzero(free.any(axis=0))
                cx = cols[0]
                cy = np.flatnonzero(free[:, cx])[0]
                if best is None or (cx, cy) < (best[0], best[1]):
                    best = (cx, cy, r)
            if best is not None:
                cx, cy, r = best
                mk = masks[(p.id, r)]
                sheets[si][cy:cy + mk.shape[0], cx:cx + mk.shape[1]] |= mk
                # mask origin is (-grow, -grow) from the part bbox corner
                out.append(Placement(p, si, r, ox + cx * cell + grow, oy + cy * cell + grow))
                placed = True
                break
        if not placed:
            raise ValueError(f"part {p.id} does not fit an empty sheet")
    return Result("raster_bl", out, time.perf_counter() - t0, {"cell_mm": cell})
