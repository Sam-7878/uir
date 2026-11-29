"""T167: power of the paired exact McNemar test with Holm correction, by simulation (10^4 replicates per scenario).

Each scenario gives the per-case probability that the baseline errs (p_b) and that UIR errs (p_u), treated as
independent within a case (a conservative choice when errors are positively correlated), the number of paired
cases n, and the number m of comparisons inside one model's Holm family (5 baselines x 2 endpoints = 10, or 4 x 2 = 8).
Power is the probability that this comparison is rejected at familywise alpha = 0.05 when it is the strongest effect
in the family (Holm step 1, threshold alpha/m) — an optimistic upper bound for weaker comparisons.
"""
import argparse
import json
import math
import random

import numpy as np


def mcnemar_p(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def power(p_b, p_u, n, m, reps=10000, seed=126):
    rng = np.random.default_rng(seed)
    base = rng.random((reps, n)) < p_b
    uir = rng.random((reps, n)) < p_u
    b = (base & ~uir).sum(axis=1)
    c = (uir & ~base).sum(axis=1)
    cache = {}
    hits = 0
    for bi, ci in zip(b.tolist(), c.tolist()):
        key = (bi, ci)
        if key not in cache:
            cache[key] = mcnemar_p(bi, ci)
        hits += cache[key] <= 0.05 / m
    return hits / reps


def min_discordant(m, alpha=0.05):
    """Smallest one-sided count of discordant pairs (all in one direction) giving p <= alpha/m."""
    k = 1
    while 2 * 0.5 ** k > alpha / m:
        k += 1
    return k


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", required=True, help="JSON list of {name, p_b, p_u}")
    parser.add_argument("--ns", default="150,300,600,900")
    parser.add_argument("--m", type=int, default=8)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    scenarios = json.loads(open(args.scenarios).read())
    ns = [int(x) for x in args.ns.split(",")]
    rows = []
    for s in scenarios:
        for n in ns:
            rows.append({**s, "n": n, "m": args.m, "power": round(power(s["p_b"], s["p_u"], n, args.m), 3)})
            print(rows[-1], flush=True)
    json.dump({"min_one_sided_discordant_for_holm_step1": min_discordant(args.m), "rows": rows}, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
