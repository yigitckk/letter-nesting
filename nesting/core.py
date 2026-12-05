"""Shared geometry, problem definition, metrics and validation."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import shapely
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.strtree import STRtree


@dataclass
class Part:
    id: str
    job: str
    layer: str
    poly: Polygon  # normalised: bbox min corner at (0, 0)

    @property
    def area(self) -> float:
        return self.poly.area

    def bbox(self, rot: int) -> tuple[float, float]:
        minx, miny, maxx, maxy = self.poly.bounds
        w, h = maxx - minx, maxy - miny
        return (h, w) if rot in (90, 270) else (w, h)

    def rotated(self, rot: int) -> Polygon:
        """Rotate by rot degrees (multiple of 90) and re-normalise to (0, 0)."""
        g = affinity.rotate(self.poly, rot, origin=(0, 0)) if rot else self.poly
        minx, miny, _, _ = g.bounds
        return affinity.translate(g, -minx, -miny)


@dataclass
class Sheet:
    name: str
    W: float  # long side, along x (mm)
    H: float  # short side, along y (mm)
    price: float  # currency units per sheet (see README for source)
    currency: str = "GBP"


@dataclass
class Problem:
    parts: list[Part]
    sheet: Sheet
    spacing: float = 5.0  # min gap between parts (kerf + safety), mm
    margin: float = 5.0  # min gap between part and sheet edge, mm


@dataclass
class Placement:
    part: Part
    sheet: int
    rot: int
    x: float  # position of the rotated part's bbox min corner, sheet coords
    y: float

    def geom(self) -> Polygon:
        return affinity.translate(self.part.rotated(self.rot), self.x, self.y)


@dataclass
class Result:
    algo: str
    placements: list[Placement]
    runtime_s: float
    notes: dict = field(default_factory=dict)


def load_parts(path: Path, jobs=None, layers=None) -> list[Part]:
    d = json.loads(Path(path).read_text())
    out = []
    for p in d["parts"]:
        if jobs and p["job"] not in jobs:
            continue
        if layers and p["layer"] not in layers:
            continue
        out.append(Part(p["id"], p["job"], p["layer"], Polygon(p["outer"], p["holes"])))
    return out


def metrics(prob: Problem, res: Result) -> dict:
    S = prob.sheet
    n_sheets = 1 + max(pl.sheet for pl in res.placements)
    part_area = sum(pl.part.area for pl in res.placements)
    # "consumed" view: on each sheet, cut straight across after the right-most
    # part (+ margin) and keep the rest as a reusable offcut.
    consumed_len = 0.0
    for s in range(n_sheets):
        xs = [pl.geom().bounds[2] for pl in res.placements if pl.sheet == s]
        consumed_len += min(S.W, max(xs) + prob.margin)
    sheet_area = S.W * S.H
    return {
        "sheets": n_sheets,
        "util_sheets_pct": 100 * part_area / (n_sheets * sheet_area),
        "consumed_m2": consumed_len * S.H / 1e6,
        "util_consumed_pct": 100 * part_area / (consumed_len * S.H),
        "cost_sheets": n_sheets * S.price,
        "cost_consumed": S.price * consumed_len / S.W,
        "runtime_s": res.runtime_s,
    }


def validate(prob: Problem, res: Result, tol: float = 0.05) -> dict:
    """Exact polygon check: every part placed once, inside the sheet margin,
    and at least `spacing` away from every other part on the same sheet."""
    ids = sorted(pl.part.id for pl in res.placements)
    assert ids == sorted(p.id for p in prob.parts), f"{res.algo}: parts missing/duplicated"
    S, m = prob.sheet, prob.margin
    inner = box(m - tol, m - tol, S.W - m + tol, S.H - m + tol)
    min_gap = float("inf")
    by_sheet: dict[int, list[Polygon]] = {}
    for pl in res.placements:
        g = pl.geom()
        assert inner.contains(g), f"{res.algo}: {pl.part.id} outside sheet {g.bounds}"
        by_sheet.setdefault(pl.sheet, []).append(g)
    for gs in by_sheet.values():
        tree = STRtree(gs)
        for i, g in enumerate(gs):
            for j in tree.query(g.buffer(prob.spacing)):
                if j <= i:
                    continue
                d = shapely.distance(g, gs[j])
                min_gap = min(min_gap, d)
    ok = min_gap >= prob.spacing - tol
    if not ok:
        raise AssertionError(f"{res.algo}: min gap {min_gap:.2f} < spacing {prob.spacing}")
    return {"min_gap_mm": round(min_gap, 2) if min_gap != float("inf") else None}
