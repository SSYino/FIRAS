#!/usr/bin/env python3
"""Chi-square uniformity analysis for the output of test_sampling.exec.

Usage:
    python3 analyze_sampling.py sampling.log [more.log ...] [--outdir results]

Each QUERY line holds a chi-square statistic for "every one of the k results is
sampled with probability 1/k". Under a correct sampler the per-query p-values
are Uniform(0,1); we check that with a Kolmogorov-Smirnov test across queries.
Writes results/sampling_test.md and results/fig_sampling_pvalues.png.
"""
import argparse
import math
import os
import re

MODES = ["correct", "stdalias", "reseed", "biased"]
DESC = {
    "correct": "FIRAS sampling step, seeded once (clean test of the algorithm)",
    "stdalias": "like correct, but candidate lists chosen with std::discrete_distribution instead of the repo's alias class",
    "reseed": "same as correct, but srand(time(NULL)) before every call, as in the benchmark executables",
    "biased": "deliberately wrong sampler (lists picked uniformly) - must FAIL",
}


def chi2_sf(x, df):
    try:
        from scipy.stats import chi2
        return float(chi2.sf(x, df))
    except ImportError:
        # Wilson-Hilferty normal approximation, accurate for df >= ~100
        z = ((x / df) ** (1.0 / 3) - (1 - 2.0 / (9 * df))) / math.sqrt(2.0 / (9 * df))
        return 0.5 * math.erfc(z / math.sqrt(2))


def ks_uniform(ps):
    n = len(ps)
    ps = sorted(ps)
    d = max(max((i + 1) / n - p, p - i / n) for i, p in enumerate(ps))
    lam = (math.sqrt(n) + 0.12 + 0.11 / math.sqrt(n)) * d
    if lam < 1e-9:
        return d, 1.0
    s = sum((-1) ** (j - 1) * math.exp(-2 * j * j * lam * lam) for j in range(1, 101))
    return d, max(0.0, min(1.0, 2 * s))


def parse(path):
    runs, cur = {}, None
    for ln in open(path, errors="replace"):
        m = re.match(r"^\s*Mode\s*:\s*(\w+)", ln)
        if m:
            cur = runs.setdefault(m.group(1), [])
            continue
        if ln.startswith("QUERY") and cur is not None:
            cur.append({k: float(v) for k, v in re.findall(r"(\w+)=([-\d.eE+]+)", ln)})
    return runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--outdir", default="results")
    a = ap.parse_args()
    runs = {}
    for p in a.logs:
        for mode, rows in parse(p).items():
            runs.setdefault(mode, []).extend(rows)
    if not runs:
        raise SystemExit("no QUERY lines found")
    os.makedirs(a.outdir, exist_ok=True)

    rows_md, pvals = [], {}
    for mode in MODES:
        rs = runs.get(mode)
        if not rs:
            continue
        ps = [chi2_sf(r["chi2"], r["df"]) for r in rs]
        pvals[mode] = ps
        d, pks = ks_uniform(ps)
        exact = sum(1 for r in rs if r["exact"] == 1)
        dups = int(sum(r["dups"] for r in rs))
        ratio = sum(r["chi2"] / r["df"] for r in rs) / len(rs)
        low05 = sum(1 for p in ps if p < 0.05)
        same = sum(r.get("identical_calls", 0) for r in rs)
        calls = sum(r.get("calls", 0) for r in rs)
        verdict = "consistent with uniform" if pks > 0.01 else "NOT uniform"
        vr = [r["alloc_var_ratio"] for r in rs if r.get("alloc_var_ratio", -1) >= 0]
        zs = sorted(r["alloc_max_z"] for r in rs if "alloc_max_z" in r)
        tdup = int(sum(r.get("truth_dups", 0) for r in rs))
        rows_md.append([mode, len(rs), f"{int(min(r['k'] for r in rs))}-{int(max(r['k'] for r in rs))}",
                        f"{exact}/{len(rs)}", f"{ratio:.3f}", f"{min(ps):.2g}", f"{pks:.3g}", verdict,
                        f"{sum(vr) / len(vr):.3f}" if vr else "n/a",
                        f"{zs[len(zs) // 2]:.1f}" if zs else "n/a",
                        f"{int(same)}/{int(calls)}", tdup])

    o = ["# FIRAS sampling uniformity test (chi-square)\n",
         "For each query, the sampler is called repeatedly and the hit count of every result interval is "
         "compared with the expected count (draws / k). chi2/df should be about 1, and the per-query "
         "p-values should be uniformly distributed on (0,1) (KS test across queries).\n",
         "| mode | queries | k range | logs exact | mean chi2/df | min p | KS p-value | verdict | alloc var ratio (want ~1) | alloc max z (median, want <4) | identical consecutive calls | duplicate ids |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    o += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows_md]
    o.append("")
    for m in MODES:
        if m in runs:
            o.append(f"- **{m}**: {DESC[m]}")
    o.append("\n'logs exact' = the candidate logs enumerate exactly the brute-force result set, with no misses and no duplicates.")
    o.append("'alloc' diagnostics look only at how many of the s samples go to each candidate list: the variance of those counts across calls "
             "relative to the binomial variance (about 0 means every call allocates identically), and the largest deviation of the mean count from "
             "its expectation in standard errors.")
    text = "\n".join(o) + "\n"
    open(os.path.join(a.outdir, "sampling_test.md"), "w").write(text)
    print(text)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed; skipping figure")
        return
    col = {"correct": "#257de0", "stdalias": "#f2a600", "reseed": "#f47230", "biased": "#00b894"}
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    ax.plot([0, 1], [0, 1], color="#c2c2c2", lw=1.2, label="ideal (uniform)")
    # distinct markers: failing modes both sit at p~0 and would otherwise hide each other
    style = {"correct": dict(marker="o", ms=4.5), "reseed": dict(marker="o", ms=4.5),
             "stdalias": dict(marker="^", ms=5), "biased": dict(marker="s", ms=8, mfc="none", mew=1.5)}
    for m in ("biased", "reseed", "stdalias", "correct"):
        if m in pvals:
            ps = sorted(pvals[m])
            n = len(ps)
            ax.plot([(i + 0.5) / n for i in range(n)], ps, ls="none", color=col[m], label=m, **style[m])
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_xlabel("expected quantile", color="#666666")
    ax.set_ylabel("observed chi-square p-value", color="#666666")
    ax.set_title("p-values of per-query chi-square tests", loc="left", fontsize=10)
    ax.grid(color="#e7e7e7", lw=0.8)
    ax.set_axisbelow(True)
    leg = ax.legend(frameon=False, loc="upper left")
    for t in leg.get_texts():
        t.set_color("#666666")
    p = os.path.join(a.outdir, "fig_sampling_pvalues.png")
    fig.savefig(p, dpi=160, bbox_inches="tight")
    print("wrote", p)


if __name__ == "__main__":
    main()
