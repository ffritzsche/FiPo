# -*- coding: utf-8 -*-
"""Downloader for the FinancePoster market/indicator data.

All sources are public and free of charge:

* FRED (St. Louis Fed) .. CC-BY-4.0 licensed CSV export, no API key needed
* ECB ................... official 'Changes in ECB interest rates' web table
* Frankfurter.app ....... daily ECB reference exchange rates (no key)
* Yahoo Finance ......... free daily end-of-day quotes for indices, gold,
                          commodities and crypto (no key)

Each series is written to ``data/<key>.csv`` with columns ``date,value``.
"""

import datetime
import io
import re

import pandas as pd
import requests

from settings import ROOT, CONFIG_DIR

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

HEADERS = {"User-Agent": USER_AGENT}

# description of every panel: source-type, source-id,
# optional second id (needed for the spread = DGS10 - DGS2)
SERIES_DEF = {
    "fed_rate": ("fred", "DFF"),
    "oil": ("fred", "DCOILBRENTEU"),
    "us_2y10y": ("fred_pair", "DGS10", "DGS2"),
    "ezb_rate": ("ecb", None),
    "eur_usd": ("frankfurter", None),
    "gold": ("yahoo", "GC=F"),
    "btc": ("yahoo", "BTC-USD"),
    "nasdaq": ("yahoo", "^IXIC"),
    "sp500": ("yahoo", "^GSPC"),
    "eurostoxx600": ("yahoo", "^STOXX"),
    "national": ("yahoo", "@SYMBOL@"),  # replaced from settings
}

_PANEL_KEYS = [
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


def _ts_to_date(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d").date()


def _as_float(value):
    """Return float or None; tolerates '-', NaN, 'n/a' tokens."""
    if value is None:
        return None
    try:
        f = float(value)
        return f
    except (TypeError, ValueError):
        return None


def _download_bytes(url):
    """Download bytes; prefers requests, falls back to curl.exe (Windows).

    The bundled urllib3/pyopenssl in some Python installs cannot complete TLS
    handshakes with a few hosts (e.g. fred.stlouisfed.org). curl.exe is used
    as a drop-in replacement then. stdout piping via subprocess can corrupt
    the transfer on this machine, so curl writes to a temp file instead.
    """
    try:
        resp = requests.get(url, headers=HEADERS, timeout=60)
        resp.raise_for_status()
        return resp.content
    except Exception:
        import os
        import subprocess
        import tempfile

        fd, tmp = tempfile.mkstemp(suffix=".dat", prefix="fposter_")
        os.close(fd)
        try:
            cmd = ["curl.exe", "-sS", "-m", "120", "-o", tmp, url]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if proc.returncode != 0:
                raise RuntimeError(
                    "curl fallback failed ({}) for {}".format(
                        proc.stderr.decode("utf-8", "replace")[:300], url
                    )
                )
            with open(tmp, "rb") as fh:
                return fh.read()
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read_csv_url(url):
    """Download CSV text and parse it. Works even if plain urllib gets blocked."""
    content = _download_bytes(url)
    text = content.decode("utf-8", errors="replace")
    return pd.read_csv(io.StringIO(text))


# ----------------------------------------------------------------------------
# FRED
# ----------------------------------------------------------------------------
def _fetch_fred(series_id):
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + series_id
    df = _read_csv_url(url)
    date_col = [c for c in df.columns if c.lower() == "observation_date"][0]
    val_col = [c for c in df.columns if c != date_col][0]
    out = df[[date_col, val_col]].copy()
    out.columns = ["date", "value"]
    out["date"] = pd.to_datetime(out["date"])
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    return out.set_index("date")["value"].astype(float)


def _fetch_fred_pair(id_long, id_short):
    long_s = _fetch_fred(id_long).rename(id_long)
    short_s = _fetch_fred(id_short).rename(id_short)
    merged = pd.concat([long_s, short_s], axis=1)
    merged = merged.ffill().dropna()
    return (merged[id_long] - merged[id_short]).astype(float)


# ----------------------------------------------------------------------------
# ECB - key policy interest rate (main refinancing operations)
# Official ECB web table 'Changes in ECB interest rates'. The local Python
# environment cannot validate the ECB certificate chain (old CA bundle), so
# certificate verification is disabled for this single host on purpose.
# ----------------------------------------------------------------------------
_ECB_PAGE = (
    "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/"
    "key_ecb_interest_rates/html/index.en.html"
)

_ECB_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _fetch_ecb():
    content = _download_bytes(_ECB_PAGE)
    tables = pd.read_html(
        io.StringIO(content.decode("utf-8", errors="replace")),
        flavor="html5lib",
    )
    if not tables:
        raise RuntimeError("ECB page: no interest-rate table found")
    t = tables[0]
    t.columns = ["year", "daymonth", "depo", "mro_fixed", "mro_var", "mrf"]
    # the year column is only printed for the first row of each group
    t["year"] = pd.to_numeric(t["year"], errors="coerce").ffill()

    dates = []
    rates = []
    date_re = re.compile(r"(\d{1,2})\s+([A-Za-z]{3,4})")
    for _idx, row in t.iterrows():
        dm = str(row["daymonth"])
        m = date_re.match(dm.strip())
        if m is None:
            continue  # footnote / footer rows
        year = row["year"]
        if year is None or (isinstance(year, float) and (year != year or not bool(year))):
            continue
        month = _ECB_MONTHS.get(m.group(2).lower()[:3])
        if month is None:
            continue
        dates.append(datetime.date(int(year), month, int(m.group(1))))
        mro = _as_float(row["mro_fixed"])
        mro_v = _as_float(row["mro_var"])
        depo = _as_float(row["depo"])
        if mro is not None:
            rates.append(mro)
        elif mro_v is not None:
            rates.append(mro_v)
        elif depo is not None:
            rates.append(depo + 0.15)
        else:
            rates.append(depo)

    series = pd.Series(rates, index=pd.DatetimeIndex(dates), dtype=float)
    series = series[~series.index.duplicated(keep="last")].sort_index()

    # daily step function
    full = pd.Series(
        series.reindex(
            pd.date_range(series.index.min(), datetime.date(2026, 12, 31), freq="D")
        ).ffill(),
        dtype=float,
    )
    return full


# ----------------------------------------------------------------------------
# Frankfurter.app - ECB reference rates, daily
# ----------------------------------------------------------------------------
def _fetch_frankfurter(start, end):
    url = "https://api.frankfurter.app/{start}..{end}?from=EUR&to=USD".format(
        start=start, end=end
    )
    resp = requests.get(url, headers=HEADERS, timeout=90)
    resp.raise_for_status()
    payload = resp.json()
    dates = []
    values = []
    for day, rates in payload.get("rates", {}).items():
        if "USD" in rates:
            dates.append(pd.to_datetime(day))
            values.append(float(rates["USD"]))
    out = pd.Series(values, index=dates, dtype=float)
    out = out[~out.index.duplicated()]
    return out.sort_index()


# ----------------------------------------------------------------------------
# Yahoo Finance - daily end-of-day quotes for indices, gold futures, crypto
# Free JSON chart API; no API key required. Symbols: ^GSPC, ^IXIC, ^STOXX,
# ^GDAXI, GC=F, BTC-USD, ...
# ----------------------------------------------------------------------------
def _fetch_yahoo(symbol, start, end):
    import time as _time
    import urllib.parse

    p1 = int(pd.Timestamp(start).timestamp())
    p2 = int(pd.Timestamp(end).timestamp())
    quoted = urllib.parse.quote(symbol, safe="")
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
        "?period1={p1}&period2={p2}&interval=1d".format(
            sym=quoted, p1=p1, p2=p2
        )
    )
    last_exc = None
    for host in ("query1", "query2"):
        try:
            resp = requests.get(
                url.replace("query1", host), headers=HEADERS, timeout=120
            )
            resp.raise_for_status()
            payload = resp.json()
            result = payload.get("chart", {}).get("result")
            if not result:
                raise RuntimeError(
                    "Yahoo error for {}: {}".format(
                        symbol, payload.get("chart", {}).get("error")
                    )
                )
            entry = result[0]
            ts = entry.get("timestamp", [])
            closes = entry["indicators"]["quote"][0].get("close", [])
            rows = [
                (pd.to_datetime(t, unit="s"), float(c))
                for t, c in zip(ts, closes)
                if c is not None
            ]
            out = pd.Series(
                [v for _, v in rows], index=[d for d, _ in rows], dtype=float
            )
            out = out[~out.index.duplicated()].sort_index()
            return out
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            _time.sleep(2)
    raise RuntimeError("Yahoo fetch failed for {}: {!r}".format(symbol, last_exc))


# ----------------------------------------------------------------------------
# orchestrator
# ----------------------------------------------------------------------------
def resolve_series_definitions(settings):
    defs = {}
    for key in _PANEL_KEYS:
        defs[key] = list(SERIES_DEF[key])
        if defs[key][1] == "@SYMBOL@":
            defs[key][1] = settings.national_symbol
    return defs


def fetch_all(settings, force=False, on_each=None):
    """Download all series into data/<key>.csv. Returns dict key -> DataFrame.

    ``force`` re-downloads even if the CSV already exists.
    ``on_each`` is an optional callback (key) for progress reporting.
    """
    data_dir = settings.data_dir
    data_dir.mkdir(parents=True, exist_ok=True)

    start = settings.date_start
    end = settings.date_end
    defs = resolve_series_definitions(settings)

    result = {}
    for key in _PANEL_KEYS:
        target = data_dir / (key + ".csv")
        if not force and target.exists():
            result[key] = _read_local(target)
            if on_each:
                on_each(key, "cached")
            continue

        kind = defs[key][0]
        if kind == "fred":
            series = _fetch_fred(defs[key][1])
        elif kind == "fred_pair":
            series = _fetch_fred_pair(defs[key][1], defs[key][2])
        elif kind == "ecb":
            series = _fetch_ecb()
        elif kind == "frankfurter":
            series = _fetch_frankfurter(start, end)
        elif kind == "yahoo":
            series = _fetch_yahoo(defs[key][1], start, end)
        else:
            raise ValueError("unknown source kind: " + kind)

        series = series.loc[pd.Timestamp(start): pd.Timestamp(end)]
        _save_local(target, series)
        result[key] = pd.DataFrame({"value": series})
        if on_each:
            on_each(key, "downloaded")
    return result


def _read_local(path):
    df = pd.read_csv(path, parse_dates=["date"])
    df = df.dropna(subset=["value"])
    df = df.set_index("date")["value"]
    return pd.DataFrame({"value": df})


def _save_local(path, series):
    out = pd.DataFrame({"value": series})
    out.index.name = "date"
    out.to_csv(path)


def load_all(settings):
    """Load previously downloaded data from disk without network access."""
    data_dir = settings.data_dir
    result = {}
    for key in _PANEL_KEYS:
        path = data_dir / (key + ".csv")
        result[key] = _read_local(path)
    return result