"""PlatePipeline end-to-end: SVG -> per-color STLs + backing + preview +
manifest, all watertight and gap-free.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pytest
import trimesh

from colorplate.classify import Classifier
from colorplate.config import Color, PlateConfig
from colorplate.mesh import MeshBuilder
from colorplate.pipeline import PlatePipeline

_PALETTE = [
    Color.from_hex("c0", "#231F1D"),
    Color.from_hex("c1", "#F9CF26"),
    Color.from_hex("c2", "#ED4324"),
    Color.from_hex("c3", "#F4F4F4"),
]


def test_pipeline_svg_end_to_end(sample_svg_path, tmp_path, monkeypatch):
    calls = []
    silhouettes = []
    classify = Classifier.classify
    build_backing = MeshBuilder.build_backing

    def record_classification(self, raster):
        regions = classify(self, raster)
        silhouettes.append(regions.silhouette)
        return regions

    def record_backing(self, mask, front, back):
        calls.append((mask, front, back))
        return build_backing(self, mask, front, back)

    monkeypatch.setattr(Classifier, "classify", record_classification)
    monkeypatch.setattr(MeshBuilder, "build_backing", record_backing)
    cfg = PlateConfig(size_mm=120, front_mm=1.0, back_mm=2.0,
                      backing_color="c0", raster_px=600, palette=_PALETTE)
    res = PlatePipeline(cfg).run(sample_svg_path, str(tmp_path))

    # a backing plate plus at least a couple of color shells
    assert "backing" in res.files
    assert len([n for n in res.files if n != "backing"]) >= 2
    assert res.gap_px == 0

    # every exported STL exists and is a watertight solid
    for path in res.files.values():
        assert os.path.exists(path)
        mesh = trimesh.load(path)
        assert mesh.is_watertight
        assert mesh.volume > 0

    # backing overlaps the front shell without increasing total height
    backing = trimesh.load(res.files["backing"])
    assert backing.bounds[:, 2] == pytest.approx([0.98, 3.0], abs=1e-6)
    assert len(calls) == len(silhouettes) == 1
    assert calls[0][0] is silhouettes[0]
    assert calls[0][1:] == (1.0, 2.0)

    # manifest is valid and self-consistent
    man = json.load(open(res.manifest))
    assert man["size_mm"] == 120 and man["front_mm"] == 1.0 and man["back_mm"] == 2.0
    assert man["backing"] is not None
    assert {c["stl"] for c in man["colors"]} <= {os.path.basename(p) for p in res.files.values()}
    assert os.path.exists(res.preview)


def test_pipeline_front_shells_and_manifest(sample_svg_path, tmp_path):
    cfg = PlateConfig(size_mm=120, front_mm=1.0, back_mm=2.0,
                      backing_color="c0", raster_px=600, palette=_PALETTE)
    res = PlatePipeline(cfg).run(sample_svg_path, str(tmp_path))
    shells = [path for name, path in res.files.items() if name != "backing"]
    assert shells
    for path in shells:
        assert trimesh.load(path).bounds[:, 2] == pytest.approx([0, 1], abs=1e-6)
    man = json.load(open(res.manifest))
    assert man["front_mm"] == 1.0 and man["back_mm"] == 2.0
    assert man["backing"] is not None


@pytest.mark.parametrize("front,back,expected", [
    (1.0, 2.0, (0.98, 3.0)),
    (0.2, 0.4, (0.18, 0.6)),
    (2.0, 3.0, (1.98, 5.0)),
    (0.4334, 1.0, (0.4134, 1.4334)),
    (0.03, 0.4, (0.015, 0.43)),
    (2.0, 0.03, (1.985, 2.03)),
])
def test_backing_overlap_bounds(front, back, expected):
    mask = np.ones((10, 10), dtype=bool)
    mesh = MeshBuilder(1.0).build_backing(mask, front, back)
    assert mesh.bounds[:, 2] == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize("front,layer", [(1.0, 0.2), (1.0, 0.1), (0.96, 0.12), (0.96, 0.08)])
def test_backing_stays_out_of_the_color_layers(front, layer):
    """Slicers cut each layer at its middle. The backing must start above the
    middle of the last color layer, or it replaces that layer's colors."""
    mesh = MeshBuilder(1.0).build_backing(np.ones((10, 10), dtype=bool), front, 2.0)
    assert front - layer / 2 < mesh.bounds[0, 2] < front


def test_pipeline_no_backing_when_unset(sample_svg_path, tmp_path):
    cfg = PlateConfig(size_mm=100, backing_color=None, raster_px=500, palette=_PALETTE)
    res = PlatePipeline(cfg).run(sample_svg_path, str(tmp_path))
    assert "backing" not in res.files
    assert not list(tmp_path.glob("*_backing.stl"))
    assert json.load(open(res.manifest))["backing"] is None
