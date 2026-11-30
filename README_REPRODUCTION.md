# Reproducing FIRAS (SIGMOD 2026) on the BTC dataset

Individual short project, **Track 1: Reproducibility**. This folder is the authors' repository
(<https://github.com/psimatis/FIRAS>) plus the scripts, patch and tests listed below.
Original README: `README.md`.

## Quick start

```bash
sudo apt update && sudo apt install -y build-essential unzip libboost-dev python3 python3-matplotlib
./run_all.sh                 # full run
QUICK=1 ./run_all.sh         # smoke test (small query sets) to check the setup first
PATCH=0 ./run_all.sh         # same run with the authors' original, unpatched sampler (before/after)
```

Run it from the Linux filesystem (for example `~/FIRAS` in WSL2), not from `/mnt/c/...`, which is slow
and distorts timings. Outputs: `results/results.md` (all tables and claim checks), `results/sampling_test.md`,
the PNG figures in `results/`, and the raw logs in `logs/` (`logs/environment.txt` records the machine).

`run_all.sh` does, in order: environment check, unzip the data, apply the sampler patch, build and run the
authors' `run.sh`, run the sweeps, run the sampling test, and produce the tables and figures.

## What is reproduced

Only BTC is available (it is the only dataset shipped in the repository), so that is what was run: 2,538,921
intervals, 5 runs per query. The paper's claims that were checked:

| # | Claim | Where |
|---|---|---|
| 1 | FIRAS memory is close to the interval tree (IT) and far below AIT | Table 4 |
| 2 | FIRAS builds slightly slower than IT and much faster than AIT | Table 3 |
| 3 | FIRAS range queries beat IT and are comparable to HINT | Fig. 6 |
| 4 | FIRAS sampling (IRS) time does not depend on the result size, is close to AIT and far below IT and HINT | Fig. 7 |
| 5 | On evolving data LIT-FIRAS has much lower memory than LIT-EDAIT and much faster queries than LIT | Tables 5-6, Figs. 9-10 |
| 6 | (added) the samples are uniform over the query result | Section 3.2 |

### Main results (this run: i7-10750H, 16 GB, WSL2; patched sampler)

| Measure | Ours | Paper |
|---|---|---|
| Index memory IT / HINT / AIT / FIRAS (MiB) | 51.8 / 111.6 / 254.5 / 71.2 | 52 / 112 / 255 / 71 |
| Build time relative to IT: HINT / AIT / FIRAS | 1.09x / 5.9x / 1.41x | 1.06x / 6.7x / 1.42x |
| Build time FIRAS (s) | 0.68 | 0.44 (faster CPU) |
| Average result size at 1% extent, shipped query file | 33,613 | 33,613 |
| IRS time, 0.01% to 10% extent (average result 1.1K to 248K): FIRAS (us) | 4.6, 4.5, 4.4, 4.3 | flat |
| same, AIT (us) | 4.1, 4.2, 4.0, 4.0 | flat |
| same, HINT (us) | 4.3, 6.6, 33.3, 304.1 | grows with k |
| same, IT (us) | 4.6, 8.5, 51.8, 450.1 | grows with k |
| Range query at 10% extent: IT / HINT / AIT / FIRAS (us) | 613 / 313 / 346 / 306 | FIRAS about HINT |
| Evolving data memory LIT / LIT-EDAIT / LIT-FIRAS (MiB) | 29.1 / 251.3 / 72.7 | 29 / 251 / 73 |
| Evolving data IRS, LIT / LIT-EDAIT / LIT-FIRAS (us per query) | 358.9 / 6.7 / 10.6 | LIT-FIRAS far below LIT |
| Checksums (XOR of all results) | identical across all methods, every extent | n/a |

`results/results.md` has the full tables, per-claim verdicts and the figures.

## Modifications

1. **Sampler seeding fix (`patch_alias.py`, applied by `run_all.sh`).**
   `utils/weighted_sampling.hpp` gives class `alias` a member `pcg32 mt;` that is never seeded. A
   default-constructed `pcg32` always starts from the same fixed state, and the benchmark builds a new `alias`
   for every sampling call, so every call makes the same random choices among the candidate lists. The patch
   replaces the member with one shared engine seeded once from `std::random_device`.
   Evidence (`main_sampling_test.cpp`, 30 BTC queries, about 2.8 million draws per mode):

   | Sampler | mean chi2/df (want 1) | KS p of the 30 p-values | candidate-list allocation variance (want 1) |
   |---|---|---|---|
   | original `alias` | 2.56, all 30 p < 0.05 | 8e-28 | 0.000 (every call identical) |
   | patched `alias` | 1.000 | 0.66 | 1.005 |
   | control: `std::discrete_distribution` | 1.002 | 0.16 | 0.996 |

   The patch changes only random number generation, so all checksums are unchanged. It makes sampling slightly
   slower (IRS at 1% extent, s=100: AIT 3.2 to 4.0 us, FIRAS 4.2 to 4.4 us; s=1000: AIT 21.4 to 26.2 us, FIRAS
   19.9 to 21.2 us), which leaves FIRAS and AIT closer together. We have not isolated the cause of the slowdown;
   the original's identical random choices may simply have been friendlier to caches and branch prediction.
   Run `PATCH=0 ./run_all.sh` to get both sets of numbers.
2. **Not changed, only documented:** the benchmark executables call `srand(time(NULL))` before every sampling step
   (for example in `main_it_firas.cpp` and `main_stream_firas_dit.cpp`). Within one second this restarts the same
   `rand()` sequence, so repeated calls pick the same positions. The sampling test reproduces this in its `reseed`
   mode: mean chi2/df 807, and the test fails even with the patched `alias`. Timings are unaffected.
3. **Added files:**

   | File | Purpose |
   |---|---|
   | `run_all.sh` | one-command pipeline |
   | `gen_queries.py`, `run_static_sweeps.sh` | 10,000 uniformly positioned queries at 0.01, 0.1, 1, 10% extent; sweeps of extent and sample size (the shipped `run.sh` runs only the 1% query file with s=100) |
   | `analyze.py` | parses the logs, compares with the paper's numbers, checks the claims, draws the figures |
   | `main_sampling_test.cpp`, `run_sampling_test.sh`, `analyze_sampling.py` | exactness and chi-square uniformity test of FIRAS sampling |
   | `patch_alias.py` | the fix described above (`--revert` undoes it) |

## Differences from the paper

- **Hardware.** An i7-10750H under WSL2 against the paper's i7-14700K: absolute times are about 1.4x slower
  (index build). Memory, checksums and relative orderings and ratios are what should be compared.
- **Datasets.** Only BTC (the paper has five). The dynamic experiments use the shipped stream, whose queries all
  have 1% extent; the paper's dynamic extent sweep (Figs. 9-10) was not repeated.
- **Query sets.** The shipped `BTC_queries.txt` (1,000 queries) reproduces the paper's average result size
  exactly (33,613 at 1%). Our generated queries, 10,000 uniformly positioned as the paper describes, give 9-22%
  fewer results (for example 26,113 at 1%), so we do not know exactly how the paper placed its queries. Trends are the
  same on both sets; absolute times for the generated sets are not directly comparable with the paper's.
- **Update time (Table 5).** Ours: LIT 2.2 s, LIT-EDAIT 7.4 s, LIT-FIRAS 3.3 s, against the paper's 0.17, 2.94,
  0.32 s. The ordering is the same, but the values and the EDAIT/FIRAS ratio (2.3x against 9.2x) are not. About
  1.4 s of our total is live-index insert and remove time that is identical for all three methods, and the code
  times each of the 7.6 million stream events separately; the cause of the gap is not established.
- **Compiler flags.** The paper mentions `-march=native`; the Linux build in the repository's Makefiles does not
  use it, and we kept the Makefile defaults.

## Troubleshooting

- `fatal error: boost/dynamic_bitset.hpp`: `sudo apt install libboost-dev` (needed by `indices/LIT`).
- `run.sh` starts with `rm -f *.log` in the repository root; that is why our logs live in `logs/`.
- `make` does not track header changes. After applying or reverting the patch, rebuild with `make clean && make`
  (`run_all.sh` does this through `run.sh`).
- WSL2 killing a run: set `memory=12GB` in `C:\Users\<you>\.wslconfig` and run `wsl --shutdown`.
