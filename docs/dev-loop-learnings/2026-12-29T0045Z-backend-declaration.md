### 2026-12-29 — A preinstalled backend hides a missing dependency declaration

**Context:** Checked on 2026-12-29 on Python 3.10 and 3.12 environments that
already held `manifold3d` 4.0.0, with the new stack-export tests added on top of
commit 5fc5f88 and `pyproject.toml` still unchanged.
`test_merge_terrace_unions_overlapping_slabs`, `test_cli_stack_export_is_one_solid`
and `test_generate_stack_export` passed while `pyproject.toml` did not declare
`manifold3d`. Only a direct read of `project.dependencies` with `tomllib` showed
the gap. With the import of `manifold3d` blocked, those three tests failed.
This entry supersedes the installation finding in
`2026-12-28T2339Z-stack-union-has-no-backend.md`: `manifold3d` is now a core
dependency.
**Tags:** dependency declaration, packaging, manifold3d, trimesh, boolean backend, union, body count
**Affected paths:** pyproject.toml, colorplate/stack.py, tests/test_stack_export.py
**Learning:** A passing geometry test says what the current environment can do,
not what the package asks an installer for. A backend installed by hand makes
both look the same.
**How to apply:** Check the declaration in `pyproject.toml` separately from the
geometry. Keep the body-count and volume assertions, since they catch the
concatenation fallback. Expect one body only from connected artwork: a sample of
two separate discs exported as two watertight bodies with the backend installed.
