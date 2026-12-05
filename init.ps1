# Riphah International University — Deliverable 1 One-Command Setup & Benchmark Runner (PowerShell)
$ErrorActionPreference = "Stop"

Write-Host "=== [1/4] Starting MongoDB 7.0 Single-Node Baseline & Benchclient ===" -ForegroundColor Cyan
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

Write-Host "=== [2/4] Waiting for MongoDB health check ===" -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    $ping = docker compose exec -T mongo-baseline mongosh --quiet --eval "db.adminCommand('ping').ok" 2>$null
    if ($ping -match "1") { $ready = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $ready) { throw "MongoDB did not become healthy in time" }
Write-Host "MongoDB is healthy!" -ForegroundColor Green

Write-Host "=== [3/4] Generating Reproducible Dataset (273,300 documents, seed=42) ===" -ForegroundColor Cyan
docker compose exec -T benchclient python scripts/generate_data.py --uri mongodb://mongo-baseline:27017 --db riphah_adbms --seed 42
if ($LASTEXITCODE -ne 0) { throw "Data generation failed" }

Write-Host "=== [4/4] Running Baseline Benchmark (1, 4, 8, 16 clients x 60s) & Generating Chart ===" -ForegroundColor Cyan
docker compose exec -T benchclient python scripts/workload_benchmark.py --uri mongodb://mongo-baseline:27017 --db riphah_adbms --clients 1,4,8,16 --duration 60 --warmup 5 --out-csv results/baseline_results.csv --out-json results/baseline_raw_metrics.json
if ($LASTEXITCODE -ne 0) { throw "Benchmark failed" }

if (Get-Command python -ErrorAction SilentlyContinue) {
    python -c "import matplotlib" 2>$null
    if ($LASTEXITCODE -eq 0) {
        python scripts/generate_charts.py
    } else {
        Write-Host "Note: install matplotlib on host (pip install matplotlib) to regenerate PNG charts." -ForegroundColor Yellow
    }
}

Write-Host "`nAll Deliverable 1 baseline steps completed! Results saved in ./results/" -ForegroundColor Green
