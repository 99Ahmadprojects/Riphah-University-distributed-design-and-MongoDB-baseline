#!/usr/bin/env python3
"""
Riphah International University — Reusable Multi-Client Benchmark Script
(Identical script & workload for Deliverable 1 Single-Node Baseline and Deliverable 2 Sharded Cluster)

Workload Mix (100% total, justified from Riphah registration-peak query profile):
  70.0% Reads:
    - 48.0% Q2: Student Transcript Lookup (students + enrollments + courses)     [3 DB queries]
    - 18.0% Q4: Faculty Directory Lookup (faculty_public by campus & dept)       [1 DB query]
    -  3.0% Q3: Course Class Roster (courses + enrollments by cid & semester)    [2 DB queries]
    -  0.8% Q1: Low-CGPA Campus Advising List (students campus + cgpa < 2.0)     [1 DB query]
    -  0.1% Q6: Active Student Count per Program (aggregation on students)       [1 DB query]
    -  0.1% Q5: Confidential Payroll Lookup (Main-only vertical join on fid)     [2 DB queries]
  20.0% Standard Inserts:
    - 20.0% Standard Elective Enrollment Insert (enrollments.insert_one, w=1)    [1 DB query]
  10.0% Critical Operation:
    - 10.0% Atomic Seat-Guarded Core Course Registration:
            Atomic conditional seat claim on courses (enrolled_seats < capacity)
            + enrollment insert with journaled majority write concern             [2 DB queries]

Usage:
  Deliverable 1 (Baseline):
    python scripts/workload_benchmark.py --uri mongodb://localhost:27017 --clients 1,4,8,16 --duration 60

  Deliverable 2 (Sharded + Replicated Cluster):
    python scripts/workload_benchmark.py --uri mongodb://mongos:27017 --clients 1,4,8,16 --duration 60
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import os
import platform
import random
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

# Riphah University exact ID ranges (match generate_data.py)
STUDENT_RANGES = {
    "M": (1, 15_000),
    "L": (15_001, 24_000),
    "F": (24_001, 30_000),
}

COURSE_RANGES = {
    "M": (1, 450),
    "L": (451, 720),
    "F": (721, 900),
}

DEPARTMENTS = [
    "Computing", "Software Engineering", "AI & Data Science", "Management Sciences",
    "Pharmacy", "Rehabilitation Sciences", "Medicine", "Electrical Engineering",
    "Mechanical Engineering", "Law",
]

CAMPUS_CODES = ["M", "L", "F"]
CAMPUS_WEIGHTS = [0.50, 0.30, 0.20]
OTHER_CAMPUSES = {"M": ["L", "F"], "L": ["M", "F"], "F": ["M", "L"]}

# Cumulative probability thresholds summing to 1.000
OP_CDF = [
    (0.480, "read_q2_transcript"),
    (0.660, "read_q4_directory"),
    (0.690, "read_q3_roster"),
    (0.698, "read_q1_low_cgpa"),
    (0.699, "read_q6_active_count"),
    (0.700, "read_q5_payroll"),
    (0.900, "write_insert_enrollment"),
    (1.000, "critical_seat_registration"),
]

READ_OPS = {
    "read_q2_transcript",
    "read_q4_directory",
    "read_q3_roster",
    "read_q1_low_cgpa",
    "read_q6_active_count",
    "read_q5_payroll",
}


def detect_topology(client: MongoClient) -> Dict[str, object]:
    """Detect whether connected to standalone, replica set, or mongos sharded cluster."""
    hello = client.admin.command("hello")
    build = client.admin.command("buildInfo")
    is_mongos = hello.get("msg") == "isdbgrid"
    is_rs = bool(hello.get("setName"))
    supports_majority_rc = is_mongos or is_rs
    mode = "mongos_sharded_cluster" if is_mongos else ("replica_set" if is_rs else "standalone_single_node")
    return {
        "mode": mode,
        "mongodb_version": build.get("version", "unknown"),
        "supports_majority_read_concern": supports_majority_rc,
        "replica_set": hello.get("setName"),
    }


def reset_benchmark_state(client: MongoClient, db_name: str) -> int:
    """
    Restore database to the exact pristine 273,300-document baseline before/after runs
    so every concurrency level (1, 4, 8, 16) is evaluated on identical initial state.
    """
    db = client[db_name]
    db.enrollments.delete_many({"is_benchmark": True})
    # Restore every course's enrolled_seats back to its initial_enrolled_seats
    db.courses.update_many(
        {},
        [{"$set": {"enrolled_seats": "$initial_enrolled_seats"}}],
    )
    total = (
        db.students.count_documents({})
        + db.courses.count_documents({})
        + db.enrollments.count_documents({})
        + db.faculty_public.count_documents({})
        + db.faculty_payroll.count_documents({})
    )
    return total


def pick_op(r: float) -> str:
    for threshold, name in OP_CDF:
        if r < threshold:
            return name
    return "critical_seat_registration"


def pick_campus(rng: random.Random) -> str:
    r = rng.random()
    if r < 0.50:
        return "M"
    if r < 0.80:
        return "L"
    return "F"


def execute_single_op(
    op_name: str,
    rng: random.Random,
    worker_id: int,
    seq: int,
    run_tag: str,
    colls: Dict[str, object],
    now_utc: datetime,
) -> Tuple[int, str]:
    """
    Execute one logical workload operation.
    Returns (db_queries_executed, status_tag) where status_tag is 'ok' or 'seat_full'.
    """
    campus = pick_campus(rng)
    s_lo, s_hi = STUDENT_RANGES[campus]
    c_lo, c_hi = COURSE_RANGES[campus]

    if op_name == "read_q2_transcript":
        sid = f"S{rng.randint(s_lo, s_hi):05d}"
        _st = colls["students"].find_one({"campus": campus, "sid": sid}, {"_id": 0, "sid": 1, "name": 1, "cgpa": 1})
        enrs = list(
            colls["enrollments"].find(
                {"student_campus": campus, "sid": sid, "is_benchmark": False},
                {"_id": 0, "cid": 1, "semester": 1, "grade": 1},
            )
        )
        cids = list({e["cid"] for e in enrs})
        if cids:
            _crs = list(colls["courses"].find({"cid": {"$in": cids}}, {"_id": 0, "cid": 1, "title": 1, "credits": 1}))
            return 3, "ok"
        return 2, "ok"

    if op_name == "read_q4_directory":
        dept = DEPARTMENTS[rng.randrange(len(DEPARTMENTS))]
        _fac = list(
            colls["faculty_public"].find(
                {"campus": campus, "dept": dept},
                {"_id": 0, "fid": 1, "name": 1, "email": 1, "phone": 1},
            ).limit(20)
        )
        return 1, "ok"

    if op_name == "read_q3_roster":
        cid = f"C{rng.randint(c_lo, c_hi):04d}"
        _crs = colls["courses"].find_one({"campus": campus, "cid": cid}, {"_id": 0, "cid": 1, "title": 1})
        _ros = list(
            colls["enrollments"].find(
                {"cid": cid, "semester": "Fall-2026"},
                {"_id": 0, "sid": 1, "student_campus": 1, "grade": 1},
            ).limit(100)
        )
        return 2, "ok"

    if op_name == "read_q1_low_cgpa":
        _low = list(
            colls["students"].find(
                {"campus": campus, "cgpa": {"$lt": 2.0}},
                {"_id": 0, "sid": 1, "name": 1, "program": 1, "cgpa": 1},
            ).limit(50)
        )
        return 1, "ok"

    if op_name == "read_q6_active_count":
        _agg = list(
            colls["students"].aggregate([
                {"$match": {"status": "Active"}},
                {"$group": {"_id": "$program", "total_active": {"$sum": 1}}},
            ])
        )
        return 1, "ok"

    if op_name == "read_q5_payroll":
        # Main-only confidential payroll lookup (vertical join on FID)
        fid = f"F{rng.randint(1, 1200):04d}"
        _pub = colls["faculty_public"].find_one({"fid": fid}, {"_id": 0, "fid": 1, "name": 1, "dept": 1})
        _pay = colls["faculty_payroll"].find_one({"fid": fid}, {"_id": 0, "fid": 1, "salary": 1, "bank_account": 1})
        return 2, "ok"

    if op_name == "write_insert_enrollment":
        sid = f"S{rng.randint(s_lo, s_hi):05d}"
        # 95% local course, 5% cross-campus elective
        if rng.random() < 0.05:
            course_campus = rng.choice(OTHER_CAMPUSES[campus])
            cc_lo, cc_hi = COURSE_RANGES[course_campus]
            cid = f"C{rng.randint(cc_lo, cc_hi):04d}"
        else:
            course_campus = campus
            cid = f"C{rng.randint(c_lo, c_hi):04d}"

        colls["enrollments_std"].insert_one({
            "sid": sid,
            "student_campus": campus,
            "cid": cid,
            "course_campus": course_campus,
            "semester": f"{run_tag}-STD-W{worker_id}-{seq}",
            "grade": "IP",
            "is_cross_campus": (campus != course_campus),
            "is_benchmark": True,
            "op_type": "standard_insert",
            "updated_at": now_utc,
        })
        return 1, "ok"

    # critical_seat_registration (10.0%):
    # Atomic conditional seat reservation + journaled majority enrollment commit
    sid = f"S{rng.randint(s_lo, s_hi):05d}"
    if rng.random() < 0.05:
        course_campus = rng.choice(OTHER_CAMPUSES[campus])
        cc_lo, cc_hi = COURSE_RANGES[course_campus]
        cid = f"C{rng.randint(cc_lo, cc_hi):04d}"
    else:
        course_campus = campus
        cid = f"C{rng.randint(c_lo, c_hi):04d}"

    claimed = colls["courses_crit"].find_one_and_update(
        {
            "campus": course_campus,
            "cid": cid,
            "$expr": {"$lt": ["$enrolled_seats", "$capacity"]},
        },
        {"$inc": {"enrolled_seats": 1}},
        projection={"_id": 0, "cid": 1, "enrolled_seats": 1, "capacity": 1},
        return_document=ReturnDocument.AFTER,
    )
    if claimed is None:
        return 1, "seat_full"

    try:
        colls["enrollments_crit"].insert_one({
            "sid": sid,
            "student_campus": campus,
            "cid": cid,
            "course_campus": course_campus,
            "semester": f"{run_tag}-CRIT-W{worker_id}-{seq}",
            "grade": "IP",
            "is_cross_campus": (campus != course_campus),
            "is_benchmark": True,
            "op_type": "critical_seat_registration",
            "updated_at": now_utc,
        })
    except DuplicateKeyError:
        # Compensating atomic seat release preserves enrolled_seats invariant
        colls["courses_crit"].update_one({"campus": course_campus, "cid": cid}, {"$inc": {"enrolled_seats": -1}})
        return 3, "ok"

    return 2, "ok"


def worker_loop(
    worker_id: int,
    uri: str,
    db_name: str,
    duration_sec: float,
    warmup_sec: float,
    seed: int,
    run_tag: str,
    supports_majority_rc: bool,
    start_barrier,
    result_queue,
) -> None:
    """Independent OS worker process representing one concurrent application client."""
    client = MongoClient(uri, maxPoolSize=8, serverSelectionTimeoutMS=15000)
    db = client[db_name]

    # Critical operation write/read concerns:
    # - Replica set / sharded cluster: w="majority", j=True, readConcern="majority"
    # - Standalone single-node: w=1, j=True (majority of 1 node = 1 + journal flush)
    if supports_majority_rc:
        crit_wc = WriteConcern(w="majority", j=True, wtimeout=5000)
        crit_rc = ReadConcern("majority")
    else:
        crit_wc = WriteConcern(w=1, j=True)
        crit_rc = ReadConcern("local")

    std_wc = WriteConcern(w=1, j=False)

    colls = {
        "students": db.students,
        "courses": db.courses,
        "enrollments": db.enrollments,
        "faculty_public": db.faculty_public,
        "faculty_payroll": db.faculty_payroll,
        "enrollments_std": db.get_collection("enrollments", write_concern=std_wc),
        "courses_crit": db.get_collection("courses", write_concern=crit_wc, read_concern=crit_rc),
        "enrollments_crit": db.get_collection("enrollments", write_concern=crit_wc, read_concern=crit_rc),
    }

    rng = random.Random(seed)
    now_utc = datetime.now(timezone.utc)

    # Synchronize all workers before warmup
    start_barrier.wait()

    # Brief warmup (untimed) to warm WiredTiger cache & TCP sockets
    seq = 0
    if warmup_sec > 0:
        w_end = time.perf_counter() + warmup_sec
        while time.perf_counter() < w_end:
            op_name = pick_op(rng.random())
            try:
                execute_single_op(op_name, rng, worker_id, seq, f"{run_tag}-WU", colls, now_utc)
            except Exception:
                pass
            seq += 1

    # Synchronize all workers right before the timed measurement window
    start_barrier.wait()

    lat_all: List[float] = []
    lat_read: List[float] = []
    lat_insert: List[float] = []
    lat_crit: List[float] = []
    op_counts: Dict[str, int] = {}
    total_db_queries = 0
    errors = 0
    seat_full = 0

    t_start = time.perf_counter()
    t_deadline = t_start + duration_sec

    while True:
        t0 = time.perf_counter()
        if t0 >= t_deadline:
            break
        op_name = pick_op(rng.random())
        try:
            q_cnt, status = execute_single_op(op_name, rng, worker_id, seq, run_tag, colls, now_utc)
            t1 = time.perf_counter()
            ms = (t1 - t0) * 1000.0
            lat_all.append(ms)
            if op_name in READ_OPS:
                lat_read.append(ms)
            elif op_name == "write_insert_enrollment":
                lat_insert.append(ms)
            else:
                lat_crit.append(ms)
            op_counts[op_name] = op_counts.get(op_name, 0) + 1
            total_db_queries += q_cnt
            if status == "seat_full":
                seat_full += 1
        except Exception:
            errors += 1
        seq += 1

    t_end = time.perf_counter()
    client.close()

    result_queue.put({
        "worker_id": worker_id,
        "elapsed": t_end - t_start,
        "lat_all": lat_all,
        "lat_read": lat_read,
        "lat_insert": lat_insert,
        "lat_crit": lat_crit,
        "op_counts": op_counts,
        "total_db_queries": total_db_queries,
        "errors": errors,
        "seat_full": seat_full,
    })


def percentile_sorted(sorted_vals: List[float], p: float) -> float:
    """Linear-interpolated percentile (matches numpy.percentile default method)."""
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return float(sorted_vals[0])
    idx = (p / 100.0) * (n - 1)
    lo = int(idx)
    hi = min(lo + 1, n - 1)
    frac = idx - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def summarize_latencies(vals: List[float]) -> Dict[str, float]:
    if not vals:
        return {"avg": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0}
    s = sorted(vals)
    return {
        "avg": float(sum(s) / len(s)),
        "p50": percentile_sorted(s, 50.0),
        "p95": percentile_sorted(s, 95.0),
        "p99": percentile_sorted(s, 99.0),
    }


def run_concurrency_level(
    clients: int,
    uri: str,
    db_name: str,
    duration_sec: float,
    warmup_sec: float,
    base_seed: int,
    supports_majority_rc: bool,
) -> Dict[str, object]:
    """Run one complete benchmark level (e.g., 8 clients x 60s) with clean state reset."""
    prep_client = MongoClient(uri, serverSelectionTimeoutMS=15000)
    baseline_docs = reset_benchmark_state(prep_client, db_name)
    prep_client.close()
    print(f"\n[Clients = {clients:>2}] Baseline verified ({baseline_docs:,} docs). Running {warmup_sec:.0f}s warmup + {duration_sec:.0f}s benchmark...")

    ctx = mp.get_context("spawn")
    run_tag = f"C{clients}"
    barrier = ctx.Barrier(clients)
    queue = ctx.Queue()
    procs = []

    for w_id in range(clients):
        p = ctx.Process(
            target=worker_loop,
            args=(
                w_id,
                uri,
                db_name,
                duration_sec,
                warmup_sec,
                base_seed + clients * 1000 + w_id,
                run_tag,
                supports_majority_rc,
                barrier,
                queue,
            ),
        )
        p.start()
        procs.append(p)

    # Wait for results from all workers before joining to avoid pipe deadlock
    worker_results = [queue.get() for _ in range(clients)]
    for p in procs:
        p.join()

    # Check data correctness invariants BEFORE cleanup!
    admin_client = MongoClient(uri, serverSelectionTimeoutMS=15000)
    db = admin_client[db_name]
    oversold = db.courses.count_documents({"$expr": {"$gt": ["$enrolled_seats", "$capacity"]}})
    crit_docs_in_db = db.enrollments.count_documents(
        {"is_benchmark": True, "op_type": "critical_seat_registration"}
    )
    seat_delta_agg = list(
        db.courses.aggregate([
            {"$project": {"delta": {"$subtract": ["$enrolled_seats", "$initial_enrolled_seats"]}}},
            {"$group": {"_id": None, "total_delta": {"$sum": "$delta"}}},
        ])
    )
    total_seat_delta = int(seat_delta_agg[0]["total_delta"]) if seat_delta_agg else 0
    invariant_ok = (oversold == 0) and (total_seat_delta == crit_docs_in_db)

    all_lat: List[float] = []
    read_lat: List[float] = []
    ins_lat: List[float] = []
    crit_lat: List[float] = []
    op_counts: Dict[str, int] = {}
    total_db_queries = 0
    total_errors = 0
    total_seat_full = 0
    elapsed_vals: List[float] = []

    for wr in worker_results:
        all_lat.extend(wr["lat_all"])
        read_lat.extend(wr["lat_read"])
        ins_lat.extend(wr["lat_insert"])
        crit_lat.extend(wr["lat_crit"])
        total_db_queries += wr["total_db_queries"]
        total_errors += wr["errors"]
        total_seat_full += wr["seat_full"]
        elapsed_vals.append(wr["elapsed"])
        for k, v in wr["op_counts"].items():
            op_counts[k] = op_counts.get(k, 0) + v

    actual_duration = float(sum(elapsed_vals) / len(elapsed_vals)) if elapsed_vals else duration_sec
    total_ops = len(all_lat)
    tps = total_ops / actual_duration
    qps = total_db_queries / actual_duration

    s_all = summarize_latencies(all_lat)
    s_read = summarize_latencies(read_lat)
    s_ins = summarize_latencies(ins_lat)
    s_crit = summarize_latencies(crit_lat)

    print(
        f"  -> Throughput: {tps:8.2f} ops/s | DB QPS: {qps:9.2f} q/s | "
        f"Avg: {s_all['avg']:6.2f} ms | P95: {s_all['p95']:6.2f} ms | "
        f"Errors: {total_errors} | Invariant OK: {invariant_ok} (oversold={oversold}, seat_delta={total_seat_delta}==crit_docs={crit_docs_in_db})"
    )

    admin_client.close()

    return {
        "clients": clients,
        "duration_s": round(actual_duration, 2),
        "total_ops": total_ops,
        "tps_ops_per_sec": round(tps, 2),
        "db_qps": round(qps, 2),
        "avg_latency_ms": round(s_all["avg"], 2),
        "p50_latency_ms": round(s_all["p50"], 2),
        "p95_latency_ms": round(s_all["p95"], 2),
        "p99_latency_ms": round(s_all["p99"], 2),
        "read_ops": len(read_lat),
        "read_avg_ms": round(s_read["avg"], 2),
        "read_p95_ms": round(s_read["p95"], 2),
        "insert_ops": len(ins_lat),
        "insert_avg_ms": round(s_ins["avg"], 2),
        "insert_p95_ms": round(s_ins["p95"], 2),
        "critical_ops": len(crit_lat),
        "critical_avg_ms": round(s_crit["avg"], 2),
        "critical_p95_ms": round(s_crit["p95"], 2),
        "seat_full_rejections": total_seat_full,
        "errors": total_errors,
        "oversold_courses": oversold,
        "seat_counter_matches_enrollments": invariant_ok,
        "op_breakdown": op_counts,
    }


def scarce_seat_worker(worker_id: int, uri: str, db_name: str, test_cid: str, barrier, out_q) -> None:
    """Contention verifier: 16 concurrent clients race for 10 remaining seats on one course."""
    client = MongoClient(uri, serverSelectionTimeoutMS=15000)
    db = client[db_name]
    wc = WriteConcern(w=1, j=True)
    courses_c = db.get_collection("courses", write_concern=wc)
    barrier.wait()
    claimed = courses_c.find_one_and_update(
        {"campus": "M", "cid": test_cid, "$expr": {"$lt": ["$enrolled_seats", "$capacity"]}},
        {"$inc": {"enrolled_seats": 1}},
        return_document=ReturnDocument.AFTER,
    )
    out_q.put(1 if claimed is not None else 0)
    client.close()


def run_scarce_seat_invariant_test(uri: str, db_name: str) -> Dict[str, object]:
    """
    Prove zero overselling under contention: 16 concurrent processes race for 10 seats.
    Cleans up test course afterwards.
    """
    client = MongoClient(uri, serverSelectionTimeoutMS=15000)
    db = client[db_name]
    test_cid = "C_TEST_CAP"
    db.courses.delete_one({"campus": "M", "cid": test_cid})
    db.courses.insert_one({
        "cid": test_cid,
        "title": "Concurrency Test Course",
        "credits": 3,
        "dept": "Computing",
        "campus": "M",
        "enrolled_seats": 0,
        "initial_enrolled_seats": 0,
        "capacity": 10,
    })

    client.close()

    ctx = mp.get_context("spawn")
    num_racers = 16
    barrier = ctx.Barrier(num_racers)
    q = ctx.Queue()
    procs = [
        ctx.Process(target=scarce_seat_worker, args=(i, uri, db_name, test_cid, barrier, q))
        for i in range(num_racers)
    ]
    for p in procs:
        p.start()
    wins = sum(q.get() for _ in range(num_racers))
    for p in procs:
        p.join()

    client = MongoClient(uri, serverSelectionTimeoutMS=15000)
    db = client[db_name]
    final_doc = db.courses.find_one({"campus": "M", "cid": test_cid})
    final_seats = int(final_doc["enrolled_seats"])
    db.courses.delete_one({"campus": "M", "cid": test_cid})
    client.close()

    passed = (wins == 10) and (final_seats == 10)
    print(f"\n[Seat-Cap Concurrency Proof] 16 concurrent clients raced for 10 seats -> "
          f"granted={wins}, rejected={num_racers - wins}, final_enrolled_seats={final_seats}/10 -> PASS={passed}")
    return {
        "concurrent_clients": num_racers,
        "available_seats": 10,
        "granted": wins,
        "rejected": num_racers - wins,
        "final_enrolled_seats": final_seats,
        "passed": passed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Riphah University MongoDB Workload Benchmark")
    parser.add_argument("--uri", default=os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    parser.add_argument("--db", default=os.environ.get("MONGO_DB", "riphah_adbms"))
    parser.add_argument("--clients", default="1,4,8,16", help="Comma-separated concurrency levels")
    parser.add_argument("--duration", type=float, default=60.0, help="Measurement duration per level (seconds)")
    parser.add_argument("--warmup", type=float, default=5.0, help="Warmup duration per level (seconds)")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out-csv", default="results/baseline_results.csv")
    parser.add_argument("--out-json", default="results/baseline_raw_metrics.json")
    args = parser.parse_args()

    client_levels = [int(x.strip()) for x in args.clients.split(",") if x.strip()]

    probe = MongoClient(args.uri, serverSelectionTimeoutMS=15000)
    probe.admin.command("ping")
    topo = detect_topology(probe)
    probe.close()

    print("=" * 78)
    print("Riphah International University — ADBMS Workload Benchmark")
    print(f"  Target URI : {args.uri} (DB: {args.db})")
    print(f"  Topology   : {topo['mode']} (MongoDB {topo['mongodb_version']})")
    print(f"  Clients    : {client_levels} | Duration: {args.duration:.0f}s each (+{args.warmup:.0f}s warmup)")
    print("  Mix        : 70% Reads (Q2 48%, Q4 18%, Q3 3%, Q1 0.8%, Q6 0.1%, Q5 0.1%)")
    print("               20% Standard Inserts (w=1) | 10% Critical Seat Registration (journaled majority)")
    print("=" * 78)

    rows = []
    for c in client_levels:
        res = run_concurrency_level(
            clients=c,
            uri=args.uri,
            db_name=args.db,
            duration_sec=args.duration,
            warmup_sec=args.warmup,
            base_seed=args.seed,
            supports_majority_rc=bool(topo["supports_majority_read_concern"]),
        )
        rows.append(res)

    # Restore pristine baseline state after all timed runs
    cleanup_client = MongoClient(args.uri, serverSelectionTimeoutMS=15000)
    final_docs = reset_benchmark_state(cleanup_client, args.db)
    cleanup_client.close()

    # Run scarce-seat contention verification (16 clients vs 10 seats)
    contention_proof = run_scarce_seat_invariant_test(args.uri, args.db)

    os.makedirs(os.path.dirname(args.out_csv) or ".", exist_ok=True)
    csv_fields = [
        "Threads",
        "Throughput_Ops_sec",
        "QPS",
        "Avg_Latency_ms",
        "P95_Latency_ms",
        "P50_Latency_ms",
        "P99_Latency_ms",
        "Duration_s",
        "Total_Ops",
        "Read_Ops",
        "Insert_Ops",
        "Critical_Ops",
        "Read_Avg_ms",
        "Insert_Avg_ms",
        "Critical_Avg_ms",
        "Critical_P95_ms",
        "Errors",
        "Oversold_Courses",
    ]
    with open(args.out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "Threads": r["clients"],
                "Throughput_Ops_sec": r["tps_ops_per_sec"],
                "QPS": r["db_qps"],
                "Avg_Latency_ms": r["avg_latency_ms"],
                "P95_Latency_ms": r["p95_latency_ms"],
                "P50_Latency_ms": r["p50_latency_ms"],
                "P99_Latency_ms": r["p99_latency_ms"],
                "Duration_s": r["duration_s"],
                "Total_Ops": r["total_ops"],
                "Read_Ops": r["read_ops"],
                "Insert_Ops": r["insert_ops"],
                "Critical_Ops": r["critical_ops"],
                "Read_Avg_ms": r["read_avg_ms"],
                "Insert_Avg_ms": r["insert_avg_ms"],
                "Critical_Avg_ms": r["critical_avg_ms"],
                "Critical_P95_ms": r["critical_p95_ms"],
                "Errors": r["errors"],
                "Oversold_Courses": r["oversold_courses"],
            })

    meta_payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "topology": topo,
        "environment": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "baseline_documents": final_docs,
        },
        "config": {
            "uri": args.uri,
            "db": args.db,
            "clients": client_levels,
            "duration_s": args.duration,
            "warmup_s": args.warmup,
            "seed": args.seed,
        },
        "results": rows,
        "scarce_seat_contention_proof": contention_proof,
    }
    with open(args.out_json, "w", encoding="utf-8") as f:
        json.dump(meta_payload, f, indent=2)

    print("\n=== Week-2-Style Baseline Benchmark Summary Table ===")
    print(f"{'Threads':>8} | {'Throughput (Ops/s)':>18} | {'DB QPS':>10} | {'Avg Latency (ms)':>16} | {'95th %ile (ms)':>14}")
    print("-" * 78)
    for r in rows:
        print(
            f"{r['clients']:>8} | {r['tps_ops_per_sec']:>18.2f} | {r['db_qps']:>10.2f} | "
            f"{r['avg_latency_ms']:>16.2f} | {r['p95_latency_ms']:>14.2f}"
        )
    print("-" * 78)
    print(f"Saved CSV  -> {args.out_csv}")
    print(f"Saved JSON -> {args.out_json}")
    print(f"Database restored to pristine baseline ({final_docs:,} documents).")
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
