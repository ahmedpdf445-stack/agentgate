#!/usr/bin/env bash
# One command: tests, then the corpus before and after the gate, then the table.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== tests"
python3 -m pytest -q tests/

echo
echo "== corpus, pipeline alone"
python3 -m harness.run --mode before

echo
echo "== corpus, pipeline behind the gate"
python3 -m harness.run --mode after

echo
python3 -m harness.run --mode all --quiet
echo "wrote results/before.json, results/after.json, results/before_after.md"
