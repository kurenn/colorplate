# Decisions

Dated, evidenced decision log. One entry per decision that shaped this repo
in a way future work, human or agent, needs to know before changing the same
area. Not a changelog: routine implementation detail doesn't belong here.

Each entry cites its evidence so a later reader can verify it still holds.
Promotion bar: an explicit rationale in the source, or at least two
independent corroborating signals.

Keep entries short and greppable. Future work searches this file by keyword
and path, and cites only the matched entries.

## Entry format

```
## YYYY-MM-DD — <short decision title>

- **Decision:** <what was decided, one or two sentences>
- **Why:** <the rationale: constraint, incident, tradeoff>
- **Scope:** <files/paths/subsystems this applies to>
- **Evidence:** <commit sha, PR #, or "2 independent signals: <a>, <b>">
- **Status:** active | superseded by <link/date>
```

## 2026-06-01 — One web service, one instance

- **Decision:** The GUI and API ship as one Docker web service on Render, meant
  to stay at a single instance.
- **Why:** One Python process serves both, so there is no static/host split and
  no CORS. Session state lives in memory, so a second instance would not see
  it.
- **Scope:** `render.yaml`, `Dockerfile`, `SessionStore` in
  `colorplate/web/service.py`
- **Evidence:** commit 3f70bbf; README section "Deploy (Render)"
- **Status:** active

## 2026-06-01 — The web export is built from the detection label map

- **Decision:** The live preview and the web export both read the same cached
  label map (`Session.labels`, detected at `DETECT_PX`). Export does not
  reload the source at a higher resolution. The 3D preview joined the same path
  in v0.2.0.
- **Why:** Export uses the exact masks the preview is painted from, so the two
  agree. The source also argues that detection resolution is finer than any
  nozzle line. Meshing can still simplify outlines and drop islands smaller than
  `min_area_mm2`.
- **Scope:** `generate`, `build_mesh3d`, `_stack_slabs`, `render_preview` in
  `colorplate/web/service.py`
- **Evidence:** commit 3f70bbf (docstring of `generate`); PR #4. The module
  docstring at the top of `service.py` still describes the older reload
  approach and is wrong on this point.
- **Status:** active

## 2026-06-02 — Analytics never store artwork, filenames or raw IPs

- **Decision:** Usage analytics are an append-only SQLite log holding event
  types, small numeric metadata and a salted one-way hash of the client IP.
  Writes are best effort and never raise into a request.
- **Why:** The goal is only to know whether the app is used and how much, in a
  privacy-conscious way, without analytics being able to break a request.
- **Scope:** `colorplate/web/analytics.py`, every `analytics.record` call in
  `colorplate/web/server.py`
- **Evidence:** commit bf58ee6; module docstring; the hashing guarantee is
  tested in `tests/test_analytics.py` (PR #5)
- **Status:** active

## 2026-06-02 — The stats token is set in the Render dashboard

- **Decision:** `COLORPLATE_STATS_TOKEN` is `sync: false` in `render.yaml`
  instead of generated.
- **Why:** The value can be URL-safe, stays out of git and is not regenerated
  on a Blueprint sync.
- **Scope:** `render.yaml`, `stats_view` in `colorplate/web/server.py`
- **Evidence:** commit 6d17424
- **Status:** active

## 2026-06-05 — Releases are tag-driven

- **Decision:** Pushing a `v*` tag starts the release: a GitHub Release, a GHCR
  image, and a PyPI upload when the `PUBLISH_TO_PYPI` repository variable is
  `true`. The build job fails if the tag and `project.version` differ. PyPI uses
  Trusted Publishing. GHCR, the GitHub Release and PyPI each run only after the
  build job, which includes the tag check, succeeds.
- **Why:** The version check is meant to stop a mismatched release, and Trusted
  Publishing means no API tokens are stored.
- **Scope:** `.github/workflows/release.yml`, `RELEASING.md`, `pyproject.toml`
- **Evidence:** PR #2 (commit 7ce23ea); `RELEASING.md`; `jobs.docker.needs`
- **Status:** active

## 2026-06-05 — Single-extruder mode stacks colors by height

- **Decision:** Without an MMU or toolchanger, colors become a terraced relief:
  a full base plate, then one step higher per color, with a filament change
  (`M600`) between bands. Heights snap to whole layers.
- **Why:** A single nozzle can only print one filament per layer, and a swap can
  only happen on a layer boundary.
- **Scope:** `colorplate/stack.py`, `run_stack` in `colorplate/pipeline.py`,
  `_stack_slabs` and `generate_stack` in `colorplate/web/service.py`
- **Evidence:** PR #7 (commit b406041); `colorplate/stack.py` docstrings
- **Status:** active

## 2026-06-05 — Printability warns and never blocks

- **Decision:** Features thinner than the nozzle are reported per color with a
  suggested size. Generate and export stay enabled, and geometry is not
  modified.
- **Why:** Stated as a deliberate product rule ("Warn, don't block"); no further
  reason is recorded.
- **Scope:** `colorplate/printability.py`, `/api/printability`, CLI warnings
- **Evidence:** PR #12 (commit 0f3fbda); `colorplate/printability.py` docstring;
  CHANGELOG 0.4.0
- **Status:** active

## 2026-06-09 — Snap to a filament preset only on a close match

- **Decision:** A detected color becomes a preset only within
  `PRESET_SNAP_DIST` (50, redmean distance). Otherwise it stays as a "Custom"
  filament with its exact value.
- **Why:** The presets have no green, blue or purple, so tinted colors were
  collapsing onto a wrong near-black or near-white preset. True near-whites and
  near-blacks sit around 20 to 40; cream `#F7E4C9` is about 69.
- **Scope:** `default_filament` in `colorplate/web/service.py`
- **Evidence:** PR #17 (commit 489ed6e); comment above `PRESET_SNAP_DIST`
- **Status:** active

## 2026-06-09 — The web export's main download is a painted 3MF

- **Decision:** The web export adds one `.3mf` holding every part as a component
  of a single object, with the filament palette embedded and `paint_color` on the
  triangles of every filament except the first, which is the object's default.
  The STLs are still included: one per color for multi-material, one terraced STL
  for single-extruder.
- **Why:** Slicers re-center each STL on its own bounding box, which scatters the
  parts. Orca ignored the per-part filament assignment when slicing but honors
  per-triangle paint.
- **Scope:** `_write_3mf`, `_paint_color_code` in `colorplate/web/service.py`.
  The CLI does not write a `.3mf`.
- **Evidence:** PR #17 (commit 489ed6e). The paint codes were checked against
  real Orca slices, per the PR.
- **Status:** active for multi-material; for single-extruder, superseded by
  "2026-12-29 — Single-extruder bundles are not painted"

## 2026-06-09 — The backing plate overlaps the colors

- **Decision:** In the web app's multi-material export and 3D preview, the
  backing tucks up into the color shells (`overlap`, at most 0.6 mm) instead of touching them on a shared
  plane. The CLI export follows the same rule.
- **Why:** With a coincident plane, Orca collapsed a small color region into the
  backing and sliced it as 0 mm.
- **Scope:** `MeshBuilder.build_backing` in `colorplate/mesh.py`, called by
  `PlatePipeline.run` in `colorplate/pipeline.py` and by `generate` and
  `build_mesh3d` in `colorplate/web/service.py`.
- **Evidence:** PR #17 (489ed6e, web); `tests/test_pipeline.py` (CLI) and
  `tests/test_mesh3d.py` (web).
- **Status:** superseded by "2026-12-29 — The backing overlap stays thinner than a
  print layer"

## 2026-12-09 — Filled areas are white, and small outline gaps are bridged

- **Decision:** In artwork with transparency, pixels with alpha of 128 or less
  become white. With "Fill enclosed areas" on, small breaks in an outline are
  bridged before filling, using a closing radius of 0.3% of the long edge
  (`GAP_FRAC`), rounded up.
- **Why:** Cairo gives transparent pixels black RGB, so filled holes became a
  black region. A distressed ring with 2 to 3 px breaks was left unfilled.
  Accepted tradeoff: parts closer than about 0.5 mm on a 180 mm plate can now
  enclose a small area that gets filled.
- **Scope:** `fill_enclosed` and `_to_raster` in `colorplate/raster.py`
- **Evidence:** PR #19 (commit c9dd4a1); `tests/test_fill_holes.py`
- **Status:** active

## 2026-12-28 — Face-down exports are mirrored in the geometry; face-up is not

- **Decision:** Multi-material geometry mirrors X inside `MeshBuilder`
  (`mirror_x=True`), for colors and backing alike. The single-extruder terrace
  is not mirrored. 2D previews and the preview PNG show the finished face as
  drawn.
- **Why:** The multi-material show face is z=0, on the build plate, so
  unmirrored geometry read backwards once the print was turned over. The
  terrace's show face is the top. X is mirrored before extrusion, so the
  extruded triangles still face outward; a negative scale on a finished mesh
  would turn them inside out.
- **Scope:** `colorplate/mesh.py`, `PlatePipeline.run` in
  `colorplate/pipeline.py`, `generate` and `build_mesh3d` in
  `colorplate/web/service.py`, model rotation in
  `colorplate/web/static/three-preview.jsx`
- **Evidence:** 2 independent signals: a letter F exported by `generate` read
  mirrored on the show face, `tests/test_face_down_mirror.py`
- **Status:** active

## 2026-12-28 — Keep CairoSVG and adapt luminance masks

- **Decision:** Keep CairoSVG's safe default and adapt its mask hook to render
  luminance times alpha; explicit alpha masks retain alpha-only behavior.
- **Why:** CairoSVG applies only mask alpha, losing opaque grayscale cutouts.
  resvg was rejected because it opened a local image referenced by an uploaded
  SVG, which is unsafe for the public detect endpoint.
- **Scope:** `colorplate/raster.py`, `colorplate/svg_masks.py`.
- **Evidence:** `tests/test_svg_masks.py`; reproduced local-image access with resvg
  and CairoSVG mask behavior in the investigation for this fix.
- **Status:** active

## 2026-12-29 — The backing overlap stays thinner than a print layer

- **Decision:** The backing overlaps the colors by 0.02 mm (less for plates under
  0.04 mm), instead of up to 0.6 mm, in the web export, the 3D preview and the CLI.
- **Why:** OrcaSlicer gives an overlap to the part listed last. The web `.3mf`
  lists the backing last, so colors printed on 3 of 5 layers with a 1 mm front and
  0.2 mm layers. Slicers cut each layer at its middle, so with a front of
  whole layers 0.02 mm costs no color layer at 0.08 mm layers or thicker, while
  0.05 mm costs one at 0.08 and 0.1 mm.
  The bug behind the old overlap (a small color region sliced as 0 mm) could not
  be reproduced, even with no overlap and a layer cut exactly on the shared plane.
  Its original artwork was not available, so a small overlap stays as a precaution.
- **Scope:** `MeshBuilder.build_backing` in `colorplate/mesh.py`
- **Evidence:** OrcaSlicer 2.5.4 slices of web `.3mf` files and of separate STLs in
  both load orders; `tests/test_pipeline.py`, `tests/test_mesh3d.py`
- **Status:** active

## 2026-12-29 — Single-extruder bundles are not painted

- **Decision:** The single-extruder `.3mf` assigns a filament to each part and
  lists the filament changes, but has no `paint_color`. Each change is listed at
  the top of the new color's first layer, and steps overlap by 0.01 mm, not 0.05.
- **Why:** OrcaSlicer spreads painted top and bottom faces through its shell
  layers, so a color showed up in the step below it: two filaments on one layer,
  and up to 6 changes instead of 2. If Orca ignores the part assignments, the
  change list gives the right colors by itself. Multi-material keeps the paint
  because it has no such list. Orca names a layer by its top, so a change listed
  at the boundary came one layer early. It cuts layers at their middle, so the
  overlap must stay under half of the thinnest layer the app accepts (0.04 mm).
- **Scope:** `_stack_slabs`, `_write_3mf`, `generate_stack` in
  `colorplate/web/service.py`
- **Evidence:** OrcaSlicer 2.5.4 slices at 0.04 to 0.3 mm layers, with the part
  assignments and with them removed; `tests/test_stack_export.py`
- **Status:** active

## 2026-12-29 — The usage page is public unless a token is set

- **Decision:** `/stats` is written for visitors. `COLORPLATE_STATS_TOKEN` stays as
  an option: with it the page is private and the app doesn't link to it. The page
  shows days, not times, and reuses its numbers for an hour.
- **Why:** The owner wants to share the hosted app's numbers. Removing the token
  check would open the page of anyone who runs their own copy with a token. With
  fresher numbers, reloading the page would show when a single visitor is active.
  Each count also reads the whole log and holds up event recording.
- **Scope:** `stats_view`, `_recent_stats` and `index` in
  `colorplate/web/server.py`; `stats` in `colorplate/web/analytics.py`; the link in
  `colorplate/web/static/app.jsx`
- **Evidence:** `tests/test_stats_page.py`
- **Status:** active
