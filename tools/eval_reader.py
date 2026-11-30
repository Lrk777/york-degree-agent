"""Measure the transcript reader on synthetic students in every text layout (plain text, CSV, PDF-style text).

  python tools/eval_reader.py --n 40                 # 12 layouts, clean and noisy
  python tools/eval_reader.py --n 40 --show 5        # print the first 5 failures
Screenshots are measured by tools/eval_ocr.py.
"""
from __future__ import annotations

import argparse
import collections
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from transcript_gen import COURSES, LAYOUTS, noisy, render, student  # noqa: E402
from ydn.transcript import parse_transcript_text  # noqa: E402

KNOWN = {c[1] for c in COURSES}
CREDITS = {f"{c[1]} {c[2]}": c[3] for c in COURSES}


TITLES = {f"{c[1]} {c[2]}": c[4] for c in COURSES}


def lookup(code):
    return CREDITS.get(code.key)


def tlookup(code):
    return TITLES.get(code.key)


def score(attempts, key):
    got = {a.code.key: a for a in attempts}
    s = collections.Counter()
    for k, (cr, g, st) in key.items():
        s["expected"] += 1
        a = got.get(k)
        if not a:
            s["missed"] += 1
            continue
        s["found"] += 1
        s["credits_ok"] += abs(a.credits - cr) < 1e-6
        s["status_ok"] += a.status == st
        s["grade_ok"] += (a.grade or "IP") == g or (g == "IP" and a.status == "in_progress")
    s["extra"] += sum(1 for k in got if k not in key)
    return s


def report(name, s):
    e = max(1, s["expected"])
    f = max(1, s["found"])
    return (f"{name:<24} courses found {100 * s['found'] / e:5.1f}%  extra {s['extra']:3d}  "
            f"credits {100 * s['credits_ok'] / f:5.1f}%  grade {100 * s['grade_ok'] / f:5.1f}%  "
            f"status {100 * s['status_ok'] / f:5.1f}%   (n={s['expected']})")


def run_text(n, seed, noise_levels=(0.0, 0.25)):
    total = collections.Counter()
    fails = []
    for lay in range(LAYOUTS):
        for noise in noise_levels:
            s = collections.Counter()
            for i in range(n):
                rng = random.Random(seed * 100000 + lay * 1000 + i + int(noise * 10))
                rows, key = student(rng)
                text = render(rows, lay, rng)
                if noise:
                    text = noisy(text, rng, noise)
                got = parse_transcript_text(text, KNOWN, lookup, tlookup)
                sc = score(got, key)
                s.update(sc)
                if sc["missed"] or sc["extra"] or sc["status_ok"] < sc["found"] or sc["credits_ok"] < sc["found"]:
                    fails.append((lay, noise, i, text, got, key))
            total.update(s)
            print(report(f"layout {lay} noise {noise}", s))
    print(report("ALL TEXT", total))
    return total, fails


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mode", default="text")
    ap.add_argument("--show", type=int, default=0)
    a = ap.parse_args()
    if a.mode == "text":
        total, fails = run_text(a.n, a.seed)
        for lay, noise, i, text, got, key in fails[: a.show]:
            gk = {x.code.key: x for x in got}
            print("=" * 80, f"layout {lay} noise {noise} #{i}")
            for k, (cr, g, st) in key.items():
                x = gk.get(k)
                if not x or x.status != st or abs(x.credits - cr) > 1e-6:
                    print(f"  {k:10} want {cr} {g:3} {st:12} got {x and (x.credits, x.grade, x.status, x.line)}")
            for k in gk:
                if k not in key:
                    print("  EXTRA", k, gk[k].line)
