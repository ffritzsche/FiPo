# -*- coding: utf-8 -*-
"""Loading of localized events and UI strings.

Each language file (config/events_<locale>.json) holds:
    * ui               - all user-facing strings (title, panel labels, units, ...)
    * events           - global/macro events that apply across panels
    * national_events  - events that are specific to the configured national index
"""

import datetime
import json

from settings import language_file

# mapping used in the JSON files -> data/panel keys
PANEL_KEYS = [
    "ezb_rate",
    "fed_rate",
    "us_2y10y",
    "eur_usd",
    "oil",
    "gold",
    "btc",
    "nasdaq",
    "sp500",
    "eurostoxx600",
    "national",
]


class Event:
    __slots__ = ("date", "panel", "panels", "text", "national")

    def __init__(self, raw, national=False):
        self.date = datetime.datetime.strptime(raw["date"], "%Y-%m-%d")
        self.text = raw.get("text", "")
        self.national = national
        # label panel: where the text box is drawn
        self.panel = raw.get("panel") or (PANEL_KEYS[0] if not national else "national")
        if national:
            self.panel = "national"
        # panels: vertical line is drawn on all of these (default: the label panel)
        self.panels = raw.get("panels") or [self.panel]
        if national:
            self.panels = ["national"]

    @property
    def ltx(self):
        "matplotlib numeric x coordinate"
        import matplotlib.dates as mdates

        return mdates.date2num(self.date)


def load_language(settings):
    """Load the language/events file for the requested locale."""
    path = language_file(settings.locale)
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_events(settings):
    """Return (events, national_events) with panel keys resolved."""
    data = load_language(settings)
    events = [Event(e) for e in data.get("events", [])]
    national = [Event(e, national=True) for e in data.get("national_events", [])]
    return events, national


def get_ui(settings):
    """UI strings dict with dynamic placeholders filled (e.g. @NATIONAL@)."""
    data = load_language(settings)
    ui = data.get("ui", {})
    out = {}
    for key, value in ui.items():
        if isinstance(value, dict):
            out[key] = {
                k: v.replace("@NATIONAL@", settings.national_name) for k, v in value.items()
            }
        else:
            out[key] = str(value).replace("@NATIONAL@", settings.national_name)
    return out