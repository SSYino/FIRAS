#!/usr/bin/env bash
# One-command reproduction of the FIRAS (SIGMOD 2026) experiments on the BTC dataset.
# See README_REPRODUCTION.md for what is run and how to read the results.
#
#   ./run_all.sh              full run (patched sampler)
#   QUICK=1 ./run_all.sh      smoke test: small query sets, 1 run per query, 10 sampling-test queries
#   PATCH=0 ./run_all.sh      run the shipped, UNPATCHED sampler (for the before/after comparison);
#                             outputs go to logs_unpatched/ and results_unpatched/
set -euo pipefail
cd "$(dirname "$0")"

PATCH=${PATCH:-1}
if [[ "$PATCH" == 1 ]]; then
  export LOGDIR=logs OUTDIR=results
else
  export LOGDIR=logs_unpatched OUTDIR=results_unpatched
fi
if [[ "${QUICK:-0}" == 1 ]]; then
  export N=1000 RUNS=1 QUERIES=10
  echo "QUICK mode: results are for checking the setup only, not for the report."
fi
mkdir -p "$LOGDIR" "$OUTDIR"
step() { echo; echo "=== $* ==="; }

step "Checking the environment"
need() { command -v "$1" >/dev/null 2>&1 || { echo "missing: $1  ->  $2"; exit 1; }; }
need g++ "sudo apt install build-essential"
need python3 "sudo apt install python3"
need unzip "sudo apt install unzip"
if ! echo '#include <boost/dynamic_bitset.hpp>' | g++ -fsyntax-only -x c++ - 2>/dev/null; then
  echo "missing: Boost headers (needed by indices/LIT)  ->  sudo apt install libboost-dev"
  exit 1
fi
if ! python3 -c "import matplotlib" 2>/dev/null; then
  echo "note: matplotlib not found, figures will be skipped (sudo apt install python3-matplotlib)"
fi
{
  echo "date:    $(date -Is)"
  echo "kernel:  $(uname -srm)"
  echo "os:      $( (lsb_release -ds 2>/dev/null || grep PRETTY_NAME /etc/os-release 2>/dev/null) | head -1)"
  echo "cpu:     $(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2- | sed 's/^ //')"
  echo "memory:  $(free -h 2>/dev/null | awk '/Mem:/ {print $2}')"
  echo "g++:     $(g++ --version | head -1)"
  echo "python:  $(python3 --version 2>&1)"
  echo "patch:   PATCH=$PATCH QUICK=${QUICK:-0}"
} > "$LOGDIR/environment.txt"
cat "$LOGDIR/environment.txt"

step "Preparing the data"
for z in data/Static/BTC.zip data/Static/BTC_queries.zip data/Dynamic/BTC_stream.zip; do
  f="${z%.zip}.txt"
  if [[ ! -f "$f" ]]; then unzip -o -q "$z" -d "$(dirname "$z")"; fi
  [[ -f "$f" ]] || { echo "missing $f"; exit 1; }
done

step "Sampler seeding patch (PATCH=$PATCH)"
if [[ "$PATCH" == 1 ]]; then
  python3 patch_alias.py
elif [[ -f utils/weighted_sampling.hpp.orig ]]; then
  python3 patch_alias.py --revert
else
  echo "original (unpatched) utils/weighted_sampling.hpp in use"
fi

step "Building and running the shipped benchmark suite (run.sh)"
./run.sh                          # note: run.sh deletes *.log in the repository root
cp benchmark.log "$LOGDIR/benchmark.log"

step "Static sweeps: extents 0.01-10% and sample sizes 10-1000"
OUT="$LOGDIR/sweep.log" ./run_static_sweeps.sh

step "Sampling uniformity test (chi-square)"
OUT="$LOGDIR/sampling.log" ./run_sampling_test.sh

step "Analysis"
python3 analyze.py "$LOGDIR/benchmark.log" "$LOGDIR/sweep.log" --outdir "$OUTDIR"

echo
echo "Done. Results: $OUTDIR/results.md, $OUTDIR/sampling_test.md and the PNG figures in $OUTDIR/."
echo "Raw logs: $LOGDIR/"
