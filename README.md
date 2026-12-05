# Riphah International University — Distributed Database Project (ADBMS)
**Deliverable 1: Design & Single-Node Baseline**

**Team:** Mir Ahmad Shah (54906) • Shahid Zaman (55123) • Sinwan Haider (56275) • Kashan Shahid (53686) • Hasnain Saif (57029)
**Course:** Advanced Database Systems (ADBMS), Fall 2026
**Instructor:** Mr. Abdul Mateen

---

## Quick Start (Runs From a Fresh Clone)

### Prerequisites
- Docker Desktop (running, ≥ 4 GB RAM recommended)
- PowerShell (Windows) or Bash / Git Bash (Linux/macOS/Windows)

### Option A — One-Command Reproducible Run
**Windows PowerShell:**
```powershell
.\init.ps1
```
**Git Bash / Linux / macOS:**
```bash
chmod +x init.sh && ./init.sh
```

### Option B — Step-by-Step Commands
1. **Start MongoDB 7.0 Baseline + Benchclient containers:**
   ```bash
   docker compose up -d --build
   docker compose ps
   ```
2. **Generate & verify the reproducible 273,300-document dataset (`seed=42`):**
   ```bash
   docker compose exec -T benchclient python scripts/generate_data.py \
     --uri mongodb://mongo-baseline:27017 --db riphah_adbms --seed 42
   ```
3. **Run the 1, 4, 8, 16-client × 60s baseline benchmark:**
   ```bash
   docker compose exec -T benchclient python scripts/workload_benchmark.py \
     --uri mongodb://mongo-baseline:27017 --db riphah_adbms \
     --clients 1,4,8,16 --duration 60 --warmup 5 \
     --out-csv results/baseline_results.csv \
     --out-json results/baseline_raw_metrics.json
   ```
4. **Regenerate Charts (optional, requires host `matplotlib`):**
   ```bash
   python scripts/generate_charts.py
   ```
5. **Stop or Clean Reset:**
   ```bash
   docker compose stop        # Preserve data volume
   docker compose down -v     # Full clean reset
   ```

> **Deliverable 2 Reuse:** Run the **exact same** `scripts/workload_benchmark.py` against the sharded cluster router by changing only `--uri mongodb://mongos:27017`.

---

## Measured Single-Node Baseline Results (MongoDB 7.0.45)

| Threads (Clients) | Throughput (Ops/sec) | DB QPS | Avg Latency (ms) | 95th %ile Latency (ms) | Critical Avg / P95 (ms) | Errors / Oversells |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 250.02 | 520.12 | 3.99 | 9.32 | 9.39 / 21.07 | 0 / 0 |
| 4 | 581.92 | 1,222.62 | 6.87 | 20.07 | 21.64 / 47.37 | 0 / 0 |
| 8 | 600.33 | 1,259.59 | 13.31 | 43.16 | 50.04 / 133.10 | 0 / 0 |
| 16 | 607.19 | 1,272.99 | 26.33 | 82.57 | 75.07 / 161.74 | 0 / 0 |


- **Dataset Loaded:** `273,300` documents (`30,000` students, `900` courses, `240,000` enrollments, `1,200` `faculty_public`, `1,200` `faculty_payroll`)
- **Scarce-Seat Concurrency Verification:** `16` concurrent clients raced for `10` seats → `10` granted, `6` rejected, `0` oversells.

---

## Repository Structure

```
.
├── docker-compose.yml                      # Single-node MongoDB 7.0 baseline + slim benchclient
├── init.ps1 / init.sh                      # One-command clean-clone runners
├── requirements.txt                        # Python dependencies
├── client/Dockerfile                       # Lightweight pymongo runtime container
├── scripts/
│   ├── generate_data.py                    # Deterministic 273,300-doc loader + verifier
│   ├── workload_benchmark.py               # Reusable 1/4/8/16-client × 60s load generator
│   ├── generate_charts.py                  # Generates throughput_chart.png & architecture_diagram.png
│   └── build_deliverables.py               # Builds .docx, .pptx, and Markdown reports from CSV/JSON
├── results/
│   ├── baseline_results.csv                # Measured benchmark CSV table
│   ├── baseline_raw_metrics.json           # Full telemetry + invariant proof JSON
│   ├── throughput_chart.png                # Baseline Throughput & Latency chart (300 DPI)
│   └── architecture_diagram.png            # Planned 3×3 Sharded+Replicated topology diagram (300 DPI)
└── docs/
    ├── Deliverable1_Design_Document.docx   # Design Document (<= 4 pages)
    ├── Deliverable1_Design_Document.pdf    # Design Document PDF (<= 4 pages)
    ├── Deliverable1_Presentation.pptx      # Presentation Slides (6 slides)
    ├── design_document.md                  # Markdown source of Design Document
    └── slides.md                           # Slide script, speaker notes & Q&A defense prep
```
