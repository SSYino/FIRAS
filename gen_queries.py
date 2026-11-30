#!/usr/bin/env python3
"""Generate static query files for the FIRAS extent sweep (paper Section 5.1).

Each query interval has length = extent% of the domain and a uniformly random
position inside the domain. Output format matches data/Static/BTC_queries.txt:
one "lo hi" pair per line.

Sanity check: --extents 1 --n 1000 produces queries of length 68764, exactly
like the shipped BTC_queries.txt (1% of the 6,876,400 domain).

Example:
    python3 gen_queries.py --data data/Static/BTC.txt --outdir data/Static
"""
import argparse
import os
import random


def domain_of(path):
    lo, hi = None, None
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) < 2:
                continue
            a, b = int(p[0]), int(p[1])
            lo = a if lo is None else min(lo, a)
            hi = b if hi is None else max(hi, b)
    return lo, hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/Static/BTC.txt",
                    help="interval file, used only to read the domain")
    ap.add_argument("--domain", type=int, default=None,
                    help="domain size; overrides --data (BTC: 6876400)")
    ap.add_argument("--extents", type=float, nargs="+",
                    default=[0.01, 0.1, 1, 10], help="query extents in percent")
    ap.add_argument("--n", type=int, default=10000, help="queries per file")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--outdir", default="data/Static")
    ap.add_argument("--prefix", default="BTC_queries_")
    a = ap.parse_args()

    if a.domain is not None:
        lo, hi = 0, a.domain
    else:
        lo, hi = domain_of(a.data)
    size = hi - lo
    os.makedirs(a.outdir, exist_ok=True)

    for ext in a.extents:
        length = round(size * ext / 100.0)
        rng = random.Random(a.seed)  # same positions pattern for every extent
        path = os.path.join(a.outdir, f"{a.prefix}{ext:g}.txt")
        with open(path, "w") as f:
            for _ in range(a.n):
                start = rng.randint(lo, hi - length)
                f.write(f"{start} {start + length}\n")
        print(f"{path}: {a.n} queries, length {length} ({ext:g}% of {size})")


if __name__ == "__main__":
    main()
