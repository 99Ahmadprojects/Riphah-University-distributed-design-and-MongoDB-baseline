# Riphah International University — Distributed Build & Break One-Command Runner (PowerShell)
$ErrorActionPreference = "Stop"

Write-Host "=== [1/7] Starting Config Server, 9 Shard Members (3x3 RS) & Benchclient ===" -ForegroundColor Cyan
docker compose up -d --build cfg sm1 sm2 sm3 sl1 sl2 sl3 sf1 sf2 sf3 benchclient
if ($LASTEXITCODE -ne 0) { throw "Failed to start base cluster containers" }

Write-Host "=== [2/7] Initializing Config RS (cfgrs) & 3 Shard Replica Sets (M, L, F) ===" -ForegroundColor Cyan
docker compose exec -T benchclient python scripts/init_cluster.py rs
if ($LASTEXITCODE -ne 0) { throw "Replica set initialization failed" }

Write-Host "=== [3/7] Starting mongos Router & Configuring Campus Zone Sharding ===" -ForegroundColor Cyan
docker compose up -d mongos
if ($LASTEXITCODE -ne 0) { throw "Failed to start mongos" }
docker compose exec -T benchclient python scripts/init_cluster.py sharding
if ($LASTEXITCODE -ne 0) { throw "Zone sharding setup failed" }

Write-Host "=== [4/7] Loading Reproducible 273,300-Doc Dataset (Identical Generator, seed=42) ===" -ForegroundColor Cyan
docker compose exec -T benchclient python scripts/generate_data.py --uri mongodb://mongos:27017 --db riphah_adbms --seed 42 --keep-collections
if ($LASTEXITCODE -ne 0) { throw "Data loading failed" }

Write-Host "=== [5/7] Verifying 50/30/20 Distribution, 3x3 Replication, Payroll Isolation & explain() ===" -ForegroundColor Cyan
docker compose exec -T benchclient python scripts/verify_cluster.py
if ($LASTEXITCODE -ne 0) { throw "Cluster verification failed" }

Write-Host "=== [6/7] Running Identical 1, 4, 8, 16-Client x 60s Benchmark vs Baseline ===" -ForegroundColor Cyan
docker compose exec -T benchclient python scripts/workload_benchmark.py --uri mongodb://mongos:27017 --db riphah_adbms --clients 1,4,8,16 --duration 60 --warmup 5 --out-csv results/cluster_results.csv --out-json results/cluster_raw_metrics.json
if ($LASTEXITCODE -ne 0) { throw "Cluster benchmark failed" }

Write-Host "=== [7/7] Running Break It & Prove It Suite (SIGKILL Failover, Partition, Quorum, Concurrency & 2PC) ===" -ForegroundColor Cyan
python scripts/run_break_tests.py
if ($LASTEXITCODE -ne 0) { throw "Break test suite failed" }

python -c "import matplotlib" 2>$null
if ($LASTEXITCODE -eq 0) {
    python scripts/generate_charts.py
}

Write-Host "`nALL DISTRIBUTED BUILD & BREAK STEPS COMPLETED! Results saved in ./results/" -ForegroundColor Green
