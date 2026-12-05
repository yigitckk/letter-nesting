"""Charts for the README / blog post (light background, benchmark data)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import PathPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402

from nesting.core import Part, Placement, load_parts  # noqa: E402

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results" / "synthetic"
DATA = ROOT / "data" / "parts.json"
LABEL = {"shelf": "Shelf (rows, by hand)", "maxrects": "MaxRects (bbox)",
         "raster_bl": "Bottom-left, true shape", "cpsat_bbox": "CP-SAT (bbox)",
         "sparrow_trueshape": "sparrow (true shape)"}
COLOR = {"shelf": "#9ca3af", "maxrects": "#60a5fa", "raster_bl": "#f59e0b",
         "cpsat_bbox": "#2563eb", "sparrow_trueshape": "#059669"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "white", "axes.facecolor": "white"})


def poly_patch(g: Polygon, **kw):
    verts, codes = [], []
    for ring in [g.exterior, *g.interiors]:
        cs = list(ring.coords)
        verts += cs
        codes += [MPath.MOVETO] + [MPath.LINETO] * (len(cs) - 2) + [MPath.CLOSEPOLY]
    return PathPatch(MPath(verts, codes), **kw)


def layouts_figure(name: str, algos: list[str], fname: str):
    lay = json.loads((OUT / "layouts.json").read_text())[name]
    rows = {(r["instance"], r["algo"]): r for r in json.loads((OUT / "summary.json").read_text())["rows"]}
    W, H = lay["sheet"]
    parts = {p.id: p for p in load_parts(DATA)}
    nmax = max(1 + max(pl[1] for pl in lay["algos"][a]) for a in algos)
    fig, axs = plt.subplots(len(algos), nmax, figsize=(3.3 * nmax, 1.95 * len(algos)), squeeze=False)
    for i, a in enumerate(algos):
        pls = [Placement(parts[pid], s, rot, x, y) for pid, s, rot, x, y in lay["algos"][a]]
        r = rows[(name, a)]
        for s in range(nmax):
            ax = axs[i][s]
            ax.set_xlim(-20, W + 20); ax.set_ylim(-20, H + 20); ax.set_aspect("equal"); ax.axis("off")
            used = any(pl.sheet == s for pl in pls)
            ax.add_patch(Rectangle((0, 0), W, H, fc="#f8fafc" if used else "white",
                                   ec="#94a3b8" if used else "#e5e7eb", lw=0.8, ls="-" if used else ":"))
            for pl in pls:
                if pl.sheet != s:
                    continue
                g = pl.geom()
                if a in ("shelf", "maxrects", "cpsat_bbox"):
                    minx, miny, maxx, maxy = g.bounds
                    ax.add_patch(Rectangle((minx, miny), maxx - minx, maxy - miny, fc="none",
                                           ec="#cbd5e1", lw=0.5, ls="--"))
                ax.add_patch(poly_patch(g, fc=COLOR[a], ec="#1f2937", lw=0.3, alpha=0.85))
            if s == 0:
                ax.set_title(f"{LABEL[a]}: {r['sheets']} sheet(s), {r['util_consumed_pct']:.0f}% of used length",
                             loc="left", fontsize=9.5)
    fig.tight_layout()
    fig.savefig(OUT / fname, dpi=90)
    plt.close(fig)


def utilisation_figure():
    rows = json.loads((OUT / "summary.json").read_text())["rows"]
    insts = list(dict.fromkeys(r["instance"] for r in rows))
    algos = [a for a in LABEL if any(r["algo"] == a for r in rows)]
    fig, ax = plt.subplots(figsize=(8.5, 0.42 * len(insts) + 1.2))
    for k, inst in enumerate(insts):
        ax.axhline(k, color="#f1f5f9", lw=6, zorder=0)
        for a in algos:
            r = next(r for r in rows if r["instance"] == inst and r["algo"] == a)
            ax.scatter(r["util_consumed_pct"], k, s=38, color=COLOR[a], zorder=3,
                       label=LABEL[a] if k == 0 else None, edgecolor="white", lw=0.6)
    ax.set_yticks(range(len(insts)))
    ax.set_yticklabels([f"{i} ({next(r['parts'] for r in rows if r['instance'] == i)} parts)" for i in insts])
    ax.invert_yaxis()
    ax.set_xlabel("Part area / material consumed (%)  — higher is better")
    ax.set_xlim(0, 100)
    ax.grid(axis="x", color="#e5e7eb", lw=0.6)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=3, frameon=False, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(OUT / "utilisation.png", dpi=110)
    plt.close(fig)


def bbox_fill_figure():
    ps = [p for p in load_parts(DATA)]
    ratios = []
    for p in ps:
        w, h = p.bbox(0)
        ratios.append(100 * p.area / (w * h))
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    ax.hist(ratios, bins=range(0, 105, 5), color="#60a5fa", edgecolor="white")
    med = sorted(ratios)[len(ratios) // 2]
    ax.axvline(med, color="#1f2937", lw=1, ls="--")
    ax.text(med + 1, ax.get_ylim()[1] * 0.9, f"median {med:.0f}%", fontsize=9)
    ax.set_xlabel("Part area as % of its own bounding rectangle")
    ax.set_ylabel("parts")
    ax.set_title(f"{len(ps)} {'synthetic' if json.loads(DATA.read_text()).get('synthetic') else 'real'} letter faces and backs: a rectangle packer ships the white space too",
                 loc="left", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "bbox_fill.png", dpi=110)
    plt.close(fig)
    return med


def main(data=None, out=None):
    global DATA, OUT
    DATA, OUT = Path(data or DATA), Path(out or OUT)
    utilisation_figure()
    med = bbox_fill_figure()
    algos = [a for a in LABEL]
    layouts_figure("batch-faces", algos, "layouts_batch_faces.png")
    print("charts written; median bbox fill", round(med, 1))


if __name__ == "__main__":
    main()
