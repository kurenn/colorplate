"""Single-extruder ("filament swap") geometry + export.

Covers the terraced band-slab model, the layer-snapped swap schedule, the union
that merges the slabs, the CLI export, the `generate_stack` export (one terraced
STL + schedule + manifest + zip), plus the `/api/generate-stack` endpoint.
"""
from __future__ import annotations

import json
import os
import re
import zipfile

import pytest
import trimesh

from colorplate import cli
from colorplate.stack import merge_terrace
from colorplate.web import server, service


def _assignments_and_order(payload):
    assignments = [{"name": r["filament"]["name"], "hex": r["filament"]["hex"]}
                   for r in payload["regions"]]
    order = []
    for a in assignments:
        if a["hex"] not in order:
            order.append(a["hex"])
    return assignments, order


def _overlapping_cubes():
    """Two side-2 cubes offset 1 along X: they enclose 12 once unioned, and 16
    when their shells are only concatenated."""
    a = trimesh.creation.box(extents=(2, 2, 2))
    b = a.copy()
    b.apply_translation((1, 0, 0))
    return [a, b]


# ---------------------------------------------------------------------------
# Layer snapping + swap schedule
# ---------------------------------------------------------------------------
def test_snap_to_layer():
    assert service._snap(0.8, 0.2) == pytest.approx(0.8)
    assert service._snap(0.75, 0.2) == pytest.approx(0.8)     # nearest layer
    assert service._snap(0.05, 0.2) == pytest.approx(0.2)     # min one layer


def test_swap_bands_layers_and_heights():
    order = ["#231F1D", "#F9CF26", "#ED4324", "#F4F4F4"]
    bands = service._swap_bands(order, base_mm=0.8, step_mm=0.6, layer_mm=0.2)
    assert [b["action"] for b in bands] == ["start", "swap", "swap", "swap"]
    assert [b["z0"] for b in bands] == [0.0, 0.8, 1.4, 2.0]
    assert [b["layer"] for b in bands] == [1, 5, 8, 11]       # z/layer + 1


# ---------------------------------------------------------------------------
# Band-slab geometry
# ---------------------------------------------------------------------------
def test_stack_slabs_are_nested_from_base(sample_session):
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    assign_hex = [a["hex"] for a in assignments]
    slabs, total = service._stack_slabs(session, assign_hex, order,
                                        size_mm=120, base_mm=0.8, step_mm=0.6)
    assert len(slabs) == len(order)
    # band 0 is the full-silhouette base plate; every band has geometry here
    assert all(s["mesh"] is not None for s in slabs)
    # footprints shrink as you go up: base slab is the widest
    areas = [s["mesh"].area for s in slabs]
    assert areas[0] == max(areas)
    assert total == pytest.approx(0.8 + 3 * 0.6, abs=1e-6)


def test_build_stack3d_payload(sample_session):
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    assign_hex = [a["hex"] for a in assignments]
    out = service.build_stack3d(session, assignments=assign_hex, order=order,
                                size_mm=120, base_mm=0.8, step_mm=0.6, layer_mm=0.2)
    assert len(out["regions"]) == len(order)
    assert out["regions"][0]["color"] == order[0]            # base band carries its color
    assert out["backing"] is None                            # base is band 0, not a separate plate
    assert out["bbox"][2] == pytest.approx(0.0, abs=1e-6)
    assert out["bbox"][5] == pytest.approx(out["totalHeight"], abs=1e-2)
    assert len(out["bands"]) == len(order)


# ---------------------------------------------------------------------------
# Merging the slabs
# ---------------------------------------------------------------------------
def test_merge_terrace_unions_overlapping_slabs(monkeypatch):
    real_union = trimesh.boolean.union
    results = []

    def spy(meshes):
        results.append(real_union(meshes))
        return results[-1]

    monkeypatch.setattr(trimesh.boolean, "union", spy)
    solid = merge_terrace(_overlapping_cubes())

    assert len(results) == 1 and solid is results[0]         # not the fallback
    assert solid.is_watertight
    assert solid.body_count == 1
    assert solid.volume == pytest.approx(12.0, abs=1e-6)


def _union_raises(meshes):
    raise ValueError("No boolean backend")


@pytest.mark.parametrize("broken_union", [
    _union_raises,
    lambda meshes: None,
    lambda meshes: trimesh.Trimesh(),
], ids=["raises", "returns-none", "returns-empty"])
def test_merge_terrace_falls_back_to_concatenation(monkeypatch, broken_union):
    monkeypatch.setattr(trimesh.boolean, "union", broken_union)
    solid = merge_terrace(_overlapping_cubes())

    assert solid.body_count == 2
    assert solid.volume == pytest.approx(16.0, abs=1e-6)


def test_merge_terrace_without_meshes():
    assert merge_terrace([]) is None
    assert merge_terrace([None]) is None


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def test_cli_stack_export_is_one_solid(sample_svg_path, tmp_path):
    rc = cli.main([
        sample_svg_path, "-o", str(tmp_path),
        "--height", "100", "--raster-px", "600",
        "--palette", "dark=#231F1D,gold=#F9CF26,red=#ED4324,white=#F4F4F4",
        "--single-extruder", "--base", "0.8", "--step", "0.6", "--layer-height", "0.2",
    ])
    assert rc == 0

    stl = next(tmp_path.glob("*_stack.stl"))
    mesh = trimesh.load(stl)
    assert mesh.is_watertight
    assert mesh.body_count == 1
    assert mesh.bounds[0][2] == pytest.approx(0.0, abs=1e-3)
    assert mesh.bounds[1][2] == pytest.approx(2.6, abs=1e-2)
    man = json.loads((tmp_path / stl.name.replace("_stack.stl", "_manifest.json")).read_text())
    assert [b["layer"] for b in man["bands"]] == [1, 5, 8, 11]


def test_generate_stack_export(sample_session):
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    res = service.generate_stack(session, assignments, order,
                                 size_mm=120, base_mm=0.8, step_mm=0.6, layer_mm=0.2)

    names = [f["name"] for f in res["files"]]
    assert any(n.endswith("_stack.stl") for n in names)
    assert any(n.endswith("_swaps.txt") for n in names)
    assert any(n.endswith("_manifest.json") for n in names)
    assert res["totalHeight"] == pytest.approx(2.6, abs=1e-6)
    assert res["swaps"] == len(order) - 1

    # the single STL is one closed solid spanning 0..total height
    stl = next(n for n in names if n.endswith("_stack.stl"))
    mesh = trimesh.load(os.path.join(session.out_dir, stl))
    assert mesh.is_watertight
    assert mesh.body_count == 1
    assert mesh.bounds[0][2] == pytest.approx(0.0, abs=1e-3)
    assert mesh.bounds[1][2] == pytest.approx(2.6, abs=1e-2)

    # manifest is single-extruder with one band per color
    man = json.load(open(os.path.join(session.out_dir, stl.replace("_stack.stl", "_manifest.json"))))
    assert man["mode"] == "single-extruder"
    assert len(man["bands"]) == len(order)
    assert man["bands"][0]["action"] == "start"
    assert [b["layer"] for b in man["bands"]] == [1, 5, 8, 11]

    # zip bundles everything
    zpath = os.path.join(session.out_dir, res["zip"])
    with zipfile.ZipFile(zpath) as zf:
        members = zf.namelist()
    assert any(m.endswith("_stack.stl") for m in members)
    assert any(m.endswith("_swaps.txt") for m in members)


def _read_bundle(session, res, name):
    with zipfile.ZipFile(os.path.join(session.out_dir, res["model3mf"])) as zf:
        return zf.read(name).decode()


@pytest.mark.parametrize("layer,tops", [
    (0.04, [0.84, 1.44, 2.04]),
    (0.125, [0.875, 1.5, 2.125]),
    (0.2, [1.0, 1.6, 2.2]),
    (0.28, [1.12, 1.68, 2.24]),
])
def test_stack_bundle_swaps_at_the_first_layer_of_each_color(sample_session, layer, tops):
    """Slicers name a layer by its top, so the change belongs to the layer that
    ends one layer above the band boundary, not to the one that ends on it."""
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    res = service.generate_stack(session, assignments, order,
                                 size_mm=120, base_mm=0.8, step_mm=0.6, layer_mm=layer)
    xml = _read_bundle(session, res, "Metadata/custom_gcode_per_layer.xml")
    rows = re.findall(r'top_z="([^"]+)" type="2" extruder="(\d+)" color="([^"]+)"', xml)
    assert [float(z) for z, _, _ in rows] == pytest.approx(tops, abs=1e-6)
    assert [(e, c) for _, e, c in rows] == [("2", order[1]), ("3", order[2]), ("4", order[3])]


def test_stack_bundle_assigns_filaments_without_paint(sample_session):
    """Orca spreads painted faces into the layers below, which puts two filaments
    on one layer. Multi-material bundles keep the paint."""
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    res = service.generate_stack(session, assignments, order,
                                 size_mm=120, base_mm=0.8, step_mm=0.6, layer_mm=0.2)
    assert "paint_color" not in _read_bundle(session, res, "3D/3dmodel.model")
    parts = _read_bundle(session, res, "Metadata/model_settings.config").split("<part ")[1:]
    assert [re.search(r'key="extruder" value="(\d+)"', p)[1] for p in parts] == ["1", "2", "3", "4"]

    res = service.generate(session, assignments, size_mm=120, front_mm=1.0, back_mm=2.0,
                           backing_hex="#FFFFFF")
    assert "paint_color" in _read_bundle(session, res, "3D/3dmodel.model")


def test_stack_slabs_stay_out_of_the_layer_below(sample_session):
    """Slicers cut each layer at its middle, so a slab must stay clear of the
    middle of the thinnest layer the app accepts (0.02 mm down at 0.04 mm)."""
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    slabs, _ = service._stack_slabs(session, [a["hex"] for a in assignments], order, 120, 0.8, 0.6)
    for b, slab in enumerate(slabs[1:]):
        boundary = 0.8 + b * 0.6
        assert boundary - 0.015 < slab["mesh"].bounds[0][2] < boundary


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@pytest.fixture()
def client(sample_session):
    from fastapi.testclient import TestClient
    session, _ = sample_session
    server.store.put(session)
    return TestClient(server.app)


def test_api_generate_stack(client, sample_session):
    session, payload = sample_session
    assignments, order = _assignments_and_order(payload)
    resp = client.post("/api/generate-stack", json={
        "uploadId": session.id, "assignments": assignments, "order": order,
        "size": 120, "base": 0.8, "step": 0.6, "layer": 0.2,
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["swaps"] == len(order) - 1
    assert any(f["name"].endswith("_stack.stl") for f in data["files"])
    assert data["zip"].endswith(".zip")


def test_api_generate_stack_unknown_upload_404(client):
    resp = client.post("/api/generate-stack", json={
        "uploadId": "nope", "assignments": [], "order": [],
        "size": 120, "base": 0.8, "step": 0.6, "layer": 0.2,
    })
    assert resp.status_code == 404
