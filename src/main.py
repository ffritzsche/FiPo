# -*- coding: utf-8 -*-
"""FinancePoster command line entry point.

Examples:
    python src/main.py                      # use cached data, render poster
    python src/main.py --fetch              # force re-download everything
    python src/main.py --locale en          # English poster
    python src/main.py --fetch --locale en  # English data + rendering

The config (national index, date range, output size, ...) lives in
config/settings.json.
"""

import argparse
import sys


def _existing_args():
    p = argparse.ArgumentParser(description="FinancePoster generator")
    p.add_argument("--fetch", action="store_true",
                   help="re-download all data from the public sources")
    p.add_argument("--locale", default=None,
                   help="language override (de/en), replaces settings.json")
    return p


def main(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    args = _existing_args().parse_args(argv)

    from settings import load_settings
    from events import load_events, get_ui
    import data as datamod
    import poster

    settings = load_settings()
    if args.locale:
        settings._data["locale"] = args.locale

    data_dir = settings.data_dir
    data_dir.mkdir(parents=True, exist_ok=True)

    refresh = args.fetch or settings._data.get("refresh", False)
    if refresh:
        print("[fetch] downloading series ...")

        def on_each(key, status):
            print("   {:<14} {}".format(key, status))

        dataframes = datamod.fetch_all(settings, force=True, on_each=on_each)
    else:
        print("[data] loading cached files from {}".format(data_dir))
        dataframes = datamod.load_all(settings)

    events, national_events = load_events(settings)
    ui = get_ui(settings)

    print("[plot] rendering poster ({}) ...".format(settings.locale))
    files = poster.render_to(
        settings.output_dir, settings, ui, dataframes, events, national_events,
        tag=settings.locale,
    )
    for path in files:
        print("[done] {}".format(path))
    return 0


if __name__ == "__main__":
    sys.exit(main())