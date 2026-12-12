#!/usr/bin/env python3
"""
Riphah International University — Host Orchestrator for All "Break It & Prove It" Tests
(Pure Python stdlib — ZERO host pip packages required! Runs Docker chaos + benchclient probes.)

Executes 4 live chaos & correctness tests against the 11-container MongoDB sharded cluster:
  - Break Test 1 : Live Primary Hard-Kill (`docker compose kill`) under continuous critical writes
                   -> measures real RTO (write pause) and RPO (acknowledged OK vs DB count),
                   -> verifies automatic new PRIMARY election & old primary rejoin as SECONDARY.
  - Break Test 2A: Real Split-Brain Network Partition (`docker network disconnect` on shardF_rs primary)
                   -> proves isolated 1-node minority REJECTS w:'majority' writes and steps down to SECONDARY,
                   -> proves 2-node majority elects new PRIMARY and CONTINUES accepting critical writes,
                   -> heals partition (`docker network connect`) and verifies automatic oplog convergence!
  - Break Test 2B: Below-Quorum Minority Outage (2 of 3 members stopped in shardF_rs)
                   -> proves Faisalabad shard refuses writes (1 < quorum 2) while Main & Lahore remain 100% writable!
  - Break Test 3 : Concurrency & 2PC Distributed Transaction Suite
                   -> 32 clients racing for 10 seats (0 oversells),
                   -> 16 clients duplicate-enrollment storm (1 insert, 0 seat leaks),
                   -> Cross-shard 2PC student campus transfer (Lahore -> Main) + mid-tx abort rollback proof!

Outputs:
  - results/failover_log.txt
  - results/break_test_results.json
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List


def run_cmd(cmd: List[str], check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=check, timeout=timeout)


def get_rs_members(service: str) -> List[Dict[str, str]]:
    js = "JSON.stringify(rs.status().members.map(m => ({name: m.name, state: m.stateStr, health: m.health})))"
    res = run_cmd(["docker", "compose", "exec", "-T", service, "mongosh", "--quiet", "--eval", js])
    return json.loads(res.stdout.strip().splitlines()[-1])


def find_primary_service(services: List[str]) -> str:
    for svc in services:
        try:
            members = get_rs_members(svc)
            for m in members:
                if m["state"] == "PRIMARY":
                    return m["name"].split(":")[0]
        except Exception:
            continue
    raise RuntimeError(f"Could not identify PRIMARY among {services}")


def wait_for_rs_healthy(services: List[str], timeout_s: int = 90) -> List[Dict[str, str]]:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for svc in services:
            try:
                members = get_rs_members(svc)
                states = [m["state"] for m in members]
                if states.count("PRIMARY") == 1 and states.count("SECONDARY") == len(services) - 1:
                    return members
            except Exception:
                pass
        time.sleep(2.0)
    raise TimeoutError(f"Replica set {services} did not stabilize to 1 PRIMARY + 2 SECONDARY in time")


def wait_for_primary_on_survivors(survivors: List[str], timeout_s: int = 45) -> str:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for svc in survivors:
            try:
                members = get_rs_members(svc)
                for m in members:
                    if m["state"] == "PRIMARY" and m["name"].split(":")[0] in survivors:
                        return m["name"].split(":")[0]
            except Exception:
                pass
        time.sleep(1.5)
    raise TimeoutError(f"No surviving PRIMARY elected among {survivors}")


def get_container_id_and_network(service: str):
    cid = run_cmd(["docker", "compose", "ps", "-q", service]).stdout.strip()
    net = run_cmd([
        "docker", "inspect", cid,
        "--format", "{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}",
    ]).stdout.strip()
    return cid, net


def probe_via_mongos(campus: str, tag: str, timeout_ms: int = 7000, wtimeout_ms: int = 3000) -> dict:
    res = run_cmd([
        "docker", "compose", "exec", "-T", "benchclient",
        "python", "scripts/break_worker.py", "majority-probe",
        "--campus", campus, "--tag", tag,
        "--timeout-ms", str(timeout_ms), "--wtimeout-ms", str(wtimeout_ms),
    ])
    return json.loads(res.stdout.strip().splitlines()[-1])


def count_on_member(service: str, coll: str, query_js: str = "{}") -> int:
    js = (
        f"db.getMongo().setReadPref('secondaryPreferred'); "
        f"print(db.getSiblingDB('riphah_adbms').{coll}.countDocuments({query_js}));"
    )
    res = run_cmd(["docker", "compose", "exec", "-T", service, "mongosh", "--quiet", "--eval", js])
    return int(res.stdout.strip().splitlines()[-1])


def test_1_primary_hard_kill() -> dict:
    print("\n" + "=" * 78)
    print("[Break Test 1] Live Primary Hard-Kill (SIGKILL) Failover — RTO & RPO Proof")
    print("=" * 78)
    shard_l = ["sl1", "sl2", "sl3"]
    before_members = wait_for_rs_healthy(shard_l)
    victim = find_primary_service(shard_l)
    survivors = [s for s in shard_l if s != victim]
    print(f"  Identified shardL_rs PRIMARY: {victim} (survivors: {survivors})")

    # Launch continuous write loop (180 writes @ 200ms ~ 40-50s total including failover pause)
    loop_proc = subprocess.Popen(
        [
            "docker", "compose", "exec", "-T", "benchclient",
            "python", "scripts/break_worker.py", "failover-loop",
            "--count", "180", "--interval-ms", "200",
            "--run-tag", "FAILOVER_L",
            "--log", "results/failover_log.txt",
            "--out", "results/failover_loop.json",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    print("  Letting healthy baseline writes run for 12 seconds before SIGKILL...")
    time.sleep(12.0)

    kill_iso = datetime.now(timezone.utc).isoformat()
    print(f"  >>> EXECUTING HARD KILL: docker compose kill {victim} at {kill_iso}")
    run_cmd(["docker", "compose", "kill", victim])

    # Wait for write loop to complete (continues through election & recovery!)
    stdout_text, _ = loop_proc.communicate(timeout=180)
    if loop_proc.returncode != 0:
        print(stdout_text)
        raise RuntimeError("Failover write loop exited with error")

    new_primary = wait_for_primary_on_survivors(survivors)
    during_members = get_rs_members(new_primary)
    print(f"  New elected shardL_rs PRIMARY: {new_primary}")

    # Restart killed primary and confirm it rejoins as SECONDARY & catches up 100%
    print(f"  Restarting killed node {victim} (docker compose start {victim})...")
    run_cmd(["docker", "compose", "start", victim])
    recovered_members = wait_for_rs_healthy(shard_l, timeout_s=90)
    rejoined_state = next(m["state"] for m in recovered_members if m["name"].startswith(victim + ":"))
    time.sleep(3.0)

    cnt_new_pri = count_on_member(new_primary, "enrollments", "{op_type: 'FAILOVER_L'}")
    cnt_rejoined = count_on_member(victim, "enrollments", "{op_type: 'FAILOVER_L'}")
    print(f"  Post-recovery sync check: {new_primary}={cnt_new_pri} docs | rejoined {victim} ({rejoined_state})={cnt_rejoined} docs")

    with open(os.path.join("results", "failover_loop.json"), "r", encoding="utf-8") as f:
        loop_summary = json.load(f)

    return {
        "target_shard": "shardL_rs (Lahore Campus)",
        "killed_primary": victim,
        "kill_timestamp_utc": kill_iso,
        "new_elected_primary": new_primary,
        "rejoined_old_primary_state": rejoined_state,
        "before_members": before_members,
        "during_outage_members": during_members,
        "after_recovery_members": recovered_members,
        "post_recovery_doc_count_new_primary": cnt_new_pri,
        "post_recovery_doc_count_rejoined_node": cnt_rejoined,
        "oplog_catchup_exact_match": (cnt_new_pri == cnt_rejoined and cnt_new_pri == loop_summary["surviving_docs_in_db"]),
        **loop_summary,
    }


def test_2a_real_network_partition() -> dict:
    print("\n" + "=" * 78)
    print("[Break Test 2A] Real Split-Brain Network Partition (`docker network disconnect`) — CAP CP Proof")
    print("=" * 78)
    shard_f = ["sf1", "sf2", "sf3"]
    wait_for_rs_healthy(shard_f)
    old_primary = find_primary_service(shard_f)
    survivors = [s for s in shard_f if s != old_primary]
    cid, net_name = get_container_id_and_network(old_primary)
    print(f"  Partitioning shardF_rs PRIMARY '{old_primary}' from network '{net_name}' (container stays ALIVE!)...")

    part_iso = datetime.now(timezone.utc).isoformat()
    run_cmd(["docker", "network", "disconnect", net_name, cid])

    try:
        # 1. Immediately attempt a w:'majority' critical write DIRECTLY inside the isolated old primary!
        minority_js = """
        const t0 = Date.now();
        try {
          db.getSiblingDB('riphah_adbms').enrollments.insertOne(
            {sid:'S24001', student_campus:'F', cid:'C0721', course_campus:'F',
             semester:'PART-MINORITY-TEST', grade:'IP', is_cross_campus:false, is_benchmark:true, op_type:'part_minority'},
            {writeConcern: {w: 'majority', j: true, wtimeout: 3000}}
          );
          print(JSON.stringify({accepted: true, elapsed_ms: Date.now()-t0, error: null}));
        } catch (e) {
          print(JSON.stringify({accepted: false, elapsed_ms: Date.now()-t0, error: e.codeName || e.name || String(e).slice(0,120)}));
        }
        """
        m_res = run_cmd(["docker", "compose", "exec", "-T", old_primary, "mongosh", "--quiet", "--eval", minority_js])
        minority_write_attempt = json.loads(m_res.stdout.strip().splitlines()[-1])
        print(f"  Minority ({old_primary}) w:'majority' write result: {minority_write_attempt}")

        # 2. Wait for majority {survivors} to elect a new PRIMARY and old primary to step down!
        new_primary = wait_for_primary_on_survivors(survivors, timeout_s=35)
        time.sleep(2.0)

        # Check isolated old primary's self-reported state (must have stepped down to SECONDARY!)
        iso_state_js = "print(db.hello().isWritablePrimary ? 'PRIMARY' : 'SECONDARY')"
        iso_state = run_cmd(["docker", "compose", "exec", "-T", old_primary, "mongosh", "--quiet", "--eval", iso_state_js]).stdout.strip().splitlines()[-1]
        print(f"  Isolated old primary ({old_primary}) state after election timeout: {iso_state}")
        print(f"  Majority ({survivors}) elected new PRIMARY: {new_primary}")

        # 3. Verify majority partition CONTINUES accepting critical w:'majority' writes via mongos!
        majority_write = probe_via_mongos("F", "PART-MAJORITY-OK-1")
        print(f"  Majority (via mongos -> {new_primary}) critical write result: {majority_write}")
    finally:
        # 4. Heal the network partition!
        heal_iso = datetime.now(timezone.utc).isoformat()
        print(f"  Healing network partition: docker network connect {net_name} {old_primary} at {heal_iso}")
        run_cmd(["docker", "network", "connect", net_name, cid])

    recovered = wait_for_rs_healthy(shard_f, timeout_s=90)
    time.sleep(3.0)
    rejoined_state = next(m["state"] for m in recovered if m["name"].startswith(old_primary + ":"))
    synced_majority_doc = count_on_member(old_primary, "enrollments", "{semester: 'PART-MAJORITY-OK-1'}")
    minority_doc_after_heal = count_on_member(new_primary, "enrollments", "{semester: 'PART-MINORITY-TEST'}")
    print(f"  Post-heal convergence: {old_primary} rejoined as {rejoined_state}, has majority doc={synced_majority_doc} (expect 1), minority uncommitted doc on primary={minority_doc_after_heal} (expect 0)")

    passed = (
        (not minority_write_attempt["accepted"])
        and iso_state == "SECONDARY"
        and majority_write["accepted"]
        and rejoined_state == "SECONDARY"
        and synced_majority_doc == 1
        and minority_doc_after_heal == 0
    )
    return {
        "target_shard": "shardF_rs (Faisalabad Campus)",
        "partitioned_old_primary": old_primary,
        "network_name": net_name,
        "partition_start_utc": part_iso,
        "partition_heal_utc": heal_iso,
        "minority_write_rejected": (not minority_write_attempt["accepted"]),
        "minority_write_detail": minority_write_attempt,
        "old_primary_stepped_down_state": iso_state,
        "majority_elected_new_primary": new_primary,
        "majority_write_succeeded": majority_write["accepted"],
        "majority_write_detail": majority_write,
        "rejoined_state_after_heal": rejoined_state,
        "majority_write_synced_to_rejoined": (synced_majority_doc == 1),
        "minority_uncommitted_rolled_back": (minority_doc_after_heal == 0),
        "cp_guarantee_passed": passed,
    }


def test_2b_below_quorum_fault_isolation() -> dict:
    print("\n" + "=" * 78)
    print("[Break Test 2B] Below-Quorum Outage (2 of 3 Down in shardF_rs) — Fault Isolation Proof")
    print("=" * 78)
    shard_f = ["sf1", "sf2", "sf3"]
    wait_for_rs_healthy(shard_f)
    # Stop 2 of 3 members (sf2, sf3) leaving only sf1 (1 < quorum 2)
    print("  Stopping sf2 and sf3 (shardF_rs drops to 1/3 members — below quorum)...")
    run_cmd(["docker", "compose", "stop", "sf2", "sf3"])
    time.sleep(8.0)

    try:
        probe_f = probe_via_mongos("F", "QUORUM-F-DOWN", timeout_ms=5000, wtimeout_ms=2500)
        probe_m = probe_via_mongos("M", "QUORUM-M-ALIVE", timeout_ms=8000, wtimeout_ms=4000)
        probe_l = probe_via_mongos("L", "QUORUM-L-ALIVE", timeout_ms=8000, wtimeout_ms=4000)
        print(f"  shardF_rs (1/3) write accepted={probe_f['accepted']} (expect False) | err={probe_f['error']}")
        print(f"  shardM_rs (3/3) write accepted={probe_m['accepted']} (expect True)  | {probe_m['elapsed_ms']} ms")
        print(f"  shardL_rs (3/3) write accepted={probe_l['accepted']} (expect True)  | {probe_l['elapsed_ms']} ms")
    finally:
        print("  Restoring sf2 and sf3 (docker compose start sf2 sf3)...")
        run_cmd(["docker", "compose", "start", "sf2", "sf3"])

    wait_for_rs_healthy(shard_f, timeout_s=90)
    passed = (not probe_f["accepted"]) and probe_m["accepted"] and probe_l["accepted"]
    return {
        "stopped_nodes": ["sf2", "sf3"],
        "surviving_node_below_quorum": "sf1 (1/3 < quorum 2)",
        "faisalabad_write_rejected": (not probe_f["accepted"]),
        "faisalabad_probe": probe_f,
        "main_shard_remained_writable": probe_m["accepted"],
        "main_probe": probe_m,
        "lahore_shard_remained_writable": probe_l["accepted"],
        "lahore_probe": probe_l,
        "fault_isolation_passed": passed,
    }


def test_3_concurrency_and_2pc() -> dict:
    print("\n" + "=" * 78)
    print("[Break Test 3] High-Concurrency Conflicts & Cross-Shard 2PC Campus Transfer")
    print("=" * 78)
    run_cmd([
        "docker", "compose", "exec", "-T", "benchclient",
        "python", "scripts/break_worker.py", "concurrency",
        "--out", "results/concurrency_results.json",
    ], timeout=120)
    with open(os.path.join("results", "concurrency_results.json"), "r", encoding="utf-8") as f:
        res = json.load(f)
    print("  3A Scarce-Seat Race (32 vs 10):", res["test_3a_scarce_seat_race"])
    print("  3B Duplicate Storm  (16 same) :", res["test_3b_duplicate_enrollment_storm"])
    print("  3C Cross-Shard 2PC  (L -> M)  :", res["test_3c_cross_shard_2pc_campus_transfer"])
    return res


def main() -> int:
    t0 = time.perf_counter()
    results = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "test_1_primary_hard_kill_failover": test_1_primary_hard_kill(),
        "test_2a_network_partition_cp": test_2a_real_network_partition(),
        "test_2b_below_quorum_isolation": test_2b_below_quorum_fault_isolation(),
        "test_3_concurrency_and_2pc": test_3_concurrency_and_2pc(),
    }

    # Restore cluster back to exact pristine 273,300 documents!
    clean_out = run_cmd([
        "docker", "compose", "exec", "-T", "benchclient",
        "python", "scripts/break_worker.py", "cleanup",
    ]).stdout.strip().splitlines()[-1]
    results["post_break_cleanup"] = json.loads(clean_out)
    results["total_suite_duration_sec"] = round(time.perf_counter() - t0, 2)

    out_path = os.path.join("results", "break_test_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    all_passed = (
        results["test_1_primary_hard_kill_failover"]["rpo_zero_pass"]
        and results["test_1_primary_hard_kill_failover"]["rto_target_15s_pass"]
        and results["test_1_primary_hard_kill_failover"]["oplog_catchup_exact_match"]
        and results["test_2a_network_partition_cp"]["cp_guarantee_passed"]
        and results["test_2b_below_quorum_isolation"]["fault_isolation_passed"]
        and results["test_3_concurrency_and_2pc"]["test_3a_scarce_seat_race"]["passed"]
        and results["test_3_concurrency_and_2pc"]["test_3b_duplicate_enrollment_storm"]["passed"]
        and results["test_3_concurrency_and_2pc"]["test_3c_cross_shard_2pc_campus_transfer"]["passed"]
    )
    print("\n" + "=" * 78)
    print(f"ALL BREAK IT & PROVE IT TESTS PASSED = {all_passed}")
    print(f"Saved full chaos & correctness telemetry -> {out_path}")
    print(f"Database restored to pristine baseline -> {results['post_break_cleanup']['pristine_total_docs']:,} docs")
    print("=" * 78)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
