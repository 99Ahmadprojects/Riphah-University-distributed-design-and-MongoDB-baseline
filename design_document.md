# Deliverable 1: Design & Single-Node Baseline
**Project:** Distributed MongoDB Database for Riphah International University
**Team:** Mir Ahmad Shah (54906) • Shahid Zaman (55123) • Sinwan Haider (56275) • Kashan Shahid (53686) • Hasnain Saif (57029)
**Course:** Advanced Database Systems (ADBMS), Fall 2026) | **Instructor:** Mr. Abdul Mateen

---

## 1. Scenario Analysis & Data Model
Riphah International University operates three campuses—Main (`M`, 50%), Lahore (`L`, 30%), and Faisalabad (`F`, 20%)—currently backed by a centralized database at Main. During semester registration peaks, regional users suffer high WAN latency and single-node contention. Our reproducible MongoDB 7.0 baseline implements the exact multi-campus schema presented in class:

| Collection | Documents | Campus Split (M / L / F) | Planned Shard / Placement Policy |
|---|---:|---|---|
| `students` | 30,000 | 15,000 / 9,000 / 6,000 | Zone-sharded on `{campus: 1, sid: 1}` |
| `courses` | 900 | 450 / 270 / 180 | Zone-sharded on `{campus: 1, cid: 1}` |
| `enrollments` | 240,000 | 120,000 / 72,000 / 48,000 | Derived Zone-sharded on `{student_campus: 1, sid: 1}` (95% local / 5% cross-campus) |
| `faculty_public` | 1,200 | 600 / 360 / 240 | Vertical Fragment 1 (public directory; replicated for Q4 reads) |
| `faculty_payroll` | 1,200 | 1,200 (Main-Only) | Vertical Fragment 2 (confidential payroll; physically isolated on `shardM_rs`) |
| **TOTAL** | **273,300** | **50% / 30% / 20%** | Exceeds 200,000-doc minimum (`seed=42`, 11 sharding-compatible indexes) |

## 2. Workload Definition & Justification (70% Reads / 20% Inserts / 10% Critical)
Derived directly from Riphah's daily workload profile (`Q2` 5,000/day, `Q4` 2,000/day, `Q3` 300/day, `Q1` 40/day, `Q6` 5/day, `Q5` 2/day) plus registration-peak writes:
- **70.0% Reads:** Q2 Student Transcript (`48.0%`, 3 indexed queries), Q4 Faculty Directory (`18.0%`, 1 query), Q3 Course Class Roster (`3.0%`, 2 queries), Q1 Low-CGPA Advising (`0.8%`), Q6 Active Count/Program (`0.1%`), Q5 Confidential Payroll (`0.1%`, Main-only join).
- **20.0% Standard Inserts:** Open elective enrollment insert (`enrollments.insert_one`, `w: 1`, 95% local / 5% cross-campus).
- **10.0% Critical Operation — Atomic Seat-Guarded Core Registration:** Conditional atomic seat reservation (`courses.find_one_and_update` requiring `enrolled_seats < capacity`) followed by enrollment insert, using `writeConcern: {w: "majority", j: true, wtimeout: 5000}` and `readConcern: "majority"` (with compensating seat release on duplicate key).

## 3. Single-Node Baseline Benchmark Results
Executed via `benchclient` against `mongo-baseline` (MongoDB `7.0.45`, `--wiredTigerCacheSizeGB 1`, `4` host vCPUs) with independent OS client processes (`1, 4, 8, 16`), 5s warmup + 60s timed run, and pristine 273,300-doc reset before every level:

| Threads (Clients) | Throughput (Ops/sec) | DB QPS | Avg Latency (ms) | 95th %ile Latency (ms) | Critical Avg / P95 (ms) | Errors / Oversells |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 250.02 | 520.12 | 3.99 | 9.32 | 9.39 / 21.07 | 0 / 0 |
| 4 | 581.92 | 1,222.62 | 6.87 | 20.07 | 21.64 / 47.37 | 0 / 0 |
| 8 | 600.33 | 1,259.59 | 13.31 | 43.16 | 50.04 / 133.10 | 0 / 0 |
| 16 | 607.19 | 1,272.99 | 26.33 | 82.57 | 75.07 / 161.74 | 0 / 0 |

![Single-Node Baseline Throughput & Latency Chart](../results/throughput_chart.png)

- **Peak Throughput:** `607.19` ops/s (`1,272.99` DB QPS) at `16` clients (`2.43×` 1-client throughput).
- **Latency Degradation:** Avg latency increases from `3.99` ms to `26.33` ms; P95 rises `8.9×` (`9.32` ms → `82.57` ms).
- **Bottlenecks:** Synchronous journal flushes (`j: true`) on critical writes (`161.74` ms P95 at 16 clients), single-node CPU/WiredTiger lock contention on course counters, zero fault tolerance, and WAN RTT from Lahore/Faisalabad in production.
- **Scarce-Seat Concurrency Proof:** `16` concurrent processes raced for `10` seats → `10` granted, `6` rejected, `0` oversold seats.

## 4. Pre-Build Quantitative Targets
1. **RPO = 0 acknowledged critical writes lost** on abrupt primary crash (`docker compose kill`).
2. **Automatic Failover RTO ≤ 15 seconds** (`electionTimeoutMillis = 10s` + heartbeat & driver retry).
3. **Fault Tolerance:** Survive 1 node failure per 3-member shard replica set (quorum `2/3`).
4. **Correctness:** `0` oversold seats and `0` duplicate enrollments under 16+ concurrent clients.
5. **Routing Locality:** `≥ 95%` targeted single-shard routing (verified via `explain()` in Deliverable 2).

## 5. Distributed Cluster Design
![Planned Distributed MongoDB Architecture](../results/architecture_diagram.png)

- **Topology:** 3 Campus Shards (`shardM_rs` Zone `M`, `shardL_rs` Zone `L`, `shardF_rs` Zone `F`), each a 3-member PSA Replica Set (9 shard nodes) + `cfgrs` Config Server RS (3-node prod; 1-node Lab-11 laptop budget noted as SPOF) + `mongos` router (2+ behind LB in prod).
- **Chosen Shard Keys:** `students {campus: 1, sid: 1}`, `enrollments {student_campus: 1, sid: 1}`, `courses {campus: 1, cid: 1}` with MongoDB Zones. High cardinality (30k/240k), splittable chunks, targeted single-shard Q1/Q2/local writes, and valid non-hashed prefix for unique PK `(student_campus, sid, cid, semester)`.
- **Rejected Alternatives:**
  1. *Pure Hashed `{sid: "hashed"}`:* Even 33/33/33 split, but destroys campus locality, forces WAN fan-out on Q1/Q2, disallows unique compound indexes on hashed fields, and breaks regional offline resilience.
  2. *`{status: 1}` or Course-derived `{cid: 1}`:* `status` has cardinality 3 (jumbo chunks + migration on graduation); `cid` penalizes 5,000/day Q2 transcripts to optimize 300/day Q3 rosters.

## 6. CAP Stance & Partition Behavior (Critical Operation)
- **Write/Read Settings:** `writeConcern: {w: "majority", j: true, wtimeout: 5000}`, `readConcern: "majority"`, `readPreference: "primary"`.
- **CAP Choice:** **CP** for seat-guarded registration (minority partition rejects writes rather than permitting overselling or rolled-back receipts); optional **AP** (`secondaryPreferred`) for read-only Q4 faculty directory.
- **Partition Behavior:** Isolated 1-node old primary fails `w: "majority"` after 5s `wtimeout` and steps down within 10s; 2-node majority elects a new primary in ~10–12s and continues with `RPO = 0`. During a Faisalabad WAN outage, local `shardF_rs` serves 95% local traffic while 5% cross-campus electives pause safely.
