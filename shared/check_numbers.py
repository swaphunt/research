"""Check that every number in article.md and FINDINGS.md can be traced to findings.json.

Usage:  python shared/check_numbers.py <study-dir> [extra files relative to the study, e.g. pitch/drafts.md]

Each numeric leaf in findings.json is expanded into the formats the article uses
(rounding, thousands separator, percent, absolute value, K/M/B). Numbers in the text that
do not match are listed for manual review. article.md and *.en.md are read as English (1,234.5);
other files (FINDINGS.md, drafts) are Danish and may use either 1.234,5 or 1,234.5, and a number
counts as traced if either reading matches. Years, dates, clock times, IP addresses, single digits, list numbers,
code spans and code blocks are ignored.

If data/results/private/findings_full.json exists (full key figures kept out of the public repo),
it counts as a source too; in the public repo only findings.json is there.

Numbers that are not results go in data/results/allowed_numbers.json:
    {"constants": ["0.1"], "brief": ["46"]}
"constants" are definitions (fees, thresholds), "brief" are the brief's expectations,
which FINDINGS.md quotes in order to test them. Both must be strings exactly as they appear in the text.

Cited keys: a number followed directly by one findings.json key in parentheses, e.g.
    −3.9 % (`results.fear.r180.median`)   or   n = 26 (`results.fear.r180.n`)
must be that key's value (same formats as above, and not the opposite sign). This is how n per horizon is
checked: write n with its key next to the median. Only "%" may stand between the number and the parenthesis,
and the parenthesis may hold one key only; other citations ("3189 days (`key`)", "595 of 597 (`key`)",
several keys, templates like r{h}) are not checked. Short key prefixes are declared in allowed_numbers.json: {"key_aliases": {"P": "results.label.fear.reset14"}}.

Exits with code 1 if there are numbers without a source or numbers that differ from their cited key.
"""
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

NUM = re.compile(r"(?<![\w.,])[-−]?\$?(\d[\d.,]*\d|\d)")
EN = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
DA = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?")


def readings(s: str, danish: bool) -> list:
    """The number `s` as it is written in English and, for Danish files, as Danish (converted to English)."""
    out = [s] if EN.fullmatch(s) else []
    if danish and DA.fullmatch(s):
        out.append(s.replace(".", "").replace(",", "."))
    return out


def leaves(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("desc", "source"):
                continue
            yield from leaves(v)
    elif isinstance(o, list):
        for v in o:
            yield from leaves(v)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        yield o


def variants(x) -> set:
    out = set()
    d = Decimal(repr(x))
    scaled = {d, d * 100, d / 1000, d / 1_000_000, d / 1_000_000_000}
    for v in scaled | {abs(s) for s in scaled}:
        out.add(f"{v.normalize():f}")  # full precision, e.g. 5e-05 → "0.00005"
        for nd in range(7):
            # both mathematical rounding and Python's float formatting (0.8135 → "81.3" with :.1%)
            for q in (v.quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP),
                      Decimal(f"{float(v):.{nd}f}")):
                s = f"{q:,.{nd}f}"
                out.add(s)
                out.add(s.replace(",", ""))
    return out


def strip(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"\d{4}-\d{2}-\d{2}(T[\d:]+Z?)?", "", text)
    text = re.sub(r"(?<![\d.])\d{1,2}:\d{2}(:\d{2})?(?![\d.])", "", text)  # clock times
    text = re.sub(r"(?<![\d.])\d{1,3}(\.\d{1,3}){3}(?![\d.])", "", text)  # IPv4 addresses
    text = re.sub(r"\]\([^)]*\)", "]", text)  # link and image paths
    text = re.sub(r"`[^`]*`", "", text)  # code spans (file names, keys)
    text = re.sub(r"(?m)^\s*\d+\.\s", "", text)  # list numbers
    text = re.sub(r"(?m)^#+\s*\d+[.)]?\s", "", text)  # numbered headings
    return text


CITED = re.compile(
    r"(?<![\w.,])(?<!of\s)(?<!af\s)(?P<sign>[-−+])?\$?(?P<num>\d[\d.,]*\d|\d)\s*%?\s*"  # the number, not "k of n"
    r"\((?:[^()`|]{0,40},\s*)?`(?P<key>[^`]+)`[^()`|]*\)")  # "(`key`)" or "(without 2024, `key`)", one key only


def lookup(sources: list, aliases: dict, key: str):
    """The numeric value of the dot path `key` (first part may be an alias) in one of the findings files, or None."""
    head, _, rest = key.partition(".")
    path = (aliases.get(head, head) + ("." + rest if rest else "")).split(".")
    for node in sources:
        for p in path:
            node = node.get(p) if isinstance(node, dict) else None
        v = node.get("value") if isinstance(node, dict) else None
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return v
    return None


def check_cited(text: str, sources: list, aliases: dict, danish: bool) -> list:
    """(line number, number, message) for each number that differs from the single key cited right after it."""
    bad, fenced = [], False
    for ln, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        line = re.sub(r"\d{4}-\d{2}-\d{2}(T[\d:]+Z?)?", "DATE", line)
        for m in CITED.finditer(line):
            v = lookup(sources, aliases, m["key"])
            if v is None:
                continue  # not a key (file name, template like r{h}) or not a number
            sign = m["sign"] or ""
            wrong_sign = (sign in "-−" and sign and v > 0) or (sign == "+" and v < 0)
            if wrong_sign or not any(r in variants(v) for r in readings(m["num"], danish)):
                bad.append((ln, sign + m["num"], f"differs from `{m['key']}` = {v!r}"))
    return bad


def check(study: Path, names=("article.md", "FINDINGS.md")) -> list:
    results = study / "data" / "results"
    ok, sources, aliases = set(), [], {}
    # a study may keep its full key figures privately and export a reduced findings.json
    for fj in (results / "findings.json", results / "private" / "findings_full.json"):
        if fj.exists():
            sources.append(json.loads(fj.read_text()))
            for x in leaves(sources[-1]):
                ok |= variants(x)
    allowed_file = results / "allowed_numbers.json"
    if allowed_file.exists():
        for group, vals in json.loads(allowed_file.read_text()).items():
            if group == "key_aliases":
                aliases = vals
            else:
                ok |= set(vals)

    bad = []
    for name in names:
        f = study / name
        if not f.exists():
            continue
        danish = not (name == "article.md" or name.endswith(".en.md"))
        for ln, line in enumerate(strip(f.read_text()).splitlines(), 1):
            for m in NUM.finditer(line):
                s = m.group(1)
                if any(r in ok or re.fullmatch(r"\d|(19|20)\d\d", r) for r in readings(s, danish)):
                    continue
                bad.append((name, ln, s, line.strip()[:110]))
        bad += [(name, ln, s, msg) for ln, s, msg in check_cited(f.read_text(), sources, aliases, danish)]
    return bad


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    bad = check(Path(argv[1]), ("article.md", "FINDINGS.md", *argv[2:]))
    for name, ln, s, ctx in bad:
        print(f"{name}:{ln}: '{s}'  …{ctx}")
    print(f"\n{len(bad)} numbers not traced to findings.json or different from their cited key")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
