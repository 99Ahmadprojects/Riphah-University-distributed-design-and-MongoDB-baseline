#!/usr/bin/env bash
# Riphah International University — Distributed Build & Break One-Command Runner (Bash / Git Bash)
set -euo pipefail

echo "=== [1/7] Starting Config Server, 9 Shard Members (3x3 RS) & Benchclient ==="
docker compose up -d --build cfg sm1 sm2 sm3 sl1 sl2 sl3 sf1 sf2 sf3 benchclient

echo "=== [2/7] Initializing Config RS (cfgrs) & 3 Shard Replica Sets (M, L, F) ==="
docker compose exec -T benchclient python scripts/init_cluster.py rs

echo "=== [3/7] Starting mongos Router & Configuring Campus Zone Sharding ==="
docker compose up -d mongos
docker compose exec -T benchclient python scripts/init_cluster.py sharding

echo "=== [4/7] Loading Reproducible 273,300-Doc Dataset (Identical Generator, seed=42) ==="
docker compose exec -T benchclient python scripts/generate_data.py \
  --uri mongodb://mongos:27017 --db riphah_adbms --seed 42 --keep-collections

echo "=== [5/7] Verifying 50/30/20 Distribution, 3x3 Replication, Payroll Isolation & explain() ==="
docker compose exec -T benchclient python scripts/verify_cluster.py

echo "=== [6/7] Running Identical 1, 4, 8, 16-Client x 60s Benchmark vs Baseline ==="
docker compose exec -T benchclient python scripts/workload_benchmark.py \
  --uri mongodb://mongos:27017 --db riphah_adbms \
  --clients 1,4,8,16 --duration 60 --warmup 5 \
  --out-csv results/cluster_results.csv --out-json results/cluster_raw_metrics.json

echo "=== [7/7] Running Break It & Prove It Suite (SIGKILL Failover, Partition, Quorum, Concurrency & 2PC) ==="
python3 scripts/run_break_tests.py || python scripts/run_break_tests.py

if command -v python3 >/dev/null 2>&1 && python3 -c "import matplotlib" 2>/dev/null; then
  python3 scripts/generate_charts.py
elif command -v python >/dev/null 2>&1 && python -c "import matplotlib" 2>/dev/null; then
  python scripts/generate_charts.py
fi

echo ""
echo "ALL DISTRIBUTED BUILD & BREAK STEPS COMPLETED! Results saved in ./results/"
