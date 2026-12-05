#!/usr/bin/env python3
"""
Generates high-DPI publication-quality charts for Deliverable 1:
  1. results/throughput_chart.png     — Baseline Throughput (Week-2 style) + Latency (Avg & P95)
  2. results/architecture_diagram.png — Planned MongoDB Sharded + 3-Member Replica Set Topology
"""

from __future__ import annotations

import csv
import json
import os
import sys
from typing import List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

# Riphah University brand palette (matches class presentation & report)
NAVY = "#1B365D"
TEAL = "#0D7377"
AMBER = "#D97706"
CRIMSON = "#B91C1C"
SLATE = "#475569"
LIGHT_BG = "#F8FAFC"
CARD_BG = "#EFF6FF"
BORDER = "#CBD5E1"
GREEN = "#15803D"


def generate_throughput_chart(csv_path: str, json_path: str, out_path: str) -> None:
    threads: List[int] = []
    tps: List[float] = []
    qps: List[float] = []
    avg_ms: List[float] = []
    p95_ms: List[float] = []

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            threads.append(int(row["Threads"]))
            tps.append(float(row["Throughput_Ops_sec"]))
            qps.append(float(row["QPS"]))
            avg_ms.append(float(row["Avg_Latency_ms"]))
            p95_ms.append(float(row["P95_Latency_ms"]))

    baseline_docs = 273_300
    duration_s = 60
    if os.path.exists(json_path):
        with open(json_path, "r", encoding="utf-8") as jf:
            meta = json.load(jf)
            baseline_docs = meta.get("environment", {}).get("baseline_documents", baseline_docs)
            duration_s = int(round(meta.get("config", {}).get("duration_s", duration_s)))

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9), dpi=300)
    fig.patch.set_facecolor("white")

    x_idx = list(range(len(threads)))
    x_labels = [str(t) for t in threads]

    # --- Panel A: Week-2 Style Throughput Chart (Threads vs Throughput Ops/s) ---
    ax1.set_facecolor(LIGHT_BG)
    ax1.grid(True, linestyle="--", linewidth=0.7, alpha=0.65, color="#94A3B8", zorder=0)
    ax1.plot(
        x_idx, tps, marker="o", markersize=8.5, linewidth=2.6,
        color=NAVY, markerfacecolor="white", markeredgewidth=2.4,
        label="Throughput (Ops/sec)", zorder=3,
    )
    ax1.fill_between(x_idx, tps, alpha=0.10, color=NAVY, zorder=2)

    max_tps = max(tps) if tps else 1.0
    for i, (t_val, q_val) in enumerate(zip(tps, qps)):
        ax1.annotate(
            f"{t_val:,.1f} ops/s\n({q_val:,.0f} QPS)",
            xy=(x_idx[i], t_val),
            xytext=(0, 12),
            textcoords="offset points",
            ha="center", va="bottom",
            fontsize=8.2, fontweight="bold", color=NAVY,
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor=BORDER, alpha=0.92),
        )

    ax1.set_xticks(x_idx)
    ax1.set_xticklabels(x_labels, fontsize=10, fontweight="bold")
    ax1.set_xlim(-0.35, len(threads) - 0.65)
    ax1.set_xlabel("Concurrent Clients (Threads)", fontsize=10.5, fontweight="bold", color=NAVY, labelpad=6)
    ax1.set_ylabel("Throughput (Operations / sec)", fontsize=10.5, fontweight="bold", color=NAVY, labelpad=6)
    ax1.set_title("A. Throughput Scaling (Week-2 Style)", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax1.set_ylim(0, max_tps * 1.28)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", frameon=True, facecolor="white", edgecolor=BORDER, fontsize=9)

    # --- Panel B: Avg & 95th-Percentile Latency Chart ---
    ax2.set_facecolor(LIGHT_BG)
    ax2.grid(True, linestyle="--", linewidth=0.7, alpha=0.65, color="#94A3B8", zorder=0)
    ax2.plot(
        x_idx, avg_ms, marker="s", markersize=7.5, linewidth=2.4,
        color=TEAL, markerfacecolor="white", markeredgewidth=2.2,
        label="Avg Latency (ms)", zorder=3,
    )
    ax2.plot(
        x_idx, p95_ms, marker="^", markersize=8.5, linewidth=2.6,
        color=AMBER, markerfacecolor="white", markeredgewidth=2.2,
        label="95th %ile Latency (ms)", zorder=4,
    )

    max_lat = max(p95_ms + avg_ms) if (p95_ms or avg_ms) else 1.0
    for i, (a_val, p_val) in enumerate(zip(avg_ms, p95_ms)):
        ax2.annotate(
            f"{p_val:.2f} ms",
            xy=(x_idx[i], p_val),
            xytext=(0, 10),
            textcoords="offset points",
            ha="center", va="bottom",
            fontsize=8.3, fontweight="bold", color="#B45309",
        )
        if i == 0 and a_val < max_lat * 0.12:
            # Place right of the first point so it never collides with x-axis tick '1'
            ax2.annotate(
                f"{a_val:.2f} ms",
                xy=(x_idx[i], a_val),
                xytext=(13, -5),
                textcoords="offset points",
                ha="left", va="center",
                fontsize=8.2, fontweight="bold", color=TEAL,
            )
        else:
            ax2.annotate(
                f"{a_val:.2f} ms",
                xy=(x_idx[i], a_val),
                xytext=(0, 9),
                textcoords="offset points",
                ha="center", va="bottom",
                fontsize=8.2, fontweight="bold", color=TEAL,
            )

    ax2.set_xticks(x_idx)
    ax2.set_xticklabels(x_labels, fontsize=10, fontweight="bold")
    ax2.set_xlim(-0.35, len(threads) - 0.65)
    ax2.set_xlabel("Concurrent Clients (Threads)", fontsize=10.5, fontweight="bold", color=NAVY, labelpad=6)
    ax2.set_ylabel("Latency (milliseconds)", fontsize=10.5, fontweight="bold", color=NAVY, labelpad=6)
    ax2.set_title("B. Average vs. 95th-Percentile Latency", fontsize=11.5, fontweight="bold", color=NAVY, pad=10)
    ax2.set_ylim(0, max_lat * 1.25)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper left", frameon=True, facecolor="white", edgecolor=BORDER, fontsize=9)

    fig.suptitle(
        "Single-Node MongoDB 7.0 Baseline Benchmark — Riphah University Registration Workload",
        fontsize=13, fontweight="bold", color=NAVY, y=0.98,
    )
    fig.text(
        0.5, 0.01,
        f"Dataset: {baseline_docs:,} docs (30k students, 900 courses, 240k enrollments, 2.4k faculty)  |  "
        f"Mix: 70% Reads / 20% Inserts / 10% Critical (journaled)  |  {duration_s}s per client level",
        ha="center", fontsize=8.5, color=SLATE,
    )
    plt.tight_layout(rect=[0.0, 0.04, 1.0, 0.93])
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    plt.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Saved baseline benchmark chart -> {out_path}")


def draw_box(ax, x, y, w, h, title, body, fc="#FFFFFF", ec=NAVY, title_bg=None, title_color="white", body_size=7.8, title_size=8.8):
    box = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.14",
        facecolor=fc, edgecolor=ec, linewidth=1.6, zorder=2,
    )
    ax.add_patch(box)
    if title_bg:
        hdr_h = min(0.42, h * 0.34)
        hdr = FancyBboxPatch(
            (x, y + h - hdr_h), w, hdr_h,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            facecolor=title_bg, edgecolor=ec, linewidth=1.2, zorder=3,
        )
        ax.add_patch(hdr)
        ax.text(x + w / 2, y + h - hdr_h / 2, title, ha="center", va="center",
                fontsize=title_size, fontweight="bold", color=title_color, zorder=4)
        ax.text(x + w / 2, y + (h - hdr_h) / 2, body, ha="center", va="center",
                fontsize=body_size, color="#1E293B", linespacing=1.32, zorder=4)
    else:
        ax.text(x + w / 2, y + h * 0.68, title, ha="center", va="center",
                fontsize=title_size, fontweight="bold", color=ec, zorder=4)
        ax.text(x + w / 2, y + h * 0.30, body, ha="center", va="center",
                fontsize=body_size, color="#334155", linespacing=1.25, zorder=4)


def draw_arrow(ax, x1, y1, x2, y2, color=NAVY, style="-|>", lw=1.6, ls="-"):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle=style, mutation_scale=13,
        color=color, linewidth=lw, linestyle=ls, zorder=5,
    )
    ax.add_patch(arr)


def generate_architecture_diagram(out_path: str) -> None:
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, ax = plt.subplots(figsize=(12.4, 6.8), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0, 12.4)
    ax.set_ylim(0, 6.8)
    ax.axis("off")

    # Title banner
    ax.text(6.2, 6.52, "Planned Distributed MongoDB Architecture — Riphah International University",
            ha="center", va="center", fontsize=13.5, fontweight="bold", color=NAVY)
    ax.text(6.2, 6.23, "3 Campus-Aligned Shards (Zone Sharding)  ×  3-Member Replica Sets  +  Config Server RS  +  mongos Query Router",
            ha="center", va="center", fontsize=9.0, color=SLATE)

    # Layer 1: Campus Portals / Clients
    draw_box(ax, 0.5, 5.15, 3.2, 0.82,
             "Main Campus Clients (50%)",
             "Q2 Transcripts • Q4 Dir • Q5 Payroll • Reg",
             fc="#EFF6FF", ec=NAVY, title_size=8.6, body_size=7.4)
    draw_box(ax, 4.6, 5.15, 3.2, 0.82,
             "Lahore Campus Clients (30%)",
             "Q2 Transcripts • Q1 Advising • Q4 Dir • Reg",
             fc="#F0FDFA", ec=TEAL, title_size=8.6, body_size=7.4)
    draw_box(ax, 8.7, 5.15, 3.2, 0.82,
             "Faisalabad Campus Clients (20%)",
             "Q2 Transcripts • Q3 Roster • Q4 Dir • Reg",
             fc="#FFFBEB", ec=AMBER, title_size=8.6, body_size=7.4)

    # Layer 2: mongos Router + Config Server RS
    draw_box(ax, 0.55, 3.66, 6.20, 1.06,
             "mongos Query Router (Stateless Routing Layer)",
             "Zone-Aware Keys: students{campus, sid}  |  enrollments{student_campus, sid}  |  courses{campus, cid}\n"
             "Targeted single-shard routing for Q1, Q2 & local registration (95%)  •  Prod: 2+ mongos behind LB",
             fc="#FFFFFF", ec=NAVY, title_bg=NAVY, title_size=8.6, body_size=7.0)

    draw_box(ax, 7.55, 3.66, 4.35, 1.06,
             "Config Server Replica Set (cfgrs)",
             "Stores shard map, chunk metadata & Zone tag ranges\n"
             "Zones: 'M' -> shardM_rs  |  'L' -> shardL_rs  |  'F' -> shardF_rs\n"
             "(Prod: 3-node RS; Lab Docker budget: 1-node cfg)",
             fc="#F8FAFC", ec=SLATE, title_bg=SLATE, title_size=8.6, body_size=7.0)

    # Arrows Clients -> mongos
    draw_arrow(ax, 2.1, 5.15, 2.75, 4.74, color=NAVY)
    draw_arrow(ax, 6.2, 5.15, 4.10, 4.74, color=TEAL)
    draw_arrow(ax, 10.3, 5.15, 5.45, 4.74, color=AMBER)

    # Arrow mongos <-> cfgrs
    draw_arrow(ax, 6.77, 4.19, 7.53, 4.19, color=SLATE, style="<->", ls="--", lw=1.5)
    ax.text(7.15, 4.34, "metadata", ha="center", va="bottom", fontsize=7.0, color=SLATE, style="italic")

    # Layer 3: Three Campus Shards (each a 3-member Replica Set)
    shards = [
        (
            0.35, NAVY, "#EFF6FF",
            "Shard 1: shardM_rs  (Main — Zone 'M', 50%)",
            ["sm1 (PRIMARY)", "sm2 (SEC)", "sm3 (SEC)"],
            "STUDENT_M (15,000)  •  COURSE_M (450)\n"
            "ENROLL_M (120,000, derived by SID)\n"
            "FACULTY_PUBLIC (1,200)  [local read copy]\n"
            "FACULTY_PAYROLL (1,200) [MAIN-ONLY ISOLATED]",
        ),
        (
            4.35, TEAL, "#F0FDFA",
            "Shard 2: shardL_rs  (Lahore — Zone 'L', 30%)",
            ["sl1 (PRIMARY)", "sl2 (SEC)", "sl3 (SEC)"],
            "STUDENT_L (9,000)  •  COURSE_L (270)\n"
            "ENROLL_L (72,000, derived by SID)\n"
            "FACULTY_PUBLIC (1,200)  [local read copy]\n"
            "No payroll columns stored at regional site",
        ),
        (
            8.35, AMBER, "#FFFBEB",
            "Shard 3: shardF_rs  (Faisalabad — Zone 'F', 20%)",
            ["sf1 (PRIMARY)", "sf2 (SEC)", "sf3 (SEC)"],
            "STUDENT_F (6,000)  •  COURSE_F (180)\n"
            "ENROLL_F (48,000, derived by SID)\n"
            "FACULTY_PUBLIC (1,200)  [local read copy]\n"
            "No payroll columns stored at regional site",
        ),
    ]

    for sx, col, bg, hdr_txt, members, data_txt in shards:
        # Outer shard container
        outer = FancyBboxPatch(
            (sx, 0.96), 3.7, 2.22,
            boxstyle="round,pad=0.02,rounding_size=0.14",
            facecolor=bg, edgecolor=col, linewidth=1.8, zorder=2,
        )
        ax.add_patch(outer)
        hdr = FancyBboxPatch(
            (sx, 2.78), 3.7, 0.40,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            facecolor=col, edgecolor=col, linewidth=1.2, zorder=3,
        )
        ax.add_patch(hdr)
        ax.text(sx + 1.85, 2.98, hdr_txt, ha="center", va="center",
                fontsize=8.0, fontweight="bold", color="white", zorder=4)

        # 3 Replica Set Members inside each shard
        m_positions = [
            (sx + 0.14, 2.22, 1.30, 0.44, "#DBEAFE" if col == NAVY else ("#CCFBF1" if col == TEAL else "#FEF3C7"), col, True),
            (sx + 1.66, 2.26, 0.90, 0.36, "white", SLATE, False),
            (sx + 2.68, 2.26, 0.88, 0.36, "white", SLATE, False),
        ]
        for idx, (mx, my, mw, mh, mfc, mec, is_pri) in enumerate(m_positions):
            mb = FancyBboxPatch(
                (mx, my), mw, mh,
                boxstyle="round,pad=0.01,rounding_size=0.08",
                facecolor=mfc, edgecolor=mec, linewidth=1.4 if is_pri else 1.1, zorder=4,
            )
            ax.add_patch(mb)
            ax.text(mx + mw / 2, my + mh / 2, members[idx], ha="center", va="center",
                    fontsize=6.9 if is_pri else 6.6, fontweight="bold" if is_pri else "normal",
                    color=mec, zorder=5)

        # Oplog replication label centered cleanly inside shard
        ax.text(sx + 1.85, 2.08, "3-Node Replica Set  •  Oplog Replication  •  Quorum 2/3",
                ha="center", va="center", fontsize=6.4, color=SLATE, style="italic", zorder=4)
        draw_arrow(ax, sx + 1.45, 2.44, sx + 1.65, 2.44, color=col, lw=1.1)
        draw_arrow(ax, sx + 2.57, 2.44, sx + 2.67, 2.44, color=SLATE, lw=1.0)

        # Data summary box inside shard
        dbox = FancyBboxPatch(
            (sx + 0.14, 1.06), 3.42, 0.92,
            boxstyle="round,pad=0.01,rounding_size=0.08",
            facecolor="white", edgecolor=BORDER, linewidth=1.0, zorder=3,
        )
        ax.add_patch(dbox)
        ax.text(sx + 1.85, 1.52, data_txt, ha="center", va="center",
                fontsize=6.8, color="#1E293B", linespacing=1.32, zorder=4)

    # Arrows mongos -> 3 Shards
    draw_arrow(ax, 2.65, 3.64, 2.20, 3.20, color=NAVY, lw=1.8)
    draw_arrow(ax, 3.85, 3.64, 6.20, 3.20, color=TEAL, lw=1.8)
    draw_arrow(ax, 5.15, 3.64, 10.20, 3.20, color=AMBER, lw=1.8)

    # Bottom Governance / CAP / Targets Banner
    footer = FancyBboxPatch(
        (0.35, 0.14), 11.7, 0.66,
        boxstyle="round,pad=0.02,rounding_size=0.10",
        facecolor="#F1F5F9", edgecolor=NAVY, linewidth=1.2, zorder=2,
    )
    ax.add_patch(footer)
    ax.text(
        6.2, 0.47,
        "Critical Op (Seat-Guarded Registration): writeConcern {w: 'majority', j: true, wtimeout: 5000}, readConcern: 'majority'  |  "
        "CAP Stance: CP (minority partition rejects writes)\n"
        "Pre-Build Targets: RPO = 0 acknowledged writes lost  •  Failover RTO <= 15s  •  "
        "Survive 1 node failure per shard (quorum 2/3)  •  >= 95% targeted single-shard routing",
        ha="center", va="center", fontsize=6.95, fontweight="bold", color=NAVY, linespacing=1.45, zorder=3,
    )

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    plt.tight_layout(pad=0.2)
    plt.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Saved architecture diagram -> {out_path}")


def main() -> int:
    csv_path = os.path.join("results", "baseline_results.csv")
    json_path = os.path.join("results", "baseline_raw_metrics.json")
    if os.path.exists(csv_path):
        generate_throughput_chart(csv_path, json_path, os.path.join("results", "throughput_chart.png"))
    else:
        print(f"Skipping throughput chart (CSV not found yet: {csv_path})")
    generate_architecture_diagram(os.path.join("results", "architecture_diagram.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
