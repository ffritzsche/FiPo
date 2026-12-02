# -*- coding: utf-8 -*-
"""Configuration loading for the FinancePoster project.

Files (all below ``config/``):
    settings.json              general settings (locale, index, format, theme, ...)
    formats.json               poster formats (A0/A1/A2) incl. relevance limits
    series.json                blocks and series (layout, relevance, styling)
    national/<id>.json         national index definition (symbol, name, event files)
    events/global.json         language independent global events
    events/national_<id>.json  language independent national events
    i18n/<locale>/*.json       UI strings and event texts
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
ASSETS_DIR = ROOT / "assets"


def _read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


class Settings:
    """Attribute-style wrapper around settings.json (+ command line overrides)."""

    def __init__(self, data, root=ROOT):
        self._data = dict(data)
        self.root = pathlib.Path(root)
        self._national = None

    # -- simple values ------------------------------------------------------
    def __getitem__(self, key):
        return self._data[key]

    def get(self, key, default=None):
        return self._data.get(key, default)

    @property
    def locale(self):
        return self._data.get("locale", "de")

    @property
    def format_name(self):
        return self._data.get("format", "A1")

    @property
    def theme_name(self):
        return self._data.get("theme", "paper")

    @property
    def national_id(self):
        return self._data.get("national_index", "dax")

    @property
    def national(self):
        if self._national is None:
            self._national = _read_json(CONFIG_DIR / "national" / (self.national_id + ".json"))
        return self._national

    @property
    def national_name(self):
        return self.national.get("name", self.national_id.upper())

    @property
    def national_symbol(self):
        return self.national["symbol"]

    @property
    def data_dir(self):
        return (self.root / self._data.get("data_dir", "data")).resolve()

    @property
    def output_dir(self):
        return (self.root / self._data.get("output_dir", "output")).resolve()

    @property
    def date_start(self):
        return self._data.get("date_start", "2006-01-03")

    @property
    def date_end(self):
        """'auto' (default) means: last available data point."""
        value = self._data.get("date_end", "auto")
        return None if value in (None, "", "auto") else value

    @property
    def crisis_bands(self):
        return self._data.get("crisis_bands", [])

    @property
    def export_files(self):
        return list(self._data.get("export", {}).get("files", ["pdf", "png", "svg"]))

    # -- derived paths ------------------------------------------------------
    def series_file(self, key):
        """CSV file of a series. The national index is cached per index id."""
        if key == "national":
            return self.data_dir / "national_{}.csv".format(self.national_id)
        return self.data_dir / (key + ".csv")


def load_settings(overrides=None, root=ROOT):
    data = _read_json(CONFIG_DIR / "settings.json")
    for key, value in (overrides or {}).items():
        if value is not None:
            data[key] = value
    return Settings(data, root=root)


def load_formats():
    raw = _read_json(CONFIG_DIR / "formats.json")
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def load_series_config():
    return _read_json(CONFIG_DIR / "series.json")


def i18n_path(locale, name):
    return CONFIG_DIR / "i18n" / locale / name
