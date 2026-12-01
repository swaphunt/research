# extreme-fear

- **Status:** published
- **Data period:** Fear & Greed Index 2018-02-01 – 2026-10-29; last BTC close 2026-10-28
- **Published:** 2026-10-31, [https://swaphunt.dev/research/extreme-fear-bitcoin-buy-signal](https://swaphunt.dev/research/extreme-fear-bitcoin-buy-signal)

## Run

```
python -m venv venv && venv/bin/pip install -r requirements.txt
./run_all.sh
```

`run_all.sh` runs all scripts in order and finally `shared/check_numbers.py` against `article.md` (if present) and `FINDINGS.md`.

### Reproducing the published numbers

- **Versions.** `requirements.txt` pins the versions that produced the published numbers: numpy 2.5.4, pandas 3.1.0 and matplotlib 3.11.2, on Python 3.12. All random draws use seed 20261029.
- **Cutoff.** `00_extract.py` stores whatever the two APIs return on the day you run it, which is the whole history up to that day. `01_prepare.py` cuts the series to the published study's cutoff: Fear & Greed days up to and including 2026-10-29, and BTC daily candles that closed before 2026-10-29 12:00 UTC (last close 2026-10-28). Change it with `--fng-last-day` and `--btc-closed-before`, or with the environment variables `EF_FNG_LAST_DAY` and `EF_BTC_CLOSED_BEFORE` when you use `run_all.sh`. With another cutoff the episode counts and medians differ from the published ones.
- **Verifying a fresh fetch.** `data/results/fetch_log.json` is the log of our own fetch (URL, time, HTTP status, sha256 and size of each raw response). The raw responses are not redistributed, and a later fetch cannot have the same hashes for `fng.json` and the last candle page, because those responses then contain later days. So `01_prepare.py` checks the input after the cutoff instead: it computes the sha256 of the two cut series and compares them with `data/results/series_sha256.json`. If they match, the scripts run on the same input as the published study; if not, it stops and says which series differs. `--update-checksums` writes the file for a cutoff of your own.
- **Checking the text.** `shared/check_numbers.py` checks that every number in `FINDINGS.md` exists in `findings.json`, and that a number written directly before a key, such as `26 (P.r180.n)`, is that key's value. It does not check that a comparison in a sentence is right.

| Script | What |
|---|---|
| `00_extract.py` | Fetches Fear & Greed (alternative.me) and BTCUSDT daily candles (Binance) as raw responses to `data/raw/`. Uses existing raw data; `--refresh` fetches again |
| `01_prepare.py` | Applies the cutoff, checks the input against `series_sha256.json`, and writes the daily table `data/results/private/daily.csv` (index values and BTC prices; not redistributed), data quality and zone/episode counts in `findings.json` |
| `02_analysis.py` | Forward returns after episodes against all days, random days and a matched baseline; bootstrap, robustness and leave-one-year-out |
| `03_charts.py` | Three charts (PNG + SVG) for the article using `shared/chartstyle.py` |
| `04_tables.py` | The episode table for the article (`data/results/episodes_table.md`), generated from findings.json |

## Folders
- `scripts/`: numbered scripts
- `data/raw/`: created locally by `00_extract.py`; raw responses are not redistributed, see `data/SOURCES.md`
- `data/results/findings.json`: all key figures; `allowed_numbers.json`: constants and the brief's figures; `fetch_log.json` and `series_sha256.json`: see "Reproducing the published numbers"
- `charts/`: PNG and SVG
- `FINDINGS.md`: key figures, definitions and caveats
- Article: https://swaphunt.dev/research/extreme-fear-bitcoin-buy-signal

## License

The price data in this study comes from Binance Vision, which is licensed CC BY-NC-SA 4.0. Everything derived from it is therefore licensed **CC BY-NC-SA 4.0** (https://creativecommons.org/licenses/by-nc-sa/4.0/), not CC BY 4.0: the files in `data/results/`, the charts in `charts/` and the figures in `FINDINGS.md`. Non-commercial use only; share adaptations under the same licence. Credit: "SwapHunt (swaphunt.dev). Price data: Binance Vision". Code: MIT.

## Versions

- `extreme-fear-v1` (2026-10-31): first publication.
- `extreme-fear-v2` (2026-11-01): adds the credit "Price data: Binance Vision" to the method notes and every chart, and licenses everything derived from the Binance price data CC BY-NC-SA 4.0 (see License). The numbers are unchanged.
- `extreme-fear-v3` (2026-12-01): corrections after an external review ([issue #4](https://github.com/swaphunt/research/issues/4)). No published number changed. Text: the episode rule is stated as the code applies it (the first observed day counts as outside the zone), with the sensitivity of leaving out the first episode; n is given per horizon; Extreme Greed is above all days at all four horizons, not three; the data period is given per series; three claims the repo does not document are reworded. Reproducibility: cutoff parameters, pinned versions, `fetch_log.json`, checksums of the input series, and `check_numbers.py` now compares numbers with the keys cited next to them. New keys in `findings.json`: `data.cutoff.*`, `data.btc_days`, `*.no2018_n`, `*.strict_start.*`, `*.first_episode_days_observed_before`.
