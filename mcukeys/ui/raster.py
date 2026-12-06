"""Anti-aliased raster surfaces for the canvas-drawn Material widgets.

Tk's canvas primitives (arcs, ovals, lines) are not anti-aliased, which leaves
the rounded Material 3 shapes looking stepped.  This module paints the same
shapes into an RGB pixel buffer at sub-pixel resolution and hands the result to
Tk as a small PNG-backed ``PhotoImage`` whose edges fade smoothly into the
background.

Every image is composited over an opaque background colour, so no alpha channel
is needed and the shapes blend into the surface they sit on.  Results are cached
by their draw arguments, which keeps hover and pressed states free once they
have been shown once.  Only the standard library is used.
"""

from __future__ import annotations

import base64
import math
import struct
import tkinter as tk
import zlib
from array import array
from collections.abc import Callable

from .theme import hex_to_rgb

# Sub-samples used for the vertical anti-aliasing of filled shapes.
_SUBSAMPLES = 4
# Sub-samples per axis used when stroking lines.
_STROKE_SAMPLES = 3
_CACHE_LIMIT = 512

_cache: dict[tuple, tk.PhotoImage] = {}


def _rgb(color: str) -> tuple[int, int, int]:
    return hex_to_rgb(color)


def clear_cache() -> None:
    """Drop every cached image (used when the palette is regenerated)."""
    _cache.clear()


def _png(width: int, height: int, rows: list[bytes]) -> bytes:
    raw = bytearray()
    for row in rows:
        raw.append(0)
        raw += row

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


def _store(key: tuple, image: tk.PhotoImage) -> tk.PhotoImage:
    if len(_cache) >= _CACHE_LIMIT:
        _cache.clear()
    _cache[key] = image
    return image


class Raster:
    """A tiny painter that renders Material shapes into a photo image.

    Coordinates are in device pixels.  Filled shapes average four sub-rows per
    pixel row and resolve horizontal coverage analytically; strokes are sampled
    on a small sub-pixel grid.  The buffer is opaque, so shapes are painted over
    the background colour the callers pass in.
    """

    def __init__(self, width: float, height: float, background: str) -> None:
        self.width = max(1, int(round(width)))
        self.height = max(1, int(round(height)))
        color = _rgb(background)
        self._pixels = array("B", bytes(color) * (self.width * self.height))
        self._alpha = [0.0] * self.width

    # -- shapes ------------------------------------------------------------
    def rounded_rect(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        radius: float,
        color: str,
        *,
        opacity: float = 1.0,
    ) -> None:
        """Fill a rounded rectangle (a circle when *radius* is half the side)."""
        left, right = (x1, x2) if x1 <= x2 else (x2, x1)
        top, bottom = (y1, y2) if y1 <= y2 else (y2, y1)
        left = max(0.0, float(left))
        top = max(0.0, float(top))
        right = min(float(self.width), float(right))
        bottom = min(float(self.height), float(bottom))
        if right - left < 0.01 or bottom - top < 0.01:
            return
        radius = max(0.0, min(float(radius), (right - left) / 2, (bottom - top) / 2))
        paint = _rgb(color)
        samples = _SUBSAMPLES
        for row in range(max(0, int(math.floor(top))), min(self.height, int(math.ceil(bottom)))):
            spans: list[tuple[float, float]] = []
            for sample in range(samples):
                y = row + (sample + 0.5) / samples
                if y < top or y > bottom:
                    continue
                if radius > 0 and y < top + radius:
                    dy = top + radius - y
                elif radius > 0 and y > bottom - radius:
                    dy = y - (bottom - radius)
                else:
                    dy = 0.0
                inset = radius - math.sqrt(max(0.0, radius * radius - dy * dy)) if dy > 0 else 0.0
                span_left = left + inset
                span_right = right - inset
                if span_right - span_left >= 0.01:
                    spans.append((span_left, span_right))
            if not spans:
                continue
            if spans.count(spans[0]) == len(spans):
                self._paint_span(row, spans[0][0], spans[0][1], paint, opacity)
            else:
                self._accumulate(row, spans, paint, opacity)

    def circle(
        self, cx: float, cy: float, radius: float, color: str, *, opacity: float = 1.0
    ) -> None:
        self.rounded_rect(
            cx - radius, cy - radius, cx + radius, cy + radius, radius, color, opacity=opacity
        )

    def rect(self, x1: float, y1: float, x2: float, y2: float, color: str) -> None:
        self.rounded_rect(x1, y1, x2, y2, 0, color)

    def path(
        self,
        points: list[tuple[float, float]],
        width: float,
        color: str,
        *,
        closed: bool = False,
        opacity: float = 1.0,
    ) -> None:
        """Stroke a polyline with round caps and joins."""
        if not points:
            return
        radius = max(0.4, float(width) / 2)
        paint = _rgb(color)
        if len(points) == 1:
            self.circle(points[0][0], points[0][1], radius, color, opacity=opacity)
            return
        segments = list(zip(points, points[1:]))
        if closed:
            segments.append((points[-1], points[0]))
        limit = radius * radius
        samples = _STROKE_SAMPLES
        min_x = max(0, int(math.floor(min(p[0] for p in points) - radius - 1)))
        max_x = min(self.width, int(math.ceil(max(p[0] for p in points) + radius + 1)))
        min_y = max(0, int(math.floor(min(p[1] for p in points) - radius - 1)))
        max_y = min(self.height, int(math.ceil(max(p[1] for p in points) + radius + 1)))
        total = samples * samples
        for row in range(min_y, max_y):
            for column in range(min_x, max_x):
                hits = 0
                for sub_y in range(samples):
                    y = row + (sub_y + 0.5) / samples
                    for sub_x in range(samples):
                        x = column + (sub_x + 0.5) / samples
                        if _near_segments(x, y, segments, limit):
                            hits += 1
                if hits:
                    self._blend_pixel(row, column, paint, hits / total * opacity)

    def arc(
        self,
        cx: float,
        cy: float,
        radius: float,
        width: float,
        color: str,
        *,
        start: float = 0.0,
        extent: float = 360.0,
        steps: int = 24,
    ) -> None:
        """Stroke a circular arc (angles in degrees, counter-clockwise from 3 o'clock)."""
        points = [
            (
                cx + math.cos(math.radians(start + extent * step / steps)) * radius,
                cy - math.sin(math.radians(start + extent * step / steps)) * radius,
            )
            for step in range(steps + 1)
        ]
        if abs(extent) >= 360:
            self.path(points, width, color, closed=True)
        else:
            self.path(points, width, color)

    # -- painting helpers --------------------------------------------------
    def _paint_span(
        self, row: int, left: float, right: float, color: tuple[int, int, int], opacity: float
    ) -> None:
        first = max(0, int(math.floor(left)))
        last = min(self.width, int(math.ceil(right)))
        if last <= first:
            return
        if opacity < 1.0:
            for column in range(first, last):
                cover = (min(right, column + 1.0) - max(left, float(column))) * opacity
                self._blend_pixel(row, column, color, cover)
            return
        if left > first:
            self._blend_pixel(row, first, color, min(1.0, first + 1.0 - left))
            first += 1
        if right < last:
            self._blend_pixel(row, last - 1, color, right - last + 1.0)
            last -= 1
        if last <= first:
            return
        start = (row * self.width + first) * 3
        self._pixels[start : start + (last - first) * 3] = array(
            "B", bytes(color) * (last - first)
        )

    def _accumulate(
        self,
        row: int,
        spans: list[tuple[float, float]],
        color: tuple[int, int, int],
        opacity: float,
    ) -> None:
        alpha = self._alpha
        share = opacity / len(spans)
        touched_lo, touched_hi = self.width, 0
        for left, right in spans:
            first = max(0, int(math.floor(left)))
            last = min(self.width, int(math.ceil(right)))
            for column in range(first, last):
                cover = min(right, column + 1.0) - max(left, float(column))
                if cover > 0:
                    alpha[column] += cover * share
            touched_lo = min(touched_lo, first)
            touched_hi = max(touched_hi, last)
        if touched_hi <= touched_lo:
            return
        for column in range(touched_lo, touched_hi):
            cover = alpha[column]
            if cover > 0:
                self._blend_pixel(row, column, color, cover)
        alpha[touched_lo:touched_hi] = [0.0] * (touched_hi - touched_lo)

    def _blend_pixel(
        self, row: int, column: int, color: tuple[int, int, int], opacity: float
    ) -> None:
        if opacity <= 0:
            return
        if opacity > 1:
            opacity = 1.0
        pixels = self._pixels
        offset = (row * self.width + column) * 3
        pixels[offset] += int((color[0] - pixels[offset]) * opacity + 0.5)
        pixels[offset + 1] += int((color[1] - pixels[offset + 1]) * opacity + 0.5)
        pixels[offset + 2] += int((color[2] - pixels[offset + 2]) * opacity + 0.5)

    # -- output ------------------------------------------------------------
    def image(self, master: tk.Misc | None = None) -> tk.PhotoImage:
        rows = []
        stride = self.width * 3
        for row in range(self.height):
            offset = row * stride
            rows.append(bytes(self._pixels[offset : offset + stride]))
        data = base64.b64encode(_png(self.width, self.height, rows))
        return tk.PhotoImage(master=master, data=data, format="png")


def _near_segments(
    x: float,
    y: float,
    segments: list[tuple[tuple[float, float], tuple[float, float]]],
    limit: float,
) -> bool:
    for (ax, ay), (bx, by) in segments:
        dx = bx - ax
        dy = by - ay
        span = dx * dx + dy * dy
        if span > 1e-9:
            t = ((x - ax) * dx + (y - ay) * dy) / span
            if t <= 0.0:
                t = 0.0
            elif t >= 1.0:
                t = 1.0
        else:
            t = 0.0
        px = ax + t * dx - x
        py = ay + t * dy - y
        if px * px + py * py <= limit:
            return True
    return False


def compose(
    key: tuple,
    width: float,
    height: float,
    background: str,
    paint: Callable[[Raster], None],
    master: tk.Misc | None = None,
) -> tk.PhotoImage:
    """Render *paint* into a cached image of the requested size."""
    image = _cache.get(key)
    if image is not None:
        try:
            image.width()
            return image
        except tk.TclError:
            # The window that owned this image was destroyed; render it again.
            _cache.pop(key, None)
    raster = Raster(width, height, background)
    paint(raster)
    return _store(key, raster.image(master))


def rounded(
    width: float,
    height: float,
    radius: float,
    fill: str,
    background: str,
    *,
    outline: str | None = None,
    outline_width: float = 1.0,
    inset: float = 0.0,
    master: tk.Misc | None = None,
) -> tk.PhotoImage:
    """A rounded surface, optionally with an outline of *outline_width* pixels."""
    key = (
        "rounded",
        round(width, 2),
        round(height, 2),
        round(radius, 2),
        round(inset, 2),
        fill,
        background,
        outline,
        round(outline_width, 2),
    )

    def paint(raster: Raster) -> None:
        if outline:
            raster.rounded_rect(inset, inset, width - inset, height - inset, radius, outline)
            inner = inset + outline_width
            raster.rounded_rect(
                inner,
                inner,
                width - inner,
                height - inner,
                max(0.5, radius - inner),
                fill,
            )
        else:
            raster.rounded_rect(0, 0, width, height, radius, fill)

    return compose(key, width, height, background, paint, master)
