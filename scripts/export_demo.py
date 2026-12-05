"""Export the anonymised public parts + precomputed layouts for the web demo.

    python scripts/export_demo.py <out_dir>

Writes <out_dir>/data.json.  Only jobs J1-J6 (not the trademarked J7 set)
and only face parts are exported; outlines are simplified to 0.5 mm.
"""
import json
import sys
from pathlib import Path

from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PUBLIC = ["J1", "J2", "J3", "J4", "J5", "J6"]


def main(out_dir: Path):
    d = json.loads((ROOT / "data" / "parts.json").read_text())
    parts = []
    for p in d["parts"]:
        if p["job"] not in PUBLIC or p["layer"] != "face":
            continue
        g = Polygon(p["outer"], p["holes"]).simplify(0.5, preserve_topology=True)
        r = lambda cs: [v for x, y in list(cs)[:-1] for v in (round(x, 1), round(y, 1))]
        parts.append({"id": p["id"], "job": p["job"], "o": r(g.exterior.coords),
                      "h": [r(h.coords) for h in g.interiors], "a": round(Polygon(p["outer"], p["holes"]).area)})
    jobs = {j: m for j, m in d["jobs"].items() if j in PUBLIC}
    summ = json.loads((ROOT / "results" / "synthetic" / "summary.json").read_text())
    lay = json.loads((ROOT / "results" / "synthetic" / "layouts.json").read_text())
    pre = {}
    for name in ("batch-faces", "batch-faces-3050"):
        if name not in lay:
            continue
        W, H = lay[name]["sheet"]
        pre[f"{W}x{H}"] = {
            "layouts": {a: lay[name]["algos"][a] for a in ("cpsat_bbox", "sparrow_trueshape", "raster_bl", "shelf")
                        if a in lay[name]["algos"]},
            "metrics": {r["algo"]: {k: r[k] for k in ("sheets", "util_sheets_pct", "util_consumed_pct",
                                                      "consumed_m2", "runtime_s")}
                        for r in summ["rows"] if r["instance"] == name},
        }
    out = {"parts": parts, "jobs": jobs, "precomputed": pre,
           "settings": {"spacing": summ["settings"]["spacing"], "margin": summ["settings"]["margin"],
                        "cpsat_time": summ["settings"]["cpsat_time"]}}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data.json").write_text(json.dumps(out, separators=(",", ":")))
    print("parts", len(parts), "bytes", (out_dir / "data.json").stat().st_size)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "demo")
