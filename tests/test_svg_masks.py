"""Regression tests for SVG luminance masks."""
import base64
import io

import numpy as np
import pytest
from PIL import Image

from colorplate.raster import RasterLoader


def svg_file(tmp_path, body, size=100):
    path = tmp_path / 'art.svg'
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {size} {size}">{body}</svg>')
    return str(path)


def png_uri(array):
    buf = io.BytesIO()
    Image.fromarray(array.astype('uint8')).save(buf, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


def test_embedded_canva_images(tmp_path):
    art = np.full((100, 100, 3), (255, 0, 0), dtype='uint8')
    mask = np.zeros((100, 100, 3), dtype='uint8')
    mask[20:80, 20:80] = 255
    path = svg_file(tmp_path, f'''<defs><filter id="a"><feColorMatrix type="matrix" values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 1 0"/></filter><filter id="b"><feColorMatrix type="matrix" values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 1 0"/></filter><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100"><image width="100" height="100" xlink:href="{png_uri(mask)}" filter="url(#a)"/></mask></defs><image width="100" height="100" xlink:href="{png_uri(art)}" filter="url(#b)" mask="url(#m)"/>''')
    silhouette = RasterLoader(100).load(path).silhouette
    expected = np.zeros((100, 100), dtype=bool)
    expected[20:80, 20:80] = True
    assert np.array_equal(silhouette, expected)


@pytest.mark.parametrize('units', ['', 'maskUnits="userSpaceOnUse"'])
def test_black_hides_white_shows(tmp_path, units):
    path = svg_file(tmp_path, f'<defs><mask id="m" {units}><rect width="100" height="100" fill="white"/><rect width="50" height="100" fill="black"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    silhouette = RasterLoader(100).load(path).silhouette
    assert not silhouette[50, 25]
    assert silhouette[50, 75]


def test_gray_mask_half_alpha(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m"><rect width="100" height="100" fill="#808080"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    assert 126 <= RasterLoader(100)._render_svg(path)[50, 50, 3] <= 130


def test_premultiplied_color_mask(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m"><rect width="100" height="100" fill="red" opacity="0.5"/></mask></defs><rect width="100" height="100" fill="blue" mask="url(#m)"/>')
    assert 26 <= RasterLoader(100)._render_svg(path)[50, 50, 3] <= 28


def test_white_shape_on_transparency(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m"><circle cx="50" cy="50" r="30" fill="white"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    mask = RasterLoader(100).load(path).silhouette
    assert mask[50, 50] and not mask[0, 0]


@pytest.mark.parametrize('setting', ['mask-type="alpha"', 'style="mask-type: alpha"'])
def test_alpha_mask_preserves_alpha_behavior(tmp_path, setting):
    path = svg_file(tmp_path, f'<defs><mask id="m" {setting}><rect width="100" height="100" fill="black"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    assert RasterLoader(100)._render_svg(path)[50, 50, 3] == 255


def test_mask_uses_output_resolution(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m"><rect width="24" height="24" fill="black"/><circle cx="12" cy="12" r="9" fill="white"/></mask></defs><rect width="24" height="24" fill="red" mask="url(#m)"/>', size=24)
    mask = RasterLoader(1000).load(path).silhouette
    y, x = np.indices(mask.shape)
    distance = np.hypot(x + .5 - 500, y + .5 - 500)
    assert not np.any(mask[distance > 377])
    assert np.all(mask[distance < 373])


def test_huge_mask_region_keeps_circle_sharp(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m" maskUnits="userSpaceOnUse" x="-50000" y="-50000" width="100000" height="100000"><circle cx="50" cy="50" r="30" fill="white"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    mask = RasterLoader(1000).load(path).silhouette
    y, x = np.indices(mask.shape)
    distance = np.hypot(x + .5 - 500, y + .5 - 500)
    assert not np.any(mask[distance > 302])
    assert np.all(mask[distance < 298])


def test_offset_mask_region_is_clipped_correctly(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m" maskUnits="userSpaceOnUse" x="20" y="15" width="40" height="35"><rect x="0" y="0" width="100" height="100" fill="white"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    mask = RasterLoader(1000).load(path).silhouette
    assert mask[300, 400]
    assert not mask[100, 400] and not mask[300, 100]
    assert not mask[300, 650] and not mask[550, 400]


@pytest.mark.parametrize('resolution', [1000, 997])
def test_mask_on_rotated_group(tmp_path, resolution):
    path = svg_file(tmp_path, '<defs><mask id="m" maskUnits="userSpaceOnUse" x="-50000" y="-50000" width="100000" height="100000"><rect x="25" y="40" width="50" height="20" fill="white"/></mask></defs><g transform="rotate(30 50 50)" mask="url(#m)"><rect width="100" height="100" fill="red"/></g>')
    mask = RasterLoader(resolution).load(path).silhouette
    y, x = np.indices(mask.shape)
    dx, dy = (x + .5) * 100 / resolution - 50, (y + .5) * 100 / resolution - 50
    local_x = dx * np.cos(np.pi / 6) + dy * np.sin(np.pi / 6)
    local_y = -dx * np.sin(np.pi / 6) + dy * np.cos(np.pi / 6)
    inside = (np.abs(local_x) < 24.8) & (np.abs(local_y) < 9.8)
    outside = (np.abs(local_x) > 25.2) | (np.abs(local_y) > 10.2)
    assert np.all(mask[inside])
    assert not np.any(mask[outside])


@pytest.mark.parametrize('offset,visible', [((30, 40), True), ((200, 200), False)])
def test_mask_surface_offset_and_empty_intersection(offset, visible):
    import cairocffi as cairo
    from colorplate.svg_masks import _MaskContext

    source = cairo.ImageSurface(cairo.FORMAT_ARGB32, 20, 20)
    source_context = cairo.Context(source)
    source_context.set_source_rgb(1, 1, 1)
    source_context.paint()
    target = cairo.ImageSurface(cairo.FORMAT_ARGB32, 100, 100)
    context = cairo.Context(target)
    context.set_source_rgb(1, 0, 0)
    _MaskContext(context).mask_surface(source, *offset)
    target.flush()
    pixels = np.ndarray((100, 100), dtype=np.uint32, buffer=target.get_data(),
                        strides=(target.get_stride(), 4))
    assert bool(pixels[50, 40] >> 24) is visible
    assert not pixels[39, 40] and not pixels[50, 50]


@pytest.mark.parametrize('missing', ['SVGSurface', '_create_surface'])
def test_install_skips_incompatible_surface(monkeypatch, missing):
    import cairosvg.surface
    from colorplate.svg_masks import install
    def original(*args):
        pass
    monkeypatch.setattr(cairosvg.surface, 'paint_mask', original)
    if missing == 'SVGSurface':
        monkeypatch.delattr(cairosvg.surface, 'SVGSurface')
    else:
        monkeypatch.setattr(cairosvg.surface, 'SVGSurface', type('OldSurface', (), {}))
    install()
    assert cairosvg.surface.paint_mask is original
    if missing == '_create_surface':
        assert cairosvg.surface.SVGSurface.__name__ == 'OldSurface'


def test_nested_masks_and_two_masks(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="outer"><rect width="100" height="100" fill="white"/><rect width="25" height="100" fill="black"/></mask><mask id="inner"><rect width="100" height="100" fill="white"/><rect x="75" width="25" height="100" fill="black"/></mask></defs><g mask="url(#outer)"><rect width="100" height="100" fill="red" mask="url(#inner)"/></g>')
    mask = RasterLoader(100).load(path).silhouette
    assert not mask[50, 10] and mask[50, 50] and not mask[50, 90]


def test_local_image_is_blocked(tmp_path):
    Image.new('RGB', (4, 4), 'red').save(tmp_path / 'secret.png')
    path = svg_file(tmp_path, '<image width="100" height="100" xlink:href="secret.png"/>')
    assert RasterLoader(100)._render_svg(path)[50, 50, 3] == 0


def test_zero_size_mask_is_empty(tmp_path):
    path = svg_file(tmp_path, '<defs><mask id="m" width="0" height="0"><rect width="100" height="100" fill="white"/></mask></defs><rect width="100" height="100" fill="red" mask="url(#m)"/>')
    assert RasterLoader(100)._render_svg(path)[50, 50, 3] == 0


def test_missing_hook_keeps_svg_loading(tmp_path, monkeypatch):
    import cairosvg.surface
    from colorplate.svg_masks import install
    path = svg_file(tmp_path, '<rect width="100" height="100" fill="red"/>')
    monkeypatch.delattr(cairosvg.surface, 'paint_mask', raising=False)
    install()
    assert RasterLoader(100)._render_svg(path)[50, 50, 3] == 255


def test_install_is_idempotent():
    import cairosvg.surface
    from colorplate.svg_masks import install
    install()
    wrapper = cairosvg.surface.paint_mask
    install()
    assert cairosvg.surface.paint_mask is wrapper
