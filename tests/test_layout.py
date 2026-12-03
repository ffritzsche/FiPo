import numpy as np

from layout import Fonts, Occupancy, nearest_point_distance
from settings import ASSETS_DIR


def test_wrap_respects_width_and_keeps_units_together():
    f = Fonts(ASSETS_DIR / "fonts")
    lines, widest = f.wrap("Schuldenbremse wird gelockert, 500 Mrd. € Sondervermögen", "regular", 2.5, 30)
    assert widest <= 30 + 1e-6 or len(lines[0].split()) == 1
    assert any("500 Mrd. €" in l for l in lines)


def test_best_position_is_free_and_near_anchor():
    occ = Occupancy(0, 0, 100, 50, cell=1.0)
    occ.mark_rect(40, 0, 60, 50)            # vertical wall
    res = occ.best([(20, 8, None)], (0, 0, 100, 50),
                   lambda x, y, w, h: nearest_point_distance(x, y, w, h, 50, 25))
    cost, _, x, y, w, h = res
    assert x + w <= 41 or x >= 59           # never inside the wall
    assert cost <= 14.0   # anchor sits in the wall: 10 mm away * x-weight 1.35


def test_no_overlap_between_consecutive_placements():
    occ = Occupancy(0, 0, 60, 30, cell=1.0)
    boxes = []
    for _ in range(12):
        r = occ.best([(15, 6, None)], (0, 0, 60, 30),
                     lambda x, y, w, h: nearest_point_distance(x, y, w, h, 30, 15))
        if r is None:
            break
        _, _, x, y, w, h = r
        for bx, by, bw, bh in boxes:
            assert x + w <= bx or bx + bw <= x or y + h <= by or by + bh <= y
        boxes.append((x, y, w, h))
        occ.mark_rect(x, y, x + w, y + h)
    assert len(boxes) >= 8


def test_segments_cross():
    from layout import segments_cross
    assert segments_cross([(0, 0, 10, 10)], 0, 10, 10, 0)
    assert not segments_cross([(0, 0, 10, 0)], 0, 1, 10, 1)
    assert not segments_cross([(0, 0, 5, 5)], 5, 5, 10, 0)      # shared end point only
