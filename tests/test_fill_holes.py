"""Fill enclosed areas: hole-filling the silhouette so blank spaces inside the
design (e.g. white letter interiors) become paintable regions.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from colorplate.config import PlateConfig
from colorplate.pipeline import PlatePipeline
from colorplate.raster import fill_enclosed
from colorplate.web import server, service


def test_fill_enclosed_fills_holes_not_border():
    sil = np.zeros((50, 50), bool)
    sil[10:40, 10:40] = True       # solid square
    sil[20:30, 20:30] = False      # an enclosed hole
    out = fill_enclosed(sil)
    assert out[25, 25]             # enclosed hole filled
    assert out[10:40, 10:40].all()
    assert not out[0, 0]           # outer (border-connected) background stays out


def _holed_session():
    """Black square frame around a white interior, on a white background — the
    interior is excluded by background detection until holes are filled."""
    h = w = 200
    rgb = np.full((h, w, 3), 255, int)
    sil = np.zeros((h, w), bool)
    sil[20:180, 20:180] = True
    sil[60:140, 60:140] = False    # white hole (interior)
    rgb[sil] = (10, 10, 10)        # black design
    rgb[60:140, 60:140] = (250, 250, 250)
    return service.Session(id="holed", filename="t.png", src_path="", out_dir="",
                           rgb=rgb, sil=sil, sil_raw=sil)


def _has_near_white(payload):
    return any(int(r["detected"][1:3], 16) > 200 for r in payload["regions"])


def test_detect_with_fill_adds_the_interior_region():
    sess = _holed_session()
    off = service.detect_from_path(sess, 4, fill_holes=False)
    on = service.detect_from_path(sess, 4, fill_holes=True)
    assert off["fillHoles"] is False and on["fillHoles"] is True
    assert not _has_near_white(off)        # interior missing without fill
    assert _has_near_white(on)             # interior surfaces as a paintable color


def test_detect_reports_enclosed_pct_for_nudge():
    sess = _holed_session()            # ~25% of the design is the enclosed hole
    rep = service.detect_from_path(sess, 4, fill_holes=False)
    assert rep["enclosedPct"] > 0.05   # significant -> the GUI shows the fill nudge
    # a solid design (no enclosed holes) reports ~0
    h = w = 100
    solid = np.zeros((h, w), bool); solid[20:80, 20:80] = True
    s2 = service.Session(id="s", filename="x.png", src_path="", out_dir="",
                         rgb=np.zeros((h, w, 3), int), sil=solid, sil_raw=solid)
    assert service.detect_from_path(s2, 4, fill_holes=False)["enclosedPct"] == 0.0


def test_api_redetect_fill_holes(sample_session):
    from fastapi.testclient import TestClient
    sess = _holed_session()
    server.store.put(sess)
    client = TestClient(server.app)
    off = client.post("/api/redetect", json={"uploadId": sess.id, "maxColors": 4, "fillHoles": False})
    on = client.post("/api/redetect", json={"uploadId": sess.id, "maxColors": 4, "fillHoles": True})
    assert off.status_code == 200 and on.status_code == 200
    assert len(on.json()["regions"]) > len(off.json()["regions"])


def test_cli_pipeline_fill_holes(tmp_path):
    a = np.full((200, 200, 3), 255, np.uint8)
    a[40:160, 40:160] = (10, 10, 10)       # black square
    a[80:120, 80:120] = (255, 255, 255)    # enclosed white hole
    p = tmp_path / "holed.png"
    Image.fromarray(a).save(p)

    off = PlatePipeline(PlateConfig(size_mm=100, raster_px=400, fill_holes=False)).run(
        str(p), str(tmp_path / "off"))
    on = PlatePipeline(PlateConfig(size_mm=100, raster_px=400, fill_holes=True)).run(
        str(p), str(tmp_path / "on"))
    assert len(on.files) > len(off.files)  # the white interior becomes its own color


STAMP_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
  <path fill="#0000f2" fill-rule="evenodd"
        d="M100 5a95 95 0 1 0 0.01 0zM100 25a75 75 0 1 0 0.01 0z"/>
  <rect x="80" y="80" width="40" height="40" fill="#0000f2"/>
</svg>"""


def test_transparent_holes_fill_as_white(tmp_path):
    """A single-color design on a transparent background (e.g. a blue stamp
    ring): filled holes must become a white region, not black."""
    from colorplate.raster import RasterLoader

    p = tmp_path / "stamp.svg"
    p.write_text(STAMP_SVG)
    raw = RasterLoader(200).load(str(p))
    filled = RasterLoader(200).load(str(p), fill_holes=True)
    holes = filled.silhouette & ~raw.silhouette
    assert holes.sum() > 1000
    px = filled.rgb[holes]
    assert (px.min(axis=1) > 100).all()          # nothing dark: not cairo's (0,0,0)
    assert (px.min(axis=1) >= 250).mean() > 0.9  # interior is white (edges antialias)

    session, payload = service.load_session(
        "stamp", "stamp.svg", str(p), str(tmp_path), max_colors=4, fill_holes=True)
    detected = {r["detected"] for r in payload["regions"]}
    assert "#000000" not in detected
    assert _has_near_white(payload)


def test_fill_bridges_small_gaps_in_outline():
    """A ring with a hairline break (distressed stamp edge) still encloses its
    inside; a wide opening (a real 'C' shape) does not."""
    yy, xx = np.mgrid[:400, :400]
    d = np.hypot(yy - 200, xx - 200)
    ring = (d > 150) & (d < 170)
    hair = ring.copy()
    hair[190:192, 340:] = False          # 2px break through the ring
    assert fill_enclosed(hair)[200, 200]
    wide = ring.copy()
    wide[150:250, 300:] = False          # 100px opening: genuinely open
    assert not fill_enclosed(wide)[200, 200]
