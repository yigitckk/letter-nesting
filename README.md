# letter-nesting

**On 109 real channel-letter faces from six past sign jobs, a simple true-shape bottom-left heuristic fits them on 2 acrylic sheets (2440 × 1220). Hand-style row layout needs 4. OR-Tools CP-SAT packing their bounding rectangles needs 3, and its own bound proves 3 is the minimum for any rectangle-based layout.** At £72.76 a sheet that is £145.52 less than rows and £72.76 less than the best rectangle packing for this batch. Material actually consumed (with offcuts kept) drops 36 % and 23 %.

**Write-up:** <https://yigitc.tech/blog/nesting-letter-parts-heuristic-vs-or-tools> · **Free tool on your own DXFs:** <https://yigitc.tech/tools/sheet-nesting/>

> **Data note.** The numbers above were measured on real client cut files. Those outlines are **not** in this repo: even shuffled, a client's letter shapes and typeface can identify the job. `data/parts.json` here is a **synthetic stand-in** (generic DejaVu glyphs, same job/part structure and letter heights, built by `scripts/make_synthetic.py`). The measured tables and charts are kept in [`results/real-jobs/`](results/real-jobs/); a full re-run on the synthetic data is in [`results/synthetic/`](results/synthetic/) and tells the same story (batch of faces: true shape 2 sheets, rectangles 3).

## Who this is for

Small sign shops and fabricators who cut letter faces and back plates from stock acrylic, ACM or aluminium on a CNC router or laser. Many lay parts out by hand in rows or use a rectangle nester. The question is how much material that costs on *their* part shapes compared with true-shape nesting, and whether an exact solver (OR-Tools) is worth it. It doubles as a worked operations-research case study: an exact method applied to the wrong model, measured against a heuristic applied to the right one.

## Result (real jobs, measured)

`python run_benchmark.py` on the private parts file (12-core laptop; CP-SAT 60 s limit, sparrow 20 s per sheet round). Gap between parts 5 mm, 5 mm sheet edge margin. Every layout is re-checked with exact polygons (all parts placed once, inside the margin, ≥ 5 mm apart).

**Batches (parts from several jobs nested together):**

| instance | parts | method | sheets | parts / full sheets | used m² | parts / used | £ sheets | runtime |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| 6 jobs, faces, acrylic 2440×1220 | 109 | shelf rows | 4 | 29.0 % | 8.57 | 40.3 % | 291.04 | <0.1 s |
| | | MaxRects (bbox) | 3 | 38.7 % | 7.30 | 47.3 % | 218.28 | <0.1 s |
| | | **bottom-left, true shape** | **2** | **58.0 %** | **5.48** | **63.0 %** | **145.52** | 6.8 s |
| | | CP-SAT (bbox) | 3 ✔ | 38.7 % | 7.17 | 48.2 % | 218.28 | 60 s |
| | | sparrow (true shape) | 2 | 58.0 % | 5.32 | 64.9 % | 145.52 | 43 s |
| 5 jobs, back plates, ACM 3050×1500 | 97 | shelf rows | 2 | 30.1 % | 7.26 | 38.0 % | 281.44 | <0.1 s |
| | | MaxRects (bbox) | 2 | 30.1 % | 6.44 | 42.8 % | 281.44 | <0.1 s |
| | | **bottom-left, true shape** | **1** | **60.3 %** | **4.57** | **60.3 %** | **140.72** | 10.7 s |
| | | CP-SAT (bbox) | 2 ✔ | 30.1 % | 6.20 | 44.5 % | 281.44 | 60 s |
| | | sparrow (true shape) | 1 | 60.3 % | 4.28 | 64.5 % | 140.72 | 21 s |
| 7 jobs incl. large logo set, acrylic 3050×1500 | 132 | shelf rows | 6 | 26.6 % | 20.77 | 35.2 % | 670.94* | <0.1 s |
| | | MaxRects (bbox) | 4 | 39.9 % | 15.41 | 47.4 % | 447.30* | <0.1 s |
| | | **bottom-left, true shape** | **3** | **53.2 %** | **11.97** | **61.0 %** | **335.47*** | 17 s |
| | | CP-SAT (bbox) | 4 ✔ | 39.9 % | 15.25 | 47.9 % | 447.30* | 60 s |
| | | sparrow (true shape) | 3 | 53.2 % | 12.38 | 59.0 % | 335.47* | 64 s |

✔ = CP-SAT proved this sheet count optimal *for rectangles* (it equals the area lower bound of the inflated bounding boxes). \* 3050×1500 acrylic priced pro-rata by area from the 2440×1220 price (no verified list price found).

**Single jobs (faces only, acrylic 2440×1220):** everything fits on one sheet whatever the method, so sheet count does not separate them. The material actually consumed does. Parts / used length per job: shelf 17–45 % (mean 37.5 %), MaxRects 22–56 % (43.2 %), bottom-left 22–63 % (49.1 %), CP-SAT bbox 22–66 % (48.0 %), sparrow 22–72 % (54.1 %). Over the six jobs, bottom-left uses 7.50 m² against 9.82 m² for rows (−24 %). On two jobs of uniform, upright capitals, CP-SAT on rectangles beats the bottom-left heuristic. Full table: [`results/real-jobs/benchmark.md`](results/real-jobs/benchmark.md).

Why rectangles hit a ceiling: across all 252 parts the median letter fills only **56 %** of its own bounding rectangle (`results/real-jobs/bbox_fill.png`). A rectangle packer ships the white inside every A, L and Y as if it were material. CP-SAT can pack those rectangles optimally and still lose to a greedy heuristic that sees the outline.

### Reproducible run on the synthetic stand-in

`python run_benchmark.py --quick` (CP-SAT 10 s, sparrow 5 s/round) on `data/parts.json`, batch of 109 faces on 2440 × 1220 acrylic:

| method | sheets | used m² | parts / used |
|---|---:|---:|---:|
| shelf rows | 3 | 7.46 | 46.4 % |
| MaxRects (bbox) | 3 | 7.35 | 47.0 % |
| **bottom-left, true shape** | **2** | **5.63** | **61.5 %** |
| CP-SAT (bbox) | 3 ✔ | 7.31 | 47.3 % |
| sparrow (true shape) | 2 | 5.49 | 63.0 % |

Generic glyphs fill their bounding box a little better than the real lettering (median 65 % vs 56 %), so the rectangle methods do slightly better here than on the real jobs. Layouts (synthetic parts only):

![layouts on synthetic parts](results/synthetic/layouts_batch_faces.png)

## Method

- **Data.** `scripts/extract_parts.py` (author's machine only) reads the real cut DXFs (layer `FACE_CUT` = letter faces, `BACK_CUT` = back plates, mm). It flattens arcs to 0.25 mm chords and turns nested polylines into holes (letter counters). It writes the private parts file (job ids J1–J7, part order shuffled; J7 is a set of trademarked logo cut files that appears in the numbers only). That file is gitignored; the public `data/parts.json` is generated by `scripts/make_synthetic.py` with the same structure.
- **Shelf rows** (`nesting/rects.py`): sort by height and fill rows. A new row starts when the current one is full, a new sheet when the sheet is full. It runs two passes (rows along the long side, rows across the short side) and keeps the better one, so the baseline is a careful hand layout rather than a straw man.
- **MaxRects** (`rectpack`, best-short-side-fit, 90° rotation): a standard rectangle-packing heuristic.
- **CP-SAT on bounding rectangles** (OR-Tools 9.15): 2D bin packing with sheets laid side by side on one axis and a single `NoOverlap2D`. Each part gets a rotation boolean (0/90°). The objective is lexicographic: number of sheets, then the sum of used lengths. The model gets an area lower bound on sheets and a warm start (`AddHint`) from the better rectangle heuristic, and runs 60 s on 8 workers. Spacing comes from inflating every rectangle and the usable sheet by the gap.
- **Bottom-left, true shape** (`nesting/raster.py`, the "simple heuristic"): a 2.5 mm raster. Every part and its four 90° orientations are rasterised *conservatively*: a cell is marked if it might touch the part grown by gap/2. Disjoint masks therefore guarantee the gap. Parts go largest-bbox-first into the first sheet with room, at the left-most and then lowest feasible position. All positions are found at once by FFT correlation of the occupancy grid with the part mask. Under 100 lines, no solver.
- **sparrow** (`spyrrow` 0.10, Python bindings of the sparrow strip-packing algorithm, state of the art for true-shape strip packing): it packs into a strip as tall as the sheet. Parts that end inside the first sheet length are kept and the rest re-nested, sheet by sheet. It does not use holes.
- **Metrics** (`nesting/core.py`): *sheets* started; *parts / full sheets* = part area ÷ (sheets × sheet area); *used m²* = on each sheet, cut straight across after the right-most part (+ margin) and keep the rest as offcut; *parts / used* = part area ÷ used area. Part area is the true letter area (counters subtracted).
- **Prices** (ex VAT, read 2026-12-04): 3 mm clear acrylic 2440×1220, £72.76: <https://plasticexperts.co.uk/3mm-clear-acrylic-sheet-8ftx4ft.html>; 3 mm ACM (Alupanel, white) 3050×1500, £140.72: <https://mrplastic.co.uk/alupanel-aluminium-composite-sheet-3050mm-x-1500mm-x-3mm-signal-white>.

## Usage

```bash
pip install --user -r requirements.txt
python scripts/make_synthetic.py     # (re)build the synthetic data/parts.json
python run_benchmark.py              # full run, ~17 min (CP-SAT 60 s per instance)
python run_benchmark.py --quick      # CP-SAT 10 s, sparrow 5 s/round
python run_benchmark.py --only batch-faces --cpsat-time 120
python scripts/export_demo.py out/   # parts + precomputed layouts for the web demo
# only with access to the original DXFs (data/*.local.json is not in git):
python scripts/extract_parts.py && python run_benchmark.py --data data/parts.local.json --out results/real-jobs
```

Outputs (default `results/synthetic/`): `benchmark.{csv,md}`, `summary.json`, `layouts.json`, three PNG charts.

## Limits

- **Batching across jobs needs the same material.** Faces of different jobs are often different colours or thicknesses, and then they cannot share a sheet. The single-job numbers are the conservative case.
- **Two cost views, both simplifications.** "Sheets" assumes leftovers are scrap. "Used m²" assumes every offcut is reused. Real shops are in between.
- **Not a CAM nester.** There are no lead-ins, tabs, common-line cuts or toolpath order. Cutting time is not modelled. Parts are kept 5 mm from the sheet edge.
- **Rotation is free** in 90° steps. On brushed aluminium, mirror ACM or directional films the grain forbids it, which costs utilisation. Free-angle rotation (sparrow supports it) was not tested.
- **Small parts can land inside letter counters** in the bottom-left heuristic. That is real material saving, but such parts need hold-down on a vacuum bed. sparrow does not use counters at all.
- **The raster is conservative.** The 2.5 mm grid adds up to ~3.5 mm of extra clearance per part, so the bottom-left numbers are slightly pessimistic.
- **CP-SAT optimality is about sheet count only**, and only for rectangles. Used length is not proven optimal in 60 s. CP-SAT also ran on rectangles only; a true-shape CP model (no-fit polygons) was out of scope.
- **Small sample.** Seven jobs (252 parts) from one designer's style. Script-heavy or very uniform lettering will behave differently. On uniform capitals, rectangles are already close to the outline.
- **No nest2d / pynest2d.** Neither installs from PyPI for Python 3.14 (`No matching distribution`), so spyrrow is the true-shape reference instead. Deepnest ports were not tried.
- **Prices** are single UK retail list prices ex VAT with no quantity breaks.

## What's next

A shop version would read their own DXF/SVG exports and respect material, colour and grain per part. It would also nest against their offcut stock instead of fresh sheets and write the nest back as a DXF for their CAM. Measuring their last month of jobs this way gives a concrete £/month figure before anyone changes a workflow.

## License

MIT — see [LICENSE](LICENSE).
