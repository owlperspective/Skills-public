import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "rank_sector.py"
STRONG = dict(eps_growth="40", sales_growth="30%", annual_eps_growth="30", roe="20", off_high="-2",
              catalyst="new drug approved", updown_volume="1.5", base_depth="10", rs_rank="95",
              inst_own="80", inst_change="2")


def run(rows, *args, ok=True):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "s.csv"
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, sorted({k for r in rows for k in r}))
            writer.writeheader()
            writer.writerows(rows)
        done = subprocess.run([sys.executable, str(SCRIPT), str(path), *args], capture_output=True, text=True)
    if ok:
        assert done.returncode == 0, done.stderr
        return done.stdout
    assert done.returncode != 0
    return done.stderr


def row(ticker, cap="10B", industry="Biotech", **extra):
    return dict(ticker=ticker, industry=industry, market_cap=cap, **extra)


def first(rows, *args):
    return json.loads(run(rows, "--json", *args))["industries"]["Biotech"][0]


class RankSector(unittest.TestCase):
    def test_full_score_and_correction_downgrade(self):
        self.assertEqual((first([row("AAA", **STRONG)], "--market", "2")["points"],
                          first([row("AAA", **STRONG)], "--market", "2")["tier"]), (14, "A"))
        self.assertEqual(first([row("AAA", **STRONG)], "--market", "0")["tier"], "B")

    def test_missing_is_not_zero(self):
        r = first([row("AAA", **{**STRONG, "roe": ""})], "--market", "2")
        self.assertIsNone(r["letters"]["A"])
        self.assertEqual((r["assessed"], r["tier"]), (6, "Undetermined"))

    def test_unknown_market_leaves_tier_open(self):
        self.assertEqual(first([row("AAA", **STRONG)])["tier"], "Undetermined")

    def test_unchecked_catalyst_is_not_none_found(self):
        self.assertIsNone(first([row("A", **{**STRONG, "catalyst": ""})])["letters"]["N"])
        self.assertEqual(first([row("A", **{**STRONG, "catalyst": "none"})])["letters"]["N"], 1)

    def test_size_selects_and_score_ranks(self):
        rows = [row("BIG", "1.2T", **{**STRONG, "rs_rank": "10"}), row("MID", "50B", **STRONG), row("TINY", "1B", **STRONG)]
        out = json.loads(run(rows, "--json", "--top", "2", "--market", "2"))
        self.assertEqual([r["ticker"] for r in out["industries"]["Biotech"]], ["BIG", "MID"])
        self.assertEqual(out["ranking"], ["MID", "BIG"])

    def test_deal_is_listed_but_not_ranked(self):
        rows = [row("AAA", **STRONG, deal="$175 cash"), row("BBB", **STRONG)]
        self.assertEqual(json.loads(run(rows, "--json"))["ranking"], ["BBB"])
        self.assertIn("AAA: $175 cash", run(rows))

    def test_turnaround_and_loss(self):
        self.assertEqual(first([row("A", sales_growth="52", eps_note="turnaround")])["letters"]["C"], 1)
        self.assertEqual(first([row("A", sales_growth="5", eps_note="loss")])["letters"]["C"], 0)

    def test_bad_input_is_rejected(self):
        self.assertIn("not a number", run([row("A", roe="abc")], ok=False))
        self.assertIn("duplicate", run([row("A"), row("a")], ok=False))
        self.assertIn("Missing required", run([{"ticker": "A"}], ok=False))


if __name__ == "__main__":
    unittest.main()
