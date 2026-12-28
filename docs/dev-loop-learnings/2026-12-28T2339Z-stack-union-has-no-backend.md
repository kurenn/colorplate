### 2026-12-28 — The single-extruder STL merges only with a boolean backend installed

**Context:** Checked on 2026-12-28 at commit c9dd4a1 with a clean install of
`.[web,test,auto]`. `trimesh.boolean.union` raised "No boolean backend", so
`merge_terrace` fell back to concatenation. The sample from `tests/conftest.py`
exported as 4 overlapping bodies; with `manifold3d` available the same command
gave 1 body. `manifold3d` is not in `pyproject.toml`, the Dockerfile or the
packages CI installed for that commit.
**Tags:** single extruder, terrace, boolean, union, manifold3d, trimesh, watertight, STL
**Affected paths:** colorplate/stack.py, colorplate/pipeline.py, colorplate/web/service.py, pyproject.toml
**Learning:** `merge_terrace` needs a boolean backend that the project does not
install. Without one it falls back to concatenation, and the terraced STL holds
overlapping shells. The fallback is deliberate: the docstring says slicers union
overlapping shells anyway. The suite does not show which path ran:
trimesh reported the concatenated sample as watertight, and all 71 tests passed
with and without `manifold3d`.
**How to apply:** Don't assume a single solid when working on the terraced
export. For the sample, check the body count as well as watertightness, and
verify the union geometry separately.
Making the union reliable means shipping a boolean backend, which is a separate
decision.
