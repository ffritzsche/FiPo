"""Layout quality checks on a real render (A2 for speed): texts stay clear of everything that is
drawn above their backdrop, keep a minimum distance to each other, leaders stay short."""
import math

import numpy as np

import data as datamod
from events import load_events, load_ui
from layout import Fonts
from render import BOX_GAP, MAX_LEADER, Poster
from settings import ASSETS_DIR, load_formats, load_series_config, load_settings
from theme import get_theme


def _build():
    st = load_settings()
    cfg = load_series_config()
    data = datamod.load_all(st, [c["key"] for c in cfg["series"]])
    p = Poster(st, "A2", load_formats()["A2"], load_ui(st), cfg, data, load_events(st),
               Fonts(ASSETS_DIR / "fonts"), get_theme("white"))
    p.build()
    return p


def _enters(line, box, shrink):
    x0, y0, x1, y1 = box[0] + shrink, box[1] + shrink, box[2] - shrink, box[3] - shrink
    xs, ys = np.asarray(line.get_xdata(), float), np.asarray(line.get_ydata(), float)
    ok = np.isfinite(xs) & np.isfinite(ys)
    xs, ys = xs[ok], ys[ok]
    if len(xs) < 2 or xs.max() < x0 or xs.min() > x1 or ys.max() < y0 or ys.min() > y1:
        return False
    seg = np.hypot(np.diff(xs), np.diff(ys))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    t = np.arange(0.0, cum[-1], 0.25)
    px, py = np.interp(t, cum, xs), np.interp(t, cum, ys)
    return bool(np.any((px > x0) & (px < x1) & (py > y0) & (py < y1)))


def test_text_quality_a2():
    p = _build()
    s = p.s
    above = [l for l in p.ax.lines if l.get_zorder() > 4.91]      # curves, leaders, brackets, axes
    for pl in p.placed:
        for line in above:
            assert not _enters(line, pl["box"], 0.35 * s), pl["ev"].id
    boxes = [pl["box"] for pl in p.placed]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            gap = math.hypot(max(b[0] - a[2], a[0] - b[2], 0), max(b[1] - a[3], a[1] - b[3], 0))
            assert gap >= BOX_GAP * s * 0.9
    for pl in p.placed:
        if pl["ev"].level > 1:
            assert math.hypot(pl["end"][0] - pl["ax"], pl["end"][1] - pl["ay"]) <= MAX_LEADER * s + 0.01
