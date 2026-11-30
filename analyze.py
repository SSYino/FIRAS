#!/usr/bin/env python3
"""Parse FIRAS benchmark logs, compare with the paper's BTC numbers, draw figures.

Usage:
    python3 analyze.py benchmark.log [sweep.log ...] [--outdir results]

Accepts the plain output of run.sh (no markers -> extent 1%, the shipped query
file) and the output of run_static_sweeps.sh ("### CONFIG extent=.. s=.." markers).
Writes results/results.md (tables + claim checks) and PNG figures.
"""
import argparse
import os
import re

TITLES = {
    "Interval tree": ("IT", False),
    "HINT^m": ("HINT", False),
    "FIRAS with Interval Tree": ("FIRAS", False),
    "Augmented Interval Tree (AIT)": ("AIT", False),
    "Stream pureLIT 3-Column": ("LIT", True),
    "Stream AIT": ("LIT-EDAIT", True),
    "Stream FIRAS with DIT": ("LIT-FIRAS", True),
}
STATIC = ["IT", "HINT", "AIT", "FIRAS"]
DYN = ["LIT", "LIT-EDAIT", "LIT-FIRAS"]

# Paper numbers for BTC (SIGMOD 2026 FIRAS paper, Tables 3-6 and Figs. 7/10).
PAPER = {
    "build": {"IT": 0.31, "HINT": 0.33, "AIT": 2.06, "FIRAS": 0.44},          # Table 3, s
    "mem": {"IT": 52, "HINT": 112, "AIT": 255, "FIRAS": 71,                   # Table 4, MiB
            "LIT": 29, "LIT-EDAIT": 251, "LIT-FIRAS": 73},                    # Table 6
    "update": {"LIT": 0.17, "LIT-EDAIT": 2.94, "LIT-FIRAS": 0.32},            # Table 5, s
    "k_static": {0.01: 1218, 0.1: 4182, 1.0: 33613, 10.0: 304541},            # Fig. 7
    "k_dyn": {0.01: 1104, 0.1: 5926, 1.0: 54013, 10.0: 557752},               # Fig. 10
}

COL = {"IT": "#257de0", "HINT": "#f47230", "AIT": "#00b894", "FIRAS": "#f2a600",
       "LIT": "#f47230", "LIT-EDAIT": "#00b894", "LIT-FIRAS": "#f2a600"}
INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


# ----------------------------------------------------------------- parsing
def norm(k):
    return re.sub(r"\s+", " ", k.strip().lower())


def num(v):
    try:
        return float(v.split()[0])
    except (ValueError, IndexError):
        return v


def finish(block):
    f = block["f"]
    r = {"method": block["method"], "dyn": block["dyn"]}
    nq, qt = f.get("num of queries"), f.get("total querying time [secs]")
    ok = lambda x: isinstance(x, float)
    r["avg_us"] = qt / nq * 1e6 if ok(nq) and ok(qt) and nq else None
    size = f.get("size [bytes]")
    r["mem"] = size / 2**20 if ok(size) else None
    r["build"] = f.get("indexing time [secs]") if ok(f.get("indexing time [secs]")) else None
    r["update"] = f.get("total update time [secs]") if ok(f.get("total update time [secs]")) else None
    r["xor"] = f.get("total result [xor]")
    r["qfile"] = os.path.basename(str(f.get("query file") or f.get("stream file") or "?"))
    logs = f.get("total logs length")
    r["k"] = logs / nq if ok(logs) and ok(nq) and nq else None
    cfg = block["cfg"]
    if "s" in cfg:
        r["s"] = int(float(cfg["s"]))
    else:
        s = f.get("sample size")
        r["s"] = int(s) if ok(s) else 0
    if "extent" in cfg:
        r["extent"] = float(cfg["extent"])
    elif ok(f.get("avg query extent [%]")):
        r["extent"] = round(f["avg query extent [%]"], 6)
    else:
        r["extent"] = 1.0  # shipped BTC_queries.txt / stream use 1% queries
    return r


def parse(path):
    lines = open(path, errors="replace").read().splitlines()
    cfg, cur, blocks = {}, None, []
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        m = re.match(r"^### CONFIG (.*)$", ln)
        if m:
            cfg = dict(kv.split("=", 1) for kv in m.group(1).split())
            i += 1
            continue
        if ln.strip() and i + 1 < len(lines) and re.match(r"^=+\s*$", lines[i + 1]):
            t = TITLES.get(ln.strip())
            cur = {"method": t[0], "dyn": t[1], "cfg": dict(cfg), "f": {}} if t else None
            if cur:
                blocks.append(cur)
            i += 2
            continue
        if cur is not None:
            m = re.match(r"^\s*([^:]+?)\s*:\s*(.*?)\s*$", ln)
            if m:
                cur["f"][norm(m.group(1))] = num(m.group(2))
        i += 1
    return [finish(b) for b in blocks]


QUERY_FIELDS = ("avg_us", "k")


def agg(recs, field, method, extent=None, s=None):
    rs = [r for r in recs
          if r["method"] == method and r.get(field) is not None
          and (extent is None or abs(r["extent"] - extent) < 1e-9)
          and (s is None or r["s"] == s)]
    if field in QUERY_FIELDS and rs:
        # The same (method, extent, s) can appear in several logs that used
        # different query sets (e.g. the shipped BTC_queries.txt in benchmark.log
        # and the generated BTC_queries_1.txt in sweep.log). Never mix them:
        # use the records of the log given last on the command line.
        last = max(r["src"] for r in rs)
        rs = [r for r in rs if r["src"] == last]
    vals = [r[field] for r in rs]
    return sum(vals) / len(vals) if vals else None


def exts(recs, dyn, s_zero):
    return sorted({r["extent"] for r in recs if r["dyn"] == dyn and ((r["s"] == 0) == s_zero)})


def ssizes(recs, dyn, extent=1.0):
    return sorted({r["s"] for r in recs if r["dyn"] == dyn and r["s"] > 0
                   and abs(r["extent"] - extent) < 1e-9})


# ------------------------------------------------------------------ tables
def f(x, d=2):
    return "n/a" if x is None else f"{x:.{d}f}"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def report(recs):
    o = []
    # ---- correctness
    o.append("## 1. Correctness checks\n")
    # Checksums are only comparable between runs on the SAME query file.
    groups = {}
    for r in recs:
        if r["s"] == 0 and r["xor"] is not None:
            groups.setdefault((r["dyn"], r["extent"], r["qfile"]), {}) \
                  .setdefault(r["method"], set()).add(r["xor"])
    rows = []
    for (dyn, e, qf), by_m in sorted(groups.items()):
        allv = set().union(*by_m.values())
        rows.append(["dynamic" if dyn else "static", f"{e:g}%", qf, ", ".join(by_m),
                     ", ".join(f"{v:.0f}" for v in sorted(allv)),
                     "all equal" if len(allv) == 1 else "MISMATCH"])
    o += table(["data", "extent", "query file", "methods compared", "XOR checksum", "result"], rows)
    o.append("")
    kg = {}
    for r in recs:
        if r["k"]:
            kg.setdefault((r["dyn"], r["extent"], r["qfile"]), []).append(r["k"])
    rows = []
    for (dyn, e, qf), ks in sorted(kg.items()):
        p = (PAPER["k_dyn"] if dyn else PAPER["k_static"]).get(e)
        rows.append(["dynamic" if dyn else "static", f"{e:g}%", qf, f"{sum(ks) / len(ks):,.0f}",
                     f"{p:,}" if p else "n/a"])
    o.append("Average result size k per query file (ours vs paper Fig. 7 / Fig. 10):\n")
    o += table(["data", "extent", "query file", "k (ours)", "k (paper)"], rows)

    # ---- build & memory
    o.append("\n## 2. Static index: build time and memory (Tables 3-4)\n")
    it_b = agg(recs, "build", "IT")
    rows = []
    for m in STATIC:
        b, mem = agg(recs, "build", m), agg(recs, "mem", m)
        pb = PAPER["build"][m]
        rows.append([m, f(b, 3), f(pb), f(b / it_b if b and it_b else None),
                     f(pb / PAPER["build"]["IT"]), f(mem, 1), PAPER["mem"][m]])
    o += table(["method", "build s (ours)", "build s (paper)", "x IT (ours)", "x IT (paper)",
                "memory MiB (ours)", "memory MiB (paper)"], rows)

    # ---- queries
    for title, s_zero, s in (("range query", True, 0), ("IRS, s=100", False, 100)):
        o.append(f"\n## 3. Static {title}: average time per query (us)\n")
        es = exts(recs, False, s_zero)
        rows = [[m] + [f(agg(recs, "avg_us", m, e, s), 1) for e in es] for m in STATIC]
        o += table(["method"] + [f"{e:g}% extent" for e in es], rows)
    ss = ssizes(recs, False)
    if len(ss) > 1:
        o.append("\n## 3c. Static IRS at 1% extent, varying sample size (us/query)\n")
        o += table(["method"] + [f"s={s}" for s in ss],
                   [[m] + [f(agg(recs, "avg_us", m, 1.0, s), 1) for s in ss] for m in STATIC])

    # ---- dynamic
    o.append("\n## 4. Evolving data (Tables 5-6, Figs. 9-10), 1% extent, s=100\n")
    rows = []
    for m in DYN:
        rows.append([m, f(agg(recs, "update", m)), f(PAPER["update"][m]),
                     f(agg(recs, "mem", m), 1), PAPER["mem"][m],
                     f(agg(recs, "avg_us", m, 1.0, 0), 1), f(agg(recs, "avg_us", m, 1.0, 100), 1)])
    o += table(["method", "update s (ours)", "update s (paper)", "memory MiB (ours)",
                "memory MiB (paper)", "range us/query", "IRS us/query"], rows)

    # ---- claim checks
    o.append("\n## 5. Do the paper's qualitative claims hold? (1% extent, s=100)\n")
    q = lambda m, s: agg(recs, "avg_us", m, 1.0, s)
    claims = []

    def add(text, cond, detail):
        claims.append([text, "n/a" if cond is None else ("holds" if cond else "does NOT hold"), detail])

    def lt(a, b):
        return None if a is None or b is None else a < b

    def ratio(a, b):
        return None if a is None or not b else a / b

    add("FIRAS range query faster than IT", lt(q("FIRAS", 0), q("IT", 0)),
        f"IT/FIRAS = {f(ratio(q('IT', 0), q('FIRAS', 0)))}x")
    r = ratio(q("FIRAS", 0), q("HINT", 0))
    add("FIRAS range query comparable to HINT (within 2x)", None if r is None else 0.5 <= r <= 2,
        f"FIRAS/HINT = {f(r)}x")
    r = ratio(q("FIRAS", 100), q("AIT", 100))
    add("FIRAS IRS comparable to AIT (within 2x), AIT slightly faster", None if r is None else 1 <= r <= 2,
        f"FIRAS/AIT = {f(r)}x")
    add("FIRAS IRS much faster than IT and HINT (>5x)",
        None if None in (q("IT", 100), q("HINT", 100), q("FIRAS", 100)) else
        min(q("IT", 100), q("HINT", 100)) / q("FIRAS", 100) > 5,
        f"IT/FIRAS = {f(ratio(q('IT', 100), q('FIRAS', 100)), 1)}x, HINT/FIRAS = {f(ratio(q('HINT', 100), q('FIRAS', 100)), 1)}x")
    ie = exts(recs, False, False)
    fl = [agg(recs, "avg_us", "FIRAS", e, 100) for e in ie]
    fl = [x for x in fl if x]
    ks_ = [agg(recs, "k", "FIRAS", e, 100) for e in ie]
    ks_ = [x for x in ks_ if x]
    if len(fl) > 1 and len(ks_) > 1:
        add("FIRAS IRS time is insensitive to result size k",
            max(fl) / min(fl) < 1.5,
            f"k grows {max(ks_) / min(ks_):,.0f}x across extents, IRS time varies "
            f"{max(fl) / min(fl):.2f}x ({min(fl):.1f}-{max(fl):.1f} us)")
    m_a, m_f = agg(recs, "mem", "AIT"), agg(recs, "mem", "FIRAS")
    add("AIT needs far more memory than FIRAS (>2x)", None if None in (m_a, m_f) else m_a > 2 * m_f,
        f"AIT/FIRAS = {f(ratio(m_a, m_f))}x")
    add("FIRAS builds faster than AIT", lt(agg(recs, "build", "FIRAS"), agg(recs, "build", "AIT")),
        f"AIT/FIRAS = {f(ratio(agg(recs, 'build', 'AIT'), agg(recs, 'build', 'FIRAS')))}x")
    u = {m: agg(recs, "update", m) for m in DYN}
    add("LIT-FIRAS update cost lower than LIT-EDAIT", lt(u["LIT-FIRAS"], u["LIT-EDAIT"]),
        f"EDAIT/FIRAS = {f(ratio(u['LIT-EDAIT'], u['LIT-FIRAS']))}x (paper: 9.2x)")
    add("LIT has the lowest update cost", None if None in u.values() else u["LIT"] == min(u.values()),
        f"LIT = {f(u['LIT'])} s, LIT-FIRAS = {f(u['LIT-FIRAS'])} s")
    mm = {m: agg(recs, "mem", m) for m in DYN}
    add("LIT-FIRAS uses much less memory than LIT-EDAIT (<0.5x)",
        None if None in (mm["LIT-FIRAS"], mm["LIT-EDAIT"]) else mm["LIT-FIRAS"] < 0.5 * mm["LIT-EDAIT"],
        f"FIRAS/EDAIT = {f(ratio(mm['LIT-FIRAS'], mm['LIT-EDAIT']))}x")
    add("LIT-FIRAS range query faster than LIT", lt(q("LIT-FIRAS", 0), q("LIT", 0)),
        f"LIT/LIT-FIRAS = {f(ratio(q('LIT', 0), q('LIT-FIRAS', 0)), 1)}x")
    add("LIT-FIRAS IRS faster than LIT", lt(q("LIT-FIRAS", 100), q("LIT", 100)),
        f"LIT/LIT-FIRAS = {f(ratio(q('LIT', 100), q('LIT-FIRAS', 100)), 1)}x")
    o += table(["claim", "verdict", "evidence"], claims)
    o.append("\nNotes: the update-time rows include the live-index insert/remove cost, which is "
             "identical for all three methods (about 1.4 s here); only the closed-interval "
             "structure differs.")
    o.append("Query-time tables use the log passed last on the command line when the same "
             "configuration appears in several logs.")
    o.append("Notes: times are per query, averaged over runs (total querying time / number of "
             "queries). Memory is the index size reported by each executable, converted to MiB "
             "(this is the unit that matches the paper's tables).")
    return o


# ------------------------------------------------------------------- plots
def plots(recs, outdir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import FormatStrFormatter, NullLocator
    except ImportError:
        print("matplotlib not installed; skipping figures (sudo apt install python3-matplotlib)")
        return []
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                         "axes.edgecolor": BASE, "figure.facecolor": "white"})

    def style(ax, title):
        ax.set_facecolor("white")
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors=INK2, length=0)
        ax.set_title(title, loc="left", color=INK, fontsize=10)

    def legend(ax, **kw):
        leg = ax.legend(frameon=False, **kw)
        for t in leg.get_texts():
            t.set_color(INK2)
        return leg

    def bars(ax, ms, vals, title, ylabel, paper=None, d=1, log=False):
        style(ax, title)
        for i, (m, v) in enumerate(zip(ms, vals)):
            if v is None:
                continue
            ax.bar(i, v, 0.55, color=COL[m])
            ax.text(i, v, f"{v:.{d}f}", ha="center", va="bottom", color=INK, fontsize=8)
            if paper and paper.get(m) is not None:
                ax.plot([i - 0.36, i + 0.36], [paper[m]] * 2, color=INK, lw=1.8)
        if paper:
            ax.plot([], [], color=INK, lw=1.8, label="paper")
            legend(ax, loc="upper left")
        ax.set_xticks(range(len(ms)))
        ax.set_xticklabels(ms, color=INK)
        ax.set_ylabel(ylabel, color=INK2)
        if log:
            ax.set_yscale("log")

    def lines(ax, ms, xs, getter, title, xlabel, xfmt):
        style(ax, title)
        if len(xs) < 2:
            ax.text(0.5, 0.5, "run run_static_sweeps.sh\nto get a sweep", ha="center",
                    va="center", color=INK2, transform=ax.transAxes)
            return
        for m in ms:
            ys = [getter(m, x) for x in xs]
            pts = [(x, y) for x, y in zip(xs, ys) if y is not None]
            if pts:
                ax.plot(*zip(*pts), marker="o", ms=5, lw=2, color=COL[m], label=m)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks(xs)
        ax.xaxis.set_major_formatter(FormatStrFormatter(xfmt))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xlabel(xlabel, color=INK2)
        ax.set_ylabel("avg time per query (us)", color=INK2)
        legend(ax)

    made = []

    def save(fig, name):
        p = os.path.join(outdir, name)
        fig.savefig(p, dpi=160, bbox_inches="tight")
        plt.close(fig)
        made.append(p)

    # memory + build (static)
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    bars(ax[0], STATIC, [agg(recs, "mem", m) for m in STATIC], "Index memory (Table 4)", "MiB",
         PAPER["mem"], 0)
    bars(ax[1], STATIC, [agg(recs, "build", m) for m in STATIC], "Build time (Table 3)", "seconds",
         PAPER["build"], 2)
    save(fig, "fig_static_memory_build.png")

    # range / IRS vs extent
    re_, ie_ = exts(recs, False, True), exts(recs, False, False)
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    lines(ax[0], STATIC, re_, lambda m, x: agg(recs, "avg_us", m, x, 0),
          "Range query vs extent (cf. Fig. 6)", "query extent", "%g%%")
    lines(ax[1], STATIC, ie_, lambda m, x: agg(recs, "avg_us", m, x, 100),
          "IRS (s=100) vs extent (cf. Fig. 7)", "query extent", "%g%%")
    save(fig, "fig_static_queries.png")

    # IRS vs sample size
    ss = ssizes(recs, False)
    fig, ax = plt.subplots(figsize=(4.6, 3.6))
    lines(ax, STATIC, ss, lambda m, x: agg(recs, "avg_us", m, 1.0, x),
          "IRS vs sample size, 1% extent", "sample size s", "%g")
    save(fig, "fig_static_irs_sample_size.png")

    # dynamic
    fig, ax = plt.subplots(2, 2, figsize=(9, 6.2))
    bars(ax[0][0], DYN, [agg(recs, "update", m) for m in DYN], "Total update time (Table 5)",
         "seconds", PAPER["update"], 2)
    bars(ax[0][1], DYN, [agg(recs, "mem", m) for m in DYN], "Memory (Table 6)", "MiB",
         PAPER["mem"], 0)
    bars(ax[1][0], DYN, [agg(recs, "avg_us", m, 1.0, 0) for m in DYN], "Range query, 1% extent",
         "us per query", None, 0)
    bars(ax[1][1], DYN, [agg(recs, "avg_us", m, 1.0, 100) for m in DYN], "IRS s=100, 1% extent",
         "us per query", None, 1)
    fig.tight_layout()
    save(fig, "fig_dynamic.png")
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--outdir", default="results")
    a = ap.parse_args()
    recs = []
    for i, p in enumerate(a.logs):
        for r in parse(p):
            r["src"] = i
            recs.append(r)
    if not recs:
        raise SystemExit("no result blocks found in the given logs")
    os.makedirs(a.outdir, exist_ok=True)
    lines_ = report(recs)
    text = "# FIRAS reproduction: BTC results\n\n" + "\n".join(lines_) + "\n"
    open(os.path.join(a.outdir, "results.md"), "w").write(text)
    print(text)
    for p in plots(recs, a.outdir):
        print("wrote", p)


if __name__ == "__main__":
    main()
