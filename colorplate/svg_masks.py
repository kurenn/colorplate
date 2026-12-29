"""Work around CairoSVG's alpha-only SVG masks with luminance masks.

Remove this adapter when CairoSVG supports SVG luminance masks itself. CairoSVG
still owns mask rendering and URL fetching; this only converts its mask surface.
"""
from __future__ import annotations

import math
import threading

import numpy as np


_MAX_SIDE = 4096
_MAX_KEPT_SIDE = 2048
_MAX_KEPT_PIXELS = 64_000_000
_render_budget = threading.local()


class _MaskContext:
    def __init__(self, context):
        self._context = context

    def __getattr__(self, name):
        return getattr(self._context, name)

    def mask_surface(self, mask, x=0, y=0):
        import cairocffi as cairo

        # CairoSVG's mask is a vector surface. Its recording extents retain
        # fractional bounds, unlike Cairo's rounded clip extents.
        # Replay at output scale, not the viewBox resolution.
        mask.flush()
        if isinstance(mask, cairo.RecordingSurface) and mask.get_extents() is not None:
            mx0, my0, mw, mh = mask.get_extents()
            mx1, my1 = mx0 + mw, my0 + mh
        else:
            mx0, my0, mx1, my1 = cairo.Context(mask).clip_extents()
        matrix = self._context.get_matrix()
        sx = math.hypot(matrix.xx, matrix.yx)
        sy = math.hypot(matrix.xy, matrix.yy)
        cx0, cy0, cx1, cy1 = self._context.clip_extents()
        if not all(math.isfinite(v) for v in
                   (mx0, my0, mx1, my1, cx0, cy0, cx1, cy1, x, y, sx, sy)):
            return
        if sx <= 0 or sy <= 0:
            return
        # Both clips are in the target user space after accounting for the
        # mask-surface offset. Pad by a device pixel for filtered edge samples,
        # but never extend beyond the original mask bounds.
        x0 = max(mx0, cx0 - x - 1 / sx)
        y0 = max(my0, cy0 - y - 1 / sy)
        x1 = min(mx1, cx1 - x + 1 / sx)
        y1 = min(my1, cy1 - y + 1 / sy)
        width, height = x1 - x0, y1 - y0
        if width <= 0 or height <= 0:
            return
        # Integer upsampling avoids magnifying fixed-point rounding at distant
        # recording-surface origins; the cap below still bounds allocations.
        if sx >= 1:
            sx = math.ceil(sx - 1e-9)
        if sy >= 1:
            sy = math.ceil(sy - 1e-9)
        kept = not isinstance(self._context.get_group_target(), cairo.ImageSurface)
        max_side = min(_MAX_SIDE, _MAX_KEPT_SIDE) if kept else _MAX_SIDE
        scale = min(1.0, max_side / (width * sx), max_side / (height * sy))
        pixel_width = max(1, min(max_side, math.ceil(width * sx * scale)))
        pixel_height = max(1, min(max_side, math.ceil(height * sy * scale)))
        if kept:
            total = getattr(_render_budget, 'pixels', 0) + pixel_width * pixel_height
            if total > _MAX_KEPT_PIXELS:
                raise ValueError('SVG masks are too large to render')
            _render_budget.pixels = total
        sx, sy = sx * scale, sy * scale
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, pixel_width, pixel_height)
        ctx = cairo.Context(image)
        ctx.scale(sx, sy)
        ctx.translate(-x0, -y0)
        ctx.set_source_surface(mask)
        ctx.paint()
        image.flush()

        # Native-endian ARGB32 words contain premultiplied RGB; their weighted
        # sum is already luminance times alpha, without an unpremultiplication.
        pixels = np.ndarray((pixel_height, pixel_width), dtype=np.uint32,
                            buffer=image.get_data(), strides=(image.get_stride(), 4))
        # Work in short strips to avoid multiple full-size RGB arrays.
        for start in range(0, pixel_height, 64):
            block = pixels[start:start + 64]
            alpha = np.zeros_like(block)
            channel = np.empty_like(block)
            for shift, weight in ((16, 2126), (8, 7152), (0, 722)):
                np.right_shift(block, shift, out=channel)
                np.bitwise_and(channel, 255, out=channel)
                np.multiply(channel, weight, out=channel)
                np.add(alpha, channel, out=alpha)
            np.add(alpha, 5000, out=alpha)
            np.floor_divide(alpha, 10000, out=alpha)
            np.left_shift(alpha, 24, out=block)
        image.mark_dirty()
        pattern = cairo.SurfacePattern(image)
        pattern.set_matrix(cairo.Matrix(sx, 0, 0, sy, 0, 0))
        # Bilinear filtering must not spread coverage beyond the mask bounds.
        path = self._context.copy_path()
        self._context.save()
        try:
            self._context.new_path()
            self._context.rectangle(x + mx0, y + my0, mx1 - mx0, my1 - my0)
            self._context.clip()
            self._context.translate(x + x0, y + y0)
            self._context.mask(pattern)
        finally:
            self._context.restore()
            self._context.new_path()
            self._context.append_path(path)


def install():
    """Reset this thread's render budget and install the hook once if available."""
    _render_budget.pixels = 0
    import cairosvg.surface

    surface_module = cairosvg.surface
    original = getattr(surface_module, 'paint_mask', None)
    if original is None or getattr(original, '_colorplate_luminance', False):
        return

    # SVG surfaces used as sources are rasterized by Cairo at their own small
    # dimensions. A bounded recording surface preserves vectors until replay.
    import cairocffi as cairo
    svg_surface = getattr(surface_module, 'SVGSurface', None)
    if svg_surface is None or not callable(getattr(svg_surface, '_create_surface', None)):
        return

    class MaskRecordingSurface(svg_surface):
        def __init__(self, tree, output, dpi, parent_surface=None, *args, **kwargs):
            self._is_mask = parent_surface is not None and any(
                tree is item for item in parent_surface.masks.values())
            super().__init__(tree, output, dpi, parent_surface, *args, **kwargs)

        def _create_surface(self, width, height):
            if not self._is_mask:
                return super()._create_surface(width, height)
            return (cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA,
                                           (0, 0, width, height)), width, height)

    surface_module.SVGSurface = MaskRecordingSurface

    def paint_mask(surface, node, name, opacity):
        mask = surface.masks[name]
        from cairosvg.helpers import size
        for dimension, axis in (('width', 'x'), ('height', 'y')):
            if dimension in mask and size(surface, mask[dimension], axis) <= 0:
                return
        if mask.get('mask-type', '').strip().lower() == 'alpha':
            return original(surface, node, name, opacity)
        context = surface.context
        surface.context = _MaskContext(context)
        try:
            return original(surface, node, name, opacity)
        finally:
            surface.context = context

    paint_mask._colorplate_luminance = True
    surface_module.paint_mask = paint_mask
