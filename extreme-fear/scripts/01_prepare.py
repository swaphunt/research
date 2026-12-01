"""Combine Fear & Greed and BTC closing prices into one daily table and summarise the data basis.

Time alignment: the index value for day d has timestamp d 00:00 UTC and is known at the start of the day.
The entry price is the BTCUSDT close for the same UTC day d (Binance daily candle d 00:00-23:59 UTC),
so no information is used that was not known on the signal day.

Data cutoff: the Fear & Greed series ends on --fng-last-day and only BTC candles that closed before
--btc-closed-before are used (defaults in common.py: the published study's cutoff). With the default cutoff
the two series are compared with the sha256 values in data/results/series_sha256.json, so a fresh fetch can be
verified against the published study; --update-checksums writes that file instead.

Output: data/results/private/daily.csv, data/results/private/btc_daily.csv and data.* keys in findings.json.
"""
import argparse
import hashlib
import json
import sys
from datetime import date

import pandas as pd

import common as C

SRC = "scripts/01_prepare.py"
CHECKSUMS = C.RESULTS / "series_sha256.json"


def load_fng(last_day: date) -> pd.DataFrame:
    d = json.loads((C.RAW / "fng.json").read_text())["data"]
    f = pd.DataFrame({
        "date": pd.to_datetime([int(x["timestamp"]) for x in d], unit="s", utc=True).date,
        "fng": [int(x["value"]) for x in d],
        "fng_label": [x["value_classification"] for x in d],
    })
    assert f.date.is_unique, "duplicates in Fear & Greed"
    return f[f.date <= last_day].sort_values("date")


def load_btc(closed_before: pd.Timestamp) -> pd.DataFrame:
    rows = []
    for p in sorted(C.RAW.glob("btc_klines_*.json")):
        rows += json.loads(p.read_text())
    # only closed daily candles: close_time (field 6) must be before the fetch time and before the cutoff
    fetched_ms = min(pd.Timestamp(e["fetched_at"]).value // 10**6
                     for e in json.loads((C.RAW / "fetch_log.json").read_text()) if e["file"].startswith("btc_"))
    limit_ms = min(fetched_ms, closed_before.value // 10**6)
    rows = [r for r in rows if r[6] < limit_ms]
    b = pd.DataFrame({
        "date": pd.to_datetime([r[0] for r in rows], unit="ms", utc=True).date,
        "btc_close": [float(r[4]) for r in rows],
    }).drop_duplicates("date")
    return b.sort_values("date")


def series_sha256(fng: pd.DataFrame, btc: pd.DataFrame) -> dict:
    """sha256 of the two cut series in a fixed text form (one line per day), independent of pandas' CSV output."""
    f = "".join(f"{d.isoformat()},{v},{lbl}\n" for d, v, lbl in zip(fng.date, fng.fng, fng.fng_label))
    b = "".join(f"{d.isoformat()},{c!r}\n" for d, c in zip(btc.date, btc.btc_close.tolist()))
    return {"fng": hashlib.sha256(f.encode()).hexdigest(), "btc": hashlib.sha256(b.encode()).hexdigest()}


def verify_series(fng: pd.DataFrame, btc: pd.DataFrame, cutoff: dict, update: bool):
    """Compare the cut series with the published checksums; stop on a mismatch. Skipped for another cutoff."""
    got = {"cutoff": cutoff, "fng_days": len(fng), "btc_days": len(btc), **series_sha256(fng, btc)}
    if update or not CHECKSUMS.exists():
        CHECKSUMS.write_text(json.dumps(got, indent=2) + "\n")
        print(f"wrote {CHECKSUMS.relative_to(C.ROOT)}")
        return
    want = json.loads(CHECKSUMS.read_text())
    if want["cutoff"] != cutoff:
        print("cutoff differs from the published study; series checksums not compared")
        return
    diff = [k for k in ("fng_days", "btc_days", "fng", "btc") if got[k] != want[k]]
    if diff:
        sys.exit(f"input series differ from the published study in {diff}: got "
                 f"{ {k: got[k] for k in diff} }, expected { {k: want[k] for k in diff} }. "
                 "The source has revised its history or the fetch is incomplete; the published numbers "
                 "will not be reproduced. Nothing was written.")
    print("input series match data/results/series_sha256.json")


def episodes(fng: pd.Series, cond, reset_days: int = 14) -> int:
    """First day in the zone after at least reset_days consecutive days outside (the brief's definition).
    The first observed day counts as outside the zone: the counter starts at reset_days, so an episode can
    start before reset_days days have been observed (see episode_days in 02_analysis.py)."""
    n, outside = 0, reset_days  # the series starts "outside", so the first day in the zone counts
    for inside in cond(fng):
        if inside:
            if outside >= reset_days:
                n += 1
            outside = 0
        else:
            outside += 1
    return n


def gaps(dates: pd.Series) -> list[dict]:
    d = pd.to_datetime(pd.Series(dates)).reset_index(drop=True)
    step = d.diff().dt.days
    return [{"after": d[i - 1].date().isoformat(), "missing_days": int(step[i] - 1)} for i in step.index if step[i] > 1]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fng-last-day", default=C.FNG_LAST_DAY, help="last Fear & Greed day, YYYY-MM-DD (default %(default)s)")
    ap.add_argument("--btc-closed-before", default=C.BTC_CLOSED_BEFORE,
                    help="use only BTC daily candles closed before this UTC time (default %(default)s)")
    ap.add_argument("--update-checksums", action="store_true", help="write data/results/series_sha256.json")
    a = ap.parse_args()
    closed_before = pd.Timestamp(a.btc_closed_before)
    closed_before = closed_before.tz_localize("UTC") if closed_before.tzinfo is None else closed_before.tz_convert("UTC")
    cutoff = {"fng_last_day": date.fromisoformat(a.fng_last_day).isoformat(),
              "btc_closed_before": closed_before.strftime("%Y-%m-%dT%H:%M:%SZ")}

    fng, btc = load_fng(date.fromisoformat(a.fng_last_day)), load_btc(closed_before)
    verify_series(fng, btc, cutoff, a.update_checksums)
    df = fng.merge(btc, on="date", how="left")
    df.to_csv(C.PRIVATE / "daily.csv", index=False)
    # the whole BTC series (from 2017-08-17), so trailing returns also exist for the index's first days
    btc.to_csv(C.PRIVATE / "btc_daily.csv", index=False)

    F = C.F
    F.add("data.cutoff.fng_last_day", cutoff["fng_last_day"], "Cutoff: last Fear & Greed day used", SRC)
    F.add("data.cutoff.btc_closed_before", cutoff["btc_closed_before"],
          "Cutoff: only BTC daily candles closed before this UTC time", SRC)
    F.add("data.fng_first", str(fng.date.min()), "First Fear & Greed day", SRC)
    F.add("data.fng_last", str(fng.date.max()), "Last Fear & Greed day", SRC)
    F.add("data.fng_days", len(fng), "Days with an index value", SRC)
    g = gaps(fng.date)
    F.add("data.fng_missing_days", sum(x["missing_days"] for x in g), "Calendar days without an index value", SRC)
    (C.RESULTS / "fng_gaps.json").write_text(json.dumps(g, indent=2) + "\n")
    F.add("data.btc_first", str(btc.date.min()), "First BTCUSDT day (Binance)", SRC)
    F.add("data.btc_last", str(btc.date.max()), "Last BTCUSDT day (Binance)", SRC)
    F.add("data.btc_days", len(btc), "Days with a closed BTCUSDT daily candle", SRC)
    F.add("data.btc_missing_days", sum(x["missing_days"] for x in gaps(btc.date)), "BTC days without a closing price", SRC)
    F.add("data.fng_days_without_btc", int(df.btc_close.isna().sum()),
          "Index days without a closed BTC close (e.g. today)", SRC)

    # How many days fall in each zone under the two threshold definitions to choose between
    zones = {"fear_le25": lambda v: v <= 25, "fear_lt20": lambda v: v < 20,
             "greed_ge76": lambda v: v >= 76, "greed_gt80": lambda v: v > 80}
    for name, cond in zones.items():
        F.add(f"data.zone_days.{name}", int(cond(df.fng).sum()), f"Days in zone {name}", SRC)
        F.add(f"data.episodes_14d.{name}", episodes(df.fng, cond), f"Episodes in zone {name} (14-day reset)", SRC)
    labels = df.groupby("fng_label").fng.agg(["min", "max"])
    for lbl, r in labels.iterrows():
        key = lbl.lower().replace(" ", "_")
        F.add(f"data.label_range.{key}.min", int(r["min"]), f"Lowest value with the label '{lbl}'", SRC)
        F.add(f"data.label_range.{key}.max", int(r["max"]), f"Highest value with the label '{lbl}'", SRC)
    F.save()
    print(df.tail(3).to_string(index=False))
    print(f"{len(df)} days, {int(df.btc_close.isna().sum())} without BTC price, gaps in F&G: {g}")


if __name__ == "__main__":
    main()
