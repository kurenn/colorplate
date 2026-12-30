# Changelog

All notable changes to ColorPlate are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- **The web app fits on phones.** The top bar was wider than the screen, so the
  page scrolled sideways.
- **Side-by-side settings are no longer cut off** on phones and in smaller desktop
  windows. The right-hand field ran past the edge of the panel.

## [0.7.2] - 2026-12-29

### Changed
- **The usage page (`/stats`) is ready for visitors.** It has plain labels, shows
  days instead of exact times, and its numbers are up to an hour old. The app links
  to it when no `COLORPLATE_STATS_TOKEN` is set, because then anyone can open it. Set
  the token to keep the page private. In `/stats?format=json`, `first_event` and
  `last_event` are now dates.

### Fixed
- **"Last 7 days" and "last 14 days" on the usage page** counted one day too many.
- **Single-extruder `.3mf` files change filament at the planned layers.**
  OrcaSlicer started a color one or more layers too early, inside the color below
  it, so one layer could need two filaments. This affected the web `.3mf` since
  0.6.0, but not the single-extruder STL. To fix an older file, export it again.
  Slice with the layer height set in ColorPlate, for the first layer too.

## [0.7.1] - 2026-12-29

### Fixed
- **Colors keep their full thickness in face-down (multi-material) exports.** The
  backing overlapped the colors by up to 0.6 mm, and OrcaSlicer printed the
  overlap in the backing color: with the default settings and 0.2 mm layers,
  colors got 3 layers instead of 5. The overlap is now 0.02 mm. This affected the
  web `.3mf` since 0.6.0, and separate STLs loaded with the backing last (web
  since 0.6.0, CLI in 0.7.0). The load order no longer matters. To fix an older
  file, export it again.

## [0.7.0] - 2026-12-28

### Changed
- **`manifold3d` is now a required dependency** and the minimum `trimesh` version
  is 4.4.2; `pip` installs both. `manifold3d` 4.0.0 has no ready-made package for
  Alpine, Linux with glibc older than 2.27 or 32-bit Windows. There `pip` has to
  compile it, which can fail.
- **CLI backing plates now overlap the colors** like the web export, without
  adding height. Load the backing before the colors: when it comes last,
  OrcaSlicer gives it the overlap and the colors print thinner (0.6 mm instead of
  1 mm with the default settings and 0.2 mm layers).

### Fixed
- **Face-down (multi-material) exports are no longer mirrored** on the finished
  face. The STLs, the `.3mf` and the CLI output are now mirrored for you, so if
  you were flipping your artwork or the model by hand, stop doing that.
  Single-extruder exports are unchanged.
- Web uploads over 20 MB now return a size error.
- `colorplate.__version__` now reports the installed package version.
- GHCR publishing now waits for the version check and build.
- Single-extruder STL exports now join the stacked steps instead of leaving them
  as overlapping shells. If the union fails, the STL still contains overlapping
  shells.
- **SVG cutouts made with a mask** (Canva exports, for example) are respected. The
  mask's brightness was ignored, so the art imported as one solid rectangle. A
  file whose nested masks would need too much memory is rejected with an error.
- **Fill enclosed areas on transparent artwork** now fills with white. Transparent
  pixels carried cairo's black RGB, so a one-color design on a transparent
  background (e.g. a stamp) filled its holes as a black region.
- **Fill enclosed areas bridges hairline breaks** in outlines (up to ~0.6% of
  the image size), so textured/distressed rings still enclose their inside —
  previously the whole lettering band of a stamp was left unfilled.

## [0.6.0] - 2026-06-09

### Added
- **Pre-colored `.3mf` bundle** for the web GUI export (both Multi-material and
  Single-extruder). Alongside the per-color STLs, ColorPlate now writes a single
  assembled `.3mf` that opens as one aligned, multi-part object with each part
  **named by its color** and the filament colors **baked in** — using Bambu/Orca
  facet painting (`paint_color`) plus an embedded `filament_colour` palette — so
  it slices to the right colors with no manual painting. The separate STLs each
  center on their own bounding box, so loading them individually scatters the
  parts; the `.3mf` keeps everything in place and is offered as the recommended
  download.
- Single-extruder `.3mf` carries per-band filament-change metadata and the GUI
  shows a clear note on how/where swaps are inserted at slice time (single-nozzle
  pauses vs. AMS auto-swap), alongside the existing terraced STL + swap schedule.

### Changed
- Detected colors with no close filament-preset match (greens, blues, purples,
  light tints like cream `#F7E4C9`) now keep their **exact detected value as a
  "Custom" filament** instead of snapping to a wrong near-black/white preset.
- The Multi-material backing plate now **interlocks** with the colored relief (an
  interior overlap rather than a coincident face), so a slicer can't collapse a
  thin color region into the backing and print it in the wrong color.
- The results list shows **real per-file sizes** (B / KB / MB) instead of
  rounding small files to `0.0 MB`.

### Fixed
- 3D preview no longer **flickers (z-fighting)** at larger plate sizes: the camera
  depth range is anchored to the model so depth precision stays constant across
  sizes and zoom, and the region edge outlines use polygon offset.
- 3D preview **X rotation is no longer clamped** to ~±90° — the plate tumbles
  freely so you can inspect its back.

## [0.5.1] - 2026-06-05

### Added
- A **"Fill enclosed areas" nudge**: when a logo has significant enclosed blank
  area, the GUI now points it out right by the toggle ("…otherwise they'll print
  hollow") with a one-click "Turn on", so the option isn't missed. The detection
  response reports the enclosed-area percentage.
- A "Buy me a coffee" link in the app topbar and the README (support the project).

## [0.5.0] - 2026-06-05

### Added
- **Fill enclosed areas** (CLI + web GUI). Blank spaces *inside* a design — letter
  interiors, the holes in an outlined mark — that match the background were
  detected as background and left as empty gaps. Tick "Fill enclosed areas" in
  the GUI (or pass `--fill-holes`) to fold those enclosed regions into the
  silhouette so they're detected as their own color and become paintable.
  Background that touches the image border (the real outside) is left out.

## [0.4.0] - 2026-06-05

### Added
- **Printability guardrails** (CLI + web GUI). Detects color regions with features
  thinner than the nozzle line width at the chosen print size — strands the slicer
  would skip or print fragile — and flags colors so thin they'd vanish entirely.
  The GUI shows a per-color warnings panel, highlights the at-risk areas on the 2D
  preview, and offers a one-click "bump size to ~X mm" fix; the CLI prints a
  warning per color. Configurable nozzle width (`--nozzle`, default 0.4 mm); the
  report is written into the manifest. Warns only — nothing is blocked.
  Backed by a shared `colorplate/printability.py` and `POST /api/printability`.
- A short **guided tour** of the web GUI for first-time visitors — a spotlight
  walkthrough of the drop → printer → colors → size → preview → generate flow.
  Auto-shows once per browser and can be replayed from the "?" button. No
  dependencies (a small self-contained component).

## [0.3.1] - 2026-06-05

### Added
- Packaging metadata for discoverability — PyPI keywords, trove classifiers,
  project URLs (homepage, repository, issues, changelog), and an author/contact
  email. README gains a Contact section.

## [0.3.0] - 2026-06-05

### Added
- **Single-extruder mode** (CLI + web GUI). For printers without an MMU /
  toolchanger, colors are stacked by height into a terraced relief — a base
  plate, then each color raised one step higher — printable on one nozzle with an
  `M600` filament change between bands. Export produces one watertight terraced
  STL plus a filament-swap schedule (Z height + layer per swap, snapped to the
  layer height), a manifest, and a preview.
  - CLI: `colorplate logo.svg --single-extruder [--base --step --layer-height]`.
  - GUI: a Printer toggle (Multi-material ⟷ Single extruder) with a live 3D
    relief preview and a reorderable base→top color stack
    (`POST /api/stack3d`, `POST /api/generate-stack`).
- Full test suite (54 tests) covering the core pipeline (raster loading,
  detection/quantization, classification, mesh building, end-to-end plate
  generation), the CLI, the web service + HTTP API, single-extruder geometry +
  export, and analytics (including the IP-hashing privacy guarantee), run in CI
  on Python 3.10 & 3.12.

### Changed
- Migrate the web server's startup hook from the deprecated FastAPI
  `@app.on_event("startup")` to a `lifespan` context manager.

### Fixed
- Results sheet now fully covers the controls column when they're taller than the
  viewport (the column no longer scrolls behind the overlay).

## [0.2.0] - 2026-06-05

### Added
- **Real 3D preview** in the web GUI: a 2D/3D toggle on the print preview renders
  the actual layered geometry (one extruded mesh per color region plus the
  backing plate) with Three.js — drag to rotate, scroll or pinch to zoom,
  double-click or "Reset view" to recenter. Geometry is built from the same
  label map and `MeshBuilder` as STL export, so the preview matches what you
  print; filament reassignments recolor instantly client-side. Backed by a new
  `POST /api/mesh3d` endpoint. Degrades gracefully when WebGL is unavailable and
  honors `prefers-reduced-motion`.
- Test suite for the 3D geometry path (`build_mesh3d` and `/api/mesh3d`) and a
  CI workflow that runs `pytest` on every push and pull request (Python 3.10 &
  3.12).

## [0.1.0] - 2026-06-05

### Added
- Core pipeline: turn SVG/PNG artwork into layered, gap-free multicolor STL
  plates for face-down multi-material printing — extruded colored front shells
  plus an optional single-color backing plate, all sharing one origin.
- `colorplate` CLI: palette auto-detection from SVG fills/strokes, explicit
  named palettes (`--palette name=#hex,...`), raster quantization (`--colors`),
  and size/thickness/backing controls.
- `colorplate-web` browser GUI driving the **same** pipeline: drop a logo,
  detect colors, map each to a filament, preview the recolored art live, and
  download the generated STLs as a `.zip`.
- SQLite usage analytics with a token-protected `/stats` dashboard.
- Single-image Docker deploy (`Dockerfile`) and Render Blueprint (`render.yaml`);
  live at [colorplate.spoolr.io](https://colorplate.spoolr.io/).
- Graphical README with brand assets (hero banner, logo, pipeline graphic,
  GUI screenshots) and an MIT license.

[Unreleased]: https://github.com/kurenn/colorplate/compare/v0.7.2...HEAD
[0.7.2]: https://github.com/kurenn/colorplate/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/kurenn/colorplate/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/kurenn/colorplate/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/kurenn/colorplate/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/kurenn/colorplate/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/kurenn/colorplate/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/kurenn/colorplate/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/kurenn/colorplate/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/kurenn/colorplate/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/kurenn/colorplate/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/kurenn/colorplate/releases/tag/v0.1.0
