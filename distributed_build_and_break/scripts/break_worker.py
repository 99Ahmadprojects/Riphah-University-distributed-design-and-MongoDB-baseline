#!/usr/bin/env python3
"""
Riphah International University — Break Test Worker (runs inside benchclient container)

Subcommands:
  1. failover-loop   : Continuous stream of w:'majority', j:true critical writes to shardL_rs
                       every 200ms while host executes `docker compose kill <primary>`.
                       Logs exact ISO timestamps to results/failover_log.txt and measures
                       real RTO (max pause) and RPO (acknowledged OK vs surviving DB docs).
  2. majority-probe  : Sends a critical w:'majority', j:true write via mongos to a target campus
                       shard (used during live network partition & below-quorum tests).
  3. concurrency     : Executes 3 live correctness tests against mongos:
                       (A) 32-client scarce-seat race for 10 seats (0 oversells)
                       (B) 16-client duplicate-enrollment storm on same (sid, cid, sem) (1 insert, 0 seat leak)
                       (C) Cross-shard 2PC distributed transaction student campus transfer (L -> M)
                           + intentional mid-transaction abort rollback proof!
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
import time
from datetime import datetime, timezone

from pymongo import MongoClient, ReadPreference, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

DB_NAME = os.environ.get("MONGO_DB", "riphah_adbms")
MONGOS_URI = os.environ.get("MONGO_URI", "mongodb://mongos:27017")


def cmd_failover_loop(args) -> int:
    """
    Continuous write loop targeting Lahore shard (shardL_rs: student_campus='L', sid='S15001')
    using critical write concern {w: 'majority', j: true, wtimeout: 5000}.
    """
    client = MongoClient(
        MONGOS_URI,
        serverSelectionTimeoutMS=15000,
        socketTimeoutMS=12000,
        retryWrites=True,
    )
    db = client[DB_NAME]
    tag = args.run_tag
    crit_wc = WriteConcern(w="majority", j=True, wtimeout=5000)
    crit_rc = ReadConcern("majority")
    enr_crit = db.get_collection("enrollments", write_concern=crit_wc, read_concern=crit_rc)

    # Clean any previous failover test docs
    db.enrollments.delete_many({"student_campus": "L", "sid": "S15001", "op_type": tag})

    log_lines = []
    ok_count = 0
    failed_count = 0
    ok_seqs = []
    failed_seqs = []
    max_gap_ms = 0.0
    max_gap_before_iso = ""
    max_gap_after_iso = ""

    last_ok_perf = time.perf_counter()
    last_ok_iso = datetime.now(timezone.utc).isoformat()
    t_start = last_ok_perf

    for seq in range(1, args.count + 1):
        t_attempt = time.perf_counter()
        iso_now = datetime.now(timezone.utc).isoformat()
        doc = {
            "sid": "S15001",
            "student_campus": "L",
            "cid": "C0451",
            "course_campus": "L",
            "semester": f"{tag}-{seq:04d}",
            "grade": "IP",
            "is_cross_campus": False,
            "is_benchmark": True,
            "op_type": tag,
            "seq": seq,
            "updated_at": datetime.now(timezone.utc),
        }
        try:
            enr_crit.insert_one(doc)
            t_done = time.perf_counter()
            done_iso = datetime.now(timezone.utc).isoformat()
            gap_ms = (t_done - last_ok_perf) * 1000.0
            if ok_count > 0 and gap_ms > max_gap_ms:
                max_gap_ms = gap_ms
                max_gap_before_iso = last_ok_iso
                max_gap_after_iso = done_iso
            last_ok_perf = t_done
            last_ok_iso = done_iso
            ok_count += 1
            ok_seqs.append(seq)
            line = f"{done_iso} seq={seq:03d} OK ({(t_done - t_attempt)*1000:.1f}ms)"
        except Exception as exc:
            t_done = time.perf_counter()
            done_iso = datetime.now(timezone.utc).isoformat()
            failed_count += 1
            failed_seqs.append(seq)
            short_err = type(exc).__name__ + ": " + str(exc).splitlines()[0][:110]
            line = f"{done_iso} seq={seq:03d} FAILED ({(t_done - t_attempt)*1000:.1f}ms) | {short_err}"

        log_lines.append(line)
        print(line, flush=True)
        time.sleep(args.interval_ms / 1000.0)

    # Wait briefly for any late replication then verify surviving count via majority read
    time.sleep(2.0)
    surviving_docs = enr_crit.count_documents({"student_campus": "L", "sid": "S15001", "op_type": tag})
    # Check that EVERY single acknowledged sequence number exists in the database!
    surviving_seqs = set(
        d["seq"] for d in enr_crit.find({"student_campus": "L", "sid": "S15001", "op_type": tag}, {"_id": 0, "seq": 1})
    )
    missing_acknowledged = sorted(set(ok_seqs) - surviving_seqs)
    rpo_lost = len(missing_acknowledged)

    summary = {
        "run_tag": tag,
        "total_attempts": args.count,
        "acknowledged_ok": ok_count,
        "failed_writes": failed_count,
        "surviving_docs_in_db": surviving_docs,
        "missing_acknowledged_writes_rpo": rpo_lost,
        "rpo_zero_pass": (rpo_lost == 0 and surviving_docs >= ok_count),
        "measured_rto_max_pause_ms": round(max_gap_ms, 2),
        "measured_rto_max_pause_sec": round(max_gap_ms / 1000.0, 2),
        "rto_target_15s_pass": (max_gap_ms / 1000.0) <= 15.0,
        "pause_window_start_utc": max_gap_before_iso,
        "pause_window_end_utc": max_gap_after_iso,
        "total_elapsed_sec": round(time.perf_counter() - t_start, 2),
    }

    os.makedirs(os.path.dirname(args.log) or ".", exist_ok=True)
    with open(args.log, "w", encoding="utf-8") as lf:
        lf.write("\n".join(log_lines) + "\n")
        lf.write("\n=== SUMMARY ===\n")
        lf.write(f"Acknowledged writes (OK)       : {ok_count}\n")
        lf.write(f"Failed writes                  : {failed_count}\n")
        lf.write(f"Surviving docs in DB           : {surviving_docs}\n")
        lf.write(f"Missing acknowledged (RPO)     : {rpo_lost}\n")
        lf.write(f"Longest pause between OKs (RTO): {max_gap_ms:.2f} ms ({max_gap_ms/1000.0:.2f} s)\n")

    with open(args.out, "w", encoding="utf-8") as jf:
        json.dump(summary, jf, indent=2)

    print("\n=== Failover Loop Summary ===")
    print(json.dumps(summary, indent=2))
    client.close()
    return 0


def cmd_majority_probe(args) -> int:
    """Attempt a single critical w:'majority', j:true write to a target campus shard via mongos."""
    campus = args.campus
    sid = {"M": "S00001", "L": "S15001", "F": "S24001"}[campus]
    cid = {"M": "C0001", "L": "C0451", "F": "C0721"}[campus]

    client = MongoClient(
        MONGOS_URI,
        serverSelectionTimeoutMS=args.timeout_ms,
        socketTimeoutMS=args.timeout_ms,
        retryWrites=False,
    )
    db = client[DB_NAME]
    enr_crit = db.get_collection(
        "enrollments",
        write_concern=WriteConcern(w="majority", j=True, wtimeout=args.wtimeout_ms),
        read_concern=ReadConcern("majority"),
    )
    t0 = time.perf_counter()
    try:
        enr_crit.insert_one({
            "sid": sid,
            "student_campus": campus,
            "cid": cid,
            "course_campus": campus,
            "semester": args.tag,
            "grade": "IP",
            "is_cross_campus": False,
            "is_benchmark": True,
            "op_type": "partition_probe",
            "updated_at": datetime.now(timezone.utc),
        })
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        res = {"campus": campus, "tag": args.tag, "accepted": True, "elapsed_ms": elapsed_ms, "error": None}
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        res = {
            "campus": campus,
            "tag": args.tag,
            "accepted": False,
            "elapsed_ms": elapsed_ms,
            "error": f"{type(exc).__name__}: {str(exc).splitlines()[0][:160]}",
        }
    finally:
        client.close()

    print(json.dumps(res))
    return 0


def cmd_cleanup_test_docs(args) -> int:
    client = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = client[DB_NAME]
    res = db.enrollments.delete_many({"is_benchmark": True})
    db.courses.delete_many({"cid": {"$regex": "^C_BREAK_"}})
    db.students.delete_many({"sid": {"$regex": "^S_XFER_"}})
    db.enrollments.delete_many({"sid": {"$regex": "^S_XFER_"}})
    db.courses.update_many({}, [{"$set": {"enrolled_seats": "$initial_enrolled_seats"}}])
    total = (
        db.students.count_documents({})
        + db.courses.count_documents({})
        + db.enrollments.count_documents({})
        + db.faculty_public.count_documents({})
        + db.faculty_payroll.count_documents({})
    )
    print(json.dumps({"deleted_bench_enrollments": res.deleted_count, "pristine_total_docs": total}))
    client.close()
    return 0


# -----------------------------------------------------------------------------
# Concurrency & 2PC Distributed Transaction Tests (Break Test 3)
# -----------------------------------------------------------------------------
def _seat_race_worker(worker_id: int, cid: str, campus: str, barrier, out_q) -> None:
    client = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = client[DB_NAME]
    wc = WriteConcern(w="majority", j=True, wtimeout=5000)
    rc = ReadConcern("majority")
    courses_c = db.get_collection("courses", write_concern=wc, read_concern=rc)
    enroll_c = db.get_collection("enrollments", write_concern=wc, read_concern=rc)
    sid = f"S{1 + worker_id:05d}"

    barrier.wait()
    claimed = courses_c.find_one_and_update(
        {"campus": campus, "cid": cid, "$expr": {"$lt": ["$enrolled_seats", "$capacity"]}},
        {"$inc": {"enrolled_seats": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if claimed is None:
        out_q.put(("rejected_full", sid))
        client.close()
        return

    enroll_c.insert_one({
        "sid": sid,
        "student_campus": campus,
        "cid": cid,
        "course_campus": campus,
        "semester": "BreakRace-2026",
        "grade": "IP",
        "is_cross_campus": False,
        "is_benchmark": True,
        "op_type": "break_seat_race",
        "updated_at": datetime.now(timezone.utc),
    })
    out_q.put(("granted", sid))
    client.close()


def _dup_storm_worker(worker_id: int, cid: str, campus: str, sid: str, barrier, out_q) -> None:
    client = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = client[DB_NAME]
    wc = WriteConcern(w="majority", j=True, wtimeout=5000)
    rc = ReadConcern("majority")
    courses_c = db.get_collection("courses", write_concern=wc, read_concern=rc)
    enroll_c = db.get_collection("enrollments", write_concern=wc, read_concern=rc)

    barrier.wait()
    claimed = courses_c.find_one_and_update(
        {"campus": campus, "cid": cid, "$expr": {"$lt": ["$enrolled_seats", "$capacity"]}},
        {"$inc": {"enrolled_seats": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if claimed is None:
        out_q.put("rejected_full")
        client.close()
        return

    try:
        enroll_c.insert_one({
            "sid": sid,
            "student_campus": campus,
            "cid": cid,
            "course_campus": campus,
            "semester": "BreakDupStorm-2026",
            "grade": "IP",
            "is_cross_campus": False,
            "is_benchmark": True,
            "op_type": "break_dup_storm",
            "updated_at": datetime.now(timezone.utc),
        })
        out_q.put("inserted")
    except DuplicateKeyError:
        # Compensating atomic seat release -> prevents seat counter leak!
        courses_c.update_one({"campus": campus, "cid": cid}, {"$inc": {"enrolled_seats": -1}})
        out_q.put("duplicate_rolled_back")
    client.close()


def cmd_concurrency(args) -> int:
    client = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = client[DB_NAME]
    ctx = mp.get_context("spawn")

    # --- Test 3A: 32 concurrent clients racing for 10 scarce seats through mongos ---
    race_cid = "C_BREAK_RACE10"
    db.courses.delete_one({"campus": "M", "cid": race_cid})
    db.enrollments.delete_many({"cid": race_cid})
    db.courses.insert_one({
        "cid": race_cid, "title": "Scarce Lab Course", "credits": 3, "dept": "Computing",
        "campus": "M", "enrolled_seats": 0, "initial_enrolled_seats": 0, "capacity": 10,
    })
    client.close()

    n_racers = 32
    b1 = ctx.Barrier(n_racers)
    q1 = ctx.Queue()
    p1 = [ctx.Process(target=_seat_race_worker, args=(i, race_cid, "M", b1, q1)) for i in range(n_racers)]
    for p in p1:
        p.start()
    outcomes_1 = [q1.get() for _ in range(n_racers)]
    for p in p1:
        p.join()

    client = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = client[DB_NAME]
    granted_1 = sum(1 for o, _ in outcomes_1 if o == "granted")
    rejected_1 = sum(1 for o, _ in outcomes_1 if o == "rejected_full")
    final_seats_1 = int(db.courses.find_one({"campus": "M", "cid": race_cid})["enrolled_seats"])
    final_enr_1 = db.enrollments.count_documents({"cid": race_cid})
    pass_3a = (granted_1 == 10 and rejected_1 == 22 and final_seats_1 == 10 and final_enr_1 == 10)
    db.courses.delete_one({"campus": "M", "cid": race_cid})
    db.enrollments.delete_many({"cid": race_cid})

    # --- Test 3B: 16 concurrent clients submitting the EXACT SAME duplicate enrollment ---
    dup_cid = "C_BREAK_DUP16"
    db.courses.delete_one({"campus": "M", "cid": dup_cid})
    db.enrollments.delete_many({"cid": dup_cid})
    db.courses.insert_one({
        "cid": dup_cid, "title": "Duplicate Storm Test Course", "credits": 3, "dept": "Computing",
        "campus": "M", "enrolled_seats": 0, "initial_enrolled_seats": 0, "capacity": 100,
    })
    client.close()

    n_dup = 16
    b2 = ctx.Barrier(n_dup)
    q2 = ctx.Queue()
    p2 = [ctx.Process(target=_dup_storm_worker, args=(i, dup_cid, "M", "S00001", b2, q2)) for i in range(n_dup)]
    for p in p2:
        p.start()
    outcomes_2 = [q2.get() for _ in range(n_dup)]
    for p in p2:
        p.join()

    client = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = client[DB_NAME]
    ins_2 = outcomes_2.count("inserted")
    dup_rb_2 = outcomes_2.count("duplicate_rolled_back")
    final_seats_2 = int(db.courses.find_one({"campus": "M", "cid": dup_cid})["enrolled_seats"])
    final_enr_2 = db.enrollments.count_documents({"cid": dup_cid})
    pass_3b = (ins_2 == 1 and dup_rb_2 == 15 and final_seats_2 == 1 and final_enr_2 == 1)
    db.courses.delete_one({"campus": "M", "cid": dup_cid})
    db.enrollments.delete_many({"cid": dup_cid})

    # --- Test 3C: Cross-Shard 2PC Distributed Transaction (Student Campus Transfer L -> M, Riphah Part F.1) ---
    xfer_sid = "S_XFER_99999"
    db.students.delete_many({"sid": xfer_sid})
    db.enrollments.delete_many({"sid": xfer_sid})

    # Seed test student + 8 enrollments on Lahore shard (shardL_rs)
    db.students.insert_one({
        "sid": xfer_sid, "name": "Transfer Test Student", "program": "BSCS",
        "campus": "L", "cgpa": 3.45, "status": "Active",
    })
    db.enrollments.insert_many([
        {
            "sid": xfer_sid, "student_campus": "L", "cid": f"C{451 + i:04d}",
            "course_campus": "L", "semester": "Fall-2026", "grade": "IP",
            "is_cross_campus": False, "is_benchmark": True, "op_type": "xfer_seed",
            "updated_at": datetime.now(timezone.utc),
        }
        for i in range(8)
    ])

    # Step 1: Intentional Abort mid-transaction across shardL_rs & shardM_rs -> proves atomic rollback!
    abort_caught = False
    with client.start_session() as session:
        try:
            with session.start_transaction(
                read_concern=ReadConcern("snapshot"),
                write_concern=WriteConcern(w="majority", j=True),
            ):
                db.students.delete_one({"campus": "L", "sid": xfer_sid}, session=session)
                db.students.insert_one({
                    "sid": xfer_sid, "name": "Transfer Test Student", "program": "BSCS",
                    "campus": "M", "cgpa": 3.45, "status": "Active",
                }, session=session)
                raise RuntimeError("Simulated mid-transfer failure before commit")
        except RuntimeError:
            abort_caught = True

    after_abort_L = db.students.count_documents({"campus": "L", "sid": xfer_sid})
    after_abort_M = db.students.count_documents({"campus": "M", "sid": xfer_sid})
    abort_clean = (abort_caught and after_abort_L == 1 and after_abort_M == 0)

    # Step 2: Successful 2PC Atomic Migration from Lahore (shardL_rs) -> Main (shardM_rs)
    t_tx0 = time.perf_counter()
    with client.start_session() as session:
        with session.start_transaction(
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern(w="majority", j=True),
        ):
            st_doc = db.students.find_one({"campus": "L", "sid": xfer_sid}, session=session)
            enr_docs = list(db.enrollments.find({"student_campus": "L", "sid": xfer_sid}, session=session))
            db.students.delete_one({"campus": "L", "sid": xfer_sid}, session=session)
            st_doc.pop("_id", None)
            st_doc["campus"] = "M"
            db.students.insert_one(st_doc, session=session)

            db.enrollments.delete_many({"student_campus": "L", "sid": xfer_sid}, session=session)
            for ed in enr_docs:
                ed.pop("_id", None)
                ed["student_campus"] = "M"
                ed["is_cross_campus"] = (ed["course_campus"] != "M")
            db.enrollments.insert_many(enr_docs, session=session)
    tx_ms = round((time.perf_counter() - t_tx0) * 1000.0, 2)

    # Verify directly on shardL_rs and shardM_rs primaries!
    after_L_st = db.students.count_documents({"campus": "L", "sid": xfer_sid})
    after_M_st = db.students.count_documents({"campus": "M", "sid": xfer_sid})
    after_L_en = db.enrollments.count_documents({"student_campus": "L", "sid": xfer_sid})
    after_M_en = db.enrollments.count_documents({"student_campus": "M", "sid": xfer_sid})
    pass_3c = (abort_clean and after_L_st == 0 and after_M_st == 1 and after_L_en == 0 and after_M_en == 8)

    # Cleanup synthetic transfer student
    db.students.delete_many({"sid": xfer_sid})
    db.enrollments.delete_many({"sid": xfer_sid})
    client.close()

    payload = {
        "test_3a_scarce_seat_race": {
            "concurrent_clients": n_racers,
            "seat_capacity": 10,
            "granted": granted_1,
            "rejected_full": rejected_1,
            "final_enrolled_seats": final_seats_1,
            "final_enrollments_in_db": final_enr_1,
            "oversold": max(0, final_seats_1 - 10),
            "passed": pass_3a,
        },
        "test_3b_duplicate_enrollment_storm": {
            "concurrent_clients": n_dup,
            "inserted": ins_2,
            "duplicate_rejected_and_seat_released": dup_rb_2,
            "final_enrolled_seats": final_seats_2,
            "final_enrollments_in_db": final_enr_2,
            "seat_leaks": abs(final_seats_2 - final_enr_2),
            "passed": pass_3b,
        },
        "test_3c_cross_shard_2pc_campus_transfer": {
            "abort_rollback_verified": abort_clean,
            "commit_latency_ms": tx_ms,
            "post_commit_lahore_student": after_L_st,
            "post_commit_main_student": after_M_st,
            "post_commit_lahore_enrollments": after_L_en,
            "post_commit_main_enrollments": after_M_en,
            "passed": pass_3c,
        },
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(json.dumps(payload, indent=2))
    assert pass_3a and pass_3b and pass_3c, "Concurrency / 2PC verification FAILED!"
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fl = sub.add_parser("failover-loop")
    p_fl.add_argument("--count", type=int, default=180)
    p_fl.add_argument("--interval-ms", type=int, default=200)
    p_fl.add_argument("--run-tag", default="FAILOVER_L")
    p_fl.add_argument("--log", default="results/failover_log.txt")
    p_fl.add_argument("--out", default="results/failover_loop.json")

    p_mp = sub.add_parser("majority-probe")
    p_mp.add_argument("--campus", choices=["M", "L", "F"], required=True)
    p_mp.add_argument("--tag", required=True)
    p_mp.add_argument("--timeout-ms", type=int, default=8000)
    p_mp.add_argument("--wtimeout-ms", type=int, default=3500)

    sub.add_parser("cleanup")

    p_cc = sub.add_parser("concurrency")
    p_cc.add_argument("--out", default="results/concurrency_results.json")

    args = parser.parse_args()
    if args.cmd == "failover-loop":
        return cmd_failover_loop(args)
    if args.cmd == "majority-probe":
        return cmd_majority_probe(args)
    if args.cmd == "cleanup":
        return cmd_cleanup_test_docs(args)
    if args.cmd == "concurrency":
        return cmd_concurrency(args)
    return 1


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
