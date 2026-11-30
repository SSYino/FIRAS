#!/usr/bin/env bash
# Static-data sweeps from the paper (Fig. 6 and Fig. 7), on BTC.
#   - range queries at extents 0.01 / 0.1 / 1 / 10 %
#   - IRS (s=100) at the same extents
#   - IRS at 1% extent with s = 10 / 100 / 1000
# Every run is preceded by a "### CONFIG" marker line so analyze.py knows which
# extent / sample size the following block belongs to.
#
# Usage (after ./run.sh or `make` has built the executables):
#   ./run_static_sweeps.sh                # 10,000 queries, 5 runs
#   N=2000 RUNS=3 ./run_static_sweeps.sh  # quicker, for a smoke test
set -euo pipefail
cd "$(dirname "$0")"

DATA=data/Static/BTC.txt
RUNS=${RUNS:-5}
N=${N:-10000}
# logs live in logs/ because run.sh starts with `rm -f *.log` in the repo root
OUT=${OUT:-logs/sweep.log}
EXTENTS=(0.01 0.1 1 10)

for e in "${EXTENTS[@]}"; do
  f="data/Static/BTC_queries_${e}.txt"
  # Regenerate unless the file already has exactly N queries (a leftover from
  # a smoke test with a smaller N would otherwise be silently reused).
  if [[ ! -f "$f" || "$(wc -l < "$f")" -ne "$N" ]]; then
    python3 gen_queries.py --data "$DATA" --extents "$e" --n "$N" --outdir data/Static
  fi
done

mkdir -p "$(dirname "$OUT")"
: > "$OUT"

run() {  # run <extent> <s> <command...>   (s=0 means plain range query)
  local ext=$1 s=$2
  shift 2
  echo "### CONFIG extent=$ext s=$s" >> "$OUT"
  "$@" >> "$OUT"
}

methods() {  # methods <extent> <s>
  local ext=$1 s=$2 q="data/Static/BTC_queries_$1.txt" sflag=()
  if [[ $s -gt 0 ]]; then sflag=(-s "$s"); fi
  echo ">> extent=$ext% s=$s"
  run "$ext" "$s" ./query_intervaltree.exec "${sflag[@]}" -r "$RUNS" "$DATA" "$q"
  run "$ext" "$s" ./query_hint_m.exec -m 0 "${sflag[@]}" -r "$RUNS" "$DATA" "$q"
  run "$ext" "$s" ./query_it_firas.exec "${sflag[@]}" -r "$RUNS" "$DATA" "$q"
  run "$ext" "$s" ./query_ait.exec "${sflag[@]}" -r "$RUNS" "$DATA" "$q"
}

for e in "${EXTENTS[@]}"; do
  methods "$e" 0     # range queries
  methods "$e" 100   # IRS, default sample size
done
methods 1 10         # sample-size sweep at the default 1% extent
methods 1 1000

echo "Done. Parse with: python3 analyze.py benchmark.log logs/sweep.log"
