#!/usr/bin/env python3
"""
Riphah International University — Distributed Cluster Verification Script (Deliverable 2 Proof)

Verifies and records to results/cluster_verification.json:
  1. Exact per-shard document distribution for students (15k/9k/6k), courses (450/270/180),
     and enrollments (120k/72k/48k) across shardM_rs, shardL_rs, shardF_rs.
  2. Intra-shard 3-member replication proof: connects directly to ALL 9 shard nodes
     (sm1..sm3, sl1..sl3, sf1..sf3) and verifies 1 PRIMARY + 2 SECONDARY + matching doc counts.
  3. Vertical physical security isolation proof: confirms faculty_payroll has 1,200 docs
     ONLY on Main (shardM_rs: sm1/sm2/sm3) and 0 docs on Lahore (shardL_rs) and Faisalabad (shardF_rs).
  4. Query routing explain() proof:
     - Q2 Student Transcript (enrollments by student_campus, sid) -> SINGLE_SHARD (targeted!)
     - Q1 Low-CGPA Advising (students by campus, cgpa < 2.0)      -> SINGLE_SHARD (fragment pruning!)
     - Critical Seat Update (courses by campus, cid)              -> SINGLE_SHARD (targeted!)
     - Q3 Course Class Roster (enrollments by cid, semester)      -> SHARD_MERGE (3-shard scatter-gather trade-off!)
     - Q6 Active Student Count by Program (students aggregate)    -> 3-shard partial aggregation merged at mongos!
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from typing import Dict, List

from pymongo import MongoClient, ReadPreference

DB_NAME = os.environ.get("MONGO_DB", "riphah_adbms")
MONGOS_URI = os.environ.get("MONGO_URI", "mongodb://mongos:27017")

SHARDS = [
    ("shardM_rs", "M", ["sm1:27017", "sm2:27017", "sm3:27017"]),
    ("shardL_rs", "L", ["sl1:27017", "sl2:27017", "sl3:27017"]),
    ("shardF_rs", "F", ["sf1:27017", "sf2:27017", "sf3:27017"]),
]

COLLECTIONS = ["students", "courses", "enrollments", "faculty_public", "faculty_payroll"]


def inspect_direct_member(host: str) -> Dict[str, object]:
    client = MongoClient(
        f"mongodb://{host}",
        directConnection=True,
        read_preference=ReadPreference.SECONDARY_PREFERRED,
        serverSelectionTimeoutMS=8000,
    )
    try:
        hello = client.admin.command("hello")
        role = "PRIMARY" if hello.get("isWritablePrimary") else ("SECONDARY" if hello.get("secondary") else "OTHER")
        db = client[DB_NAME]
        counts = {c: db[c].count_documents({}) for c in COLLECTIONS}
        return {"host": host, "role": role, "counts": counts}
    finally:
        client.close()


def extract_explain_shards(explain_doc: dict) -> Dict[str, object]:
    """Extract routing type (SINGLE_SHARD vs SHARD_MERGE), targeted shards, docs/keys examined."""
    qp = explain_doc.get("queryPlanner", {})
    wp = qp.get("winningPlan", {})
    stage = wp.get("stage", "")

    shards_hit: List[str] = []
    if "shards" in wp:
        shards_hit = sorted(s.get("shardName", "") for s in wp["shards"])
    elif "winningPlan" in explain_doc:
        pass

    # For aggregate explain, shards dict is at top level
    if not shards_hit and "shards" in explain_doc and isinstance(explain_doc["shards"], dict):
        shards_hit = sorted(explain_doc["shards"].keys())
        stage = "DISTRIBUTED_AGG_MERGE"

    es = explain_doc.get("executionStats", {})
    if not shards_hit and "executionStages" in es:
        est = es["executionStages"]
        stage = est.get("stage", stage)
        if "shards" in est:
            shards_hit = sorted(s.get("shardName", "") for s in est["shards"])

    n_returned = es.get("nReturned")
    docs_examined = es.get("totalDocsExamined")
    keys_examined = es.get("totalKeysExamined")
    exec_ms = es.get("executionTimeMillis")

    if len(shards_hit) == 1:
        routing = "TARGETED_SINGLE_SHARD"
    elif len(shards_hit) > 1:
        routing = "SCATTER_GATHER_ALL_SHARDS"
    else:
        routing = stage or "UNKNOWN"

    return {
        "stage": stage,
        "routing": routing,
        "shards_targeted": shards_hit,
        "shard_count": len(shards_hit),
        "nReturned": n_returned,
        "totalKeysExamined": keys_examined,
        "totalDocsExamined": docs_examined,
        "executionTimeMillis": exec_ms,
    }


def main() -> int:
    print("=" * 78)
    print("Riphah International University — Sharded + Replicated Cluster Verification")
    print("=" * 78)

    mongos = MongoClient(MONGOS_URI, serverSelectionTimeoutMS=15000)
    db = mongos[DB_NAME]

    # 1. Global counts via mongos
    global_counts = {c: db[c].count_documents({}) for c in COLLECTIONS}
    global_total = sum(global_counts.values())
    print("\n[1] Global Counts via mongos:")
    for c, n in global_counts.items():
        print(f"    {c:<18}: {n:>9,}")
    print(f"    {'TOTAL':<18}: {global_total:>9,}")

    # 2. Direct per-shard & per-member replication check across ALL 9 shard nodes
    print("\n[2] Per-Shard Distribution & 3-Member Intra-Shard Replication Check:")
    shard_reports = {}
    all_replica_counts_match = True
    payroll_isolated = True

    for rs_name, zone, hosts in SHARDS:
        members = [inspect_direct_member(h) for h in hosts]
        roles = [m["role"] for m in members]
        primary_member = next((m for m in members if m["role"] == "PRIMARY"), members[0])
        ref_counts = primary_member["counts"]
        members_identical = all(m["counts"] == ref_counts for m in members)
        if not members_identical or roles.count("PRIMARY") != 1 or roles.count("SECONDARY") != 2:
            all_replica_counts_match = False

        if zone != "M" and ref_counts["faculty_payroll"] != 0:
            payroll_isolated = False
        if zone == "M" and ref_counts["faculty_payroll"] != 1200:
            payroll_isolated = False

        shard_reports[rs_name] = {
            "zone": zone,
            "members": members,
            "primary_counts": ref_counts,
            "all_3_members_identical": members_identical,
            "roles_valid_1P_2S": (roles.count("PRIMARY") == 1 and roles.count("SECONDARY") == 2),
        }

        role_str = ", ".join(f"{m['host'].split(':')[0]}={m['role']}" for m in members)
        print(f"  {rs_name} (Zone '{zone}') [{role_str}] | 3/3 Identical={members_identical}")
        print(
            f"      students={ref_counts['students']:,} | courses={ref_counts['courses']:,} | "
            f"enrollments={ref_counts['enrollments']:,} | faculty_public={ref_counts['faculty_public']:,} | "
            f"faculty_payroll={ref_counts['faculty_payroll']:,}"
        )

    # Verify exact 50/30/20 placement
    dist_ok = (
        shard_reports["shardM_rs"]["primary_counts"]["students"] == 15_000
        and shard_reports["shardL_rs"]["primary_counts"]["students"] == 9_000
        and shard_reports["shardF_rs"]["primary_counts"]["students"] == 6_000
        and shard_reports["shardM_rs"]["primary_counts"]["enrollments"] == 120_000
        and shard_reports["shardL_rs"]["primary_counts"]["enrollments"] == 72_000
        and shard_reports["shardF_rs"]["primary_counts"]["enrollments"] == 48_000
        and shard_reports["shardM_rs"]["primary_counts"]["courses"] == 450
        and shard_reports["shardL_rs"]["primary_counts"]["courses"] == 270
        and shard_reports["shardF_rs"]["primary_counts"]["courses"] == 180
    )

    print(f"\n[3] Vertical Physical Isolation (faculty_payroll Main-Only): PASS={payroll_isolated}")
    print(f"    Main (shardM_rs): {shard_reports['shardM_rs']['primary_counts']['faculty_payroll']:,} docs | "
          f"Lahore (shardL_rs): {shard_reports['shardL_rs']['primary_counts']['faculty_payroll']:,} docs | "
          f"Faisalabad (shardF_rs): {shard_reports['shardF_rs']['primary_counts']['faculty_payroll']:,} docs")

    # 4. Query routing explain() verification
    print("\n[4] Query Routing Verification via explain('executionStats'):")
    explains = {}

    # Q2: Student Transcript at Lahore (targeted to shardL_rs ONLY!)
    ex_q2 = db.command(
        "explain",
        {"find": "enrollments", "filter": {"student_campus": "L", "sid": "S15001", "is_benchmark": False}},
        verbosity="executionStats",
    )
    explains["Q2_transcript_lahore"] = extract_explain_shards(ex_q2)

    # Q1: Low-CGPA Advising at Lahore (fragment pruning -> shardL_rs ONLY!)
    ex_q1 = db.command(
        "explain",
        {"find": "students", "filter": {"campus": "L", "cgpa": {"$lt": 2.0}}},
        verbosity="executionStats",
    )
    explains["Q1_low_cgpa_lahore"] = extract_explain_shards(ex_q1)

    # Critical Course Seat Lookup at Faisalabad (targeted -> shardF_rs ONLY!)
    ex_crit = db.command(
        "explain",
        {"find": "courses", "filter": {"campus": "F", "cid": "C0721"}},
        verbosity="executionStats",
    )
    explains["Critical_course_faisalabad"] = extract_explain_shards(ex_crit)

    # Q3: Class Roster for Faisalabad course (deliberate cross-shard scatter-gather!)
    ex_q3 = db.command(
        "explain",
        {"find": "enrollments", "filter": {"cid": "C0721", "semester": "Fall-2026"}},
        verbosity="executionStats",
    )
    explains["Q3_roster_cross_shard"] = extract_explain_shards(ex_q3)

    # Q6: University-wide Active Student Count by Program (partial agg across 3 shards)
    ex_q6 = db.command(
        "explain",
        {
            "aggregate": "students",
            "pipeline": [
                {"$match": {"status": "Active"}},
                {"$group": {"_id": "$program", "total_active": {"$sum": 1}}},
            ],
            "cursor": {},
        },
        verbosity="executionStats",
    )
    explains["Q6_active_count_partial_agg"] = extract_explain_shards(ex_q6)

    for label, info in explains.items():
        print(
            f"    {label:<28}: {info['routing']:<26} | shards={info['shards_targeted']} "
            f"| docsExamined={info['totalDocsExamined']} | nReturned={info['nReturned']}"
        )

    routing_ok = (
        explains["Q2_transcript_lahore"]["shards_targeted"] == ["shardL_rs"]
        and explains["Q1_low_cgpa_lahore"]["shards_targeted"] == ["shardL_rs"]
        and explains["Critical_course_faisalabad"]["shards_targeted"] == ["shardF_rs"]
        and len(explains["Q3_roster_cross_shard"]["shards_targeted"]) == 3
    )

    out_payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "global_counts": global_counts,
        "global_total": global_total,
        "shards": shard_reports,
        "explain_routing": explains,
        "checks": {
            "exact_50_30_20_campus_distribution": dist_ok,
            "all_9_nodes_healthy_and_replicated": all_replica_counts_match,
            "faculty_payroll_physically_isolated_main_only": payroll_isolated,
            "targeted_vs_scatter_gather_routing_verified": routing_ok,
        },
    }

    os.makedirs("results", exist_ok=True)
    out_path = os.path.join("results", "cluster_verification.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_payload, f, indent=2)

    print("\n=== Verification Checks Summary ===")
    for k, v in out_payload["checks"].items():
        print(f"  {k:<48}: {'PASS' if v else 'FAIL'}")
    print(f"Saved verification report -> {out_path}")

    mongos.close()
    assert all(out_payload["checks"].values()), "One or more cluster verification checks FAILED!"
    return 0


if __name__ == "__main__":
    sys.exit(main())
