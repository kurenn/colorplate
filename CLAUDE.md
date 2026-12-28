# ColorPlate

Turns SVG or raster artwork into layered multicolor STL plates for face-down
3D printing. It ships as a PyPI package with a CLI (`colorplate`) and a browser
GUI (`colorplate-web`), and the GUI is hosted at https://colorplate.spoolr.io/.
MIT licensed.

## Stack & entry points

- Python >= 3.10. CI tests 3.10 and 3.12; the Docker image uses 3.12.
- Native libraries: Cairo (`libcairo2`) for SVG input, plus `libglib2.0-0` and
  `libgl1` for OpenCV on slim Debian images.
- CLI: `colorplate/cli.py` -> `PlatePipeline` in `colorplate/pipeline.py`
  (`run` for multi-material, `run_stack` for single-extruder).
- Web: `colorplate/web/server.py` (FastAPI routes) -> `colorplate/web/service.py`
  (sessions, detection, previews, export). Usage stats: `colorplate/web/analytics.py`.
- Shared stages: `raster.py` -> `classify.py` (CLI only) -> `mesh.py`, plus
  `stack.py` and `printability.py`.
- Front end: `colorplate/web/static/`, plain React and Three.js loaded from a CDN
  and compiled in the browser by Babel. There is no build step and no npm.

## Commands

Run these inside a virtualenv.

| Task | Command |
|---|---|
| install | `pip install -e ".[web,test,auto]"` |
| test (the only CI gate) | `pytest` |
| run the GUI | `colorplate-web --no-browser` (http://127.0.0.1:8000; add `--reload` for development) |
| run the CLI | `colorplate logo.svg -o out/ --backing-color c0` |
| container | `docker build -t colorplate .` then `docker run -p 8000:8000 colorplate` |
| lint/format | none configured |

## Conventions

- **The CLI and the web app export separately.** They share the loader, mesh
  builder, stack and printability code, but `pipeline.py` and `web/service.py`
  each have their own color detection and export code. Changes to shared helpers
  can affect both paths; changes to `pipeline.py` or `web/service.py` affect only
  their own path. Decide on purpose whether both need a change.
- The web preview, 3D view and export must keep using the same label map
  (`Session.labels`). See `docs/decisions.md`.
- Color assignment gives every pixel of the design exactly one color, so the
  regions have no gaps or overlaps. Meshing then simplifies outlines and drops
  islands below `min_area_mm2`.
- The filament presets and color math exist twice: `web/service.py` (the
  authoritative copy) and `web/static/emblem.jsx`. Change both together.
- Front-end files share code through `window`, and `index.html` loads them in
  order. A new `.jsx` file needs its own script tag before the files that use it.
- `scikit-learn` is optional (the `auto` extra). Import it only where it is used.
- No test covers the front end. Check UI changes in a real browser.
- Tests build their own small artwork in `tests/conftest.py`; keep them free of
  external files.
- User-visible changes get a line under `[Unreleased]` in `CHANGELOG.md`.

## Shipping

- **Merging to `main` starts a production deploy** (`autoDeploy: true` in
  `render.yaml`). GitHub does not require green CI on `main`, so check it
  yourself before merging. See deploys with
  `gh api repos/kurenn/colorplate/deployments`.
- Releases are separate: a `v*` tag starts the GitHub and GHCR release jobs, and
  the PyPI job when publishing is enabled. Follow `RELEASING.md`. The site can
  therefore be ahead of the latest release.
- Keep the service at one instance. Sessions live in memory, the oldest are
  evicted, and their temporary files go with them.

## Critical / security paths

- `web/server.py`: `/api/detect` accepts files from anyone, `_safe_artifact`
  blocks path traversal on downloads, and `stats_view` guards `/stats` with
  `COLORPLATE_STATS_TOKEN` (open when the variable is unset).
- `web/analytics.py`: never record artwork, filenames or raw IPs.
  Keep `COLORPLATE_SALT` the same: after a change, returning visitors count
  again as new.
- `_write_3mf` and `_paint_color_code` in `web/service.py`: the codes follow
  Bambu/Orca's own format. The tests don't open files in a slicer, so check any
  change there in a real one.
- `.github/workflows/release.yml`: publishes to PyPI through Trusted Publishing.

## Context pointers

- Decisions: `docs/decisions.md`
- Dev-loop learnings: `docs/dev-loop-learnings/` (format and retrieval in its `README.md`)
- This is the only agent context file in the repo.
