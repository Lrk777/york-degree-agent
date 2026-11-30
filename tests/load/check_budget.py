"""Fail the load test if it misses the performance budget. Reads locust's load_stats.csv.
    python tests/load/check_budget.py load_stats.csv --p95-ms 800 --max-fail-pct 1
"""
import argparse
import csv
import sys

ap = argparse.ArgumentParser()
ap.add_argument("stats")
ap.add_argument("--p95-ms", type=float, default=800)
ap.add_argument("--max-fail-pct", type=float, default=1.0)
a = ap.parse_args()
rows = {r["Name"]: r for r in csv.DictReader(open(a.stats))}
agg = rows["Aggregated"]
reqs, fails = int(agg["Request Count"]), int(agg["Failure Count"])
fail_pct = 100 * fails / max(1, reqs)
p95 = float(rows["/check"]["95%"])
print(f"requests {reqs}, failures {fails} ({fail_pct:.2f}%), /check p95 {p95:.0f} ms, "
      f"throughput {float(agg['Requests/s']):.1f} req/s")
ok = fail_pct <= a.max_fail_pct and p95 <= a.p95_ms
print("within budget" if ok else f"OVER BUDGET (p95 <= {a.p95_ms} ms, failures <= {a.max_fail_pct}%)")
sys.exit(0 if ok else 1)
