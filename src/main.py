# -*- coding: utf-8 -*-
"""FinancePoster command line entry point.

Examples:
    python src/main.py                         # poster in the format from settings.json (A1)
    python src/main.py --format all            # A0, A1 and A2
    python src/main.py --format A2 --only png  # only the small version, PNG only
    python src/main.py --fetch                 # (re-)download all series, then render
    python src/main.py --index dax --locale de # national index / language (see config/)
"""

import argparse
import sys

from settings import ASSETS_DIR, load_formats, load_series_config, load_settings


def parse_args(argv):
    p = argparse.ArgumentParser(description="FinancePoster generator")
    p.add_argument("--fetch", action="store_true", help="re-download all series from the public sources")
    p.add_argument("--fetch-missing", action="store_true", help="download only series that have no cached file")
    p.add_argument("--locale", help="language (folder in config/i18n)")
    p.add_argument("--index", help="national index id (file in config/national)")
    p.add_argument("--format", help="A0, A1, A2 or 'all'")
    p.add_argument("--theme", help="theme name (default: paper)")
    p.add_argument("--only", help="comma separated export types, e.g. png,pdf")
    p.add_argument("--data-dir", help="directory with the series CSV files")
    p.add_argument("--out", help="output directory")
    p.add_argument("--event-lines", choices=["format", "off", "all"], default="format",
                   help="vertical event lines: as configured per format (default), off, or for all events")
    p.add_argument("--watermark", help="diagonal watermark text (e.g. for previews with test data)")
    p.add_argument("--suffix", default=None, help="file name suffix")
    p.add_argument("--brackets", choices=["on", "off"], default=None,
                   help="thin partial frame at the side of each event text where its leader arrives")
    p.add_argument("--credits", action="store_true", default=None,
                   help="show the curator credit under the period in the title plaque (text: ui.json 'credits')")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    overrides = {"locale": args.locale, "national_index": args.index, "format": args.format,
                 "theme": args.theme, "data_dir": args.data_dir, "output_dir": args.out}
    settings = load_settings(overrides)
    if args.only:
        settings._data.setdefault("export", {})["files"] = [x.strip() for x in args.only.split(",")]

    import data as datamod
    from events import load_events, load_ui
    from layout import Fonts
    from render import Poster, export
    from theme import get_theme

    series_cfg = load_series_config()
    keys = [c["key"] for c in series_cfg["series"]]
    if args.fetch or args.fetch_missing or settings.get("refresh", False):
        print("[fetch] downloading series ...")
        keys_to_fetch = keys
        if args.fetch_missing and not args.fetch:
            keys_to_fetch = [k for k in keys if not settings.series_file(k).exists()]
        datamod.fetch_all(settings, keys_to_fetch, force=True,
                          on_each=lambda k, st: print("   {:<14} {}".format(k, st)))
    data = datamod.load_all(settings, keys)

    formats = load_formats()
    names = list(formats) if settings.format_name.lower() == "all" else [settings.format_name.upper()]
    ui, events = load_ui(settings), load_events(settings)
    fonts, theme = Fonts(ASSETS_DIR / "fonts"), get_theme(settings.theme_name)

    for name in names:
        if name not in formats:
            raise SystemExit("unknown format {}; available: {}".format(name, ", ".join(formats)))
        print("[plot] {} ({}, {}) ...".format(name, settings.national_name, settings.locale))
        poster = Poster(settings, name, formats[name], ui, series_cfg, data, events, fonts, theme,
                        event_lines=args.event_lines, watermark=args.watermark, credits=args.credits,
                        brackets=None if args.brackets is None else args.brackets == "on")
        fig, rep = poster.build()
        suffix = args.suffix if args.suffix is not None else ("_alle-linien" if args.event_lines == "all" else "")
        paths = export(fig, settings, name, formats[name], settings.output_dir, suffix)
        print("       events placed {placed} (on alternative curve {alt}), hidden by relevance {filtered}, "
              "without anchor {na}, unplaced {up}, leader crossings {cr}".format(
                  placed=rep["placed"], alt=rep["alternative"], filtered=rep["filtered"], na=len(rep["no_anchor"]),
                  up=len(rep["unplaced"]), cr=rep["crossings_final"]))
        if rep["unplaced"]:
            print("       UNPLACED:", ", ".join(rep["unplaced"]))
        for p in paths:
            print("[done] {}".format(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
