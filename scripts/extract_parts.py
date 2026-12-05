"""Extract letter outlines from real cut DXFs into an anonymised parts file.

Reads data/sources.local.json (gitignored: maps job ids J1..J7 to client
files) and writes data/parts.local.json (gitignored; run_benchmark.py --data data/parts.local.json).

Per DXF layer (FACE_CUT = letter faces, BACK_CUT = back plates), every closed
LWPOLYLINE is flattened (arcs/bulges to 0.25 mm chords).  Polylines nested an
odd number of times inside another become holes (letter counters, e.g. the
inside of an O); everything else is a separate part (an i-dot is its own part).

Part order inside a job is shuffled with a fixed seed so the stored order does
not spell the client's word.
"""
import json
import random
import sys
from pathlib import Path

import ezdxf
from ezdxf import path as ezpath
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[1]


def closed_polys(msp, layer):
    out = []
    for e in msp.query(f'LWPOLYLINE[layer=="{layer}"]'):
        pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(0.25)]
        if len(pts) < 3:
            continue
        p = Polygon(pts).buffer(0)
        if p.is_empty or p.area < 1.0:
            continue
        if p.geom_type == "MultiPolygon":
            p = max(p.geoms, key=lambda g: g.area)
        out.append(Polygon(p.exterior))
    return out


def group_parts(polys):
    polys = sorted(polys, key=lambda p: -p.area)
    depth = [0] * len(polys)
    parent = [None] * len(polys)
    for i, p in enumerate(polys):
        for j in range(i):
            if polys[j].contains(p):
                depth[i] += 1
                parent[i] = j  # last (smallest) container wins
    parts = {}
    for i, p in enumerate(polys):
        if depth[i] % 2 == 0:
            parts[i] = [p, []]
    for i, p in enumerate(polys):
        if depth[i] % 2 == 1:
            parts[parent[i]][1].append(p)
    return [orient(Polygon(o.exterior.coords, [h.exterior.coords for h in hs]))
            for o, hs in parts.values()]


def main():
    src = json.loads((ROOT / "data" / "sources.local.json").read_text())
    rng = random.Random(42)
    parts = []
    jobs = {}
    for entry in src["jobs"]:
        doc = ezdxf.readfile(entry["path"])
        assert doc.header.get("$INSUNITS", 4) == 4, "expected mm"
        msp = doc.modelspace()
        for layer, kind in entry["layers"].items():
            geoms = group_parts(closed_polys(msp, layer))
            rng.shuffle(geoms)
            for g in geoms:
                g = g.simplify(0.2, preserve_topology=True)
                minx, miny, _, _ = g.bounds
                r = lambda cs: [[round(x - minx, 1), round(y - miny, 1)] for x, y in cs][:-1]
                n = sum(1 for p in parts if p["job"] == entry["job"] and p["layer"] == kind)
                parts.append({
                    "id": f'{entry["job"]}-{kind[0].upper()}{n + 1:02d}',
                    "job": entry["job"], "layer": kind,
                    "outer": r(g.exterior.coords),
                    "holes": [r(h.coords) for h in g.interiors],
                })
        jobs.setdefault(entry["job"], {"public": entry["public"]})
    # generic description per job, computed from the geometry
    for j, meta in jobs.items():
        faces = [Polygon(p["outer"]) for p in parts if p["job"] == j and p["layer"] == "face"]
        hs = sorted(round(f.bounds[3] - f.bounds[1]) for f in faces)
        meta["n_face_parts"] = len(faces)
        meta["max_part_height_mm"] = hs[-1]
        meta["median_part_height_mm"] = hs[len(hs) // 2]
    out = {"units": "mm", "jobs": jobs, "parts": parts}
    (ROOT / "data" / "parts.local.json").write_text(json.dumps(out, separators=(",", ":")))
    for j, m in jobs.items():
        print(j, m, sum(1 for p in parts if p["job"] == j))
    print("parts:", len(parts), file=sys.stderr)


if __name__ == "__main__":
    main()
