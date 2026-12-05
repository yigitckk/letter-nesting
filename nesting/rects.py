"""Bounding-box packers: naive shelf, MaxRects (rectpack), CP-SAT (OR-Tools).

All three treat each part as its axis-aligned bounding rectangle.  Spacing is
handled by inflating every rectangle and the usable sheet by `spacing`, so two
rectangles that touch after inflation are exactly `spacing` apart.
"""
from __future__ import annotations

import math
import time

from .core import Placement, Problem, Result


def _usable(prob: Problem):
    S, m, s = prob.sheet, prob.margin, prob.spacing
    return S.W - 2 * m + s, S.H - 2 * m + s


def _check_fits(prob: Problem):
    UW, UH = _usable(prob)
    for p in prob.parts:
        w, h = p.bbox(0)
        w, h = w + prob.spacing, h + prob.spacing
        if not ((w <= UW and h <= UH) or (h <= UW and w <= UH)):
            raise ValueError(f"part {p.id} ({w:.0f}x{h:.0f}) does not fit the sheet")


def _shelf_pass(prob: Problem, across_short: bool):
    UW, UH = _usable(prob)
    s, m = prob.spacing, prob.margin
    # Work in "row coordinates": u runs along a row, v stacks rows.
    U, V = (UH, UW) if across_short else (UW, UH)
    items = []
    for p in prob.parts:
        # upright letter; when rows run across the short side the letter lies
        # on its side (rot 90) so the row is still a line of letters
        pref = 90 if across_short else 0
        alt = 90 - pref
        for rot in (pref, alt):
            w, h = p.bbox(rot)
            du, dv = (h, w) if across_short else (w, h)
            if du + s <= U and dv + s <= V:
                break
        items.append((p, rot, du + s, dv + s))
    items.sort(key=lambda t: (-t[3], -t[2]))
    out, sheet, u, v, row = [], 0, 0.0, 0.0, 0.0
    for p, rot, du, dv in items:
        if u + du > U:  # new row
            u, v, row = 0.0, v + row, 0.0
        if v + dv > V:  # new sheet
            sheet, u, v, row = sheet + 1, 0.0, 0.0, 0.0
        x, y = (v, u) if across_short else (u, v)
        out.append(Placement(p, sheet, rot, m + x, m + y))
        u += du
        row = max(row, dv)
    return out


def shelf(prob: Problem) -> Result:
    """What you do by hand: sort parts by height and lay them out in rows,
    a new row when the current one is full, a new sheet when the sheet is
    full.  Two passes (rows along the long side, rows across the short side)
    and the better one is kept, so the baseline is not a straw man."""
    from .core import metrics

    t0 = time.perf_counter()
    _check_fits(prob)
    best = None
    for across in (False, True):
        out = _shelf_pass(prob, across)
        mt = metrics(prob, Result("shelf", out, 0))
        key = (mt["sheets"], mt["consumed_m2"])
        if best is None or key < best[0]:
            best = (key, out, across)
    return Result("shelf", best[1], time.perf_counter() - t0,
                  {"rows": "across short side" if best[2] else "along long side"})


def maxrects(prob: Problem) -> Result:
    """MaxRects best-short-side-fit with 90-degree rotation (rectpack),
    parts offered largest-area first, bins filled best-fit-first."""
    import rectpack

    t0 = time.perf_counter()
    _check_fits(prob)
    UW, UH = _usable(prob)
    m, s = prob.margin, prob.spacing
    packer = rectpack.newPacker(mode=rectpack.PackingMode.Offline,
                                bin_algo=rectpack.PackingBin.BFF,
                                pack_algo=rectpack.MaxRectsBssf,
                                sort_algo=rectpack.SORT_AREA, rotation=True)
    for i, p in enumerate(prob.parts):
        w, h = p.bbox(0)
        packer.add_rect(math.ceil(w + s), math.ceil(h + s), rid=i)
    packer.add_bin(int(UW), int(UH), count=len(prob.parts))
    packer.pack()
    out = []
    for b, x, y, w, h, rid in packer.rect_list():
        p = prob.parts[rid]
        w0, _ = p.bbox(0)
        rot = 0 if abs(math.ceil(w0 + s) - w) < 1e-9 else 90
        out.append(Placement(p, b, rot, m + x, m + y))
    # rectpack numbers bins in creation order; compact the indices
    used = sorted({pl.sheet for pl in out})
    remap = {b: i for i, b in enumerate(used)}
    for pl in out:
        pl.sheet = remap[pl.sheet]
    return Result("maxrects", out, time.perf_counter() - t0)


def cpsat(prob: Problem, time_limit: float = 30.0, hint: Result | None = None,
          workers: int = 8, seed: int = 0) -> Result:
    """2D bin packing of the bounding rectangles with CP-SAT.

    Sheets are laid side by side on one long x axis (sheet b occupies
    [b*(UW+GAP), b*(UW+GAP)+UW)), so a single NoOverlap2D covers all sheets.
    Each item has rotation r in {0, 90}.  Objective, lexicographic via
    weights: (1) number of sheets, (2) total consumed length (right-most edge on
    each sheet), so ties on sheet count are broken toward a reusable offcut.
    Optionally warm-started (AddHint) from a heuristic solution.
    """
    from ortools.sat.python import cp_model

    t0 = time.perf_counter()
    _check_fits(prob)
    UWf, UHf = _usable(prob)
    UW, UH = int(math.floor(UWf)), int(math.floor(UHf))
    m, s = prob.margin, prob.spacing
    n = len(prob.parts)
    B = 1 + max(pl.sheet for pl in hint.placements) if hint else n
    GAP = 1
    STRIDE = UW + GAP
    md = cp_model.CpModel()
    dims = []
    for p in prob.parts:
        w, h = p.bbox(0)
        dims.append((math.ceil(w + s), math.ceil(h + s)))

    bin_of, rot, X, Y, Wv, Hv = [], [], [], [], [], []
    xint, yint = [], []
    used = [md.NewBoolVar(f"u{b}") for b in range(B)]
    in_bin = [[None] * B for _ in range(n)]
    L = [md.NewIntVar(0, UW, f"L{b}") for b in range(B)]
    for i, (w, h) in enumerate(dims):
        can0 = w <= UW and h <= UH
        can90 = h <= UW and w <= UH
        r = md.NewBoolVar(f"r{i}")
        if not can0:
            md.Add(r == 1)
        if not can90 or w == h:
            md.Add(r == 0)
        wi = md.NewIntVar(min(w, h), max(w, h), f"w{i}")
        hi = md.NewIntVar(min(w, h), max(w, h), f"h{i}")
        md.Add(wi == w + r * (h - w))
        md.Add(hi == h + r * (w - h))
        b = md.NewIntVar(0, B - 1, f"b{i}")
        lx = md.NewIntVar(0, UW, f"lx{i}")  # local x on its sheet
        y = md.NewIntVar(0, UH, f"y{i}")
        md.Add(lx + wi <= UW)
        md.Add(y + hi <= UH)
        gx = md.NewIntVar(0, B * STRIDE, f"gx{i}")
        md.Add(gx == b * STRIDE + lx)
        gxe = md.NewIntVar(0, B * STRIDE, f"gxe{i}")
        ye = md.NewIntVar(0, UH, f"ye{i}")
        xiv = md.NewIntervalVar(gx, wi, gxe, f"xi{i}")
        yiv = md.NewIntervalVar(y, hi, ye, f"yi{i}")
        xint.append(xiv)
        yint.append(yiv)
        for k in range(B):
            v = md.NewBoolVar(f"in{i}_{k}")
            in_bin[i][k] = v
            md.Add(b == k).OnlyEnforceIf(v)
            md.Add(b != k).OnlyEnforceIf(v.Not())
            md.AddImplication(v, used[k])
            md.Add(L[k] >= lx + wi).OnlyEnforceIf(v)
        md.AddExactlyOne(in_bin[i])
        bin_of.append(b); rot.append(r); X.append(lx); Y.append(y); Wv.append(wi); Hv.append(hi)
    md.AddNoOverlap2D(xint, yint)
    for k in range(B):
        md.Add(L[k] == 0).OnlyEnforceIf(used[k].Not())
        md.AddBoolOr([in_bin[i][k] for i in range(n)]).OnlyEnforceIf(used[k])
        if k:
            md.AddImplication(used[k], used[k - 1])  # symmetry: fill sheets in order
    # area lower bound on sheet count helps the solver prove optimality
    total = sum(w * h for w, h in dims)
    lb = math.ceil(total / (UW * UH))
    md.Add(sum(used) >= lb)
    BIG = B * UW + 1
    md.Minimize(BIG * sum(used) + sum(L))

    if hint:
        idx = {p.id: i for i, p in enumerate(prob.parts)}
        for pl in hint.placements:
            i = idx[pl.part.id]
            md.AddHint(bin_of[i], pl.sheet)
            md.AddHint(rot[i], 1 if pl.rot in (90, 270) else 0)
            md.AddHint(X[i], int(round(pl.x - m)))
            md.AddHint(Y[i], int(round(pl.y - m)))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = seed
    st = solver.Solve(md)
    status = solver.StatusName(st)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"CP-SAT: {status}")
    out = []
    for i, p in enumerate(prob.parts):
        out.append(Placement(p, solver.Value(bin_of[i]), 90 if solver.Value(rot[i]) else 0,
                             m + solver.Value(X[i]), m + solver.Value(Y[i])))
    used_bins = sorted({pl.sheet for pl in out})
    remap = {b: k for k, b in enumerate(used_bins)}
    for pl in out:
        pl.sheet = remap[pl.sheet]
    return Result("cpsat_bbox", out, time.perf_counter() - t0,
                  {"status": status, "sheet_lb": lb,
                   "best_bound": solver.BestObjectiveBound(), "obj": solver.ObjectiveValue(),
                   "sheets_proven_optimal": status == "OPTIMAL" or
                   int(solver.BestObjectiveBound() // BIG) >= int(solver.ObjectiveValue() // BIG)})
