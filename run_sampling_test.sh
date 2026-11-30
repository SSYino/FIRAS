#!/usr/bin/env bash
# Chi-square uniformity test for FIRAS sampling (see main_sampling_test.cpp).
# Run from the repository root after `make` has been run once.
#   ./run_sampling_test.sh                 # BTC, 30 queries per mode
#   QUERIES=50 ./run_sampling_test.sh      # more queries
set -euo pipefail
cd "$(dirname "$0")"

DATA=${DATA:-data/Static/BTC.txt}
QFILE=${QFILE:-data/Static/BTC_queries_0.1.txt}
QUERIES=${QUERIES:-30}
# logs live in logs/ because run.sh starts with `rm -f *.log` in the repo root
OUT=${OUT:-logs/sampling.log}

echo "Building test_sampling.exec..."
g++ -O3 -mavx -std=c++14 -w utils/utils.cpp containers/relation.cpp indices/intervaltree.cpp \
    main_sampling_test.cpp -o test_sampling.exec

mkdir -p "$(dirname "$OUT")"
: > "$OUT"
for mode in correct stdalias reseed biased; do
  echo ">> mode=$mode"
  ./test_sampling.exec -m "$mode" -q "$QUERIES" "$DATA" "$QFILE" >> "$OUT"
done
grep '^SUMMARY' "$OUT"
python3 analyze_sampling.py "$OUT"
