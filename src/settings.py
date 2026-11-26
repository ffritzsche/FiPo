# -*- coding: utf-8 -*-
"""Configuration loading for the FinancePoster project."""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


class Settings:
    """Simple attribute-style wrapper around the settings.json dict."""

    def __init__(self, data):
        self._data = data

    def __getitem__(self, key):
        return self._data[key]

    @property
    def national_name(self):
        return self._data.get("national_index", {}).get("name", "DAX")

    @property
    def national_symbol(self):
        return self._data.get("national_index", {}).get("symbol", "^dax")

    @property
    def data_dir(self):
        return (ROOT / self._data.get("data_dir", "data")).resolve()

    @property
    def output_dir(self):
        return (ROOT / self._data.get("output_dir", "output")).resolve()

    @property
    def date_start(self):
        return self._data.get("date_start", "2006-01-03")

    @property
    def date_end(self):
        return self._data.get("date_end", "2026-09-19")

    @property
    def locale(self):
        return self._data.get("locale", "de")

    @property
    def crisis_bands(self):
        return self._data.get("crisis_bands", [])


def load_settings():
    path = CONFIG_DIR / "settings.json"
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Settings(data)


def language_file(locale):
    """Path to the language/event file for the given locale."""
    return CONFIG_DIR / "events_{}.json".format(locale)