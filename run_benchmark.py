"""Benchmark: nest real channel-letter parts onto stock sheets with five methods.

    python run_benchmark.py            # full run (~15-20 min, CP-SAT 60 s/instance)
    python run_benchmark.py --quick    # smoke run (CP-SAT 10 s, sparrow 5 s/round)

Writes results/benchmark.csv, results/benchmark.md, results/summary.json,
results/*.png and results/demo_data.json (parts + precomputed layouts used by
the in-browser demo).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import time
from pathlib import Path

from nesting.core import Problem, Sheet, load_parts, metrics, validate
from nesting.raster import raster_bl
from nesting.rects import cpsat, maxrects, shelf
from nesting.trueshape import sparrow

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "parts.json"
OUT = ROOT / "results" / "synthetic"

# Prices ex VAT, read 2026-12-04 (see README for URLs)
ACRYLIC = Sheet("acrylic 3mm 2440x1220", 2440, 1220, 72.76)
ACRYLIC_BIG = Sheet("acrylic 3mm 3050x1500", 3050, 1500, 72.76 * (3050 * 1500) / (2440 * 1220))
ACM = Sheet("ACM 3mm 3050x1500", 3050, 1500, 140.72)

PUBLIC = ["J1", "J2", "J3", "J4", "J5", "J6"]
INSTANCES = [
    *[(f"{j}-faces", [j], ["face"], ACRYLIC) for j in ["J1", "J2", "J3", "J4", "J5", "J6"]],
    # J7 has a 2.6 m one-piece wordmark: only fits the 3050 sheet
    ("J7-faces", ["J7"], ["face"], ACRYLIC_BIG),
    ("batch-faces", PUBLIC, ["face"], ACRYLIC),
    ("batch-faces-3050", PUBLIC, ["face"], ACRYLIC_BIG),
    ("batch-backs-ACM", ["J1", "J2", "J3", "J4", "J5"], ["back"], ACM),
    ("batch-faces-all7", PUBLIC + ["J7"], ["face"], ACRYLIC_BIG),
]
ALGOS = ["shelf", "maxrects", "raster_bl", "cpsat_bbox", "sparrow_trueshape"]


def run(args):
    OUT.mkdir(parents=True, exist_ok=True)
    rows, layouts = [], {}
    meta = json.loads(DATA.read_text())["jobs"]
    for name, jobs, layers, sheet in INSTANCES:
        if args.only and name not in args.only:
            continue
        parts = load_parts(DATA, jobs, layers)
        prob = Problem(parts, sheet, spacing=args.spacing, margin=args.margin)
        res = {}
        res["shelf"] = shelf(prob)
        res["maxrects"] = maxrects(prob)
        res["raster_bl"] = raster_bl(prob, cell=args.cell)
        # warm-start CP-SAT from the better of the two rectangle heuristics
        hint = min((res["shelf"], res["maxrects"]),
                   key=lambda r: (metrics(prob, r)["sheets"], metrics(prob, r)["consumed_m2"]))
        res["cpsat_bbox"] = cpsat(prob, time_limit=args.cpsat_time, hint=hint, seed=args.seed)
        if not args.no_sparrow:
            res["sparrow_trueshape"] = sparrow(prob, time_per_round=args.sparrow_time, seed=args.seed)
        for algo, r in res.items():
            v = validate(prob, r)
            mt = metrics(prob, r)
            row = {"instance": name, "material": sheet.name, "parts": len(parts), "algo": algo,
                   **{k: round(x, 3) for k, x in mt.items()},
                   "min_gap_mm": v["min_gap_mm"],
                   "notes": json.dumps({k: (round(x, 1) if isinstance(x, float) else x)
                                        for k, x in r.notes.items()})}
            rows.append(row)
            print(f"{name:18s} {algo:18s} sheets={mt['sheets']} util_sheets={mt['util_sheets_pct']:.1f}% "
                  f"util_consumed={mt['util_consumed_pct']:.1f}% consumed={mt['consumed_m2']:.2f}m2 "
                  f"t={mt['runtime_s']:.1f}s {r.notes}", flush=True)
            if not set(jobs) - set(PUBLIC):
                layouts.setdefault(name, {"sheet": [sheet.W, sheet.H], "algos": {}})
                layouts[name]["algos"][algo] = [
                    [pl.part.id, pl.sheet, pl.rot, round(pl.x, 2), round(pl.y, 2)]
                    for pl in r.placements]
    with open(OUT / "benchmark.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {"generated": time.strftime("%Y-%m-%d %H:%M"), "machine": platform.processor() or platform.machine(),
               "settings": vars(args), "jobs": meta, "rows": rows}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    (OUT / "layouts.json").write_text(json.dumps(layouts, separators=(",", ":")))
    write_markdown(rows)
    return rows, layouts


def write_markdown(rows):
    lines = ["| instance | parts | method | sheets | util (sheets) % | consumed m² | util (consumed) % | cost sheets £ | cost consumed £ | runtime s |",
             "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['instance']} | {r['parts']} | {r['algo']} | {r['sheets']} | {r['util_sheets_pct']:.1f} | "
                     f"{r['consumed_m2']:.2f} | {r['util_consumed_pct']:.1f} | {r['cost_sheets']:.0f} | "
                     f"{r['cost_consumed']:.0f} | {r['runtime_s']:.1f} |")
    (OUT / "benchmark.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--cpsat-time", type=float, default=60)
    ap.add_argument("--sparrow-time", type=int, default=20)
    ap.add_argument("--spacing", type=float, default=5.0)
    ap.add_argument("--margin", type=float, default=5.0)
    ap.add_argument("--cell", type=float, default=2.5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-sparrow", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--data", type=Path, default=DATA, help="parts file (default data/parts.json)")
    ap.add_argument("--out", type=Path, default=OUT, help="output dir (default results/synthetic)")
    a = ap.parse_args()
    DATA, OUT = a.data.resolve(), a.out.resolve()
    a.data, a.out = (os.path.relpath(x, ROOT) for x in (DATA, OUT))  # no absolute paths in outputs
    if a.quick:
        a.cpsat_time, a.sparrow_time = 10, 5
    run(a)
    import plots
    plots.main(DATA, OUT)
