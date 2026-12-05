#!/usr/bin/env bash
# Riphah International University — Deliverable 1 One-Command Setup & Benchmark Runner (Bash / Git Bash)
set -euo pipefail

echo "=== [1/4] Starting MongoDB 7.0 Single-Node Baseline & Benchclient ==="
docker compose up -d --build

echo "=== [2/4] Waiting for MongoDB health check ==="
for i in $(seq 1 30); do
  if docker compose exec -T mongo-baseline mongosh --quiet --eval "db.adminCommand('ping').ok" 2>/dev/null | grep -q "1"; then
    echo "MongoDB is healthy!"
    break
  fi
  sleep 2
done

echo "=== [3/4] Generating Reproducible Dataset (273,300 documents, seed=42) ==="
docker compose exec -T benchclient python scripts/generate_data.py \
  --uri mongodb://mongo-baseline:27017 --db riphah_adbms --seed 42

echo "=== [4/4] Running Baseline Benchmark (1, 4, 8, 16 clients x 60s) & Generating Chart ==="
docker compose exec -T benchclient python scripts/workload_benchmark.py \
  --uri mongodb://mongo-baseline:27017 --db riphah_adbms \
  --clients 1,4,8,16 --duration 60 --warmup 5 \
  --out-csv results/baseline_results.csv --out-json results/baseline_raw_metrics.json

if command -v python3 >/dev/null 2>&1 && python3 -c "import matplotlib" 2>/dev/null; then
  python3 scripts/generate_charts.py
elif command -v python >/dev/null 2>&1 && python -c "import matplotlib" 2>/dev/null; then
  python scripts/generate_charts.py
else
  echo "Note: install matplotlib on host (pip install matplotlib) to regenerate PNG charts."
fi

echo ""
echo "All Deliverable 1 baseline steps completed! Results saved in ./results/"
