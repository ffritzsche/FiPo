# -*- coding: utf-8 -*-
"""Events and UI strings.

Language independent facts (date, relevance level, anchor series) live in
``config/events/*.json``; texts live in ``config/i18n/<locale>/`` so that a new language only
needs new text files. Level: 1 = essential, 2 = important, 3 = detail.
"""

import json
import sys

import pandas as pd

from settings import CONFIG_DIR, i18n_path


class Event:
    __slots__ = ("id", "date", "level", "anchor", "anchor_alt", "precision", "text", "national")

    def __init__(self, raw, text, national):
        self.id = raw["id"]
        self.date = pd.Timestamp(raw["date"])
        self.level = int(raw.get("level", 3))
        anchors = list(raw.get("anchors") or [raw.get("anchor", "national")] + list(raw.get("anchor_alt", [])))
        self.anchor = anchors[0]
        self.anchor_alt = anchors[1:]
        self.precision = raw.get("precision", "day")
        self.text = text
        self.national = national

    def anchors(self):
        return [self.anchor] + self.anchor_alt


def _read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_ui(settings):
    ui = _read_json(i18n_path(settings.locale, "ui.json"))
    gpath = i18n_path(settings.locale, "glossary.json")
    ui["glossary"] = _read_json(gpath)["entries"] if gpath.exists() else []
    name = settings.national_name

    def fill(value):
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()}
        if isinstance(value, list):
            return [fill(v) for v in value]
        return value.replace("@NATIONAL@", name) if isinstance(value, str) else value

    return fill(ui)


def load_events(settings):
    """All events of the configured national index and locale (missing texts are reported)."""
    out = []
    sources = [
        (CONFIG_DIR / "events" / "global.json", i18n_path(settings.locale, "events.json"), False),
        (CONFIG_DIR / "events" / ("national_{}.json".format(settings.national_id)),
         i18n_path(settings.locale, settings.national.get("i18n_file", "national_{}.json".format(settings.national_id))),
         True),
    ]
    for ev_path, txt_path, national in sources:
        if not ev_path.exists():
            continue
        texts = _read_json(txt_path) if txt_path.exists() else {}
        for raw in _read_json(ev_path)["events"]:
            text = texts.get(raw["id"])
            if not text:
                print("[events] no {} text for '{}' - event skipped".format(settings.locale, raw["id"]),
                      file=sys.stderr)
                continue
            ev = Event(raw, text, national)
            if national and not raw.get("anchors"):
                ev.anchor, ev.anchor_alt = "national", []
            out.append(ev)
    return out


def format_date(ev, ui):
    """day: 5.6.2014 · month: Juni 2014 · year/early/mid/late/turn: periods without a concrete date
    (labels from ui.json period_labels, e.g. 'Mitte 2017', 'Jahreswende 2016/17')."""
    d = ev.date
    labels = ui.get("period_labels", {})
    if ev.precision in labels:
        # "turn": the date is 1 January of the later year (2017-01-01 -> "Jahreswende 2016/17")
        y = d.year - 1 if ev.precision == "turn" else d.year
        return labels[ev.precision].format(y=y, y2=str(y + 1)[-2:])
    if ev.precision == "month":
        return "{} {}".format(ui["months"][d.month - 1], d.year)
    return "{}.{}.{}".format(d.day, d.month, d.year)
