---
name: finance-sector-screener
description: Use when researching a whole stock-market sector or industry, asking for the top or largest companies by industry within a sector, comparing industry leaders, or finding the best stocks in a sector such as healthcare, utilities, or technology.
---

# Finance Sector Screener

Turn one sector into a readable map: its industries, the largest companies in each, one consistent score per company, and the few names worth deeper work.

Size and quality are separate results. Market value decides who enters the screen; the score decides who leads it. The largest company in an industry is often not its best candidate.

The package is self-contained. Use any available market-data, browsing, and filing tools; no paid provider, API key, or companion skill is required. The helper script needs Python 3.10 or newer and no pip packages. Without current research tools, work from supplied data, date it, and mark the rest `N/A`.

Scores are a custom research rubric, not a tested forecast. Use `Candidate`, `Watch`, or `Reject`, not buy or sell instructions.

## Scope

Defaults, unless the user says otherwise: US-listed companies including ADRs, top 5 per industry, market value of at least $2B. State the defaults used. For a single industry, run the same workflow with one group. For one named company, this is the wrong skill; use single-company research.

## Workflow

1. **Build the universe.** Pull every company in the sector from one source with ticker, industry, and market value. Record the source and time. Keep that source's industry labels, and say so when a label misdescribes a company or a major peer sits under another label.
2. **Clean it.** Apply the checks below before ranking by size.
3. **Select the top names per industry.** Show fewer than the target when an industry has fewer real companies. Never pad with tiny or inactive listings.
4. **Check the market once.** Compare SPY, QQQ, or the relevant local index with its 50-day and 200-day averages. Every company gets the same M score.
5. **Collect the same metrics for every company**, from the same sources and the same date. See the CSV columns below. For every company within 15% of its 52-week high, search for a catalyst and fill in `catalyst`; otherwise it cannot get a complete score.
6. **Score** with `scripts/rank_sector.py`.
7. **Verify the leaders.** For the best name in each industry and the overall top 5, confirm quarterly EPS and sales against a company release or filing, search for recent deal news, and correct the CSV. Then run the script again.
8. **Write the digest** in the output format below.

## Checks that change the result

| Check | Why it matters | What to do |
|---|---|---|
| Foreign and OTC listings | Screeners limited to NYSE and Nasdaq omit companies such as Roche | Search for large global peers that are missing. Say which were added |
| Multiple share classes | Some sources count one class and understate market value | Compare with a second source when a company has several classes |
| Inactive, preferred, or duplicate listings | Delisted tickers and preferred shares can show large market values | Remove them, and keep one line per company |
| Pending takeover | The price is pinned near the offer, so momentum and low volatility mislead | Put the offer in the `deal` column. The script lists it separately |
| One-off gains or charges | Reported EPS growth can come from a contract exit, tax item, or asset sale | Use adjusted EPS for both periods, and state the reported figure too |
| Negative or tiny prior-year EPS | Growth percentages become meaningless | Leave `eps_growth` empty and put `turnaround` in `eps_note` |
| Live session | Prices and volume are incomplete | Use the last close, or label the data as intraday |
| Sources disagree by more than 5 points | One may include a divestiture or acquisition | Check the filing. Do not average |

## Scoring

Give the script a CSV with one row per company. `ticker`, `industry`, and `market_cap` are required. Leave anything unknown empty: an empty field gives `N/A`, never zero.

| Column | Meaning |
|---|---|
| `company` | Name |
| `eps_growth`, `sales_growth` | Latest quarter versus the same quarter a year earlier, % |
| `eps_note` | `turnaround` for a loss that became a profit, `loss` for a current loss |
| `annual_eps_growth`, `roe` | Current-year or latest annual EPS growth, and return on equity, % |
| `off_high` | Distance from the 52-week high, %, such as `-4` |
| `catalyst` | Short, sourced description of what is new. Empty means none was checked; `none` means checked and not found |
| `updown_volume`, `base_depth` | 50-day up-volume divided by down-volume, and depth of the latest 7-week range, % |
| `rs_rank` | 1-99 relative-strength rank against a broad market list, not only this sector |
| `inst_own`, `inst_change` | Institutional ownership and its recent change, % |
| `deal` | Pending takeover terms |

```bash
python3 scripts/rank_sector.py sector.csv --market 0 --top 5
```

`--market` is `2` for a confirmed uptrend, `1` for mixed, `0` for a correction, and omitted when unknown. Run `--rules` to print the exact cutoffs. Scores run from 0 to 14, seven letters of up to 2 points each. A company with any `N/A` letter shows its subtotal and coverage, and is not ranked against complete scores. Tiers A and B are `Candidate`, C is `Watch`, and the rest `Reject`. In a correction every tier drops one level, so a whole sector can end with no candidate. Report that plainly.

ROE and EPS suit most operating companies. For banks, insurers, REITs, regulated utilities, and pre-profit biotech, add one sector-specific measure to the digest, such as capital ratio, FFO, allowed return, or cash runway, and explain when the score misses what matters.

## Output

Lead with the conclusion, then use this order:

1. **Verdict:** one or two sentences naming the strongest industry, the best names, and whether the market supports buying.
2. **Sector map:** one table, one row per industry, top names across, each as `TICKER score`.
3. **Best per industry:** ticker, score, the main reason, and the main risk. Write `none` when nothing reaches `Watch`.
4. **Top 3 overall:** growth, setup with the price level to watch, and what would invalidate it.
5. **Excluded or corrected:** takeovers, one-off adjustments, missing listings, and label problems.
6. **Data:** sources, date and session, and what could not be checked.

When the user asked about one company in the sector, cover it directly after the verdict.

## Next step

The digest narrows a sector; it does not replace company research. If Investment Gem is installed, use it for business quality and valuation on the finalists. If Finance CANSLIM Screener is installed, use it to audit chart setups. Otherwise list the checks still needed. Keep valuation and technical conclusions separate.
