"""Face-down exports are mirrored in X; the face-up terrace is not.

The multi-material show face is z=0, on the build plate, so its geometry has to
read backwards from +z for the art to read normally once the print is turned
over. The art here is asymmetric on every count: a letter F near one corner of a
plate with one corner cut off, placed off-center on the canvas.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile

import cv2
import numpy as np
import pytest
import trimesh

from colorplate.config import Color, PlateConfig
from colorplate.mesh import MeshBuilder
from colorplate.pipeline import PlatePipeline
from colorplate.web import service

CANVAS = 240
PLATE = [(20, 20), (120, 20), (180, 80), (180, 180), (20, 180)]   # 160 x 160
LETTER_F = [(35, 35), (95, 35), (95, 55), (55, 55), (55, 80), (80, 80),
            (80, 100), (55, 100), (55, 150), (35, 150)]
DARK, GOLD = "#231F1D", "#F9CF26"
SIZE = 160.0                       # mm, so one canvas unit prints as ~1 mm
ASSIGNMENTS = [{"name": "Charcoal", "hex": DARK}, {"name": "Gold", "hex": GOLD}]

# X extent of the plate in mm: as drawn, and mirrored across the image width.
AS_DRAWN_X = (20.0, 180.0)
MIRRORED_X = (CANVAS - 180.0, CANVAS - 20.0)


def _points(poly) -> str:
    return " ".join("%d,%d" % p for p in poly)


SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d">'
    '<polygon points="%s" fill="%s"/><polygon points="%s" fill="%s"/></svg>'
    % (CANVAS, CANVAS, _points(PLATE), DARK, _points(LETTER_F), GOLD)
)


@pytest.fixture(scope="module")
def svg_path(tmp_path_factory):
    p = tmp_path_factory.mktemp("mirror_svg") / "f.svg"
    p.write_text(SVG)
    return str(p)


@pytest.fixture()
def session(svg_path, tmp_path):
    s, _ = service.load_session("mirror", "f.svg", svg_path, str(tmp_path), max_colors=2)
    assert [h.upper() for h in s.detected] == [DARK, GOLD]   # plate, then F
    return s


# -- drawn projection ---------------------------------------------------------
PX = 320


def _project(triangles, lo, hi) -> np.ndarray:
    """Top view (seen from +z) of triangles, stretched over the XY box lo..hi."""
    xy = (np.asarray(triangles)[:, :, :2] - lo[:2]) / (hi[:2] - lo[:2]) * (PX - 1)
    xy[:, :, 1] = (PX - 1) - xy[:, :, 1]
    img = np.zeros((PX, PX), "uint8")
    for tri in np.round(xy).astype(np.int32):
        cv2.fillConvexPoly(img, tri, 1)
    return img.astype(bool)


def _art(poly) -> np.ndarray:
    """A source-art polygon on the same grid, cropped to the plate."""
    pts = (np.array(poly) - 20) / 160 * (PX - 1)
    img = np.zeros((PX, PX), "uint8")
    cv2.fillPoly(img, [np.round(pts).astype(np.int32)], 1)
    return img.astype(bool)


F_ART = _art(LETTER_F)
PLATE_ART = _art(PLATE)


def _iou(a, b) -> float:
    return (a & b).sum() / (a | b).sum()


def _assert_orientation(f_mesh, plate_bounds, mirrored: bool, triangles=None):
    """The F must match the source art (or its mirror image) and sit on the
    matching side of the image."""
    lo, hi = np.asarray(plate_bounds, float)
    drawn = _project(f_mesh.triangles if triangles is None else triangles, lo, hi)
    want, other = (F_ART[:, ::-1], F_ART) if mirrored else (F_ART, F_ART[:, ::-1])
    assert _iou(drawn, want) > 0.9
    assert _iou(drawn, other) < 0.2
    assert (lo[0], hi[0]) == pytest.approx(MIRRORED_X if mirrored else AS_DRAWN_X, abs=1.5)


def _assert_solid(mesh):
    assert mesh.is_watertight
    assert mesh.is_winding_consistent
    assert mesh.volume > 0
    top = mesh.triangles[:, :, 2].min(axis=1) > mesh.bounds[1][2] - 1e-3
    bottom = mesh.triangles[:, :, 2].max(axis=1) < mesh.bounds[0][2] + 1e-3
    assert (mesh.face_normals[top, 2] > 0.99).all()
    assert (mesh.face_normals[bottom, 2] < -0.99).all()


def _top_faces(mesh):
    return mesh.triangles[mesh.triangles[:, :, 2].min(axis=1) > mesh.bounds[1][2] - 1e-3]


def _read_3mf(path) -> dict:
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    out = {}
    for obj in root.iterfind("m:resources/m:object", ns):
        if obj.find("m:mesh", ns) is None:
            continue
        v = [[float(e.get(k)) for k in "xyz"]
             for e in obj.iterfind("m:mesh/m:vertices/m:vertex", ns)]
        f = [[int(e.get(k)) for k in ("v1", "v2", "v3")]
             for e in obj.iterfind("m:mesh/m:triangles/m:triangle", ns)]
        # STL-style vertex merge so watertightness can be judged
        out[obj.get("name")] = trimesh.Trimesh(vertices=v, faces=f)
    return out


def _from_payload(geom):
    return trimesh.Trimesh(
        vertices=np.asarray(geom["positions"], float).reshape(-1, 3),
        faces=np.asarray(geom["indices"]).reshape(-1, 3))


def _generate(session):
    service.generate(session, ASSIGNMENTS, size_mm=SIZE, front_mm=1.0,
                     back_mm=2.0, backing_hex=DARK)
    return {part: trimesh.load("%s/f_%s.stl" % (session.out_dir, part))
            for part in ("charcoal", "gold", "backing")}


# -- face-down paths: mirrored ------------------------------------------------
def test_generate_stls_are_mirrored(session):
    stl = _generate(session)
    _assert_orientation(stl["gold"], stl["backing"].bounds, mirrored=True)
    for mesh in stl.values():                  # charcoal has an F-shaped hole
        _assert_solid(mesh)


def test_generate_3mf_vertices_are_mirrored(session):
    _generate(session)
    parts = _read_3mf("%s/f_colorplate.3mf" % session.out_dir)
    _assert_orientation(parts["f_gold"], parts["f_backing"].bounds, mirrored=True)
    for mesh in parts.values():
        _assert_solid(mesh)


@pytest.mark.parametrize("source", ["stl", "3mf"])
def test_generate_colors_and_backing_share_footprint(session, source):
    parts = _generate(session)
    if source == "3mf":
        named = _read_3mf("%s/f_colorplate.3mf" % session.out_dir)
        parts = {part: named["f_" + part] for part in parts}
    colors = trimesh.util.concatenate([parts["charcoal"], parts["gold"]])
    lo, hi = parts["backing"].bounds
    assert colors.bounds[:, :2] == pytest.approx(parts["backing"].bounds[:, :2], abs=0.5)
    backing = _project(parts["backing"].triangles, lo, hi)
    assert _iou(_project(colors.triangles, lo, hi), backing) > 0.97
    assert _iou(backing, PLATE_ART[:, ::-1]) > 0.97      # cut corner swapped sides


def test_build_mesh3d_matches_generate(session):
    out = service.build_mesh3d(session, size_mm=SIZE, front_mm=1.0, back_mm=2.0)
    gold = _from_payload(out["regions"][1]["geometry"])
    backing = _from_payload(out["backing"])
    _assert_orientation(gold, backing.bounds, mirrored=True)
    stl = _generate(session)
    assert gold.bounds == pytest.approx(stl["gold"].bounds, abs=1e-2)
    assert backing.bounds == pytest.approx(stl["backing"].bounds, abs=1e-2)


def test_pipeline_run_is_mirrored(svg_path, tmp_path):
    cfg = PlateConfig(size_mm=SIZE, backing_color="c0", raster_px=1000,
                      palette=[Color.from_hex("c0", DARK), Color.from_hex("c1", GOLD)])
    res = PlatePipeline(cfg).run(svg_path, str(tmp_path))
    meshes = {name: trimesh.load(path) for name, path in res.files.items()}
    _assert_orientation(meshes["c1"], meshes["backing"].bounds, mirrored=True)
    assert meshes["c0"].bounds[:, :2] == pytest.approx(
        meshes["backing"].bounds[:, :2], abs=0.5)
    for mesh in meshes.values():
        _assert_solid(mesh)


# -- face-up terrace: as drawn ------------------------------------------------
def test_run_stack_is_not_mirrored(svg_path, tmp_path):
    cfg = PlateConfig(size_mm=SIZE, raster_px=1000,
                      palette=[Color.from_hex("c0", DARK), Color.from_hex("c1", GOLD)])
    res = PlatePipeline(cfg).run_stack(svg_path, str(tmp_path), base_mm=0.8,
                                       step_mm=0.6, layer_mm=0.2)
    solid = trimesh.load(res.stl)
    _assert_orientation(solid, solid.bounds, mirrored=False, triangles=_top_faces(solid))


def test_generate_stack_is_not_mirrored(session):
    service.generate_stack(session, ASSIGNMENTS, [DARK, GOLD], size_mm=SIZE,
                           base_mm=0.8, step_mm=0.6, layer_mm=0.2)
    solid = trimesh.load("%s/f_stack.stl" % session.out_dir)
    _assert_orientation(solid, solid.bounds, mirrored=False, triangles=_top_faces(solid))


def test_build_stack3d_is_not_mirrored(session):
    out = service.build_stack3d(session, assignments=[DARK, GOLD], order=[DARK, GOLD],
                                size_mm=SIZE, base_mm=0.8, step_mm=0.6, layer_mm=0.2)
    base, top = (_from_payload(r["geometry"]) for r in out["regions"])
    _assert_orientation(top, base.bounds, mirrored=False)


# -- the builder itself -------------------------------------------------------
def test_mirrored_mesh_with_hole_stays_a_positive_solid():
    mask = np.zeros((60, 100), bool)
    mask[10:50, 5:45] = True
    mask[20:30, 10:20] = False                 # off-center hole
    plain = MeshBuilder(scale=1.0).build(mask, thickness=2.0)
    mirrored = MeshBuilder(scale=1.0, mirror_x=True).build(mask, thickness=2.0)
    _assert_solid(mirrored)
    assert mirrored.volume == pytest.approx(plain.volume)
    assert mirrored.bounds[:, 0] == pytest.approx(100 - plain.bounds[::-1, 0])
    assert mirrored.bounds[:, 1:] == pytest.approx(plain.bounds[:, 1:])
    # the hole moved with the shape: the projected area centroid is mirrored too
    def cx(m):
        top = m.face_normals[:, 2] > 0.99
        return np.average(m.triangles_center[top, 0], weights=m.area_faces[top])
    assert cx(mirrored) == pytest.approx(100 - cx(plain))
