"""Paths and shared helpers for the study. Import with `import common as C` in every script."""
import os
import sys
from pathlib import Path

# Data cutoff of the published study. `00_extract.py` stores whatever the APIs return on the day it runs;
# `01_prepare.py` cuts the series here, so a later fetch gives the same days as the published numbers.
# Override with the environment variables or with the options of `01_prepare.py`.
FNG_LAST_DAY = os.environ.get("EF_FNG_LAST_DAY", "2026-10-29")  # last Fear & Greed day (UTC date), inclusive
# only BTC daily candles that closed before this UTC time are used
BTC_CLOSED_BEFORE = os.environ.get("EF_BTC_CLOSED_BEFORE", "2026-10-29T12:00:00Z")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RESULTS = ROOT / "data" / "results"
PRIVATE = RESULTS / "private"  # near-raw or per-domain files; never exported to the public repo
CHARTS = ROOT / "charts"
PRIVATE.mkdir(parents=True, exist_ok=True)

# shared/ (chartstyle, db, findings) lives in the repo root: two levels above the study in the monorepo,
# one level in the public repo. Search upwards so the same code works in both places.
SHARED = next(p / "shared" for p in ROOT.parents if (p / "shared").is_dir())
sys.path.insert(0, str(SHARED))

from findings import Findings  # noqa: E402

F = Findings(RESULTS / "findings.json")
