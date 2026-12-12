# Deliverable 1 Presentation Outline, Speaker Notes & Q&A Defense Prep (8 min + 3 min Q&A)

## Slide-by-Slide Pacing (6 Slides = 8 Minutes Total)
1. **Slide 1 — Title & Scenario Overview (1.0 min):** Riphah 3-campus problem (`M` 50% / `L` 30% / `F` 20%), centralized registration bottleneck, 273,300-doc MongoDB baseline.
2. **Slide 2 — Data Model & 70/20/10 Workload (1.5 min):** 5 collections (derived enrollments + vertical faculty split), Q1–Q6 mapping (`Q2 = 16.7× Q3`), critical seat-guarded registration, clean-clone reproducibility.
3. **Slide 3 — Baseline Results & Bottleneck Diagnosis (1.5 min):** Week-2-style table + dual chart (`250.0` → `607.2` ops/s; P95 `9.32` → `82.57` ms), journal fsync & contention bottlenecks, 16-vs-10 seat concurrency proof.
4. **Slide 4 — Planned Distributed Architecture & Targets (1.5 min):** 3 Campus Shards × 3-member RS + `cfgrs` + `mongos`, pre-build targets (`RPO = 0`, `RTO ≤ 15s`, 1-node fault tolerance/shard, `≥ 95%` single-shard routing, SPOF awareness).
5. **Slide 5 — Shard Key Reasoning & Rejected Alternatives (1.25 min):** Zone-Aware Compound Keys vs. rejected `{sid: "hashed"}`, `{status: 1}`, and `{cid: 1}`; defending Q2-vs-Q3 and 50/30/20 skew trade-offs.
6. **Slide 6 — CAP Stance & Network Partition Behavior (1.25 min):** `w: "majority", j: true`, `readConcern: "majority"`, CP vs. AP, exact 1-vs-2 partition timeline & Faisalabad WAN isolation.

---

## Likely Instructor Q&A Questions & Crisp Answers (3-Minute Defense — 15 Marks)

1. **Why not shard on `{campus: 1}` alone?**
   `campus` only has 3 values (`M`, `L`, `F`). MongoDB cannot split a chunk if every document has the same shard key value, creating 3 indivisible jumbo chunks. Adding `sid` (`{campus: 1, sid: 1}`) gives 30,000 distinct values while keeping Zone routing on `campus`.
2. **Why did you reject `{sid: "hashed"}` even though Week 7 Lab showed it balances data 33/33/33?**
   Hashed `sid` destroys campus locality—every campus query (Q1/Q2) scatters across all 3 shards over the WAN, and MongoDB forbids unique compound indexes on hashed shard keys, weakening duplicate-enrollment enforcement.
3. **Doesn't `{student_campus: 1, sid: 1}` create a monotonic write hotspot like Week 7's `seq: 1`?**
   No—during semester registration, new enrollment inserts arrive for **existing students across all IDs (`S00001`–`S30000`)**, not strictly increasing `sid`. Writes distribute across chunks inside each campus zone rather than hitting only the max chunk.
4. **What happens if a Lahore student enrolls in a Faisalabad course (cross-campus 5%)?**
   The enrollment doc lives in `shardL_rs` (following `student_campus: "L"`), optimizing the student's Q2 transcript. A Q3 roster at Faisalabad queries across shards (acceptable since Q2 is 16.7× more frequent than Q3).
5. **Why 3 replica-set members per shard instead of 2 or 4?**
   Quorum is `⌊N/2⌋ + 1`. With `N=2`, quorum is 2 (losing 1 node halts all writes!). With `N=3`, quorum is 2 (survives 1 failure with automatic election). With `N=4`, quorum is 3 (still survives only 1 failure at 33% higher cost).
6. **What if the old primary is partitioned from the 2 secondaries—can two students book the last seat?**
   No. Because the critical op requires `w: "majority", j: true`, the isolated old primary cannot reach 2/3 nodes, blocks until `wtimeout` (5s), fails the write, and steps down within 10s (`electionTimeoutMillis`). Only the 2-node majority elects a primary and commits seats.
7. **Why did your baseline throughput plateau/slow down at 16 clients?**
   Single-node saturation: journaled critical commits (`j: true`) serialize disk fsync, all 16 processes contend for single-node CPU and WiredTiger locks on shared course documents, and P95 latency rises `8.9×`.
8. **Are there still single points of failure (SPOFs) in the Lab-11-style 11-container Compose design?**
   Yes—in a laptop lab setup with 1 `mongos` and 1 `cfg` container, those two are SPOFs. In production, we run a 3-member `cfgrs` config server replica set and 2+ stateless `mongos` routers behind a load balancer.
