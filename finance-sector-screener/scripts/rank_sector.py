#!/usr/bin/env python3
"""Rank a sector by industry from a CSV of company metrics.

Selects the largest companies per industry, scores each on one 0-14
CANSLIM-style scorecard, and prints Markdown (or JSON). It reads a local CSV
only: no network access, no API key, no trading. Missing values stay N/A.

Usage:
    python3 scripts/rank_sector.py sector.csv --market 1 --top 5
    python3 scripts/rank_sector.py sector.csv --market 0 --json
    python3 scripts/rank_sector.py --rules
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys

RULES = """Each letter scores 0-2. Any missing input it needs gives N/A.
C  2: EPS growth >= 25 and sales growth >= 25
   1: either >= 25, or both positive, or a turnaround with positive sales growth
   0: otherwise, including a current loss with sales growth below 25
A  2: annual EPS growth >= 25 and ROE >= 17    1: both positive    0: otherwise
N  2: within 5% of the 52-week high and a sourced catalyst
   1: within 15% of the high, or a sourced catalyst    0: otherwise
   (catalyst not checked and within 15% of the high: N/A)
S  2: up/down volume >= 1.2 and base depth <= 15
   1: up/down volume >= 1.0 or base depth <= 12    0: otherwise
L  2: RS rank >= 85    1: RS rank >= 60    0: otherwise
I  2: ownership >= 60 and change > 1
   1: ownership >= 40 and change > -5    0: otherwise
M  the --market value, the same for every company
Tiers: 12-14 A, 9-11 B, 6-8 C, below 6 Reject. --market 0 lowers each tier one level."""

LETTERS = "CANSLIM"
TIERS = ["A", "B", "C", "Reject"]
REQUIRED = ("ticker", "industry", "market_cap")
NUMERIC = ("market_cap", "eps_growth", "sales_growth", "annual_eps_growth", "roe", "off_high",
           "updown_volume", "base_depth", "rs_rank", "inst_own", "inst_change")


def number(text: str | None, where: str) -> float | None:
    """Parse '12.5', '12.5%', '1,200' or '3.4B'. Blank and N/A become None."""
    raw = (text or "").strip().replace(",", "").rstrip("%").lstrip("$")
    if raw.lower() in ("", "-", "n/a", "na", "nan", "none"):
        return None
    scale = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}.get(raw[-1].upper(), 1)
    try:
        value = float(raw[:-1] if scale != 1 else raw) * scale
    except ValueError:
        sys.exit(f"{where}: '{text}' is not a number")
    if not math.isfinite(value):
        sys.exit(f"{where}: '{text}' is not a finite number")
    return value


def read_rows(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            sys.exit(f"Missing required column(s): {', '.join(missing)}")
        rows, seen = [], set()
        for line, raw in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in raw.items() if isinstance(k, str) and not isinstance(v, list)}
            for key in NUMERIC:
                row[key] = number(row.get(key), f"line {line}, {key}")
            row["ticker"] = row["ticker"].upper()
            if not row["ticker"] or not row["industry"] or row["market_cap"] is None:
                sys.exit(f"line {line}: ticker, industry and market_cap are required")
            if row["ticker"] in seen:
                sys.exit(f"line {line}: duplicate ticker {row['ticker']}")
            seen.add(row["ticker"])
            rows.append(row)
    if not rows:
        sys.exit("The CSV has no companies")
    return rows


def score(row: dict, market: int | None) -> dict:
    """Return {letter: 0|1|2|None}; None means not assessable."""
    s: dict[str, int | None] = dict.fromkeys(LETTERS)
    eps, sales, note = row["eps_growth"], row["sales_growth"], row.get("eps_note", "").lower()
    if note not in ("", "turnaround", "loss"):
        sys.exit(f"{row['ticker']}: eps_note must be 'turnaround', 'loss' or empty")
    if sales is not None:
        if note == "loss":
            s["C"] = 1 if sales >= 25 else 0
        elif note == "turnaround":
            s["C"] = 1 if sales > 0 else 0
        elif eps is not None:
            s["C"] = 2 if min(eps, sales) >= 25 else 1 if max(eps, sales) >= 25 or min(eps, sales) > 0 else 0
    annual, roe = row["annual_eps_growth"], row["roe"]
    if annual is not None and roe is not None:
        s["A"] = 2 if annual >= 25 and roe >= 17 else 1 if annual > 0 and roe > 0 else 0
    high, catalyst = row["off_high"], row.get("catalyst", "")
    if high is not None:
        if not catalyst:
            s["N"] = None if high >= -15 else 0
        else:
            found = catalyst.lower() != "none"
            s["N"] = 2 if found and high >= -5 else 1 if found or high >= -15 else 0
    volume, depth = row["updown_volume"], row["base_depth"]
    if volume is not None and depth is not None:
        s["S"] = 2 if volume >= 1.2 and depth <= 15 else 1 if volume >= 1 or depth <= 12 else 0
    if row["rs_rank"] is not None:
        s["L"] = 2 if row["rs_rank"] >= 85 else 1 if row["rs_rank"] >= 60 else 0
    own, change = row["inst_own"], row["inst_change"]
    if own is not None and change is not None:
        s["I"] = 2 if own >= 60 and change > 1 else 1 if own >= 40 and change > -5 else 0
    s["M"] = market
    return s


def evaluate(row: dict, market: int | None) -> dict:
    letters = score(row, market)
    known = [v for v in letters.values() if v is not None]
    result = {"ticker": row["ticker"], "company": row.get("company", ""), "industry": row["industry"],
              "market_cap": row["market_cap"], "letters": letters, "points": sum(known),
              "assessed": len(known), "deal": row.get("deal", ""), "tier": "Undetermined"}
    if len(known) == len(LETTERS):
        level = 0 if sum(known) >= 12 else 1 if sum(known) >= 9 else 2 if sum(known) >= 6 else 3
        result["tier"] = TIERS[min(3, level + (market == 0))]
    return result


def label(r: dict) -> str:
    if r["deal"]:
        return f"{r['ticker']} deal"
    if r["assessed"] < len(LETTERS):
        return f"{r['ticker']} {r['points']}* ({r['assessed']}/7)"
    return f"{r['ticker']} {r['points']}"


def money(value: float) -> str:
    return f"${value / 1e12:.2f}T" if value >= 1e12 else f"${value / 1e9:.1f}B"


def cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="?", help="CSV with ticker, industry, market_cap and optional metrics")
    ap.add_argument("--top", type=int, default=5, help="largest companies to keep per industry (default 5)")
    ap.add_argument("--market", type=int, choices=(0, 1, 2), help="M score; omit when unknown")
    ap.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    ap.add_argument("--rules", action="store_true", help="print the scoring cutoffs and exit")
    args = ap.parse_args()
    if args.rules:
        print(RULES)
        return
    if not args.csv:
        ap.error("give a CSV file, or --rules")
    if args.top < 1:
        ap.error("--top must be at least 1")

    groups: dict[str, list[dict]] = {}
    for row in sorted(read_rows(args.csv), key=lambda r: -r["market_cap"]):
        group = groups.setdefault(row["industry"], [])
        if len(group) < args.top:
            group.append(evaluate(row, args.market))
    companies = [r for group in groups.values() for r in group]
    ranked = sorted((r for r in companies if not r["deal"]),
                    key=lambda r: (r["assessed"] < 7, -r["points"], -r["market_cap"]))
    if args.json:
        json.dump({"market": args.market, "industries": groups, "ranking": [r["ticker"] for r in ranked]},
                  sys.stdout, indent=2)
        print()
        return

    width = max(len(g) for g in groups.values())
    print("## Sector map (largest first)\n")
    print("| Industry | " + " | ".join(f"#{i + 1}" for i in range(width)) + " |")
    print("|---" * (width + 1) + "|")
    for name, group in groups.items():
        print(f"| {cell(name)} | " + " | ".join([label(r) for r in group] + ["-"] * (width - len(group))) + " |")
    print("\n## Ranking\n")
    print("| Ticker | Industry | Market value | Score | Tier | " + " | ".join(LETTERS) + " |")
    print("|---" * (5 + len(LETTERS)) + "|")
    for r in ranked:
        total = str(r["points"]) if r["assessed"] == 7 else f"{r['points']}* ({r['assessed']}/7)"
        marks = " | ".join("N/A" if r["letters"][c] is None else str(r["letters"][c]) for c in LETTERS)
        print(f"| {r['ticker']} | {cell(r['industry'])} | {money(r['market_cap'])} | {total} | {r['tier']} | {marks} |")
    if any(r["assessed"] < 7 for r in companies):
        print("\n`*` Subtotal only: letters are missing, so the company is not ranked against complete scores.")
    deals = [r for r in companies if r["deal"]]
    if deals:
        print("\n## Pending deals, not ranked\n")
        for r in deals:
            print(f"- {r['ticker']}: {r['deal']}")


if __name__ == "__main__":
    main()
