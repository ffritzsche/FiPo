# -*- coding: utf-8 -*-
"""Poster renderer in the look of the reference wall chart.

One axes covers the whole sheet; 1 data unit = 1 mm, y grows downwards. Sizes are specified in
mm at A1 and multiplied by the format scale ``s`` (A0 = 1.41, A2 = 0.84).
"""

import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402

from events import format_date  # noqa: E402
from layout import (MM_TO_PT, Occupancy, nearest_point_distance,  # noqa: E402
                    nearest_point_on_box)

# event font size (em, mm @A1) and wrap width (mm @A1) per relevance level
EVENT_EM = {1: 3.3, 2: 2.9, 3: 2.55}
EVENT_WIDTH = {1: 44.0, 2: 38.0, 3: 34.0}
WIDTH_FACTORS = (0.62, 0.8, 1.0, 1.3, 1.7, 2.3)


def _de_number(v, decimals):
    s = "{:,.{d}f}".format(abs(v), d=decimals).replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" + s) if v < 0 else s


class Poster:
    def __init__(self, settings, fmt_name, fmt, ui, series_cfg, data, events, fonts, theme):
        self.st, self.fmt_name, self.fmt = settings, fmt_name, fmt
        self.ui, self.cfg, self.data, self.events = ui, series_cfg, data, events
        self.fonts, self.th = fonts, theme
        self.s = float(fmt["scale"])
        self.W, self.H = float(fmt["width_mm"]), float(fmt["height_mm"])
        self.report = {"placed": 0, "filtered": 0, "no_anchor": [], "unplaced": []}

    # ------------------------------------------------------------------ helpers
    def T(self, x, y, text, style="regular", em=2.5, color=None, ha="left", rot=0, z=8, va="baseline"):
        em = em
        self.ax.text(x, y, text, fontproperties=self.fonts.fp(style, em), color=color or self.th["text"],
                     ha=ha, va=va, rotation=rot, zorder=z, clip_on=False)

    def role(self, name):
        r = self.th["roles"][name]
        return r["color"], r["lw"] * self.s * MM_TO_PT, r["dash"]

    def xd(self, date):
        t = (pd.Timestamp(date) - self.t0).total_seconds() / (self.t1 - self.t0).total_seconds()
        return self.x0 + t * (self.x1 - self.x0)

    # ------------------------------------------------------------------ geometry
    def setup(self):
        s = self.s
        smax = self.fmt["series_max_level"]
        self.shown = [c for c in self.cfg["series"] if c["level"] <= smax and c["key"] in self.data]
        self.t0 = pd.Timestamp(self.st.date_start)
        if self.st.date_end:
            self.t1 = pd.Timestamp(self.st.date_end)
        else:
            self.t1 = max(self.data[c["key"]].index[-1] for c in self.shown)
        self.outer, self.hdr, self.tax, self.gap, self.foot = 8 * s, 36 * s, 9 * s, 2 * s, 30 * s
        self.x0, self.x1 = 32 * s, self.W - 32 * s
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
            ser = ser[(ser.index >= self.t0) & (ser.index <= self.t1)]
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

            xs = np.array([self.xd(d) for d in vals.index])
            full = self.data[c["key"]] / div
            self.S[c["key"]] = {"cfg": c, "vals": vals, "full": full, "f": f, "x": xs, "y": f(vals.values),
                                "block": by0, "block1": by1}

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
        # year separators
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
                        ms, me = pd.Timestamp(year=yr, month=m, day=1), pd.Timestamp(year=yr, month=m, day=1) + pd.offsets.MonthEnd(0)
                        if me < self.t0 or ms > self.t1:
                            continue
                        mx = (self.xd(max(ms, self.t0)) + self.xd(min(me, self.t1))) / 2
                        yy = ybase - 0.4 * s if top else ybase + 2.0 * s
                        letter = self.ui["month_initials"][m - 1]
                        self.T(mx, yy, letter, "regular", 1.9 * s, th["text_soft"], ha="center")
        # frame
        self.ax.add_patch(Rectangle((self.x0, self.y0), self.x1 - self.x0, self.y1 - self.y0, fill=False,
                                    ec=th["rule"], lw=0.35 * self.s * MM_TO_PT, zorder=6))
        for bid, (ya, yb) in self.blocks.items():
            if abs(yb - self.y1) > 0.01:
                self.ax.plot([self.x0 - 30 * s + 6 * s, self.x1 + 30 * s - 6 * s], [yb, yb], color=th["rule"],
                             lw=0.35 * s * MM_TO_PT, zorder=6)
                self.occ.mark_rect(self.x0, yb - 0.4 * s, self.x1, yb + 0.4 * s, pad=0.3 * s)

    def draw_crisis(self):
        s = self.s
        for band in self.st.crisis_bands:
            a, b = pd.Timestamp(band["start"]), pd.Timestamp(band["end"])
            if b < self.t0 or a > self.t1:
                continue
            xa, xb = self.xd(max(a, self.t0)), self.xd(min(b, self.t1))
            self.ax.add_patch(Rectangle((xa, self.y0), xb - xa, self.y1 - self.y0, fc=self.th["band"], ec="none", zorder=1))
            label = self.ui.get("crisis", {}).get(band["label_key"], "")
            if label:
                em = 2.3 * s
                ln = self.fonts.width(label, "bold", em)
                xc = (xa + xb) / 2
                self.T(xc + em * 0.35, self.y0 + 1.5 * s, label, "bold", em, self.th["text_soft"], ha="center",
                       rot=90, va="top")
                self.occ.mark_rect(xc - em * 0.6, self.y0, xc + em * 0.6, self.y0 + 1.5 * s + ln, pad=0.5 * s)

    # ------------------------------------------------------------------ drawing: series
    def draw_axes_and_curves(self):
        s, th = self.s, self.th
        col_w = 12.5 * s
        for key, d in self.S.items():
            c = d["cfg"]
            color, lw, dash = self.role(c.get("role", "ink"))
            by0, by1 = d["block"], d["block1"]
            f = d["f"]
            ticks = c.get("ticks", [])
            axis = c.get("axis")
            if c.get("grid"):
                for t in ticks:
                    y = float(f(t))
                    if by0 + 0.5 * s < y < by1 - 0.5 * s:
                        self.ax.plot([self.x0, self.x1], [y, y], color=th["grid"], lw=0.09 * s * MM_TO_PT, zorder=3)
            if axis:
                side, col = axis["side"], axis.get("col", 0)
                xl = (self.x0 - 1.4 * s - col * col_w) if side == "left" else (self.x1 + 1.4 * s + col * col_w)
                ha = "right" if side == "left" else "left"
                vis = []
                for t in ticks:
                    y = float(f(t))
                    if by0 + 1.2 * s < y < by1 - 1.2 * s:
                        vis.append(y)
                        dec = 0 if float(t).is_integer() else 1
                        self.T(xl, y + 0.85 * s, _de_number(t, dec), "regular", 2.5 * s, color, ha=ha)
                        if col == 0:
                            xt = self.x0 if side == "left" else self.x1
                            sg = -1 if side == "left" else 1
                            self.ax.plot([xt, xt + sg * 1.0 * s], [y, y], color=color, lw=0.18 * s * MM_TO_PT, zorder=7)
                tag = self.ui.get("tags", {}).get(key)
                if tag and vis:
                    self.T(xl, min(vis) - 2.9 * s, tag, "bold", 2.2 * s, color, ha=ha)
            # moving average
            if c.get("ma200"):
                ma = d["full"].rolling(200, min_periods=200).mean()
                ma = ma[(ma.index >= self.t0) & (ma.index <= self.t1)]
                self.ax.plot([self.xd(t) for t in ma.index], f(ma.values), color=th["ma_color"],
                             lw=th["ma_lw"] * s * MM_TO_PT, zorder=4)
            # curve
            if c.get("kind") == "bars":
                base = float(f(0.0))
                self.ax.vlines(d["x"], base, d["y"], color=color, lw=0.13 * s * MM_TO_PT, zorder=5)
                self.occ.mark_fill(d["x"], d["y"], base)
            else:
                ln, = self.ax.plot(d["x"], d["y"], color=color, lw=lw, zorder=5, solid_joinstyle="round")
                if dash:
                    ln.set_dashes([v for v in dash])
                self.occ.mark_polyline(d["x"], d["y"], 1.1 * s)
            if c.get("zero_line"):
                y0 = float(f(0.0))
                self.ax.plot([self.x0, self.x1], [y0, y0], color=color, lw=0.1 * s * MM_TO_PT, zorder=3, ls=(0, (3, 2)))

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
            w = self.fonts.width(name, "bold", em) + 1.0 * s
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
            self.T(bx + 0.5 * s, by + 0.86 * h, name, "bold", em, color)
            self.occ.mark_rect(bx, by, bx + w_, by + h_, pad=0.6 * s)

    # ------------------------------------------------------------------ events
    def resolve_anchor(self, ev):
        for key in ev.anchors():
            d = self.S.get(key)
            if d is None:
                continue
            if ev.date < d["vals"].index[0] or ev.date > self.t1:
                continue
            y = self.curve_y_at(key, ev.date)
            if y is None:
                continue
            return key, self.xd(ev.date), y
        return None

    def place_events(self):
        s, fonts = self.s, self.fonts
        emax = self.fmt["events_max_level"]
        todo = []
        for ev in self.events:
            if ev.level > emax or ev.date < self.t0 or ev.date > self.t1:
                self.report["filtered"] += 1
                continue
            a = self.resolve_anchor(ev)
            if a is None:
                self.report["no_anchor"].append(ev.id)
                continue
            todo.append((ev, a))
        todo.sort(key=lambda t: (t[0].level, t[0].date))
        ov = 0.0 * s
        for ev, (key, ax_, ay_) in todo:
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
            d = self.S[key]
            region = (self.x0 + 1 * s, max(self.y0, d["block"] - ov), self.x1 - 1 * s, min(self.y1, d["block1"] + ov))

            def cost(bx0, by0, w, h, ax_=ax_, ay_=ay_):
                return nearest_point_distance(bx0, by0, w, h, ax_, ay_)
            res = self.occ.best(variants, region, cost)
            if res is None:
                wide = (self.x0 + 1 * s, self.y0 + 1 * s, self.x1 - 1 * s, self.y1 - 1 * s)
                res = self.occ.best(variants, wide, lambda bx0, by0, w, h, ax_=ax_, ay_=ay_:
                                    nearest_point_distance(bx0, by0, w, h, ax_, ay_) + 30.0)
            if res is None:
                self.report["unplaced"].append(ev.id)
                continue
            _, lines, bx, by, w, h = res
            self.report["placed"] += 1
            color, _, _ = self.role(d["cfg"].get("role", "ink"))
            px, py = nearest_point_on_box(ax_, ay_, bx, by, w, h)
            dist = math.hypot(px - ax_, py - ay_)
            if dist > 1.2 * s:
                self.ax.plot([ax_, px], [ay_, py], color=self.th["leader"], lw=0.11 * s * MM_TO_PT, zorder=6)
                self.occ.mark_polyline([ax_, px], [ay_, py], 0.4 * s)
            self.ax.add_patch(Circle((ax_, ay_), 0.62 * s, fc=color, ec=self.th["bg"], lw=0.08 * s * MM_TO_PT, zorder=7))
            for i, line in enumerate(lines):
                yb = by + pad + 0.78 * em + i * lh
                if i == 0:
                    self.T(bx + pad, yb, dstr, "bold", em, self.th["text"])
                    self.T(bx + pad + dw, yb, line, style, em, self.th["text"])
                else:
                    self.T(bx + pad, yb, line, style, em, self.th["text"])
            self.occ.mark_rect(bx, by, bx + w, by + h, pad=0.8 * s)

    # ------------------------------------------------------------------ header / footer
    def draw_header(self):
        s, th, ui = self.s, self.th, self.ui
        xl, yt = 6 * s, self.outer
        em_t = 13.5 * s
        w_title = self.fonts.width(ui["title"], "serif-bold", em_t)
        w_span = self.fonts.width(ui["title_span"], "serif-bold", em_t)
        w_sub = self.fonts.width(ui["subtitle"], "italic", 3.5 * s)
        inner = max(w_title + 10 * s + w_span, w_sub)
        pw, ph = inner + 12 * s, self.hdr
        self.ax.add_patch(Rectangle((xl, yt), pw, ph, fc=th["plaque_bg"], ec=th["rule"], lw=0.5 * s * MM_TO_PT, zorder=6))
        self.ax.add_patch(Rectangle((xl + 1.6 * s, yt + 1.6 * s), pw - 3.2 * s, ph - 3.2 * s, fill=False, ec=th["rule"],
                                    lw=0.18 * s * MM_TO_PT, zorder=6))
        self.T(xl + 6 * s, yt + 17.5 * s, ui["title"], "serif-bold", em_t, z=7)
        xs = xl + 6 * s + w_title + 5 * s
        self.ax.plot([xs, xs], [yt + 6 * s, yt + 19.5 * s], color=th["rule"], lw=0.3 * s * MM_TO_PT, zorder=7)
        self.T(xs + 5 * s, yt + 17.5 * s, ui["title_span"], "serif-bold", em_t, z=7)
        self.T(xl + 6 * s, yt + 28.5 * s, ui["subtitle"], "italic", 3.5 * s, th["text_soft"], z=7)
        # legend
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
                self.ax.add_patch(Circle((lx, y - 1 * s), 0.8 * s, fc=th["text"], ec="none", zorder=8))
            elif kind == "crisis":
                self.ax.add_patch(Rectangle((lx, y - 3 * s), 12 * s, 4 * s, fc=th["band"], ec=th["grid"], lw=0.1 * s * MM_TO_PT, zorder=7))
            else:
                self.T(lx, y, "Aa", "bold", 3.2 * s, z=7)
            self.T(lx + 16 * s, y, label, "regular", 2.8 * s, z=7)

    def draw_footer(self):
        s, th, ui = self.s, self.th, self.ui
        fy = self.y1 + self.tax + 4.5 * s
        width = self.x1 - self.x0
        colgap = 8 * s
        notes = ui.get("notes", [])
        self.T(self.x0, fy + 3.4 * s, ui["notes_title"], "bold", 3.2 * s)
        if notes:
            cw = (width - colgap * (len(notes) - 1)) / len(notes)
            em = 3.0 * s
            for i, note in enumerate(notes):
                lines, _ = self.fonts.wrap(note, "regular", em, cw)
                for j, line in enumerate(lines):
                    self.T(self.x0 + i * (cw + colgap), fy + 8.4 * s + j * 1.15 * em, line, "regular", em, th["text_soft"])
        em = 2.6 * s
        yb = self.H - self.outer - 0.2 * s
        asof = self.t1.strftime(ui["date_format"])
        self.T(self.x1, yb, "{}: {}".format(ui["as_of"], asof), "bold", em, th["text_soft"], ha="right")
        lines, _ = self.fonts.wrap(ui["disclaimer"], "italic", em, width * 0.78)
        src, _ = self.fonts.wrap(ui["sources"], "regular", em, width * 0.78)
        allines = [("regular", l) for l in src] + [("italic", l) for l in lines]
        for k, (style, line) in enumerate(reversed(allines)):
            self.T(self.x0, yb - k * 1.18 * em, line, style, em, th["text_soft"])

    # ------------------------------------------------------------------ main
    def build(self):
        self.setup()
        self.build_series()
        self.draw_background()
        self.occ = Occupancy(self.x0, self.y0, self.x1, self.y1, cell=1.0)
        self.draw_time_axes()
        self.draw_crisis()
        self.draw_axes_and_curves()
        self.draw_series_labels()
        self.place_events()
        self.draw_header()
        self.draw_footer()
        return self.fig, self.report


def export(fig, settings, fmt_name, fmt, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["svg.fonttype"] = "path"
    base = "poster_{}_{}_{}".format(settings.national_id, settings.locale, fmt_name)
    paths = []
    for ext in settings.export_files:
        p = out_dir / "{}.{}".format(base, ext)
        kw = {"dpi": fmt["png_dpi"]} if ext == "png" else {}
        fig.savefig(str(p), facecolor=fig.get_facecolor(), **kw)
        paths.append(p)
    plt.close(fig)
    return paths
