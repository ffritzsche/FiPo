# -*- coding: utf-8 -*-
"""Poster renderer in the look of the reference wall chart.

One axes covers the whole sheet; 1 data unit = 1 mm, y grows downwards. Sizes are specified in
mm at A1 and multiplied by the format scale ``s`` (A0 = 1.41, A2 = 0.84).
"""

import math
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

from events import format_date  # noqa: E402
from layout import (MM_TO_PT, Occupancy, nearest_point_distance,  # noqa: E402
                    nearest_point_on_box, segments_cross)

# event font size (em, mm @A1) and wrap width (mm @A1) per relevance level
EVENT_EM = {1: 3.3, 2: 2.9, 3: 2.55}
EVENT_WIDTH = {1: 44.0, 2: 38.0, 3: 34.0}
WIDTH_FACTORS = (0.62, 0.8, 1.0, 1.3, 1.7, 2.3)
ALT_PENALTY = 6.0       # mm @A1 per rank of an alternative anchor curve
DENSITY_PENALTY = 2.5   # mm @A1 per text already anchored nearby in the same block
DENSITY_WINDOW = 22.0   # mm @A1 (horizontal half width)
CURVE_CROSS_PENALTY = 2.0
BOX_GAP = 1.6            # mm @A1: minimum free space around every text box
LEADER_CLEARANCE = 1.0   # mm @A1: text boxes keep this distance from foreign leader lines
MAX_LEADER = 55.0        # mm @A1: longest leader for level-2/3 texts (level 1 is always placed)
MAX_DETAIL_DIST = 45.0   # mm @A1: level-3 texts further away from their curve are dropped


def _de_number(v, decimals):
    s = "{:,.{d}f}".format(abs(v), d=decimals).replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" + s) if v < 0 else s


class Poster:
    def __init__(self, settings, fmt_name, fmt, ui, series_cfg, data, events, fonts, theme,
                 event_lines="format", watermark=None, credits=None, brackets=None):
        self.st, self.fmt_name, self.fmt = settings, fmt_name, fmt
        self.ui, self.cfg, self.data, self.events = ui, series_cfg, data, events
        self.fonts, self.th = fonts, theme
        self.s = float(fmt["scale"])
        self.W, self.H = float(fmt["width_mm"]), float(fmt["height_mm"])
        self.watermark = watermark
        self.credits = settings.get("credits", False) if credits is None else credits
        self.brackets = settings.get("event_brackets", False) if brackets is None else brackets
        enabled = settings.get("event_lines", {}).get("enabled", True)
        if event_lines == "off" or (event_lines == "format" and not enabled):
            self.lines_max = 0
        elif event_lines == "all":
            self.lines_max = 3
        else:
            self.lines_max = int(fmt.get("event_lines_max_level", 2))
        self.report = {"placed": 0, "filtered": 0, "no_anchor": [], "unplaced": [], "crossings": 0,
                       "alternative": 0}

    # ------------------------------------------------------------------ helpers
    def T(self, x, y, text, style="regular", em=2.5, color=None, ha="left", rot=0, z=8, va="baseline"):
        self.ax.text(x, y, text, fontproperties=self.fonts.fp(style, em), color=color or self.th["text"],
                     ha=ha, va=va, rotation=rot, zorder=z, clip_on=False)

    def role(self, name):
        r = self.th["roles"][name]
        return r["color"], r["lw"] * self.s * MM_TO_PT, r["dash"]

    def xd(self, date):
        t = (pd.Timestamp(date) - self.t0).total_seconds() / (self.t1 - self.t0).total_seconds()
        return self.x0 + t * (self.x1 - self.x0)

    def add_box(self, x0, y0, x1, y1, pad, backdrop=True):
        """Register a text box: blocks placement, leaders and event lines. With ``backdrop`` the box
        gets an opaque paper-coloured background (tinted inside crisis phases), so no grid, year,
        zero, target, 200-day or event line ever runs through a text. Curves never lie below a box."""
        self.occ.mark_rect(x0, y0, x1, y1, pad=pad)
        self.tocc.mark_rect(x0, y0, x1, y1, pad=0.2 * self.s)
        self.boxes.append((x0, y0, x1, y1))
        if backdrop:
            self.ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=self.th["bg"], ec="none", zorder=4.9))
            for xa, xb in self.crisis_x:
                a, b = max(x0, xa), min(x1, xb)
                if b > a:
                    self.ax.add_patch(Rectangle((a, y0), b - a, y1 - y0, fc=self.th["band"], ec="none",
                                                zorder=4.91))

    # ------------------------------------------------------------------ geometry
    def eligible_events(self):
        emax = self.fmt["events_max_level"]
        return [e for e in self.events if e.level <= emax and self.t0 <= e.date <= self.t1]

    def setup(self):
        s = self.s
        smax = self.fmt["series_max_level"]
        self.shown = [c for c in self.cfg["series"]
                      if c.get("enabled", True) and c["level"] <= smax and c["key"] in self.data]
        self.t0 = pd.Timestamp(self.st.date_start)
        if self.st.date_end:
            self.t1 = pd.Timestamp(self.st.date_end)
        else:
            # last trading day of the national index; step series (rates forward-filled to today,
            # monthly inflation) must not stretch the time axis
            ends = [self.data[c["key"]].index[-1] for c in self.shown if c["key"] == "national"]
            if not ends:
                ends = [self.data[c["key"]].index[-1] for c in self.shown
                        if not c.get("step") and c["key"] not in ("ezb_rate", "fed_rate")]
            self.t1 = max(ends)
        self.outer, self.hdr, self.tax, self.gap = 8 * s, 36 * s, 9 * s, 2 * s
        self.x0, self.x1 = 32 * s, self.W - 32 * s
        self.footer = self.plan_footer()
        self.foot = self.footer["height"]
        self.y0 = self.outer + self.hdr + self.gap + self.tax
        self.y1 = self.H - self.outer - self.foot - self.tax
        used = [b for b in self.cfg["blocks"] if any(c["block"] == b["id"] for c in self.shown)]
        total = sum(b["weight"] for b in used)
        self.blocks, y = {}, self.y0
        for b in used:
            h = (self.y1 - self.y0) * b["weight"] / total
            self.blocks[b["id"]] = (y, y + h)
            y += h

    def build_series(self):
        s = self.s
        self.S = {}
        for c in self.shown:
            ser = self.data[c["key"]]
            ser = ser[(ser.index >= self.t0 - pd.Timedelta(days=31)) & (ser.index <= self.t1)]
            if ser.empty:
                continue
            div = float(c.get("div", 1))
            vals = ser / div
            by0, by1 = self.blocks[c["block"]]
            pad = 2.0 * s
            band = c.get("band", [0.0, 1.0])
            h = by1 - by0 - 2 * pad
            if c.get("range"):
                lo, hi = c["range"]
            elif c.get("kind") == "bars":
                lo, hi = 0.0, float(vals.max()) * 1.05
            else:
                lo, hi = float(vals.min()), float(vals.max())
            logscale = c.get("scale") == "log"

            def f(v, lo=lo, hi=hi, band=band, h=h, by1=by1, pad=pad, logscale=logscale):
                v = np.asarray(v, float)
                if logscale:
                    frac = (np.log(v) - math.log(lo)) / (math.log(hi) - math.log(lo))
                else:
                    frac = (v - lo) / (hi - lo)
                return by1 - pad - (band[0] + frac * (band[1] - band[0])) * h

            if c.get("step"):
                # monthly values: horizontal step from month start to next month start
                starts = [max(d, self.t0) for d in vals.index]
                ends = list(vals.index[1:]) + [min(vals.index[-1] + pd.offsets.MonthBegin(1), self.t1)]
                keep = [i for i, (a, b) in enumerate(zip(starts, ends)) if b > self.t0]
                xs, ys = [], []
                for i in keep:
                    yv = float(f(vals.values[i]))
                    xs += [self.xd(starts[i]), self.xd(min(ends[i], self.t1))]
                    ys += [yv, yv]
                xs, ys = np.array(xs), np.array(ys)
            else:
                vals = vals[vals.index >= self.t0]
                xs = np.array([self.xd(d) for d in vals.index])
                ys = f(vals.values)
            full = self.data[c["key"]] / div
            self.S[c["key"]] = {"cfg": c, "vals": vals, "full": full, "f": f, "x": xs, "y": ys,
                                "block": by0, "block1": by1,
                                "ytop": by1 - pad - band[1] * h, "ybot": by1 - pad - band[0] * h}

    # ------------------------------------------------------------------ drawing: frame
    def draw_background(self):
        self.fig = plt.figure(figsize=(self.W / 25.4, self.H / 25.4), facecolor=self.th["bg"])
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, self.W)
        self.ax.set_ylim(self.H, 0)
        self.ax.axis("off")
        self.ax.add_patch(Rectangle((0, 0), self.W, self.H, fc=self.th["bg"], ec="none", zorder=0))

    def draw_time_axes(self):
        s, th = self.s, self.th
        for yr in range(self.t0.year, self.t1.year + 2):
            d = pd.Timestamp(year=yr, month=1, day=1)
            if self.t0 < d < self.t1:
                major = yr % 5 == 0
                self.ax.plot([self.xd(d)] * 2, [self.y0, self.y1], zorder=2,
                             color=th["year_line_major" if major else "year_line"],
                             lw=(0.16 if major else 0.1) * s * MM_TO_PT)
        for top in (True, False):
            ybase = (self.y0 - 1.2 * s) if top else (self.y1 + 1.2 * s)
            for yr in range(self.t0.year, self.t1.year + 1):
                a = max(pd.Timestamp(year=yr, month=1, day=1), self.t0)
                b = min(pd.Timestamp(year=yr, month=12, day=31), self.t1)
                xc = (self.xd(a) + self.xd(b)) / 2
                if top:
                    self.T(xc, ybase - 3.2 * s, str(yr), "bold", 4.2 * s, ha="center")
                else:
                    self.T(xc, ybase + 6.4 * s, str(yr), "bold", 4.2 * s, ha="center")
                if self.fmt.get("month_letters", True):
                    for m in range(1, 13):
                        ms = pd.Timestamp(year=yr, month=m, day=1)
                        me = ms + pd.offsets.MonthEnd(0)
                        if me < self.t0 or ms > self.t1:
                            continue
                        mx = (self.xd(max(ms, self.t0)) + self.xd(min(me, self.t1))) / 2
                        yy = ybase - 0.4 * s if top else ybase + 2.0 * s
                        self.T(mx, yy, self.ui["month_initials"][m - 1], "regular", 1.9 * s, th["text_soft"], ha="center")
        self.ax.add_patch(Rectangle((self.x0, self.y0), self.x1 - self.x0, self.y1 - self.y0, fill=False,
                                    ec=th["rule"], lw=0.35 * self.s * MM_TO_PT, zorder=6))
        for bid, (ya, yb) in self.blocks.items():
            if abs(yb - self.y1) > 0.01:
                self.ax.plot([self.x0 - 24 * s, self.x1 + 24 * s], [yb, yb], color=th["rule"],
                             lw=0.35 * s * MM_TO_PT, zorder=6)
                self.occ.mark_rect(self.x0, yb - 0.4 * s, self.x1, yb + 0.4 * s, pad=0.3 * s)

    def draw_crisis(self):
        s = self.s
        for band in self.st.crisis_bands:
            a, b = pd.Timestamp(band["start"]), pd.Timestamp(band["end"])
            if b < self.t0 or a > self.t1:
                continue
            xa, xb = self.xd(max(a, self.t0)), self.xd(min(b, self.t1))
            self.crisis_x.append((xa, xb))
            self.ax.add_patch(Rectangle((xa, self.y0), xb - xa, self.y1 - self.y0, fc=self.th["band"], ec="none", zorder=1))
            label = self.ui.get("crisis", {}).get(band["label_key"], "")
            if label:
                em = 2.3 * s
                ln = self.fonts.width(label, "bold", em)
                xc = (xa + xb) / 2
                self.T(xc + em * 0.35, self.y0 + 1.5 * s, label, "bold", em, self.th["text_soft"], ha="center",
                       rot=90, va="top")
                self.add_box(xc - em * 0.6, self.y0, xc + em * 0.6, self.y0 + 1.5 * s + ln, pad=0.5 * s,
                             backdrop=False)

    # ------------------------------------------------------------------ drawing: series
    def draw_axes_and_curves(self):
        s, th = self.s, self.th
        col_w = 12.5 * s
        for key, d in self.S.items():
            c = d["cfg"]
            color, lw, dash = self.role(c.get("role", "ink"))
            by0, by1 = d["block"], d["block1"]
            lo_y, hi_y = max(by0 + 0.5 * s, d["ytop"] - 1.0 * s), min(by1 - 0.5 * s, d["ybot"] + 1.0 * s)
            f = d["f"]
            ticks = c.get("ticks", [])
            axis = c.get("axis")
            if c.get("grid"):
                # "grid": true  -> full grid inside the series' band
                # "grid": "free" -> dotted grid only where no other grid of the block is drawn yet
                #                  (e.g. S&P 500 / Nasdaq above the end of the DAX grid)
                covered = self.grid_cover.setdefault(c["block"], [])
                free_only = c["grid"] == "free"
                for t in ticks:
                    y = float(f(t))
                    if not (lo_y < y < hi_y):
                        continue
                    if free_only and any(a - 2.0 * s <= y <= b + 2.0 * s for a, b in covered):
                        continue
                    # drawn after the texts are placed, with gaps behind every text box
                    self.grid_lines.append((y, th["grid_free" if free_only else "grid"],
                                            (0.13 if free_only else 0.09) * s * MM_TO_PT,
                                            [3.0, 2.0] if free_only else None))
                covered.append((d["ytop"], d["ybot"]))
            if axis:
                side, col = axis["side"], axis.get("col", 0)
                xl = (self.x0 - 1.4 * s - col * col_w) if side == "left" else (self.x1 + 1.4 * s + col * col_w)
                ha = "right" if side == "left" else "left"
                vis = []
                for t in ticks:
                    y = float(f(t))
                    if max(lo_y, by0 + 1.2 * s) < y < min(hi_y, by1 - 1.2 * s):
                        vis.append(y)
                        dec = 0 if float(t).is_integer() else 1
                        self.T(xl, y + 0.85 * s, _de_number(t, dec), "regular", 2.5 * s, color, ha=ha)
                        if col == 0:
                            xt = self.x0 if side == "left" else self.x1
                            sg = -1 if side == "left" else 1
                            self.ax.plot([xt, xt + sg * 1.0 * s], [y, y], color=color, lw=0.18 * s * MM_TO_PT, zorder=7)
                tag = self.ui.get("tags", {}).get(key)
                if tag and vis:
                    # keep the unit tag clear of the block separator above
                    self.T(xl, max(min(vis) - 2.9 * s, by0 + 3.2 * s), tag, "bold", 2.2 * s, color, ha=ha)
            if c.get("ma200"):
                ma = d["full"].rolling(200, min_periods=200).mean()
                ma = ma[(ma.index >= self.t0) & (ma.index <= self.t1)]
                self.ax.plot([self.xd(t) for t in ma.index], f(ma.values), color=th["ma_color"],
                             lw=th["ma_lw"] * s * MM_TO_PT, zorder=4)
            if c.get("target_line") is not None:
                yt = float(f(c["target_line"]))
                self.ax.plot([self.x0, self.x1], [yt, yt], color=th["target"], lw=0.14 * s * MM_TO_PT, zorder=3,
                             dashes=(5, 3))
                lab = self.ui.get("target_label", "")
                if lab:
                    em = 2.2 * s
                    self.T(self.x0 + 1.5 * s, yt - 0.7 * s, lab, "italic", em, th["target"], z=7)
                    self.add_box(self.x0 + 1 * s, yt - 0.7 * s - em, self.x0 + 2 * s + self.fonts.width(lab, "italic", em),
                                 yt - 0.2 * s, pad=0.3 * s)
            if c.get("kind") == "bars":
                base = float(f(0.0))
                self.ax.vlines(d["x"], base, d["y"], color=color, lw=0.13 * s * MM_TO_PT, zorder=5)
                self.occ.mark_fill(d["x"], d["y"], base)
                self.cocc.mark_fill(d["x"], d["y"], base)
            else:
                ln, = self.ax.plot(d["x"], d["y"], color=color, lw=lw, zorder=5, solid_joinstyle="round")
                if dash:
                    ln.set_dashes(list(dash))
                self.occ.mark_polyline(d["x"], d["y"], 1.1 * s)
                self.cocc.mark_polyline(d["x"], d["y"], 0.3 * s)
            rng = c.get("range") or [0, 0]
            if rng[0] < 0 < rng[1] and key not in self.zero_done:
                # one clearly visible zero line per band (inflation, rates, yield curve)
                yz = float(f(0.0))
                if lo_y < yz < hi_y:
                    self.ax.plot([self.x0, self.x1], [yz, yz], color=th["zero"], lw=th["zero_lw"] * s * MM_TO_PT,
                                 zorder=3.5)
                    self.zero_done |= {k for k, dd in self.S.items()
                                       if dd["cfg"]["block"] == c["block"] and dd["cfg"].get("band") == c.get("band")}
            if c.get("fill_negative"):
                yz = float(f(0.0))
                neg = d["y"] > yz
                self.ax.fill_between(d["x"], d["y"], yz, where=neg, interpolate=True, color=th["inversion"],
                                     alpha=0.45, lw=0, zorder=4)
                self.occ.mark_fill(d["x"], np.where(neg, d["y"], yz), yz)

    def curve_y_at(self, key, date):
        d = self.S[key]
        v = d["vals"].asof(date)
        if v != v:
            return None
        return float(d["f"](v))

    def draw_series_labels(self):
        s = self.s
        for key, d in self.S.items():
            c = d["cfg"]
            lab = c.get("label")
            name = self.ui["series"].get(key)
            if not lab or not name:
                continue
            em = 2.9 * s
            color, _, _ = self.role(c.get("role", "ink"))
            w = self.fonts.width(name, "bolditalic", em) + 1.0 * s
            h = 1.1 * em
            date = pd.Timestamp(lab["date"])
            if date < self.t0 or date > self.t1:
                continue
            ax_, ay_ = self.xd(date), self.curve_y_at(key, date)
            if ay_ is None:
                continue
            sign = -1.0 if lab.get("pos", "above") == "above" else 1.0
            tx, ty = ax_, ay_ + sign * (lab.get("dy", 3) * s + h / 2)
            region = (self.x0 + 1 * s, d["block"] + 1 * s, self.x1 - 1 * s, d["block1"] - 1 * s)

            def cost(bx0, by0, w_, h_, tx=tx, ty=ty, sign=sign, ay_=ay_):
                cx, cy = bx0 + w_ / 2, by0 + h_ / 2
                pen = np.where(sign < 0, np.maximum(by0 + h_ - ay_, 0), np.maximum(ay_ - by0, 0)) * 30.0
                return np.hypot(cx - tx, (cy - ty) * 1.6) + pen
            res = self.occ.best([(w, h, None)], region, cost)
            if res is None:
                continue
            _, _, bx, by, w_, h_ = res
            self.T(bx + 0.5 * s, by + 0.86 * h, name, "bolditalic", em, color)
            self.add_box(bx, by, bx + w_, by + h_, pad=BOX_GAP * s)

    # ------------------------------------------------------------------ events
    def anchor_options(self, ev):
        out = []
        for rank, key in enumerate(ev.anchors()):
            d = self.S.get(key)
            if d is None or ev.date < d["vals"].index[0] or ev.date > self.t1:
                continue
            y = self.curve_y_at(key, ev.date)
            if y is None:
                continue
            out.append((len(out), rank, key, self.xd(ev.date), y))
        return out

    def leader_ok(self, ax_, ay_, bx, by, w, h, strict=True, max_len=None):
        """(valid, penalty, end point) for the leader from anchor to box."""
        s = self.s
        px, py = nearest_point_on_box(ax_, ay_, bx, by, w, h)
        if max_len is not None and math.hypot(px - ax_, py - ay_) > max_len:
            return False, 0.0, (px, py)
        if math.hypot(px - ax_, py - ay_) <= 1.2 * s:
            return True, 0.0, (px, py)
        if segments_cross(self.leaders, ax_, ay_, px, py):
            return False, 0.0, (px, py)
        if self.tocc.hits_along(ax_, ay_, px, py, skip_start=0.3 * s, skip_end=0.3 * s):
            if strict:
                return False, 0.0, (px, py)
            return True, 40.0 * s, (px, py)   # lenient: may touch a text box, never another leader
        hits = self.cocc.hits_along(ax_, ay_, px, py, skip_start=1.6 * s, skip_end=0.3 * s)
        return True, hits * CURVE_CROSS_PENALTY * s, (px, py)

    def place_events(self):
        s, fonts = self.s, self.fonts
        todo = []
        eligible = set(id(e) for e in self.eligible_events())
        for ev in self.events:
            if id(ev) not in eligible:
                self.report["filtered"] += 1
                continue
            opts = self.anchor_options(ev)
            if not opts:
                self.report["no_anchor"].append(ev.id)
                continue
            todo.append((ev, opts))
        todo.sort(key=lambda t: (t[0].level, t[0].date))
        self.placed = []
        for ev, opts in todo:
            em = EVENT_EM[ev.level] * s
            style = "bold" if ev.level == 1 else "regular"
            dstr = format_date(ev, self.ui) + ":"
            dw = fonts.width(dstr, "bold", em) + fonts.space("bold", em)
            pad = 0.5 * s
            lh = 1.13 * em
            variants, seen = [], set()
            for fct in WIDTH_FACTORS:
                lines, widest = fonts.wrap(ev.text, style, em, EVENT_WIDTH[ev.level] * s * fct, indent=dw)
                sig = (len(lines), round(widest, 1))
                if sig in seen:
                    continue
                seen.add(sig)
                variants.append((widest + 2 * pad, len(lines) * lh + 2 * pad, lines))

            best = None
            max_len = None if ev.level == 1 else MAX_LEADER * s
            for k in (30, 400):
                cands = self.collect_candidates(opts, variants, k)
                best, fallback = self.choose(cands, max_len=max_len)
                if best is not None:
                    break
            if best is None and ev.level < 3:
                # important texts: search the whole plot area before accepting a crossing
                pos, rank, key, ax_, ay_ = opts[0]
                wide = (self.x0 + 1 * s, self.y0 + 1 * s, self.x1 - 1 * s, self.y1 - 1 * s)
                cands = [c + (key, ax_, ay_, 0) for c in self.occ.topk(
                    variants, wide, lambda bx0, by0, w, h, ax_=ax_, ay_=ay_:
                    nearest_point_distance(bx0, by0, w, h, ax_, ay_) + 30.0, k=400)]
                cands.sort(key=lambda c: c[0])
                best, fb2 = self.choose(cands, max_len=max_len)
                fallback = fallback or fb2
            if best is None and ev.level == 1:
                best, _fb = self.choose(self.collect_candidates(opts, variants, 400), strict=False)
            if best is None and ev.level == 1 and fallback is not None:
                # essential texts are never dropped; accept the cheapest position
                best = fallback
                self.report["crossings"] += 1
            if best is None or (ev.level == 3 and best[0] > MAX_DETAIL_DIST * s):
                self.report["unplaced"].append(ev.id)
                continue
            _, lines, bx, by, w, h, key, ax_, ay_, pos, (px, py) = best
            d = self.S[key]
            self.report["placed"] += 1
            if pos > 0:
                self.report["alternative"] += 1
            color, _, _ = self.role(d["cfg"].get("role", "ink"))
            if math.hypot(px - ax_, py - ay_) > 1.2 * s:
                self.ax.plot([ax_, px], [ay_, py], color=self.th["leader"], lw=0.11 * s * MM_TO_PT, zorder=6)
                self.occ.mark_polyline([ax_, px], [ay_, py], LEADER_CLEARANCE * s)
                self.tocc.mark_polyline([ax_, px], [ay_, py], 0.25 * s)
                self.leaders.append((ax_, ay_, px, py))
            self.ax.add_patch(Circle((ax_, ay_), 0.62 * s, fc=color, ec=self.th["bg"], lw=0.08 * s * MM_TO_PT, zorder=7))
            for i, line in enumerate(lines):
                yb = by + pad + 0.78 * em + i * lh
                if i == 0:
                    self.T(bx + pad, yb, dstr, "bold", em, self.th["text"])
                    self.T(bx + pad + dw, yb, line, style, em, self.th["text"])
                else:
                    self.T(bx + pad, yb, line, style, em, self.th["text"])
            self.add_box(bx, by, bx + w, by + h, pad=BOX_GAP * s)
            if self.brackets:
                self.draw_bracket(px, py, bx, by, w, h)
            self.placed.append({"ev": ev, "key": key, "block": d["cfg"]["block"], "ax": ax_, "ay": ay_,
                                "box": (bx, by, bx + w, by + h), "lines": lines, "end": (px, py),
                                "color": color, "level": ev.level})

    def collect_candidates(self, opts, variants, k):
        s = self.s
        cands = []
        for pos, rank, key, ax_, ay_ in opts:
            d = self.S[key]
            region = (self.x0 + 1 * s, d["block"], self.x1 - 1 * s, d["block1"])
            block = d["cfg"]["block"]
            near = sum(1 for p in self.placed if p["block"] == block and abs(p["ax"] - ax_) < DENSITY_WINDOW * s)
            extra = pos * ALT_PENALTY * s + near * DENSITY_PENALTY * s

            def cost(bx0, by0, w, h, ax_=ax_, ay_=ay_, extra=extra):
                return nearest_point_distance(bx0, by0, w, h, ax_, ay_) + extra
            for c in self.occ.topk(variants, region, cost, k=k):
                cands.append(c + (key, ax_, ay_, pos))
        cands.sort(key=lambda c: c[0])
        return cands

    def choose(self, cands, strict=True, max_len=None):
        best, fallback = None, None
        for cost_, lines, bx, by, w, h, key, ax_, ay_, pos in cands:
            if best is not None and cost_ >= best[0]:
                break
            ok, pen, end = self.leader_ok(ax_, ay_, bx, by, w, h, strict, max_len)
            if fallback is None:
                fallback = (cost_ + 100, lines, bx, by, w, h, key, ax_, ay_, pos, end)
            if ok and (best is None or cost_ + pen < best[0]):
                best = (cost_ + pen, lines, bx, by, w, h, key, ax_, ay_, pos, end)
        return best, fallback

    def draw_bracket(self, px, py, bx, by, w, h):
        """Thin partial frame on the side of the text box where the leader arrives
        ([ or ] on a side, a top/bottom rule with end ticks, an L at a corner)."""
        s = self.s
        eps = 0.05 * s
        tick = min(1.4 * s, 0.4 * h)
        on_l, on_r = abs(px - bx) < eps, abs(px - (bx + w)) < eps
        on_t, on_b = abs(py - by) < eps, abs(py - (by + h)) < eps
        segs = []
        if (on_l or on_r) and (on_t or on_b):                 # corner: L-shape
            xe = bx if on_l else bx + w
            ye = by if on_t else by + h
            run = min(0.4 * w, 12 * s) * (1 if on_l else -1)
            segs += [[(xe, by), (xe, by + h)], [(xe, ye), (xe + run, ye)]]
        elif on_l or on_r:                                     # side: [ or ]
            xe = bx if on_l else bx + w
            t = tick if on_l else -tick
            segs += [[(xe + t, by), (xe, by), (xe, by + h), (xe + t, by + h)]]
        else:                                                  # top or bottom: rule with end ticks
            ye = by if on_t else by + h
            t = tick if on_t else -tick
            segs += [[(bx, ye + t), (bx, ye), (bx + w, ye), (bx + w, ye + t)]]
        for pts in segs:
            xs, ys = zip(*pts)
            self.ax.plot(xs, ys, color=self.th["leader"], lw=self.th.get("bracket_lw", 0.14) * s * MM_TO_PT,
                         zorder=6, solid_joinstyle="miter", solid_capstyle="butt")

    def count_crossings(self):
        n = 0
        for i, (a, b, c, d) in enumerate(self.leaders):
            if segments_cross(self.leaders[i + 1:], a, b, c, d):
                n += 1
        return n

    def draw_grid_lines(self):
        """Horizontal grid lines, interrupted behind text boxes so they never run through text."""
        s = self.s
        for y, color, lw, dashes in self.grid_lines:
            cuts = sorted((bx0 - 0.4 * s, bx1 + 0.4 * s) for bx0, by0, bx1, by1 in self.boxes
                          if by0 - 0.3 * s <= y <= by1 + 0.3 * s)
            x = self.x0
            for a, b in cuts + [(self.x1, self.x1)]:
                if a > x:
                    ln, = self.ax.plot([x, min(a, self.x1)], [y, y], color=color, lw=lw, zorder=3,
                                       solid_capstyle="butt")
                    if dashes:
                        ln.set_dashes(dashes)
                x = max(x, b)
                if x >= self.x1:
                    break

    def draw_event_lines(self):
        """Vertical time line per event: strong near its anchor point, faint elsewhere."""
        if self.lines_max <= 0:
            return
        s, th = self.s, self.th
        step = 1.0 * s
        ys = np.arange(self.y0, self.y1, step)
        segs, cols, widths = [], [], []
        for p in self.placed:
            if p["level"] > self.lines_max or p["ev"].precision not in ("day", "month"):
                continue
            x = p["ax"]
            keep = np.ones(len(ys), dtype=bool)
            for bx0, by0, bx1, by1 in self.boxes:
                if bx0 - 0.4 * s <= x <= bx1 + 0.4 * s:
                    keep &= ~((ys + step > by0 - 0.4 * s) & (ys < by1 + 0.4 * s))
            dist = np.abs(ys + step / 2 - p["ay"])
            wgt = np.exp(-(dist / (th["event_line_falloff"] * s)) ** 2)
            a_near, a_far = th["event_line_alpha_near"][p["level"]], th["event_line_alpha_far"][p["level"]]
            alpha = a_far + (a_near - a_far) * wgt
            lw = (th["event_line_lw_far"] + (th["event_line_lw_near"] - th["event_line_lw_far"]) * wgt) * s * MM_TO_PT
            rgb = to_rgb(p["color"])
            for i in np.nonzero(keep)[0]:
                segs.append([(x, ys[i]), (x, min(ys[i] + step, self.y1))])
                cols.append((rgb[0], rgb[1], rgb[2], float(alpha[i])))
                widths.append(float(lw[i]))
        if segs:
            self.ax.add_collection(LineCollection(segs, colors=cols, linewidths=widths, zorder=2.6,
                                                  capstyle="butt"))

    # ------------------------------------------------------------------ header / footer
    def draw_header(self):
        s, th, ui = self.s, self.th, self.ui
        yt = self.outer
        em_t = 13.5 * s
        w_title = self.fonts.width(ui["title"], "serif-bold", em_t)
        w_span = self.fonts.width(ui["title_span"], "serif-bold", em_t)
        w_sub = self.fonts.width(ui["subtitle"], "italic", 3.5 * s)
        inner = max(w_title + 10 * s + w_span, w_sub)
        pw, ph = inner + 12 * s, self.hdr
        xl = (self.W - pw) / 2          # title plaque centred on the sheet
        self.ax.add_patch(Rectangle((xl, yt), pw, ph, fc=th["plaque_bg"], ec=th["rule"], lw=0.5 * s * MM_TO_PT, zorder=6))
        self.ax.add_patch(Rectangle((xl + 1.6 * s, yt + 1.6 * s), pw - 3.2 * s, ph - 3.2 * s, fill=False, ec=th["rule"],
                                    lw=0.18 * s * MM_TO_PT, zorder=6))
        self.T(xl + 6 * s, yt + 17.5 * s, ui["title"], "serif-bold", em_t, z=7)
        xs = xl + 6 * s + w_title + 5 * s
        self.ax.plot([xs, xs], [yt + 6 * s, yt + 19.5 * s], color=th["rule"], lw=0.3 * s * MM_TO_PT, zorder=7)
        self.T(xs + 5 * s, yt + 17.5 * s, ui["title_span"], "serif-bold", em_t, z=7)
        if self.credits and ui.get("credits"):
            # subtitle centred under the title, credits centred under the period
            self.T(xl + 6 * s + w_title / 2, yt + 28.5 * s, ui["subtitle"], "italic", 3.5 * s, th["text_soft"],
                   ha="center", z=7)
            self.T(xs + 5 * s + w_span / 2, yt + 28.5 * s, ui["credits"], "italic", 3.5 * s, th["text_soft"],
                   ha="center", z=7)
        else:
            self.T(xl + pw / 2, yt + 28.5 * s, ui["subtitle"], "italic", 3.5 * s, th["text_soft"], ha="center", z=7)
        lx, ly = self.x1 - 98 * s, yt + 8 * s
        rows = [("ma", ui.get("legend_ma", "")), ("event", ui.get("legend_event", "")),
                ("crisis", ui.get("legend_crisis", "")), ("bold", ui.get("legend_bold", ""))]
        for i, (kind, label) in enumerate(rows):
            if not label:
                continue
            y = ly + i * 7.2 * s
            if kind == "ma":
                self.ax.plot([lx, lx + 12 * s], [y - 1 * s] * 2, color=th["ma_color"], lw=0.3 * s * MM_TO_PT, zorder=7)
            elif kind == "event":
                self.ax.plot([lx, lx + 8 * s], [y - 1 * s] * 2, color=th["leader"], lw=0.15 * s * MM_TO_PT, zorder=7)
                if self.lines_max > 0:
                    self.ax.plot([lx, lx], [y - 4.5 * s, y + 2.5 * s], color=th["text"], alpha=0.45,
                                 lw=th["event_line_lw_near"] * s * MM_TO_PT, zorder=7)
                self.ax.add_patch(Circle((lx, y - 1 * s), 0.8 * s, fc=th["text"], ec="none", zorder=8))
            elif kind == "crisis":
                self.ax.add_patch(Rectangle((lx, y - 3 * s), 12 * s, 4 * s, fc=th["band"], ec=th["grid"], lw=0.1 * s * MM_TO_PT, zorder=7))
            else:
                self.T(lx, y, "Aa", "bold", 3.2 * s, z=7)
            self.T(lx + 16 * s, y, label, "regular", 2.8 * s, z=7)

    def glossary_entries(self):
        texts = [e.text for e in self.eligible_events()]
        texts += [self.ui["series"].get(c["key"], "") for c in self.shown]
        blob = "\n".join(texts)
        out = []
        for entry in self.ui.get("glossary", []):
            pats = entry.get("match") or [re.escape(entry["term"])]
            if any(re.search(p, blob) for p in pats):
                out.append(entry)
        return out

    def plan_footer(self):
        """Lay out notes + glossary; returns the items to draw and the footer height (mm)."""
        s, fonts, ui = self.s, self.fonts, self.ui
        width = self.x1 - self.x0
        gap = 7 * s
        em, lh = 2.55 * s, 1.17 * 2.55 * s
        notes = ui.get("notes", [])
        entries = self.glossary_entries()
        gcols = int(self.fmt.get("glossary_cols", 4)) if entries else 0
        ncols = 1 + gcols
        cw = (width - gap * (ncols - 1)) / ncols
        # notes column: paragraphs
        note_lines = []
        for para in notes:
            lines, _ = fonts.wrap(para, "regular", em, cw)
            note_lines += [("regular", l, 0.0) for l in lines] + [None]
        # glossary: each entry = bold term + text, hanging indent
        blocks = []
        for e in entries:
            term = e["term"] + ":"
            tw = fonts.width(term, "bold", em) + fonts.space("bold", em)
            lines, _ = fonts.wrap(e["text"], "regular", em, cw - 2.5 * s, indent=tw - 2.5 * s)
            blk = [("term", term, 0.0, lines[0], tw)] + [("regular", l, 2.5 * s) for l in lines[1:]]
            blocks.append(blk)
        cols = [[] for _ in range(gcols)]
        if gcols:
            total = sum(len(b) for b in blocks)
            target = math.ceil(total / gcols)
            ci = 0
            for b in blocks:
                if len(cols[ci]) + len(b) > target and ci < gcols - 1 and cols[ci]:
                    ci += 1
                cols[ci] += b
        content = max([len(note_lines)] + [len(c) for c in cols]) * lh
        src, _ = fonts.wrap(ui["sources"], "regular", 2.6 * s, width * 0.78)
        disc, _ = fonts.wrap(ui["disclaimer"], "italic", 2.6 * s, width * 0.78)
        bottom = (len(src) + len(disc)) * 1.18 * 2.6 * s
        height = 4.5 * s + 6.5 * s + content + 4.0 * s + bottom
        return {"height": height, "cw": cw, "gap": gap, "em": em, "lh": lh, "notes": note_lines, "cols": cols,
                "src": src, "disc": disc}

    def draw_footer(self):
        s, th, ui, F = self.s, self.th, self.ui, self.footer
        fy = self.y1 + self.tax + 4.5 * s
        em, lh, cw, gap = F["em"], F["lh"], F["cw"], F["gap"]
        self.T(self.x0, fy + 3.4 * s, ui["notes_title"], "bold", 3.2 * s)
        if F["cols"]:
            self.T(self.x0 + cw + gap, fy + 3.4 * s, ui.get("glossary_title", "Glossar"), "bold", 3.2 * s)
        y0 = fy + 6.5 * s + 0.8 * em
        for j, item in enumerate(F["notes"]):
            if item:
                self.T(self.x0, y0 + j * lh, item[1], "regular", em, th["text_soft"])
        for ci, col in enumerate(F["cols"]):
            x = self.x0 + (ci + 1) * (cw + gap)
            for j, item in enumerate(col):
                y = y0 + j * lh
                if item[0] == "term":
                    self.T(x, y, item[1], "bold", em, th["text"])
                    self.T(x + item[4], y, item[3], "regular", em, th["text_soft"])
                else:
                    self.T(x + item[2], y, item[1], "regular", em, th["text_soft"])
        em2 = 2.6 * s
        yb = self.H - self.outer - 0.2 * s
        self.T(self.x1, yb, "{}: {}".format(ui["as_of"], self.t1.strftime(ui["date_format"])), "bold", em2,
               th["text_soft"], ha="right")
        allines = [("regular", l) for l in F["src"]] + [("italic", l) for l in F["disc"]]
        for k, (style, line) in enumerate(reversed(allines)):
            self.T(self.x0, yb - k * 1.18 * em2, line, style, em2, th["text_soft"])

    def draw_watermark(self):
        if not self.watermark:
            return
        self.ax.text(self.W / 2, self.H / 2, self.watermark, fontproperties=self.fonts.fp("bold", 40 * self.s),
                     color="#C0392B", alpha=0.18, ha="center", va="center", rotation=18, zorder=20)

    # ------------------------------------------------------------------ main
    def build(self):
        self.setup()
        self.build_series()
        self.draw_background()
        self.occ = Occupancy(self.x0, self.y0, self.x1, self.y1, cell=1.0)
        self.tocc = Occupancy(self.x0, self.y0, self.x1, self.y1, cell=0.5)
        self.cocc = Occupancy(self.x0, self.y0, self.x1, self.y1, cell=0.5)
        self.boxes, self.leaders, self.placed = [], [], []
        self.crisis_x = []
        self.zero_done = set()
        self.grid_cover = {}
        self.grid_lines = []
        self.draw_time_axes()
        self.draw_crisis()
        self.draw_axes_and_curves()
        self.draw_series_labels()
        self.place_events()
        self.draw_event_lines()
        self.draw_grid_lines()
        self.draw_header()
        self.draw_footer()
        self.draw_watermark()
        self.report["crossings_final"] = self.count_crossings()
        return self.fig, self.report


def export(fig, settings, fmt_name, fmt, out_dir, suffix=""):
    out_dir.mkdir(parents=True, exist_ok=True)
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["svg.fonttype"] = "path"
    base = "poster_{}_{}_{}{}".format(settings.national_id, settings.locale, fmt_name, suffix)
    paths = []
    for ext in settings.export_files:
        p = out_dir / "{}.{}".format(base, ext)
        kw = {"dpi": fmt["png_dpi"]} if ext == "png" else {}
        fig.savefig(str(p), facecolor=fig.get_facecolor(), **kw)
        paths.append(p)
    plt.close(fig)
    return paths
