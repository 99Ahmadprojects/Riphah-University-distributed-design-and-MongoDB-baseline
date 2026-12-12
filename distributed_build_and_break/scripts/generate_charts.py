#!/usr/bin/env python3
"""
Generates 3 high-DPI (300 DPI) publication-grade charts for Deliverable 2 & 3
(Distributed Build and Break) dynamically from live measured CSV/JSON/log outputs:
  1. results/comparison_chart.png         — Single-Node Baseline vs. 3x3 Sharded Cluster (Throughput + Latency)
  2. results/shard_distribution_chart.png — Verified 50/30/20 Shard Placement, Payroll Isolation & explain() Routing
  3. results/break_tests_chart.png        — Live SIGKILL Failover Timeline (RTO/RPO) & Chaos/Concurrency Proofs
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
from datetime import datetime
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

NAVY = "#1B365D"
TEAL = "#0D7377"
AMBER = "#D97706"
CRIMSON = "#B91C1C"
GREEN = "#15803D"
SLATE = "#475569"
LIGHT_BG = "#F8FAFC"
BORDER = "#CBD5E1"


def read_bench_csv(path: str) -> List[dict]:
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def generate_comparison_chart() -> None:
    base_rows = read_bench_csv(os.path.join("results", "baseline_results.csv"))
    clus_rows = read_bench_csv(os.path.join("results", "cluster_results.csv"))

    threads = [int(r["Threads"]) for r in base_rows]
    b_tps = [float(r["Throughput_Ops_sec"]) for r in base_rows]
    c_tps = [float(r["Throughput_Ops_sec"]) for r in clus_rows]
    b_avg = [float(r["Avg_Latency_ms"]) for r in base_rows]
    c_avg = [float(r["Avg_Latency_ms"]) for r in clus_rows]
    b_p95 = [float(r["P95_Latency_ms"]) for r in base_rows]
    c_p95 = [float(r["P95_Latency_ms"]) for r in clus_rows]

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0), dpi=300)
    fig.patch.set_facecolor("white")

    x = np.arange(len(threads))
    w = 0.34

    # --- Panel A: Grouped Bar + Trend — Throughput (Ops/sec) ---
    ax1.set_facecolor(LIGHT_BG)
    ax1.grid(True, axis="y", linestyle="--", linewidth=0.7, alpha=0.65, color="#94A3B8", zorder=0)

    bars1 = ax1.bar(x - w / 2, b_tps, width=w, color=NAVY, alpha=0.90, label="Baseline (1-Node Standalone)", zorder=3)
    bars2 = ax1.bar(x + w / 2, c_tps, width=w, color=TEAL, alpha=0.92, label="Distributed (3 Shards × 3-Node RS)", zorder=3)

    max_tps = max(b_tps + c_tps) if (b_tps + c_tps) else 1.0
    for bar, val in zip(bars1, b_tps):
        ax1.text(bar.get_x() + bar.get_width() / 2, val + max_tps * 0.02, f"{val:,.0f}",
                 ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=NAVY)
    for bar, val, b_val in zip(bars2, c_tps, b_tps):
        pct = ((val - b_val) / b_val) * 100.0 if b_val else 0.0
        sign = "+" if pct >= 0 else ""
        ax1.text(bar.get_x() + bar.get_width() / 2, val + max_tps * 0.02, f"{val:,.0f}\n({sign}{pct:.0f}%)",
                 ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=TEAL)

    ax1.set_xticks(x)
    ax1.set_xticklabels([str(t) for t in threads], fontsize=10, fontweight="bold")
    ax1.set_xlabel("Concurrent Clients (Threads)", fontsize=10.2, fontweight="bold", color=NAVY, labelpad=6)
    ax1.set_ylabel("Throughput (Operations / sec)", fontsize=10.2, fontweight="bold", color=NAVY, labelpad=6)
    ax1.set_title("A. Throughput: Single-Node vs. 3×3 Cluster", fontsize=11.3, fontweight="bold", color=NAVY, pad=10)
    ax1.set_ylim(0, max_tps * 1.28)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", frameon=True, facecolor="white", edgecolor=BORDER, fontsize=8.3)

    # --- Panel B: Latency Lines (Avg & P95) ---
    ax2.set_facecolor(LIGHT_BG)
    ax2.grid(True, linestyle="--", linewidth=0.7, alpha=0.65, color="#94A3B8", zorder=0)

    ax2.plot(x, b_p95, marker="^", markersize=7.5, linewidth=2.2, linestyle="--", color=NAVY,
             markerfacecolor="white", markeredgewidth=2.0, label="Baseline P95 (ms)", zorder=3)
    ax2.plot(x, c_p95, marker="^", markersize=8.0, linewidth=2.5, color=AMBER,
             markerfacecolor="white", markeredgewidth=2.1, label="Cluster P95 (ms)", zorder=4)
    ax2.plot(x, b_avg, marker="s", markersize=6.5, linewidth=2.0, linestyle="--", color="#64748B",
             markerfacecolor="white", markeredgewidth=1.8, label="Baseline Avg (ms)", zorder=3)
    ax2.plot(x, c_avg, marker="s", markersize=7.0, linewidth=2.3, color=TEAL,
             markerfacecolor="white", markeredgewidth=2.0, label="Cluster Avg (ms)", zorder=4)

    max_lat = max(b_p95 + c_p95 + b_avg + c_avg)
    for i in range(len(threads)):
        # Cluster P95 sits high above all other series -> annotate above marker
        ax2.annotate(f"{c_p95[i]:.1f}", xy=(x[i], c_p95[i]),
                     xytext=(0, 8), textcoords="offset points",
                     ha="center", va="bottom",
                     fontsize=7.8, fontweight="bold", color="#B45309")
        # Baseline P95 sits cleanly below Cluster Avg -> annotate slightly above-right so it never hits x-axis ticks
        ax2.annotate(f"{b_p95[i]:.1f}", xy=(x[i], b_p95[i]),
                     xytext=(8, 4) if i < 3 else (-8, 6), textcoords="offset points",
                     ha="left" if i < 3 else "right", va="bottom",
                     fontsize=7.4, fontweight="bold", color=NAVY)

    ax2.set_xticks(x)
    ax2.set_xticklabels([str(t) for t in threads], fontsize=10, fontweight="bold")
    ax2.set_xlim(-0.35, len(threads) - 0.65)
    ax2.set_xlabel("Concurrent Clients (Threads)", fontsize=10.2, fontweight="bold", color=NAVY, labelpad=6)
    ax2.set_ylabel("Latency (milliseconds)", fontsize=10.2, fontweight="bold", color=NAVY, labelpad=6)
    ax2.set_title("B. Latency Comparison (Avg & 95th Percentile)", fontsize=11.3, fontweight="bold", color=NAVY, pad=10)
    ax2.set_ylim(0, max_lat * 1.24)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper left", frameon=True, facecolor="white", edgecolor=BORDER, fontsize=8.0, ncol=2)

    fig.suptitle(
        "Baseline vs. Distributed MongoDB 7.0 Cluster (Identical 70/20/10 Workload, 273,300 Docs, 60s/Run)",
        fontsize=12.6, fontweight="bold", color=NAVY, y=0.98,
    )
    fig.text(
        0.5, 0.01,
        "Baseline: 1-node standalone (w:1, j:true)  |  Cluster: 11 Docker containers on same 4-vCPU laptop (3×3 RS + mongos + cfg; w:'majority', j:true on critical ops)",
        ha="center", fontsize=8.1, color=SLATE,
    )
    plt.tight_layout(rect=[0.0, 0.04, 1.0, 0.93])
    out = os.path.join("results", "comparison_chart.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved comparison chart -> {out}")


def generate_shard_distribution_chart() -> None:
    with open(os.path.join("results", "cluster_verification.json"), "r", encoding="utf-8") as f:
        ver = json.load(f)

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.7), dpi=300)
    fig.patch.set_facecolor("white")

    # --- Panel A: Exact Per-Shard Distribution (%) for all collections ---
    colls = ["students\n(30,000)", "enrollments\n(240,000)", "courses\n(900)", "faculty_payroll\n(1,200 ISOLATED)"]
    c_keys = ["students", "enrollments", "courses", "faculty_payroll"]
    totals = [ver["global_counts"][k] for k in c_keys]
    pct_m = [ver["shards"]["shardM_rs"]["primary_counts"][k] / t * 100.0 for k, t in zip(c_keys, totals)]
    pct_l = [ver["shards"]["shardL_rs"]["primary_counts"][k] / t * 100.0 for k, t in zip(c_keys, totals)]
    pct_f = [ver["shards"]["shardF_rs"]["primary_counts"][k] / t * 100.0 for k, t in zip(c_keys, totals)]

    y = np.arange(len(colls))
    ax1.set_facecolor(LIGHT_BG)
    ax1.barh(y, pct_m, height=0.55, color=NAVY, label="shardM_rs — Main (Zone M)", zorder=3)
    ax1.barh(y, pct_l, left=pct_m, height=0.55, color=TEAL, label="shardL_rs — Lahore (Zone L)", zorder=3)
    ax1.barh(y, pct_f, left=np.array(pct_m) + np.array(pct_l), height=0.55, color=AMBER, label="shardF_rs — Faisalabad (Zone F)", zorder=3)

    for i in range(len(colls)):
        if pct_m[i] >= 15:
            ax1.text(pct_m[i] / 2, y[i], f"{pct_m[i]:.0f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=9)
        if pct_l[i] >= 15:
            ax1.text(pct_m[i] + pct_l[i] / 2, y[i], f"{pct_l[i]:.0f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=9)
        if pct_f[i] >= 15:
            ax1.text(pct_m[i] + pct_l[i] + pct_f[i] / 2, y[i], f"{pct_f[i]:.0f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=9)

    ax1.set_yticks(y)
    ax1.set_yticklabels(colls, fontsize=8.8, fontweight="bold", color=NAVY)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 100)
    ax1.set_xlabel("Percentage of Collection Documents Stored on Each Shard (%)", fontsize=9.2, fontweight="bold", color=NAVY)
    ax1.set_title("A. Verified Campus Zone Distribution & Payroll Isolation", fontsize=10.8, fontweight="bold", color=NAVY, pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=3, frameon=True, facecolor="white", edgecolor=BORDER, fontsize=7.6)

    # --- Panel B: Live explain() Targeted vs. Scatter-Gather Routing ---
    ex = ver["explain_routing"]
    q_labels = [
        "Q2: Lahore Transcript\n(48% load)",
        "Q1: Lahore Low-CGPA\n(fragment pruning)",
        "Critical: Fsd Seat Check\n(10% load)",
        "Q3: Fsd Course Roster\n(3% trade-off)",
        "Q6: Global Active Count\n(0.1% partial agg)",
    ]
    q_keys = [
        "Q2_transcript_lahore",
        "Q1_low_cgpa_lahore",
        "Critical_course_faisalabad",
        "Q3_roster_cross_shard",
        "Q6_active_count_partial_agg",
    ]
    shard_counts = [ex[k]["shard_count"] for k in q_keys]
    bar_cols = [GREEN if sc == 1 else AMBER for sc in shard_counts]

    y2 = np.arange(len(q_labels))
    ax2.set_facecolor(LIGHT_BG)
    ax2.grid(True, axis="x", linestyle="--", linewidth=0.7, alpha=0.6, color="#94A3B8", zorder=0)
    ax2.barh(y2, shard_counts, height=0.55, color=bar_cols, zorder=3)

    for i, k in enumerate(q_keys):
        sc = shard_counts[i]
        targets = ", ".join(ex[k]["shards_targeted"])
        tag = f"1 shard ({targets}) — TARGETED" if sc == 1 else f"3 shards — SCATTER-GATHER"
        ax2.text(sc + 0.08, y2[i], tag, ha="left", va="center", fontsize=8.0,
                 fontweight="bold", color=GREEN if sc == 1 else "#B45309")

    ax2.set_yticks(y2)
    ax2.set_yticklabels(q_labels, fontsize=8.4, fontweight="bold", color=NAVY)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 5.8)
    ax2.set_xticks([0, 1, 2, 3])
    ax2.set_xlabel("Number of Shards Contacted by mongos (explain() Verified)", fontsize=9.2, fontweight="bold", color=NAVY)
    ax2.set_title("B. Live explain() Query Routing Proof", fontsize=10.8, fontweight="bold", color=NAVY, pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.suptitle(
        "Verified MongoDB Zone Sharding, 3×3 Replication & Query Localization Proof",
        fontsize=12.6, fontweight="bold", color=NAVY, y=0.98,
    )
    plt.tight_layout(rect=[0.0, 0.07, 1.0, 0.93])
    out = os.path.join("results", "shard_distribution_chart.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved shard distribution & routing chart -> {out}")


def generate_break_tests_chart() -> None:
    with open(os.path.join("results", "break_test_results.json"), "r", encoding="utf-8") as f:
        bt = json.load(f)
    log_path = os.path.join("results", "failover_log.txt")

    t1 = bt["test_1_primary_hard_kill_failover"]
    t2a = bt["test_2a_network_partition_cp"]
    t2b = bt["test_2b_below_quorum_isolation"]
    t3 = bt["test_3_concurrency_and_2pc"]

    # Parse failover_log.txt timestamps & latencies
    times_ok, lats_ok = [], []
    times_fail, lats_fail = [], []
    t_zero = None
    kill_t = None
    try:
        kill_dt = datetime.fromisoformat(t1["kill_timestamp_utc"])
    except Exception:
        kill_dt = None

    line_re = re.compile(r"^(\S+)\s+seq=(\d+)\s+(OK|FAILED)\s+\(([\d.]+)ms\)")
    with open(log_path, "r", encoding="utf-8") as lf:
        for line in lf:
            m = line_re.match(line.strip())
            if not m:
                continue
            dt = datetime.fromisoformat(m.group(1))
            if t_zero is None:
                t_zero = dt
            sec = (dt - t_zero).total_seconds()
            lat = float(m.group(4))
            if m.group(3) == "OK":
                times_ok.append(sec)
                lats_ok.append(lat)
            else:
                times_fail.append(sec)
                lats_fail.append(lat)

    if kill_dt and t_zero:
        kill_t = (kill_dt - t_zero).total_seconds()

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.9), dpi=300, gridspec_kw={"width_ratios": [1.35, 1.0]})
    fig.patch.set_facecolor("white")

    # --- Panel A: Live SIGKILL Primary Failover Timeline ---
    ax1.set_facecolor(LIGHT_BG)
    ax1.grid(True, linestyle="--", linewidth=0.7, alpha=0.65, color="#94A3B8", zorder=0)

    ax1.scatter(times_ok, lats_ok, s=22, color=TEAL, alpha=0.85, label=f"Acknowledged OK ({t1['acknowledged_ok']})", zorder=3)
    if times_fail:
        ax1.scatter(times_fail, lats_fail, s=45, marker="x", color=CRIMSON, linewidths=2.0,
                    label=f"Failed During Election ({t1['failed_writes']})", zorder=4)

    if kill_t is not None:
        ax1.axvline(kill_t, color=CRIMSON, linestyle="--", linewidth=1.8, zorder=5)
        ax1.axvspan(kill_t, kill_t + t1["measured_rto_max_pause_sec"], color="#FEE2E2", alpha=0.45, zorder=1)
        max_y = max(lats_ok + lats_fail) if (lats_ok or lats_fail) else 100.0
        ax1.annotate(
            f"SIGKILL {t1['killed_primary']}\nRTO = {t1['measured_rto_max_pause_sec']:.2f}s (Target <= 15s)\n"
            f"RPO = {t1['missing_acknowledged_writes_rpo']} lost ({t1['surviving_docs_in_db']}/{t1['acknowledged_ok']} saved)",
            xy=(kill_t, max_y * 0.78),
            xytext=(kill_t + max(3.0, t1["measured_rto_max_pause_sec"] + 1.5), max_y * 0.76),
            fontsize=8.0, fontweight="bold", color=CRIMSON,
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor=CRIMSON, alpha=0.95),
            arrowprops=dict(arrowstyle="->", color=CRIMSON, lw=1.4),
            zorder=6,
        )

    ax1.set_xlabel("Elapsed Test Time (seconds)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax1.set_ylabel("Individual Write Latency (ms)", fontsize=9.8, fontweight="bold", color=NAVY)
    ax1.set_title(f"A. Live Primary SIGKILL Failover ({t1['killed_primary']} -> {t1['new_elected_primary']})",
                  fontsize=10.8, fontweight="bold", color=NAVY, pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper right", frameon=True, facecolor="white", edgecolor=BORDER, fontsize=8.0)

    # --- Panel B: Visual Summary Scoreboard of All Live Break Tests ---
    ax2.axis("off")
    ax2.set_xlim(0, 10)
    ax2.set_ylim(0, 10)
    ax2.text(5.0, 9.55, "B. Live Chaos, Partition & Correctness Results",
             ha="center", va="center", fontsize=10.8, fontweight="bold", color=NAVY)

    cards = [
        ("Test 1: SIGKILL Failover (shardL_rs)",
         f"RTO = {t1['measured_rto_max_pause_sec']:.2f}s (<=15s)  •  RPO = {t1['missing_acknowledged_writes_rpo']} lost  •  Oplog Sync: {t1['post_recovery_doc_count_rejoined_node']}/{t1['surviving_docs_in_db']}",
         t1["rpo_zero_pass"] and t1["rto_target_15s_pass"] and t1["oplog_catchup_exact_match"]),
        ("Test 2A: Real Network Partition (shardF_rs)",
         f"Minority ({t2a['partitioned_old_primary']}) rejected write -> {t2a['old_primary_stepped_down_state']}; Majority ({t2a['majority_elected_new_primary']}) stayed writable",
         t2a["cp_guarantee_passed"]),
        ("Test 2B: Below-Quorum Outage (1/3 shardF_rs)",
         "Faisalabad refused writes (1 < quorum 2); Main & Lahore stayed 100% writable",
         t2b["fault_isolation_passed"]),
        ("Test 3A: 32-Client Scarce-Seat Race (10 Seats)",
         f"Granted = {t3['test_3a_scarce_seat_race']['granted']}/10  •  Rejected = {t3['test_3a_scarce_seat_race']['rejected_full']}  •  Oversold = {t3['test_3a_scarce_seat_race']['oversold']}",
         t3["test_3a_scarce_seat_race"]["passed"]),
        ("Test 3B: 16-Client Duplicate Storm (Same PK)",
         f"Inserted = {t3['test_3b_duplicate_enrollment_storm']['inserted']}  •  Dup Rolled Back = {t3['test_3b_duplicate_enrollment_storm']['duplicate_rejected_and_seat_released']}  •  Seat Leaks = {t3['test_3b_duplicate_enrollment_storm']['seat_leaks']}",
         t3["test_3b_duplicate_enrollment_storm"]["passed"]),
        ("Test 3C: Cross-Shard 2PC Campus Transfer (L->M)",
         f"Abort rollback = {t3['test_3c_cross_shard_2pc_campus_transfer']['abort_rollback_verified']}  •  Commit = {t3['test_3c_cross_shard_2pc_campus_transfer']['commit_latency_ms']:.1f}ms (1 st + 8 enr moved)",
         t3["test_3c_cross_shard_2pc_campus_transfer"]["passed"]),
    ]

    for idx, (hdr, desc, ok) in enumerate(cards):
        cy = 7.75 - idx * 1.48
        col = GREEN if ok else CRIMSON
        badge = "PASS" if ok else "FAIL"
        box = FancyBboxPatch((0.15, cy), 9.7, 1.24, boxstyle="round,pad=0.02,rounding_size=0.18",
                             facecolor="#F0FDF4" if ok else "#FEF2F2", edgecolor=col, linewidth=1.3)
        ax2.add_patch(box)
        pill = FancyBboxPatch((8.55, cy + 0.68), 1.12, 0.42, boxstyle="round,pad=0.02,rounding_size=0.12",
                              facecolor=col, edgecolor=col, linewidth=0.8)
        ax2.add_patch(pill)
        ax2.text(9.11, cy + 0.89, badge, ha="center", va="center", fontsize=7.6, fontweight="bold", color="white")
        ax2.text(0.42, cy + 0.88, hdr, ha="left", va="center", fontsize=8.2, fontweight="bold", color=NAVY)
        ax2.text(0.42, cy + 0.34, desc, ha="left", va="center", fontsize=7.3, color="#1E293B")

    fig.suptitle(
        "Break It & Prove It — Live Failover (RTO/RPO), CAP Partition & Concurrency Test Results",
        fontsize=12.6, fontweight="bold", color=NAVY, y=0.98,
    )
    plt.tight_layout(rect=[0.0, 0.01, 1.0, 0.93])
    out = os.path.join("results", "break_tests_chart.png")
    plt.savefig(out, dpi=300)
    plt.close(fig)
    print(f"Saved break tests chart -> {out}")


def main() -> int:
    if os.path.exists(os.path.join("results", "cluster_results.csv")):
        generate_comparison_chart()
    if os.path.exists(os.path.join("results", "cluster_verification.json")):
        generate_shard_distribution_chart()
    if os.path.exists(os.path.join("results", "break_test_results.json")):
        generate_break_tests_chart()
    return 0


if __name__ == "__main__":
    sys.exit(main())
