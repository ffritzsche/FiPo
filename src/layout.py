# -*- coding: utf-8 -*-
"""Text measuring, wrapping and collision-free placement.

Everything works in millimetres. ``Occupancy`` is a boolean raster of the plot area; free
rectangles are found with a summed-area table, so even hundreds of event texts are placed in
seconds. A text is placed at the free position with the lowest cost, which mostly means: as
close as possible to its anchor point on the curve.
"""

import functools
import math

import numpy as np
from matplotlib import font_manager
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

MM_TO_PT = 72.0 / 25.4


class Fonts:
    """Bundled Liberation fonts + width measurement (in mm for an em of given size in mm)."""

    FILES = {
        "regular": "LiberationSansNarrow-Regular.ttf",
        "bold": "LiberationSansNarrow-Bold.ttf",
        "italic": "LiberationSansNarrow-Italic.ttf",
        "bolditalic": "LiberationSansNarrow-BoldItalic.ttf",
        "serif-bold": "LiberationSerif-Bold.ttf",
    }

    UNITS = {"Mrd.", "Bio.", "Mio.", "%", "€", "USD", "PP", "Punkte", "Punkten", "Punkt", "Dollar", "Prozent",
             "Mrd", "Bio", "Tagen", "Jahre", "Jahren"}

    def __init__(self, fonts_dir):
        self.props = {}
        for style, fname in self.FILES.items():
            path = fonts_dir / fname
            font_manager.fontManager.addfont(str(path))
            self.props[style] = FontProperties(fname=str(path))
        self._cache = {}

    def fp(self, style, em_mm):
        prop = self.props[style].copy()
        prop.set_size(em_mm * MM_TO_PT)
        return prop

    def width(self, text, style, em):
        key = (style, text, round(em, 3))
        w = self._cache.get(key)
        if w is None:
            if not text.strip():
                w = 0.0
            else:
                ext = TextPath((0, 0), text, size=em, prop=self.props[style]).get_extents()
                w = float(ext.width + 0.04 * em)
            self._cache[key] = w
        return w

    def space(self, style, em):
        return self.width("n n", style, em) - self.width("nn", style, em)

    def wrap(self, text, style, em, max_w, indent=0.0):
        """Greedy word wrap. ``indent`` reduces the room of the first line. Returns (lines, widest)."""
        words = []
        for tok in text.split():
            # keep numbers and their units together ("500 Mrd. €", "−0,50 PP", "9,5 %")
            if words and tok in self.UNITS and (words[-1][-1:].isdigit() or words[-1].rstrip(".") in self.UNITS):
                words[-1] = words[-1] + " " + tok
            else:
                words.append(tok)
        space = self.space(style, em)
        lines, cur, curw, widest = [], [], indent, 0.0
        for word in words:
            ww = self.width(word, style, em)
            if not cur:
                cur, curw = [word], curw + ww
                continue
            if curw + space + ww > max_w:
                lines.append(" ".join(cur))
                widest = max(widest, curw if len(lines) > 1 else curw)
                cur, curw = [word], ww
            else:
                cur.append(word)
                curw += space + ww
        if cur:
            lines.append(" ".join(cur))
            widest = max(widest, curw)
        return lines, widest


class Occupancy:
    """Boolean raster over a rectangular area (mm)."""

    def __init__(self, x0, y0, x1, y1, cell=1.0):
        self.x0, self.y0, self.x1, self.y1, self.c = x0, y0, x1, y1, cell
        self.nx = int(math.ceil((x1 - x0) / cell))
        self.ny = int(math.ceil((y1 - y0) / cell))
        self.g = np.zeros((self.ny, self.nx), dtype=bool)

    # -- marking ----------------------------------------------------------
    def _ix(self, x):
        return np.clip(np.floor((np.asarray(x) - self.x0) / self.c).astype(int), 0, self.nx - 1)

    def _iy(self, y):
        return np.clip(np.floor((np.asarray(y) - self.y0) / self.c).astype(int), 0, self.ny - 1)

    def mark_rect(self, x0, y0, x1, y1, pad=0.0):
        i0, i1 = self._iy(y0 - pad), self._iy(y1 + pad)
        j0, j1 = self._ix(x0 - pad), self._ix(x1 + pad)
        self.g[i0:i1 + 1, j0:j1 + 1] = True

    def mark_polyline(self, xs, ys, radius):
        xs, ys = np.asarray(xs, float), np.asarray(ys, float)
        if len(xs) < 2:
            return
        seg = np.hypot(np.diff(xs), np.diff(ys))
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        n = max(int(cum[-1] / (self.c * 0.5)) + 2, 2)
        t = np.linspace(0.0, cum[-1], n)
        px, py = np.interp(t, cum, xs), np.interp(t, cum, ys)
        r = int(math.ceil(radius / self.c))
        ix, iy = self._ix(px), self._iy(py)
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r + 0.5:
                    self.g[np.clip(iy + dy, 0, self.ny - 1), np.clip(ix + dx, 0, self.nx - 1)] = True

    def mark_fill(self, xs, ys, base_y):
        """Mark everything between a curve and a horizontal baseline (bar charts)."""
        px = np.arange(self.x0, self.x1, self.c)
        py = np.interp(px, xs, ys, left=np.nan, right=np.nan)
        for j, (x, y) in enumerate(zip(px, py)):
            if y == y:
                lo, hi = sorted((self._iy(y), self._iy(base_y)))
                self.g[lo:hi + 1, min(j, self.nx - 1)] = True

    # -- search -----------------------------------------------------------
    def window_free(self, w, h, region):
        """Return (I, J, free_mask) for all top-left cells whose w x h box lies inside ``region``."""
        rx0, ry0, rx1, ry1 = region
        hh, ww = int(math.ceil(h / self.c)), int(math.ceil(w / self.c))
        j0 = max(int(math.ceil((rx0 - self.x0) / self.c)), 0)
        i0 = max(int(math.ceil((ry0 - self.y0) / self.c)), 0)
        j1 = min(int(math.floor((rx1 - self.x0) / self.c)) - ww, self.nx - ww)
        i1 = min(int(math.floor((ry1 - self.y0) / self.c)) - hh, self.ny - hh)
        if j1 < j0 or i1 < i0:
            return None
        sat = np.zeros((self.ny + 1, self.nx + 1), dtype=np.int32)
        sat[1:, 1:] = np.cumsum(np.cumsum(self.g, axis=0, dtype=np.int32), axis=1, dtype=np.int32)
        a = sat[i0 + hh:i1 + hh + 1, j0 + ww:j1 + ww + 1]
        b = sat[i0:i1 + 1, j0 + ww:j1 + ww + 1]
        cc = sat[i0 + hh:i1 + hh + 1, j0:j1 + 1]
        d = sat[i0:i1 + 1, j0:j1 + 1]
        free = (a - b - cc + d) == 0
        ii, jj = np.mgrid[i0:i1 + 1, j0:j1 + 1]
        return ii, jj, free

    def best(self, variants, region, cost_fn):
        """variants: list of (w, h, payload). cost_fn(bx0, by0, w, h) -> ndarray of costs (mm units).
        Returns (cost, payload, x, y) of the cheapest free position or None."""
        best = None
        for w, h, payload in variants:
            found = self.window_free(w, h, region)
            if found is None:
                continue
            ii, jj, free = found
            if not free.any():
                continue
            bx0 = self.x0 + jj[free] * self.c
            by0 = self.y0 + ii[free] * self.c
            cost = cost_fn(bx0, by0, w, h)
            k = int(np.argmin(cost))
            cand = (float(cost[k]), payload, float(bx0[k]), float(by0[k]), w, h)
            if best is None or cand[0] < best[0]:
                best = cand
        return best


    def topk(self, variants, region, cost_fn, k=40):
        """Like ``best`` but returns up to ``k`` cheapest free positions per variant:
        list of (cost, payload, x, y, w, h)."""
        out = []
        for w, h, payload in variants:
            found = self.window_free(w, h, region)
            if found is None:
                continue
            ii, jj, free = found
            if not free.any():
                continue
            bx0 = self.x0 + jj[free] * self.c
            by0 = self.y0 + ii[free] * self.c
            cost = cost_fn(bx0, by0, w, h)
            n = min(k, len(cost))
            idx = np.argpartition(cost, n - 1)[:n]
            out.extend((float(cost[i]), payload, float(bx0[i]), float(by0[i]), w, h) for i in idx)
        out.sort(key=lambda t: t[0])
        return out

    def hits_along(self, xa, ya, xb, yb, skip_start=0.0, skip_end=0.0, step=0.4):
        """Number of separate occupied runs crossed by the segment (a -> b), ignoring the first
        ``skip_start`` and last ``skip_end`` millimetres."""
        length = math.hypot(xb - xa, yb - ya)
        if length <= skip_start + skip_end + 1e-6:
            return 0
        t = np.arange(skip_start, length - skip_end, step) / length
        px, py = xa + (xb - xa) * t, ya + (yb - ya) * t
        inside = (px >= self.x0) & (px < self.x1) & (py >= self.y0) & (py < self.y1)
        occ = np.zeros(len(t), dtype=bool)
        occ[inside] = self.g[self._iy(py[inside]), self._ix(px[inside])]
        return int(np.count_nonzero(np.diff(np.concatenate([[0], occ.astype(int)])) == 1))


def segments_cross(segs, xa, ya, xb, yb):
    """True if segment a-b properly intersects any of ``segs`` (n x 4 array: x1, y1, x2, y2).
    Shared end points (touching) do not count."""
    if len(segs) == 0:
        return False
    s = np.asarray(segs, float)
    p1x, p1y, p2x, p2y = s[:, 0], s[:, 1], s[:, 2], s[:, 3]

    def orient(ax_, ay_, bx_, by_, cx_, cy_):
        return (bx_ - ax_) * (cy_ - ay_) - (by_ - ay_) * (cx_ - ax_)
    d1 = orient(xa, ya, xb, yb, p1x, p1y)
    d2 = orient(xa, ya, xb, yb, p2x, p2y)
    d3 = orient(p1x, p1y, p2x, p2y, xa, ya)
    d4 = orient(p1x, p1y, p2x, p2y, xb, yb)
    eps = 1e-9
    return bool(np.any((d1 * d2 < -eps) & (d3 * d4 < -eps)))


def nearest_point_distance(bx0, by0, w, h, ax, ay, xweight=1.35):
    dx = np.maximum(np.maximum(bx0 - ax, ax - (bx0 + w)), 0.0)
    dy = np.maximum(np.maximum(by0 - ay, ay - (by0 + h)), 0.0)
    return np.hypot(dx * xweight, dy)


def nearest_point_on_box(x, y, bx0, by0, w, h):
    return min(max(x, bx0), bx0 + w), min(max(y, by0), by0 + h)
