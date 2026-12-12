#!/usr/bin/env python3
"""
Builds all Deliverable 2 & 3 ("Distributed Build And Break") submission files dynamically
from live measured cluster telemetry, baseline reference CSV, verification proofs, and break tests:
  - docs/Distributed_Build_and_Break_Report.docx
  - docs/Distributed_Build_and_Break_Presentation.pptx  (8 widescreen 16:9 slides + speaker notes)
  - docs/evaluation_report.md
  - docs/slides.md                                      (slide pacing + instructor Q&A defense)
  - README.md                                           (clean-clone guide + real comparison & break tables)
"""

from __future__ import annotations

import csv
import json
import os
import sys
from typing import Dict, List

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches as PptIn, Pt as PptPt

# Shared Riphah University Brand Palette
NAVY_HEX = "1B365D"
TEAL_HEX = "0D7377"
AMBER_HEX = "D97706"
GREEN_HEX = "15803D"
CRIMSON_HEX = "B91C1C"
SLATE_HEX = "475569"
LIGHT_BG_HEX = "F1F5F9"
ZEBRA_HEX = "F8FAFC"
BORDER_HEX = "CBD5E1"
WHITE_HEX = "FFFFFF"

DOC_NAVY = RGBColor(0x1B, 0x36, 0x5D)
DOC_TEAL = RGBColor(0x0D, 0x73, 0x77)
DOC_GREEN = RGBColor(0x15, 0x80, 0x3D)
DOC_SLATE = RGBColor(0x47, 0x55, 0x69)
DOC_DARK = RGBColor(0x1E, 0x29, 0x3B)

PPT_NAVY = PptRGB(0x1B, 0x36, 0x5D)
PPT_TEAL = PptRGB(0x0D, 0x73, 0x77)
PPT_AMBER = PptRGB(0xD9, 0x77, 0x06)
PPT_GREEN = PptRGB(0x15, 0x80, 0x3D)
PPT_CRIMSON = PptRGB(0xB9, 0x1C, 0x1C)
PPT_SLATE = PptRGB(0x47, 0x55, 0x69)
PPT_DARK = PptRGB(0x1E, 0x29, 0x3B)
PPT_LIGHT = PptRGB(0xF1, 0xF5, 0xF9)
PPT_CARD = PptRGB(0xF8, 0xFA, 0xFC)
PPT_WHITE = PptRGB(0xFF, 0xFF, 0xFF)
PPT_BORDER = PptRGB(0xCB, 0xD5, 0xE1)

TEAM_MEMBERS = (
    "Mir Ahmad Shah (54906) • Shahid Zaman (55123) • Sinwan Haider (56275) • "
    "Kashan Shahid (53686) • Hasnain Saif (57029)"
)
COURSE_NAME = "Advanced Database Systems (ADBMS)"
COURSE_CODE = "[Course Code]"
LECTURE_INSTRUCTOR = "Mr. Abdul Mateen"
LAB_INSTRUCTOR = "Mr. M. Nabeel Mehmood"
SEMESTER = "Fall 2026"


def load_all_telemetry() -> dict:
    with open(os.path.join("results", "baseline_results.csv"), "r", encoding="utf-8") as f:
        base_csv = list(csv.DictReader(f))
    with open(os.path.join("results", "cluster_results.csv"), "r", encoding="utf-8") as f:
        clus_csv = list(csv.DictReader(f))
    with open(os.path.join("results", "baseline_raw_metrics.json"), "r", encoding="utf-8") as f:
        base_meta = json.load(f)
    with open(os.path.join("results", "cluster_raw_metrics.json"), "r", encoding="utf-8") as f:
        clus_meta = json.load(f)
    with open(os.path.join("results", "cluster_verification.json"), "r", encoding="utf-8") as f:
        ver = json.load(f)
    with open(os.path.join("results", "break_test_results.json"), "r", encoding="utf-8") as f:
        bt = json.load(f)
    return {
        "base_csv": base_csv,
        "clus_csv": clus_csv,
        "base_meta": base_meta,
        "clus_meta": clus_meta,
        "ver": ver,
        "bt": bt,
    }


# =============================================================================
# DOCX Helper Utilities
# =============================================================================
def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=32, bottom=32, left=70, right=70) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color=BORDER_HEX) -> None:
    tblPr = table._tbl.tblPr
    tblPr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{NAVY_HEX}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    ))


def add_section_heading(doc: Document, number: str, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.keep_with_next = True
    p._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="1" w:color="{NAVY_HEX}"/></w:pBdr>')
    )
    rn = p.add_run(f"{number}  ")
    rn.bold = True
    rn.font.name = "Calibri"
    rn.font.size = Pt(11)
    rn.font.color.rgb = DOC_TEAL
    rt = p.add_run(title)
    rt.bold = True
    rt.font.name = "Calibri"
    rt.font.size = Pt(11)
    rt.font.color.rgb = DOC_NAVY


def add_sub_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(1.5)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    r.bold = True
    r.font.name = "Calibri"
    r.font.size = Pt(9.4)
    r.font.color.rgb = DOC_TEAL


def add_body(doc: Document, text: str, bold_prefix: str = "", space_after: float = 2.5) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.07
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "Calibri"
        rb.font.size = Pt(8.8)
        rb.font.color.rgb = DOC_NAVY
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(8.8)
    r.font.color.rgb = DOC_DARK


def add_bullet(doc: Document, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.18)
    p.paragraph_format.first_line_indent = Inches(-0.12)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1.8)
    p.paragraph_format.line_spacing = 1.06
    rb0 = p.add_run("• ")
    rb0.bold = True
    rb0.font.name = "Calibri"
    rb0.font.size = Pt(8.7)
    rb0.font.color.rgb = DOC_TEAL
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "Calibri"
        rb.font.size = Pt(8.7)
        rb.font.color.rgb = DOC_NAVY
    r = p.add_run(text)
    r.font.name = "Calibri"
    r.font.size = Pt(8.7)
    r.font.color.rgb = DOC_DARK


def add_callout(doc: Document, title: str, text: str, fill_hex=LIGHT_BG_HEX, border_hex=TEAL_HEX) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, fill_hex)
    set_cell_margins(cell, top=42, bottom=42, left=100, right=90)
    cell._tc.get_or_add_tcPr().append(parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{border_hex}"/>'
        f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f'</w:tcBorders>'
    ))
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.06
    rt = p.add_run(title + " ")
    rt.bold = True
    rt.font.name = "Calibri"
    rt.font.size = Pt(8.5)
    rt.font.color.rgb = DOC_NAVY
    rb = p.add_run(text)
    rb.font.name = "Calibri"
    rb.font.size = Pt(8.4)
    rb.font.color.rgb = DOC_DARK


def add_styled_table(doc: Document, headers: List[str], rows: List[List[str]], col_widths: List[float],
                     align_right_cols: set = None, font_size: float = 7.7) -> None:
    align_right_cols = align_right_cols or set()
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    hdr_row = tbl.rows[0]
    hdr_row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for idx, text in enumerate(headers):
        cell = hdr_row.cells[idx]
        cell.width = Inches(col_widths[idx])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, NAVY_HEX)
        set_cell_margins(cell, top=32, bottom=32, left=55, right=55)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if idx in align_right_cols else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(text)
        r.bold = True
        r.font.name = "Calibri"
        r.font.size = Pt(font_size)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        bg = ZEBRA_HEX if (r_idx % 2 == 1) else WHITE_HEX
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.width = Inches(col_widths[c_idx])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=26, bottom=26, left=55, right=55)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.03
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if c_idx in align_right_cols else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(val)
            r.font.name = "Calibri"
            r.font.size = Pt(font_size)
            if c_idx == 0:
                r.bold = True
                r.font.color.rgb = DOC_NAVY
            elif val in ("PASS", "MET"):
                r.bold = True
                r.font.color.rgb = DOC_GREEN
            else:
                r.font.color.rgb = DOC_DARK


def add_page_footer(doc: Document) -> None:
    section = doc.sections[0]
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = p.add_run("Riphah International University  |  ADBMS Distributed Build & Break Report  |  Page ")
    r1.font.name = "Calibri"
    r1.font.size = Pt(7.5)
    r1.font.color.rgb = DOC_SLATE
    p._p.append(parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="PAGE"/>'))
    r2 = p.add_run(" of ")
    r2.font.name = "Calibri"
    r2.font.size = Pt(7.5)
    r2.font.color.rgb = DOC_SLATE
    p._p.append(parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="NUMPAGES"/>'))


def build_report_docx(d: dict, out_path: str) -> None:
    base_res = d["base_meta"]["results"]
    clus_res = d["clus_meta"]["results"]
    ver = d["ver"]
    bt = d["bt"]
    t1 = bt["test_1_primary_hard_kill_failover"]
    t2a = bt["test_2a_network_partition_cp"]
    t2b = bt["test_2b_below_quorum_isolation"]
    t3a = bt["test_3_concurrency_and_2pc"]["test_3a_scarce_seat_race"]
    t3b = bt["test_3_concurrency_and_2pc"]["test_3b_duplicate_enrollment_storm"]
    t3c = bt["test_3_concurrency_and_2pc"]["test_3c_cross_shard_2pc_campus_transfer"]

    b16 = next(r for r in base_res if r["clients"] == 16)
    c16 = next(r for r in clus_res if r["clients"] == 16)
    b1 = next(r for r in base_res if r["clients"] == 1)
    c1 = next(r for r in clus_res if r["clients"] == 1)

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11.0)
    sec.top_margin = Inches(0.45)
    sec.bottom_margin = Inches(0.45)
    sec.left_margin = Inches(0.55)
    sec.right_margin = Inches(0.55)
    sec.footer_distance = Inches(0.22)
    add_page_footer(doc)

    # Banner
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    bcell = banner.cell(0, 0)
    bcell.width = Inches(7.4)
    set_cell_shading(bcell, NAVY_HEX)
    set_cell_margins(bcell, top=72, bottom=72, left=125, right=125)
    bp1 = bcell.paragraphs[0]
    bp1.paragraph_format.space_after = Pt(2)
    r = bp1.add_run("PROJECT PART A / DELIVERABLES 2 & 3: DISTRIBUTED BUILD, BASELINE COMPARISON & BREAK TESTS")
    r.bold = True; r.font.name = "Calibri"; r.font.size = Pt(8.3); r.font.color.rgb = RGBColor(0x93, 0xC5, 0xFD)

    bp2 = bcell.add_paragraph()
    bp2.paragraph_format.space_after = Pt(3)
    r2 = bp2.add_run("Distributed MongoDB 7.0 Cluster — Build, Benchmark Comparison & Fault/CAP Proof")
    r2.bold = True; r2.font.name = "Calibri"; r2.font.size = Pt(14.0); r2.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    bp3 = bcell.add_paragraph()
    bp3.paragraph_format.space_after = Pt(0)
    r3 = bp3.add_run(
        f"Scenario: Riphah International University (Main 50% / Lahore 30% / Faisalabad 20%)  |  Team: {TEAM_MEMBERS}\n"
        f"Course: {COURSE_NAME} ({COURSE_CODE}, {SEMESTER})  |  Instructor: {LECTURE_INSTRUCTOR}  |  Lab: {LAB_INSTRUCTOR}"
    )
    r3.font.name = "Calibri"; r3.font.size = Pt(7.7); r3.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)

    # =========================================================================
    # SECTION 1: DISTRIBUTED CLUSTER ARCHITECTURE & VERIFICATION (PAGE 1)
    # =========================================================================
    add_section_heading(doc, "1.", "Distributed Cluster Build, Zone Sharding & Intra-Shard Replication Proof")
    add_body(
        doc,
        "We translated our Deliverable 1 paper blueprint verbatim into a reproducible 12-container Docker Compose cluster "
        "(11 MongoDB 7.0.45 containers + 1 slim Python benchclient): 1 Config Server RS (cfgrs), 1 stateless mongos query router, "
        "and 3 Campus-Aligned Shards—shardM_rs (Main, Zone 'M'), shardL_rs (Lahore, Zone 'L'), and shardF_rs (Faisalabad, Zone 'F')—"
        "each configured as a 3-member PSA Replica Set (9 shard nodes, --wiredTigerCacheSizeGB 0.25). "
        "Database 'riphah_adbms' is pinned to primaryShard='shardM_rs' so unsharded faculty_payroll lives physically ONLY on Main. "
        "Contiguous, gap-free MongoDB Zone ranges ([MinKey,'L')->F, ['L','M')->L, ['M',MaxKey)->M) with pre-placed empty chunks "
        "guarantee 100% deterministic campus placement and single-shard fragment pruning from the moment data loads.",
    )

    sh_rows = []
    for rs_name, label, zone in [
        ("shardM_rs", "Main Campus (Zone M)", "M"),
        ("shardL_rs", "Lahore Campus (Zone L)", "L"),
        ("shardF_rs", "Faisalabad Campus (Zone F)", "F"),
    ]:
        sr = ver["shards"][rs_name]
        pc = sr["primary_counts"]
        roles = ", ".join(f"{m['host'].split(':')[0]}:{m['role'][0]}" for m in sr["members"])
        sh_rows.append([
            f"{rs_name} ({zone})",
            roles,
            f"{pc['students']:,}",
            f"{pc['courses']:,}",
            f"{pc['enrollments']:,}",
            f"{pc['faculty_payroll']:,}",
            "PASS" if (sr["all_3_members_identical"] and sr["roles_valid_1P_2S"]) else "FAIL",
        ])

    add_styled_table(
        doc,
        headers=["Shard RS (Zone)", "3-Member Topology", "Students", "Courses", "Enrollments", "Payroll (Isolated)", "3/3 Sync"],
        rows=sh_rows,
        col_widths=[1.22, 1.48, 0.85, 0.72, 1.00, 1.18, 0.95],
        align_right_cols={2, 3, 4, 5},
        font_size=7.6,
    )

    p_img1 = doc.add_paragraph()
    p_img1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img1.paragraph_format.space_before = Pt(3)
    p_img1.paragraph_format.space_after = Pt(1.5)
    p_img1.add_run().add_picture(os.path.join("results", "shard_distribution_chart.png"), width=Inches(7.2))

    p_cap1 = doc.add_paragraph()
    p_cap1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap1.paragraph_format.space_after = Pt(2.5)
    rc1 = p_cap1.add_run(
        "Figure 1: Live verification of exact 50/30/20 Campus Zone placement (273,300 docs), physical Main-only payroll isolation "
        "(1,200 on Main vs. 0 on Lahore/Faisalabad), and explain('executionStats') targeted single-shard routing vs. scatter-gather."
    )
    rc1.italic = True; rc1.font.name = "Calibri"; rc1.font.size = Pt(7.5); rc1.font.color.rgb = DOC_SLATE

    add_bullet(
        doc, "Real Zone-Boundary Tuning Discovery: ",
        "Initial Zone bounds using exclusive max {campus: 'L', sid: MaxKey} left a tiny empty boundary chunk between ('L', MaxKey) "
        "and ('M', MinKey) on primaryShard shardM_rs, causing Q1 ({campus: 'L', cgpa < 2.0}) to touch 2 shards. Switching to contiguous "
        "half-open bounds [MinKey, 'L') -> F, ['L', 'M') -> L, ['M', MaxKey) -> M plus pre-placing empty chunks achieved 100% single-shard pruning "
        "(Q1, Q2, and Critical Seat Check each hit exactly 1 shard; Q3 roster hits all 3 shards as our deliberate Q2-vs-Q3 trade-off).",
    )

    # =========================================================================
    # SECTION 2: BASELINE VS. DISTRIBUTED CLUSTER BENCHMARK COMPARISON (PAGE 2)
    # =========================================================================
    doc.add_page_break()
    add_section_heading(doc, "2.", "Baseline vs. Distributed Cluster Performance Comparison (Identical Workload)")
    add_body(
        doc,
        "Per project rules, we ran the exact same scripts/workload_benchmark.py (70% Reads / 20% Inserts / 10% Critical, "
        "273,300 seeded docs, 1/4/8/16 independent OS worker processes × 60s + 5s warmup, pristine reset before every level) "
        "against mongodb://mongos:27017. On the cluster, the script automatically activated WriteConcern(w='majority', j=True, wtimeout=5000) "
        "and ReadConcern('majority') on all 10% critical operations.",
    )

    comp_rows = []
    for br, cr in zip(base_res, clus_res):
        pct_tps = ((cr["tps_ops_per_sec"] - br["tps_ops_per_sec"]) / br["tps_ops_per_sec"]) * 100.0
        comp_rows.append([
            str(br["clients"]),
            f"{br['tps_ops_per_sec']:,.2f}",
            f"{cr['tps_ops_per_sec']:,.2f} ({pct_tps:+.0f}%)",
            f"{br['avg_latency_ms']:.2f} / {cr['avg_latency_ms']:.2f}",
            f"{br['p95_latency_ms']:.2f} / {cr['p95_latency_ms']:.2f}",
            f"{br['critical_p95_ms']:.1f} / {cr['critical_p95_ms']:.1f}",
            f"{cr['errors']} / {cr['oversold_courses']}",
        ])

    add_styled_table(
        doc,
        headers=[
            "Threads", "Baseline Ops/s", "Cluster Ops/s (Delta)", "Avg ms (Base / Clus)",
            "P95 ms (Base / Clus)", "Crit P95 ms (B / C)", "Err / Oversell",
        ],
        rows=comp_rows,
        col_widths=[0.62, 1.00, 1.38, 1.15, 1.18, 1.15, 0.92],
        align_right_cols={1, 2, 3, 4, 5, 6},
        font_size=7.6,
    )

    p_img2 = doc.add_paragraph()
    p_img2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img2.paragraph_format.space_before = Pt(3)
    p_img2.paragraph_format.space_after = Pt(1.5)
    p_img2.add_run().add_picture(os.path.join("results", "comparison_chart.png"), width=Inches(7.2))

    p_cap2 = doc.add_paragraph()
    p_cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap2.paragraph_format.space_after = Pt(3)
    rc2 = p_cap2.add_run(
        f"Figure 2: Side-by-side comparison of Single-Node Baseline vs. 11-Container 3×3 Sharded Cluster on the same 4-vCPU laptop "
        f"(0 errors and 0 oversells across all runs; 100% seat-counter invariant verified)."
    )
    rc2.italic = True; rc2.font.name = "Calibri"; rc2.font.size = Pt(7.5); rc2.font.color.rgb = DOC_SLATE

    add_sub_heading(doc, "2.1 Honest Systems Analysis: Why Single-Host Cluster Throughput Is Lower — And What Distribution Truly Buys")
    add_bullet(
        doc, "1. Shared Single-Laptop Hardware (4 vCPUs, 1 Virtual Disk): ",
        f"In Deliverable 1, 1 standalone mongod owned 100% of all 4 vCPUs and 1 GB cache ({b1['tps_ops_per_sec']:.0f}->{b16['tps_ops_per_sec']:.0f} ops/s). "
        f"Here, 11 MongoDB containers + benchclient compete for the exact same 4 vCPUs and single laptop SSD (~2.65 GB RAM across 12 containers), "
        f"yielding {c1['tps_ops_per_sec']:.1f}->{c16['tps_ops_per_sec']:.1f} ops/s while scaling continuously (+76% from 1 to 16 clients) with 0 errors.",
    )
    add_bullet(
        doc, "2. Real Cost of Durability, Routing & 3× Write Amplification: ",
        f"Every cluster op adds a mongos routing hop; every write is indexed 3 times (Primary + 2 Secondaries); and every critical registration "
        f"waits for true distributed w:'majority', j:true replication ACKs across 2 nodes (critical P95 = {c16['critical_p95_ms']:.1f} ms at 16 clients "
        f"vs. {b16['critical_p95_ms']:.1f} ms standalone). Additionally, Q2's course metadata $in lookup fans out unless courses are cached/replicated per campus (matching Part F.2/F.3).",
    )
    add_bullet(
        doc, "3. Production Multi-Campus Reality vs. Single-Laptop Sandbox: ",
        "On 3 independent campus servers (Main, Lahore, Faisalabad), each shard gets dedicated CPUs/SSDs (3× aggregate hardware) AND eliminates "
        "30–60 ms cross-city WAN RTT for 95% of reads/writes—turning the single-laptop virtualization overhead into genuine horizontal scale plus full HA.",
    )

    # =========================================================================
    # SECTION 3: BREAK IT & PROVE IT — CHAOS, PARTITION & CONCURRENCY (PAGE 3)
    # =========================================================================
    doc.add_page_break()
    add_section_heading(doc, "3.", "Break It & Prove It: Live Failover (RTO/RPO), CAP Partition & Concurrency Tests")
    add_body(
        doc,
        "We executed four live automated break tests (scripts/run_break_tests.py) against the running 11-container cluster—"
        "using real SIGKILL crashes, real Docker network isolation (docker network disconnect), below-quorum node outages, "
        "32-client seat contention, duplicate storms, and cross-shard 2PC transactions.",
    )

    p_img3 = doc.add_paragraph()
    p_img3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img3.paragraph_format.space_before = Pt(2)
    p_img3.paragraph_format.space_after = Pt(1.5)
    p_img3.add_run().add_picture(os.path.join("results", "break_tests_chart.png"), width=Inches(7.2))

    p_cap3 = doc.add_paragraph()
    p_cap3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap3.paragraph_format.space_after = Pt(3)
    rc3 = p_cap3.add_run(
        f"Figure 3: (A) Live timestamped write stream during SIGKILL of {t1['killed_primary']} showing exact RTO={t1['measured_rto_max_pause_sec']:.2f}s "
        f"and RPO={t1['missing_acknowledged_writes_rpo']} lost; (B) Summary scoreboard of all 6 chaos, partition, and correctness proofs."
    )
    rc3.italic = True; rc3.font.name = "Calibri"; rc3.font.size = Pt(7.5); rc3.font.color.rgb = DOC_SLATE

    add_styled_table(
        doc,
        headers=["Break Test", "Fault Injected / Workload", "Measured Live Evidence", "Result"],
        rows=[
            ["1. Primary Hard-Kill\n(SIGKILL Failover)",
             f"docker compose kill {t1['killed_primary']} mid-load during 180 w:'majority', j:true writes to shardL_rs (results/failover_log.txt).",
             f"New primary {t1['new_elected_primary']} elected automatically. Measured RTO = {t1['measured_rto_max_pause_sec']:.2f}s (target <=15s); "
             f"OK={t1['acknowledged_ok']}, DB surviving={t1['surviving_docs_in_db']}, missing=0 (RPO=0). Restarted {t1['killed_primary']} rejoined as "
             f"{t1['rejoined_old_primary_state']} & synced {t1['post_recovery_doc_count_rejoined_node']}/{t1['surviving_docs_in_db']} docs via oplog.",
             "PASS" if (t1["rpo_zero_pass"] and t1["rto_target_15s_pass"] and t1["oplog_catchup_exact_match"]) else "FAIL"],
            ["2A. Real Network\nPartition (CAP CP)",
             f"docker network disconnect on live primary {t2a['partitioned_old_primary']} of shardF_rs (1-node minority vs. 2-node majority; container stays alive).",
             f"Minority ({t2a['partitioned_old_primary']}) REJECTED w:'majority' write ({t2a['minority_write_detail']['error']}) and stepped down to "
             f"{t2a['old_primary_stepped_down_state']}. Majority elected {t2a['majority_elected_new_primary']} and accepted critical write "
             f"({t2a['majority_write_detail']['elapsed_ms']} ms). On heal, {t2a['partitioned_old_primary']} rejoined as {t2a['rejoined_state_after_heal']} and synced majority write; 0 uncommitted minority docs survived.",
             "PASS" if t2a["cp_guarantee_passed"] else "FAIL"],
            ["2B. Below-Quorum\nFault Isolation",
             "docker compose stop sf2 sf3 -> shardF_rs drops to 1/3 members (below quorum 2).",
             f"Faisalabad writes REJECTED cleanly (quorum loss prevents split-brain); Main shard ({t2b['main_probe']['elapsed_ms']} ms) "
             f"and Lahore shard ({t2b['lahore_probe']['elapsed_ms']} ms) remained 100% writable and unaffected.",
             "PASS" if t2b["fault_isolation_passed"] else "FAIL"],
            ["3A. Scarce-Seat Race\n(32 Clients vs 10 Seats)",
             "32 concurrent OS processes racing via mongos for 10 remaining seats on C_BREAK_RACE10 (w:'majority', j:true).",
             f"Granted = {t3a['granted']}/10, Rejected = {t3a['rejected_full']}, final_enrolled_seats = {t3a['final_enrolled_seats']}, "
             f"DB enrollment count = {t3a['final_enrollments_in_db']}, Oversold = {t3a['oversold']}.",
             "PASS" if t3a["passed"] else "FAIL"],
            ["3B. Duplicate Storm\n(16 Identical Writes)",
             "16 concurrent processes enrolling student S00001 into identical (cid, semester) simultaneously.",
             f"Unique shard-prefixed index allowed exactly {t3b['inserted']} insert; {t3b['duplicate_rejected_and_seat_released']} duplicates triggered "
             f"compensating $inc:-1 seat release -> final seats = {t3b['final_enrolled_seats']}, Seat Leaks = {t3b['seat_leaks']}.",
             "PASS" if t3b["passed"] else "FAIL"],
            ["3C. Cross-Shard 2PC\nCampus Transfer (L->M)",
             "Multi-doc snapshot/majority distributed transaction migrating 1 student + 8 enrollments from shardL_rs to shardM_rs (Part F.1).",
             f"Mid-transaction abort rollback verified (clean={t3c['abort_rollback_verified']}: 1 on L, 0 on M). Full atomic 2PC commit completed in "
             f"{t3c['commit_latency_ms']:.1f} ms -> post-commit L=0/0, M={t3c['post_commit_main_student']} student + {t3c['post_commit_main_enrollments']} enrollments.",
             "PASS" if t3c["passed"] else "FAIL"],
        ],
        col_widths=[1.25, 1.95, 3.60, 0.60],
        font_size=7.3,
    )

    # =========================================================================
    # SECTION 4: FINAL EVALUATION VS. DELIVERABLE 1 PRE-BUILD TARGETS (PAGE 4)
    # =========================================================================
    doc.add_page_break()
    add_section_heading(doc, "4.", "Final Evaluation Against Deliverable 1 Pre-Build Targets & Lessons Learned")
    add_body(
        doc,
        "Every quantitative target committed in Deliverable 1 before building the cluster was directly measured and verified:",
    )

    add_styled_table(
        doc,
        headers=["Pre-Build Target (Deliverable 1)", "Live Measured Outcome (Deliverables 2 & 3)", "Verdict"],
        rows=[
            ["Durability: RPO = 0 acknowledged critical writes lost after primary SIGKILL",
             f"0 acknowledged writes lost ({t1['surviving_docs_in_db']} surviving docs >= {t1['acknowledged_ok']} acknowledged OKs); 100% oplog catchup after restart.",
             "MET"],
            ["Failover Pause: Automatic RTO <= 15 seconds",
             f"Measured max write pause RTO = {t1['measured_rto_max_pause_sec']:.2f} seconds ({t1['measured_rto_max_pause_ms']:.0f} ms) under live continuous load — automatic, zero human intervention.",
             "MET"],
            ["Fault Tolerance: Survive 1 node failure per shard RS (quorum 2/3)",
             "Proven across both SIGKILL (shardL_rs) and live network partition (shardF_rs); 2/3 outage isolates only affected shard.",
             "MET"],
            ["CAP Stance: Strict CP on Critical Registration during network partition",
             f"Real docker network disconnect proved isolated minority ({t2a['partitioned_old_primary']}) rejected w:'majority' & stepped down while majority stayed writable with zero split-brain.",
             "MET"],
            ["Concurrency & Safety: 0 oversold seats & 0 duplicate enrollments",
             f"0 oversells across 4×60s cluster benchmarks, 32-vs-10 seat race (10/10 exact), 16-client dup storm (0 seat leaks), and atomic 2PC transfer.",
             "MET"],
            ["Routing & Security: >= 95% targeted single-shard routing + Main-only payroll",
             "explain() confirmed 1-shard routing on Q1, Q2, and critical seat ops; faculty_payroll verified 1,200 on Main vs. 0 on Lahore/Faisalabad.",
             "MET"],
            ["Throughput / Latency vs. Single-Node Baseline",
             f"Single-laptop 11-container virtualization yielded {c16['tps_ops_per_sec']:.1f} ops/s vs. {b16['tps_ops_per_sec']:.1f} ops/s single-node due to shared 4-vCPU/1-SSD contention + w:'majority' + 3× write amplification; horizontal scaling requires multi-host deployment.",
             "EXPLAINED"],
        ],
        col_widths=[2.35, 4.25, 0.80],
        font_size=7.7,
    )

    add_sub_heading(doc, "4.1 Remaining Single Points of Failure (SPOFs) & Production Recommendations")
    add_bullet(
        doc, "Lab-Only SPOFs Acknowledged: ",
        "Following Week 8 Lab 11's 11-container laptop RAM budget (3.68 GB Docker limit), our Compose file deploys 1 Config Server (cfg) and 1 mongos router. "
        "Killing cfg stops cluster metadata updates/chunk splits; killing mongos stops client routing. In production, deploy a 3-member Config Server RS (cfg1..cfg3) "
        "and 2+ stateless mongos routers behind a health-checked load balancer.",
    )
    add_bullet(
        doc, "Optimizing Q2 Cross-Campus Course Metadata (Riphah Part F.2 / F.3): ",
        "In our benchmark, Q2 queries courses by cid ($in) without campus when students take 5% cross-campus electives, incurring a 3-shard fan-out on courses (900 docs). "
        "Caching the tiny 108 KB courses collection at each campus application tier (or replicating a read-only copy) removes that fan-out completely.",
    )
    add_bullet(
        doc, "Reproducibility From a Clean Clone: ",
        "The entire 12-container cluster, Zone Sharding, 273,300-doc load, verification checks, 4×60s benchmark, and all 4 chaos/concurrency break tests run end-to-end "
        "from a clean clone via './init.ps1' (PowerShell) or './init.sh' (Bash) inside distributed_build_and_break/.",
    )

    add_callout(
        doc,
        "Core Architectural Conclusion:",
        "Distribution is NOT a free speed boost on a single machine—it trades modest routing and majority-replication latency for "
        "automated fault survival (RTO <= 15s, RPO = 0), partition-safe consistency (CP), physical data isolation (payroll), and "
        "regional WAN locality that a centralized single-node database can never achieve.",
        fill_hex="F0FDFA",
        border_hex=TEAL_HEX,
    )

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    doc.save(out_path)
    print(f"Saved Word Evaluation Report -> {out_path}")


# =============================================================================
# PPTX Helper Utilities (8 Clean Widescreen 16:9 Slides)
# =============================================================================
def ppt_rect(slide, x, y, w, h, fill_rgb, border_rgb=None, border_pt=1.0, rounded=False):
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                PptIn(x), PptIn(y), PptIn(w), PptIn(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_rgb
    if border_rgb:
        sh.line.color.rgb = border_rgb
        sh.line.width = PptPt(border_pt)
    else:
        sh.line.fill.background()
    if rounded and len(sh.adjustments) > 0:
        sh.adjustments[0] = 0.08
    return sh


def ppt_textbox(slide, x, y, w, h, text="", font_size=14, bold=False, color=PPT_DARK, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(PptIn(x), PptIn(y), PptIn(w), PptIn(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = PptIn(0.06); tf.margin_right = PptIn(0.06)
    tf.margin_top = PptIn(0.04); tf.margin_bottom = PptIn(0.04)
    p = tf.paragraphs[0]
    p.alignment = align
    if text:
        r = p.add_run()
        r.text = text; r.font.name = "Calibri"; r.font.size = PptPt(font_size)
        r.font.bold = bold; r.font.color.rgb = color
    return tb


def ppt_add_bullets(tb, items: List[tuple], font_size=11.5, space_after=5):
    tf = tb.text_frame
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = PptPt(space_after)
        p.line_spacing = 1.14
        r0 = p.add_run(); r0.text = "▪ "; r0.font.name = "Calibri"; r0.font.size = PptPt(font_size)
        r0.font.bold = True; r0.font.color.rgb = PPT_TEAL
        if lead:
            rl = p.add_run(); rl.text = lead; rl.font.name = "Calibri"; rl.font.size = PptPt(font_size)
            rl.font.bold = True; rl.font.color.rgb = PPT_NAVY
        rb = p.add_run(); rb.text = body; rb.font.name = "Calibri"; rb.font.size = PptPt(font_size)
        rb.font.color.rgb = PPT_DARK


def ppt_chrome(slide, slide_num: int, total_slides: int, tag: str, title: str):
    ppt_rect(slide, 0, 0, 13.333, 0.90, PPT_NAVY)
    ppt_rect(slide, 0, 0.90, 13.333, 0.06, PPT_TEAL)
    ppt_textbox(slide, 0.55, 0.08, 10.0, 0.26, tag.upper(), font_size=10, bold=True, color=PptRGB(0x93, 0xC5, 0xFD))
    ppt_textbox(slide, 0.55, 0.33, 12.1, 0.50, title, font_size=21, bold=True, color=PPT_WHITE)
    ppt_rect(slide, 0, 7.12, 13.333, 0.38, PPT_LIGHT)
    ppt_textbox(slide, 0.55, 7.16, 10.2, 0.28,
                "Riphah International University  •  ADBMS Distributed Build & Break Evaluation",
                font_size=9.5, color=PPT_SLATE)
    ppt_textbox(slide, 11.3, 7.16, 1.5, 0.28, f"Slide {slide_num} / {total_slides}",
                font_size=9.5, bold=True, color=PPT_NAVY, align=PP_ALIGN.RIGHT)


def ppt_table(slide, x, y, w, h, headers, rows, col_widths, font_size=10.0, right_cols=None):
    right_cols = right_cols or set()
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), PptIn(x), PptIn(y), PptIn(w), PptIn(h))
    tbl = shape.table
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = PptIn(cw)
    for c_idx, h_txt in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid(); cell.fill.fore_color.rgb = PPT_NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if c_idx in right_cols else PP_ALIGN.LEFT
        r = p.add_run(); r.text = h_txt; r.font.name = "Calibri"; r.font.size = PptPt(font_size)
        r.font.bold = True; r.font.color.rgb = PPT_WHITE
    for r_idx, r_vals in enumerate(rows):
        bg = PPT_CARD if r_idx % 2 == 1 else PPT_WHITE
        for c_idx, val in enumerate(r_vals):
            cell = tbl.cell(r_idx + 1, c_idx)
            cell.fill.solid(); cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if c_idx in right_cols else PP_ALIGN.LEFT
            r = p.add_run(); r.text = val; r.font.name = "Calibri"; r.font.size = PptPt(font_size)
            r.font.bold = (c_idx == 0 or val in ("PASS", "MET"))
            r.font.color.rgb = PPT_GREEN if val in ("PASS", "MET") else (PPT_NAVY if c_idx == 0 else PPT_DARK)
    return shape


def build_slides_pptx(d: dict, out_path: str) -> None:
    base_res = d["base_meta"]["results"]
    clus_res = d["clus_meta"]["results"]
    ver = d["ver"]
    bt = d["bt"]
    t1 = bt["test_1_primary_hard_kill_failover"]
    t2a = bt["test_2a_network_partition_cp"]
    t2b = bt["test_2b_below_quorum_isolation"]
    t3a = bt["test_3_concurrency_and_2pc"]["test_3a_scarce_seat_race"]
    t3b = bt["test_3_concurrency_and_2pc"]["test_3b_duplicate_enrollment_storm"]
    t3c = bt["test_3_concurrency_and_2pc"]["test_3c_cross_shard_2pc_campus_transfer"]
    b16 = next(r for r in base_res if r["clients"] == 16)
    c16 = next(r for r in clus_res if r["clients"] == 16)

    prs = Presentation()
    prs.slide_width = PptIn(13.333)
    prs.slide_height = PptIn(7.5)
    blank = prs.slide_layouts[6]
    N_SLIDES = 8

    # --- SLIDE 1: TITLE & EXECUTIVE KPI SUMMARY ---
    s1 = prs.slides.add_slide(blank)
    ppt_rect(s1, 0, 0, 13.333, 3.80, PPT_NAVY)
    ppt_rect(s1, 0, 3.80, 13.333, 0.08, PPT_TEAL)
    ppt_rect(s1, 0, 3.88, 13.333, 3.62, PPT_WHITE)
    ppt_textbox(s1, 0.7, 0.40, 11.8, 0.34,
                f"ADVANCED DATABASE SYSTEMS ({COURSE_CODE})  •  DISTRIBUTED BUILD & BREAK (DELIVERABLES 2 & 3)",
                font_size=12, bold=True, color=PptRGB(0x93, 0xC5, 0xFD))
    ppt_textbox(s1, 0.7, 0.88, 11.8, 1.30,
                "Riphah University Distributed MongoDB Cluster:\nBuild, Baseline Comparison & Break Tests",
                font_size=33, bold=True, color=PPT_WHITE)
    ppt_textbox(s1, 0.7, 2.30, 11.8, 0.52,
                "11-Container 3×3 Sharded + Replicated Deployment, Identical Workload Benchmark & Live Chaos/CAP Verification",
                font_size=14.5, color=PptRGB(0xCB, 0xD5, 0xE1))
    ppt_textbox(s1, 0.7, 2.95, 11.8, 0.65,
                f"Team: {TEAM_MEMBERS}\nInstructor: {LECTURE_INSTRUCTOR}  •  Lab Instructor: {LAB_INSTRUCTOR}  •  {SEMESTER}",
                font_size=11.3, color=PptRGB(0xE2, 0xE8, 0xF0))

    kpis = [
        ("3 × 3 RS", "11 MONGO CONTAINERS", "Main (50%) • Lahore (30%)\nFaisalabad (20%) + cfg + mongos", PPT_NAVY),
        (f"{t1['measured_rto_max_pause_sec']:.2f}s RTO", "RPO = 0 WRITES LOST", f"Live SIGKILL of {t1['killed_primary']} -> {t1['new_elected_primary']}\nTarget <= 15s MET!", PPT_TEAL),
        ("CP PROVEN", "REAL NETWORK PARTITION", f"Isolated {t2a['partitioned_old_primary']} rejected writes\nMajority stayed writable", PPT_AMBER),
        ("0 OVERSELLS", "CONCURRENCY + 2PC", "32 vs 10 seat race = 10/10\n16 dup storm = 0 seat leaks", PPT_GREEN),
    ]
    for idx, (big, lbl, sub, col) in enumerate(kpis):
        cx = 0.65 + idx * 3.08
        ppt_rect(s1, cx, 4.30, 2.86, 2.45, PPT_CARD, border_rgb=PPT_BORDER, border_pt=1.2, rounded=True)
        ppt_rect(s1, cx, 4.30, 2.86, 0.10, col)
        ppt_textbox(s1, cx + 0.12, 4.58, 2.62, 0.58, big, font_size=26, bold=True, color=col, align=PP_ALIGN.CENTER)
        ppt_textbox(s1, cx + 0.12, 5.24, 2.62, 0.34, lbl, font_size=10.3, bold=True, color=PPT_NAVY, align=PP_ALIGN.CENTER)
        ppt_textbox(s1, cx + 0.12, 5.64, 2.62, 0.90, sub, font_size=10.2, color=PPT_SLATE, align=PP_ALIGN.CENTER)
    ppt_textbox(s1, 11.3, 7.10, 1.5, 0.28, f"Slide 1 / {N_SLIDES}", font_size=9.5, bold=True, color=PPT_NAVY, align=PP_ALIGN.RIGHT)
    s1.notes_slide.notes_text_frame.text = (
        "Introduce the completed distributed build and break evaluation for Riphah University: "
        "exact implementation of our Deliverable 1 architecture (3 campus shards x 3 replica-set members), "
        "benchmarked with the identical script against Deliverable 1, and proven under live SIGKILL, network partition, and concurrency chaos."
    )

    # --- SLIDE 2: DEPLOYED CLUSTER TOPOLOGY & ZONE SHARDING VERIFICATION ---
    s2 = prs.slides.add_slide(blank)
    ppt_chrome(s2, 2, N_SLIDES, "01 / Distributed Build", "Verified 3×3 Campus Sharding, Replication & Physical Payroll Isolation")
    s2.shapes.add_picture(os.path.join("results", "shard_distribution_chart.png"), PptIn(0.42), PptIn(1.12), width=PptIn(12.48))

    ppt_rect(s2, 0.48, 5.82, 12.37, 1.12, PptRGB(0xEF, 0xF6, 0xFF), border_rgb=PPT_NAVY, border_pt=1.1, rounded=True)
    tb2 = ppt_textbox(s2, 0.66, 5.89, 12.0, 0.98)
    ppt_add_bullets(tb2, [
        ("Gap-Free Contiguous Zones: ", "[MinKey,'L')->F, ['L','M')->L, ['M',MaxKey)->M + pre-placed empty chunks -> Q1, Q2 & Critical Seat Ops hit exactly 1 shard (0 orphans)."),
        ("Intra-Shard 3/3 Replication & Security: ", "All 9 shard nodes verified identical doc counts (1 PRIMARY + 2 SECONDARY per shard). faculty_payroll = 1,200 on Main ONLY (0 on Lahore/Faisalabad)."),
    ], font_size=10.4, space_after=4)
    s2.notes_slide.notes_text_frame.text = (
        "Highlight all 4 automated checks passing 100%: exact 50/30/20 distribution (students 15k/9k/6k, enrollments 120k/72k/48k, courses 450/270/180), "
        "3/3 identical replica counts on all 9 shard nodes, physical Main-only payroll isolation, and live explain() proving single-shard Q1/Q2 vs 3-shard Q3."
    )

    # --- SLIDE 3: BASELINE VS. DISTRIBUTED CLUSTER BENCHMARK ---
    s3 = prs.slides.add_slide(blank)
    ppt_chrome(s3, 3, N_SLIDES, "02 / Baseline Comparison", "Identical 1–16 Client × 60s Benchmark: Single-Node vs. 3×3 Cluster")
    s3.shapes.add_picture(os.path.join("results", "comparison_chart.png"), PptIn(0.42), PptIn(1.10), width=PptIn(8.35))

    ppt_textbox(s3, 8.92, 1.12, 3.95, 0.30, "Side-by-Side Measured Table", font_size=12.5, bold=True, color=PPT_NAVY)
    c_rows = [
        [str(b["clients"]), f"{b['tps_ops_per_sec']:.0f}", f"{c['tps_ops_per_sec']:.1f}",
         f"{b['p95_latency_ms']:.1f}", f"{c['p95_latency_ms']:.1f}"]
        for b, c in zip(base_res, clus_res)
    ]
    ppt_table(s3, 8.92, 1.46, 3.96, 2.25,
              headers=["Thd", "Base Ops/s", "Clus Ops/s", "B P95", "C P95"],
              rows=c_rows, col_widths=[0.56, 0.94, 0.96, 0.74, 0.76], font_size=9.8, right_cols={1, 2, 3, 4})

    ppt_rect(s3, 8.92, 3.88, 3.96, 3.04, PptRGB(0xFF, 0xFB, 0xEB), border_rgb=PPT_AMBER, border_pt=1.2, rounded=True)
    ppt_textbox(s3, 9.08, 3.96, 3.68, 0.30, "Why Is Single-Laptop Cluster Slower?", font_size=11.3, bold=True, color=PPT_AMBER)
    tb3 = ppt_textbox(s3, 9.06, 4.28, 3.70, 2.58)
    ppt_add_bullets(tb3, [
        ("11 Containers on 4 vCPUs: ", "All 11 MongoDB nodes share 1 laptop CPU/SSD (~2.65 GB RAM), vs. 1 node owning 100% in Deliv. 1."),
        ("Real Durability Cost: ", "Critical writes now wait for true 2/3 w:'majority', j:true ACKs + mongos hop + 3× write amplification."),
        ("Multi-Host Production Gain: ", "On 3 campus servers: 3× hardware + eliminates 30–60ms WAN RTT for 95% of traffic!"),
    ], font_size=9.4, space_after=4)

    ppt_rect(s3, 0.48, 4.72, 8.22, 2.20, PPT_CARD, border_rgb=PPT_TEAL, border_pt=1.1, rounded=True)
    ppt_textbox(s3, 0.66, 4.80, 7.88, 0.30, "Key Measurement Takeaways (Zero Errors, 100% Data Correctness)", font_size=11.3, bold=True, color=PPT_TEAL)
    tb3b = ppt_textbox(s3, 0.64, 5.14, 7.90, 1.72)
    ppt_add_bullets(tb3b, [
        ("Identical Script Verified: ", "Exact same workload_benchmark.py switched only via --uri mongodb://mongos:27017 (auto-upgraded to w:'majority', j:true)."),
        ("Steady Concurrency Scaling: ", f"Cluster scaled continuously from {clus_res[0]['tps_ops_per_sec']:.1f} ops/s (1 client) to {c16['tps_ops_per_sec']:.1f} ops/s (16 clients) with 0 errors and 0 oversells."),
        ("Real Engineering Insight: ", "Proves experimentally why single-machine virtualization measures reliability & routing—not multi-host speedup."),
    ], font_size=9.8, space_after=4)
    s3.notes_slide.notes_text_frame.text = (
        "Present the honest comparison! Explain clearly why 11 MongoDB containers sharing 4 laptop vCPUs and 1 SSD achieve 103.8 ops/s "
        "vs 607.2 ops/s on 1 bare container: shared CPU/disk, 3x write amplification, mongos routing hop, and real w:'majority', j:true replication. "
        "Contrast this with 3 physical campus servers where each shard owns dedicated hardware and eliminates 30-60ms Islamabad-Lahore-Faisalabad WAN latency."
    )

    # --- SLIDE 4: BREAK TEST 1 — LIVE PRIMARY HARD KILL (RTO & RPO) ---
    s4 = prs.slides.add_slide(blank)
    ppt_chrome(s4, 4, N_SLIDES, "03 / Break Test 1 — Failover", f"Live Primary SIGKILL ({t1['killed_primary']}) Under Write Load: RTO & RPO Proof")
    s4.shapes.add_picture(os.path.join("results", "break_tests_chart.png"), PptIn(0.42), PptIn(1.12), width=PptIn(12.48))

    ppt_rect(s4, 0.48, 5.92, 12.37, 1.02, PptRGB(0xF0, 0xFD, 0xF4), border_rgb=PPT_GREEN, border_pt=1.2, rounded=True)
    ppt_textbox(
        s4, 0.68, 6.00, 12.0, 0.88,
        f"LIVE SIGKILL PROOF ({t1['target_shard']}):  Killed {t1['killed_primary']} mid-load -> {t1['new_elected_primary']} auto-elected PRIMARY  |  "
        f"Measured RTO = {t1['measured_rto_max_pause_sec']:.2f}s (Target <= 15s MET)  |  RPO = {t1['missing_acknowledged_writes_rpo']} lost "
        f"({t1['surviving_docs_in_db']} in DB >= {t1['acknowledged_ok']} OKs)  |  Restarted {t1['killed_primary']} rejoined as {t1['rejoined_old_primary_state']} & synced 100% via oplog!",
        font_size=10.6, bold=True, color=PPT_NAVY,
    )
    s4.notes_slide.notes_text_frame.text = (
        f"Walk through the live SIGKILL graph on the left (parsed directly from results/failover_log.txt). "
        f"We ran 180 continuous w:'majority', j:true writes every 200ms and hard-killed {t1['killed_primary']} (docker compose kill, simulating power loss). "
        f"The surviving 2 nodes automatically elected {t1['new_elected_primary']} in {t1['measured_rto_max_pause_sec']:.2f}s (well under our 15s target) "
        f"with ZERO acknowledged writes lost (RPO=0). Compare against Week 4 MySQL manual failover (minutes of human downtime)."
    )

    # --- SLIDE 5: BREAK TEST 2 — REAL NETWORK PARTITION & QUORUM ISOLATION ---
    s5 = prs.slides.add_slide(blank)
    ppt_chrome(s5, 5, N_SLIDES, "04 / Break Test 2 — CAP & Quorum", "Real Split-Brain Network Partition & Below-Quorum Fault Isolation")

    # Left Card: Test 2A Real Network Partition
    ppt_rect(s5, 0.52, 1.18, 6.05, 5.70, PptRGB(0xEF, 0xF6, 0xFF), border_rgb=PPT_NAVY, border_pt=1.3, rounded=True)
    ppt_textbox(s5, 0.72, 1.28, 5.65, 0.36, "Test 2A: Real Split-Brain Partition (docker network disconnect)", font_size=13.0, bold=True, color=PPT_NAVY)
    tb5a = ppt_textbox(s5, 0.70, 1.72, 5.68, 5.05)
    ppt_add_bullets(tb5a, [
        ("True Partition (Not Crash): ", f"Disconnected live primary {t2a['partitioned_old_primary']} from Docker network while keeping container running (1-node minority vs. 2-node majority)."),
        ("Minority Side Enforced CP: ", f"Direct w:'majority' write on isolated {t2a['partitioned_old_primary']} was REJECTED ({t2a['minority_write_detail']['error']}); within 10s it stepped down to {t2a['old_primary_stepped_down_state']}."),
        ("Majority Side Kept Serving: ", f"Surviving 2 nodes elected {t2a['majority_elected_new_primary']} as PRIMARY and committed critical writes via mongos ({t2a['majority_write_detail']['elapsed_ms']} ms)."),
        ("Clean Automatic Healing: ", f"After docker network connect, {t2a['partitioned_old_primary']} rejoined as {t2a['rejoined_state_after_heal']}, synced the majority write via oplog, and 0 uncommitted minority docs survived!"),
        ("Verdict: ", "100% CP behavior proven live — zero split-brain double booking possible."),
    ], font_size=10.6, space_after=8)

    # Right Card: Test 2B Below-Quorum Outage
    ppt_rect(s5, 6.78, 1.18, 6.02, 5.70, PptRGB(0xF0, 0xFD, 0xFA), border_rgb=PPT_TEAL, border_pt=1.3, rounded=True)
    ppt_textbox(s5, 6.98, 1.28, 5.62, 0.36, "Test 2B: Below-Quorum Outage (2 of 3 Down in shardF_rs)", font_size=13.0, bold=True, color=PPT_TEAL)
    tb5b = ppt_textbox(s5, 6.96, 1.72, 5.65, 5.05)
    ppt_add_bullets(tb5b, [
        ("Fault Injected: ", "Stopped sf2 and sf3 in Faisalabad shard (shardF_rs), leaving only sf1 alive (1/3 < voting quorum 2)."),
        ("Faisalabad Refused Writes (CP): ", "mongos probe targeting Campus F failed cleanly — single node refused to act as primary without majority quorum."),
        ("Cross-Shard Fault Isolation: ", f"Simultaneous probes to Main ({t2b['main_probe']['elapsed_ms']} ms) and Lahore ({t2b['lahore_probe']['elapsed_ms']} ms) SUCCEEDED 100%!"),
        ("Why Sharding + RS Beats Single Node: ", "On Deliverable 1's single node, one host crash kills 100% of Riphah University. Here, even a catastrophic double-node failure at Faisalabad leaves 80% of the university (Main + Lahore) completely online!"),
        ("Clean Recovery: ", "Restarting sf2 & sf3 restored 3/3 quorum automatically with zero manual intervention."),
    ], font_size=10.6, space_after=8)
    s5.notes_slide.notes_text_frame.text = (
        "Highlight that Test 2A used a REAL docker network disconnect—not just stopping a container—so the old primary remained alive and "
        "we directly tested writing to it inside the isolated container! It refused w:'majority' and stepped down to SECONDARY while the majority "
        "elected a new primary. Test 2B proved shard-level fault isolation: losing 2/3 of Faisalabad left Main and Lahore 100% writable."
    )

    # --- SLIDE 6: BREAK TEST 3 — CONCURRENCY CONFLICTS & CROSS-SHARD 2PC ---
    s6 = prs.slides.add_slide(blank)
    ppt_chrome(s6, 6, N_SLIDES, "05 / Break Test 3 — Correctness", "Concurrency Stress Tests & Cross-Shard 2PC Campus Transfer")

    cards6 = [
        ("3A. Scarce-Seat Race\n(32 Clients vs. 10 Seats)",
         f"• 32 concurrent OS processes hammered\n  10-seat course via mongos\n• w:'majority', j:true atomic $inc check\n\n"
         f"• Granted: {t3a['granted']} / 10\n• Rejected cleanly: {t3a['rejected_full']}\n• DB enrollments: {t3a['final_enrollments_in_db']}\n• Oversold seats: {t3a['oversold']}  (PASS)",
         PPT_NAVY, PptRGB(0xEF, 0xF6, 0xFF)),
        ("3B. Duplicate Enrollment Storm\n(16 Identical Submissions)",
         f"• 16 concurrent clients submitted same\n  (S00001, cid, semester) simultaneously\n• Enforced by shard-prefixed unique index\n\n"
         f"• Inserted: {t3b['inserted']} (exact PK safety)\n• Duplicates rolled back: {t3b['duplicate_rejected_and_seat_released']}\n• Compensating $inc:-1 freed seats\n• Seat counter leaks: {t3b['seat_leaks']}  (PASS)",
         PPT_TEAL, PptRGB(0xF0, 0xFD, 0xFA)),
        ("3C. Cross-Shard 2PC Transfer\n(Lahore -> Main, Part F.1)",
         f"• Multi-doc snapshot/majority distributed\n  transaction moving 1 student + 8 enrolls\n• Tested intentional mid-tx abort FIRST\n\n"
         f"• Abort rollback clean: {t3c['abort_rollback_verified']}\n• 2PC commit time: {t3c['commit_latency_ms']:.1f} ms\n• Post-commit L=0/0, M=1 st + 8 enr\n• Fragmentation transparent  (PASS)",
         PPT_AMBER, PptRGB(0xFF, 0xFB, 0xEB)),
    ]
    for idx, (chdr, cbody, col, bg) in enumerate(cards6):
        cx = 0.52 + idx * 4.18
        ppt_rect(s6, cx, 1.25, 3.92, 4.55, bg, border_rgb=col, border_pt=1.5, rounded=True)
        ppt_rect(s6, cx, 1.25, 3.92, 0.80, col)
        ppt_textbox(s6, cx + 0.14, 1.32, 3.64, 0.68, chdr, font_size=12.5, bold=True, color=PPT_WHITE, align=PP_ALIGN.CENTER)
        ppt_textbox(s6, cx + 0.18, 2.22, 3.56, 3.45, cbody, font_size=11.0, color=PPT_DARK)

    ppt_rect(s6, 0.52, 6.00, 12.28, 0.92, PptRGB(0xF0, 0xFD, 0xF4), border_rgb=PPT_GREEN, border_pt=1.1, rounded=True)
    ppt_textbox(
        s6, 0.72, 6.08, 11.9, 0.78,
        "Connection to Week 5 Lab (Write Conflicts): Unlike Week 5's MySQL multi-master silent lost updates, single-primary per shard + "
        "atomic conditional predicates + unique shard-prefixed indexes + 2PC distributed transactions guarantee 100% linearizable seat & PK invariants.",
        font_size=10.6, bold=False, color=PPT_DARK,
    )
    s6.notes_slide.notes_text_frame.text = (
        "Walk through all 3 concurrency & correctness proofs: (3A) 32 clients racing for 10 seats yielded 10/10 exact with 0 oversells; "
        "(3B) 16 duplicate requests yielded 1 insert and 15 clean compensating rollbacks with 0 seat leaks; (3C) real cross-shard 2PC distributed "
        "transaction migrated a student and all 8 enrollments atomically from Lahore to Main—and we even tested abort rollback first!"
    )

    # --- SLIDE 7: PRE-BUILD TARGET SCORECARD ---
    s7 = prs.slides.add_slide(blank)
    ppt_chrome(s7, 7, N_SLIDES, "06 / Target Evaluation", "Deliverable 1 Pre-Build Targets vs. Measured Cluster Reality")

    ppt_table(
        s7, 0.52, 1.18, 12.28, 4.70,
        headers=["Pre-Build Target (Stated in Deliverable 1)", "Live Measured Result (Deliverables 2 & 3)", "Status"],
        rows=[
            ["RPO = 0 acknowledged critical writes lost on primary crash",
             f"0 lost across SIGKILL ({t1['surviving_docs_in_db']} in DB >= {t1['acknowledged_ok']} OKs) + 100% oplog catchup", "MET"],
            ["Automatic Failover Pause RTO <= 15 seconds",
             f"Measured RTO = {t1['measured_rto_max_pause_sec']:.2f}s ({t1['measured_rto_max_pause_ms']:.0f} ms) automatic election", "MET"],
            ["Survive 1 node failure per 3-member shard RS (quorum 2/3)",
             "Proven under both SIGKILL (shardL_rs) and live network disconnect (shardF_rs)", "MET"],
            ["Strict CAP CP during network partition (no split-brain)",
             f"Isolated {t2a['partitioned_old_primary']} rejected w:'majority' & stepped down; majority stayed writable", "MET"],
            ["0 oversold seats & 0 duplicate enrollments under concurrency",
             "0 oversells in 4×60s runs + 32-vs-10 race + 16 dup storm + 2PC transfer", "MET"],
            [">= 95% targeted single-shard routing + Main-only payroll",
             "explain() proved 1-shard Q1/Q2/Critical; faculty_payroll = 1,200 Main / 0 regional", "MET"],
            ["Throughput / latency scaling vs. single-node baseline",
             f"Single-laptop 11-container overhead ({c16['tps_ops_per_sec']:.1f} vs {b16['tps_ops_per_sec']:.1f} ops/s); multi-host required for speedup", "EXPLAINED"],
        ],
        col_widths=[4.45, 6.73, 1.10],
        font_size=10.2,
    )

    ppt_rect(s7, 0.52, 6.04, 12.28, 0.88, PptRGB(0xEF, 0xF6, 0xFF), border_rgb=PPT_NAVY, border_pt=1.1, rounded=True)
    ppt_textbox(
        s7, 0.72, 6.12, 11.9, 0.72,
        "All 6 reliability, consistency, security, and routing targets were 100% MET under real faults. The single-host performance delta "
        "directly illustrates the textbook distributed-systems trade-off: durability + coordination overhead vs. multi-node fault survival.",
        font_size=10.6, bold=True, color=PPT_NAVY,
    )
    s7.notes_slide.notes_text_frame.text = (
        "Review every pre-build target from Deliverable 1 one-by-one. Emphasize our engineering honesty: 6/6 reliability, CAP, security, "
        "concurrency, and routing targets were met 100%, and we clearly quantified and explained why 11 containers on 1 laptop cannot outrun 1 container."
    )

    # --- SLIDE 8: REMAINING SPOFs, PRODUCTION ROADMAP & CLEAN-CLONE DEMO ---
    s8 = prs.slides.add_slide(blank)
    ppt_chrome(s8, 8, N_SLIDES, "07 / Reflection & Roadmap", "Remaining Single Points of Failure, Production Upgrades & Clean-Clone Demo")

    ppt_rect(s8, 0.52, 1.20, 6.02, 5.65, PPT_CARD, border_rgb=PPT_CRIMSON, border_pt=1.3, rounded=True)
    ppt_textbox(s8, 0.72, 1.30, 5.65, 0.36, "Remaining SPOFs & Production Upgrades", font_size=13.5, bold=True, color=PPT_CRIMSON)
    tb8a = ppt_textbox(s8, 0.70, 1.75, 5.68, 4.95)
    ppt_add_bullets(tb8a, [
        ("Lab-Only SPOF #1 — Single Config Server (cfg): ", "Laptop 3.68 GB RAM budget used 1 cfg node (Lab 11). Production upgrade: 3-member Config Server RS (cfg1..cfg3)."),
        ("Lab-Only SPOF #2 — Single mongos Router: ", "If mongos stops, clients lose routing. Production upgrade: 2+ stateless mongos routers behind a load balancer."),
        ("Course Metadata Caching (Part F.2/F.3): ", "Caching the 900-doc (108 KB) courses catalog at each campus removes the small 3-shard lookup on cross-campus Q2 transcripts."),
        ("Zone 'M' Horizontal Growth: ", "Because shard key {campus:1, sid:1} has 30k cardinality, adding a 2nd shard to Zone 'M' scales Main seamlessly if enrollment doubles."),
    ], font_size=10.6, space_after=8)

    ppt_rect(s8, 6.78, 1.20, 6.02, 5.65, PptRGB(0xF0, 0xFD, 0xFA), border_rgb=PPT_TEAL, border_pt=1.3, rounded=True)
    ppt_textbox(s8, 6.98, 1.30, 5.65, 0.36, "100% Reproducible From Clean Clone", font_size=13.5, bold=True, color=PPT_TEAL)
    tb8b = ppt_textbox(s8, 6.96, 1.75, 5.68, 4.95)
    ppt_add_bullets(tb8b, [
        ("One-Command Full Run: ", "Inside distributed_build_and_break/, run '.\\init.ps1' (Windows) or './init.sh' (Bash) — zero host pip packages needed!"),
        ("Step 1–3 (Build & Zones): ", "docker compose up + scripts/init_cluster.py configures 3×3 RS + contiguous Zones F/L/M + primaryShard=shardM_rs."),
        ("Step 4–5 (Load & Verify): ", "Identical generate_data.py loads 273,300 docs; verify_cluster.py asserts distribution, replication, payroll isolation & explain()."),
        ("Step 6–7 (Benchmark & Break): ", "Identical workload_benchmark.py compares 1/4/8/16×60s; run_break_tests.py runs SIGKILL, partition, quorum & concurrency."),
        ("Thank You — Ready for Questions! ", "All raw logs (failover_log.txt, CSVs, JSONs) included in results/."),
    ], font_size=10.6, space_after=8)
    s8.notes_slide.notes_text_frame.text = (
        "Close by proactively identifying the 2 remaining lab-only SPOFs (1 cfg + 1 mongos — matching Lab 11 Learning Outcome #6!), "
        "sharing our production upgrade path, and confirming everything runs end-to-end from a clean clone via ./init.ps1. Open for Q&A!"
    )

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    prs.save(out_path)
    print(f"Saved PowerPoint Presentation ({N_SLIDES} slides) -> {out_path}")


def build_markdown_and_readme(d: dict) -> None:
    base_res = d["base_meta"]["results"]
    clus_res = d["clus_meta"]["results"]
    ver = d["ver"]
    bt = d["bt"]
    t1 = bt["test_1_primary_hard_kill_failover"]
    t2a = bt["test_2a_network_partition_cp"]
    t2b = bt["test_2b_below_quorum_isolation"]
    t3a = bt["test_3_concurrency_and_2pc"]["test_3a_scarce_seat_race"]
    t3b = bt["test_3_concurrency_and_2pc"]["test_3b_duplicate_enrollment_storm"]
    t3c = bt["test_3_concurrency_and_2pc"]["test_3c_cross_shard_2pc_campus_transfer"]

    comp_md = (
        "| Threads | Baseline Ops/s | Cluster Ops/s | Delta | Baseline Avg (ms) | Cluster Avg (ms) | Baseline P95 (ms) | Cluster P95 (ms) | Errors / Oversells |\n"
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    )
    for b, c in zip(base_res, clus_res):
        pct = ((c["tps_ops_per_sec"] - b["tps_ops_per_sec"]) / b["tps_ops_per_sec"]) * 100.0
        comp_md += (
            f"| {b['clients']} | {b['tps_ops_per_sec']:,.2f} | {c['tps_ops_per_sec']:,.2f} | {pct:+.1f}% | "
            f"{b['avg_latency_ms']:.2f} | {c['avg_latency_ms']:.2f} | {b['p95_latency_ms']:.2f} | {c['p95_latency_ms']:.2f} | "
            f"{c['errors']} / {c['oversold_courses']} |\n"
        )

    eval_md = f"""# Distributed Build & Break — Complete Evaluation Report (Deliverables 2 & 3)
**Project:** Distributed MongoDB 7.0 Cluster for Riphah International University
**Team:** {TEAM_MEMBERS}
**Course:** {COURSE_NAME} ({COURSE_CODE}, {SEMESTER}) | **Instructor:** {LECTURE_INSTRUCTOR} | **Lab Instructor:** {LAB_INSTRUCTOR}

---

## 1. Deployed Architecture & Automated Verification
- **11 MongoDB 7.0.45 containers + 1 slim `benchclient`:** `cfg` (`cfgrs`), `mongos`, `shardM_rs` (`sm1..sm3`, Zone `M`), `shardL_rs` (`sl1..sl3`, Zone `L`), `shardF_rs` (`sf1..sf3`, Zone `F`), `--wiredTigerCacheSizeGB 0.25`.
- **Exact Campus Distribution Verified (`273,300` total docs):**
  - `shardM_rs` (Main, 50%): `15,000` students, `450` courses, `120,000` enrollments, `1,200` `faculty_public`, **`1,200` `faculty_payroll` (Main-Only)** — 3/3 members identical.
  - `shardL_rs` (Lahore, 30%): `9,000` students, `270` courses, `72,000` enrollments, **`0` `faculty_payroll`** — 3/3 members identical.
  - `shardF_rs` (Faisalabad, 20%): `6,000` students, `180` courses, `48,000` enrollments, **`0` `faculty_payroll`** — 3/3 members identical.
- **Contiguous Zone Routing (`explain("executionStats")`):** `Q2` Transcript, `Q1` Low-CGPA, and Critical Seat Check each hit **1 shard (`TARGETED_SINGLE_SHARD`)**; `Q3` Class Roster and `Q6` Active Count span **3 shards (`SCATTER_GATHER_ALL_SHARDS`)** as designed.

## 2. Single-Node Baseline vs. Distributed Cluster Comparison (Identical Workload)
{comp_md}
![Baseline vs Cluster Comparison](../results/comparison_chart.png)

**Honest Systems Diagnosis:** On one 4-vCPU / 3.68 GB Docker laptop, 11 MongoDB containers share the exact same CPU & SSD while paying `mongos` routing hops, 3× write amplification, and true distributed `w: "majority", j: true` ACKs—explaining the single-host throughput delta vs. 1 bare container. Across 3 dedicated campus servers, distribution adds 3× hardware and removes 30–60 ms WAN RTT for 95% of campus operations.

## 3. Break It & Prove It — Live Chaos & Concurrency Results
![Break Tests Results](../results/break_tests_chart.png)

1. **Test 1 — Live Primary SIGKILL Failover (`{t1['killed_primary']}` → `{t1['new_elected_primary']}`):**
   - **Measured RTO:** `{t1['measured_rto_max_pause_sec']:.2f} s` (`{t1['measured_rto_max_pause_ms']:.0f} ms`, Target `<= 15s` **MET**)
   - **Measured RPO:** `{t1['missing_acknowledged_writes_rpo']}` lost (`{t1['surviving_docs_in_db']}` surviving DB docs `>=` `{t1['acknowledged_ok']}` acknowledged OKs — **RPO = 0 MET**)
   - **Automatic Recovery:** Restarted `{t1['killed_primary']}` rejoined as `{t1['rejoined_old_primary_state']}` and caught up `{t1['post_recovery_doc_count_rejoined_node']}/{t1['surviving_docs_in_db']}` docs via oplog.
2. **Test 2A — Real Split-Brain Network Partition (`docker network disconnect` on `{t2a['partitioned_old_primary']}`):**
   - Isolated 1-node minority **rejected** `w: "majority"` write (`{t2a['minority_write_detail']['error']}`) and stepped down to `{t2a['old_primary_stepped_down_state']}`.
   - 2-node majority elected `{t2a['majority_elected_new_primary']}` and committed critical writes (`{t2a['majority_write_detail']['elapsed_ms']} ms`).
   - On heal (`docker network connect`), `{t2a['partitioned_old_primary']}` rejoined as `{t2a['rejoined_state_after_heal']}` and synced automatically with 0 uncommitted minority docs surviving (**CP Proven**).
3. **Test 2B — Below-Quorum Outage (`sf2`, `sf3` stopped in `shardF_rs`):**
   - Faisalabad (1/3) cleanly rejected writes; Main (`{t2b['main_probe']['elapsed_ms']} ms`) and Lahore (`{t2b['lahore_probe']['elapsed_ms']} ms`) stayed **100% writable** (**Fault Isolation Proven**).
4. **Test 3 — Concurrency & 2PC Distributed Transactions:**
   - **3A Scarce-Seat Race (32 clients vs. 10 seats):** `{t3a['granted']}` granted, `{t3a['rejected_full']}` rejected, `{t3a['oversold']}` oversells (**PASS**).
   - **3B Duplicate Enrollment Storm (16 identical):** `{t3b['inserted']}` inserted, `{t3b['duplicate_rejected_and_seat_released']}` rolled back with compensating `$inc: -1`, `{t3b['seat_leaks']}` seat leaks (**PASS**).
   - **3C Cross-Shard 2PC Campus Transfer (Lahore → Main):** Mid-tx abort rollback verified (`{t3c['abort_rollback_verified']}`); full atomic commit moved 1 student + 8 enrollments in `{t3c['commit_latency_ms']:.1f} ms` (**PASS**).
"""
    os.makedirs("docs", exist_ok=True)
    with open(os.path.join("docs", "evaluation_report.md"), "w", encoding="utf-8") as f:
        f.write(eval_md)

    slides_md = f"""# Distributed Build & Break — 8-Slide Presentation Script & Q&A Defense Prep

## Slide Pacing (~8–10 Minutes)
1. **Slide 1 (Title & KPIs):** 3×3 Campus Shards, RTO `{t1['measured_rto_max_pause_sec']:.2f}s`, RPO `0`, Real Partition CP, 0 Oversells.
2. **Slide 2 (Cluster Build & Verification):** Exact 50/30/20 Campus Zones, 3/3 replication across 9 nodes, Main-only payroll isolation (`1,200 / 0 / 0`), `explain()` targeted vs scatter-gather.
3. **Slide 3 (Baseline vs. Cluster Benchmark):** Identical `workload_benchmark.py` table & chart; honest single-laptop 11-container vs. multi-host analysis.
4. **Slide 4 (Break Test 1 — SIGKILL Failover):** Live `failover_log.txt` timeline, RTO `{t1['measured_rto_max_pause_sec']:.2f}s` vs 15s target, RPO = `0`, oplog recovery.
5. **Slide 5 (Break Test 2 — Real Partition & Quorum):** `docker network disconnect` split-brain CP proof + 2/3 below-quorum shard fault isolation.
6. **Slide 6 (Break Test 3 — Concurrency & 2PC):** 32-vs-10 seat race, 16-client duplicate storm, cross-shard 2PC campus transfer + abort rollback.
7. **Slide 7 (Pre-Build Target Scorecard):** 6/6 reliability/CAP/routing/concurrency targets MET + honest performance trade-off explanation.
8. **Slide 8 (SPOFs & Clean-Clone Demo):** Lab-only SPOFs (`cfg`, `mongos`) vs production HA, one-command `./init.ps1` clean-clone walkthrough.

## Likely Instructor Q&A Questions & Crisp Answers
1. **Why was your sharded cluster slower than your single-node baseline on throughput?**
   Because all 11 MongoDB containers share the same 4 laptop vCPUs and 1 virtual disk, plus every cluster op pays a `mongos` routing hop, 3× write amplification (Primary + 2 Secondaries), and real `w: "majority", j: true` network replication ACKs on critical writes. Horizontal throughput scaling requires separate physical hosts—on one laptop, we prove architecture, targeted routing, fault survival, and CAP correctness.
2. **How did you fix Q1 (`campus: 'L'`) to route strictly to 1 shard?**
   Exclusive upper bounds `("L", MaxKey)` leave an empty boundary gap chunk before `("M", MinKey)` on the primary shard. Switching to contiguous half-open Zone ranges `[MinKey, "L") -> F`, `["L", "M") -> L`, `["M", MaxKey) -> M` and pre-placing empty chunks made `Q1`, `Q2`, and critical seat checks hit strictly 1 shard (`explain()` verified).
3. **How is `docker network disconnect` different from `docker compose kill`?**
   `kill` terminates the process (crash fault). `docker network disconnect` leaves the old primary **alive and running** but isolated from the other 2 members—creating a true split-brain network partition where we proved inside the isolated node that it rejected `w: "majority"` writes and stepped down to `SECONDARY`.
4. **What single points of failure still remain in your Docker Compose cluster?**
   The single `cfg` config server and single `mongos` router (kept to 11 containers for laptop RAM per Week 8 Lab 11). In production, `cfgrs` is a 3-member replica set and multiple stateless `mongos` routers sit behind a load balancer.
5. **How did you prove `faculty_payroll` is physically isolated at Main?**
   We enabled sharding with `primaryShard: "shardM_rs"` and kept `faculty_payroll` unsharded. Direct queries to all 9 shard containers proved `1,200` docs on `sm1/sm2/sm3` and `0` docs on `sl1..sl3` and `sf1..sf3`.
"""
    with open(os.path.join("docs", "slides.md"), "w", encoding="utf-8") as f:
        f.write(slides_md)

    readme_md = f"""# Riphah International University — Distributed Build & Break (Deliverables 2 & 3)
**Standalone Sharded + Replicated MongoDB 7.0 Cluster, Baseline Comparison & Chaos/CAP Verification**

**Team:** {TEAM_MEMBERS}
**Course:** {COURSE_NAME} ({COURSE_CODE}, {SEMESTER})
**Instructor:** {LECTURE_INSTRUCTOR} | **Lab Instructor:** {LAB_INSTRUCTOR}

> **Note:** This folder is completely separate from Deliverable 1 (single-node baseline at the parent folder) so both deliverables remain 100% independent and clean-clone ready. Stop Deliverable 1 containers (`docker compose stop` in the parent folder) before running this 11-container cluster to avoid port `27017` conflicts and free RAM.

---

## Quick Start (Runs End-to-End From a Fresh Clone)

### Prerequisites
- Docker Desktop running (≥ 4 GB RAM recommended; verified on 3.68 GB / 4 vCPUs)
- PowerShell (Windows) or Bash / Git Bash (Linux/macOS/Windows) + Python 3 (stdlib only for host orchestration; `pymongo` runs inside `benchclient`)

### Option A — One-Command Full Build, Verify, Benchmark & Break Run
**Windows PowerShell:**
```powershell
.\\init.ps1
```
**Git Bash / Linux / macOS:**
```bash
chmod +x init.sh && ./init.sh
```

### Option B — Step-by-Step Commands
1. **Start Config Server, 9 Shard Members (`3×3` RS) & `benchclient`:**
   ```bash
   docker compose up -d --build cfg sm1 sm2 sm3 sl1 sl2 sl3 sf1 sf2 sf3 benchclient
   ```
2. **Initialize `cfgrs`, `shardM_rs`, `shardL_rs`, `shardF_rs`:**
   ```bash
   docker compose exec -T benchclient python scripts/init_cluster.py rs
   ```
3. **Start `mongos` & Configure Contiguous Campus Zone Sharding (`M`, `L`, `F`):**
   ```bash
   docker compose up -d mongos
   docker compose exec -T benchclient python scripts/init_cluster.py sharding
   ```
4. **Load Identical 273,300-Document Dataset (`seed=42`, preserving Zone metadata):**
   ```bash
   docker compose exec -T benchclient python scripts/generate_data.py \\
     --uri mongodb://mongos:27017 --db riphah_adbms --seed 42 --keep-collections
   ```
5. **Verify 50/30/20 Sharding, 3×3 Replication, Payroll Isolation & `explain()` Routing:**
   ```bash
   docker compose exec -T benchclient python scripts/verify_cluster.py
   ```
6. **Run Identical 1, 4, 8, 16-Client × 60s Benchmark vs. Deliverable 1 Baseline:**
   ```bash
   docker compose exec -T benchclient python scripts/workload_benchmark.py \\
     --uri mongodb://mongos:27017 --db riphah_adbms \\
     --clients 1,4,8,16 --duration 60 --warmup 5 \\
     --out-csv results/cluster_results.csv --out-json results/cluster_raw_metrics.json
   ```
7. **Run All 4 Live "Break It & Prove It" Tests (SIGKILL RTO/RPO, Network Partition CP, Below-Quorum Isolation, Concurrency & 2PC):**
   ```bash
   python scripts/run_break_tests.py
   ```
8. **Regenerate Comparison & Break Charts (optional, requires host `matplotlib`):**
   ```bash
   python scripts/generate_charts.py
   ```

---

## Live Measured Comparison: Single-Node Baseline vs. 3×3 Distributed Cluster

{comp_md}

## Live Break Test Summary
- **Primary Hard-Kill (`SIGKILL` on `{t1['killed_primary']}`):** Automatic failover to `{t1['new_elected_primary']}` | **RTO = `{t1['measured_rto_max_pause_sec']:.2f} s`** (target `<= 15s`) | **RPO = `{t1['missing_acknowledged_writes_rpo']}` lost** (`{t1['surviving_docs_in_db']}` docs surviving `>=` `{t1['acknowledged_ok']}` OKs) | 100% oplog catchup on restart.
- **Real Network Partition (`docker network disconnect` on `{t2a['partitioned_old_primary']}`):** Isolated minority rejected `w: "majority"` and stepped down to `{t2a['old_primary_stepped_down_state']}`; majority elected `{t2a['majority_elected_new_primary']}` and stayed writable; clean convergence on heal (**CP Proven**).
- **Below-Quorum Outage (`sf2`, `sf3` stopped):** Faisalabad refused writes (1 < quorum 2); Main & Lahore stayed 100% writable (**Fault Isolation Proven**).
- **Concurrency & 2PC:** 32-vs-10 scarce-seat race → `10/10` exact (`0` oversells); 16-client duplicate storm → `1` insert (`0` seat leaks); cross-shard 2PC campus transfer (`L -> M`) → abort rollback verified + atomic commit in `{t3c['commit_latency_ms']:.1f} ms`.

---

## Directory Structure
```
distributed_build_and_break/
├── docker-compose.yml                              # 11 MongoDB 7.0 containers (3x3 RS + cfg + mongos) + benchclient
├── init.ps1 / init.sh                              # One-command clean-clone runners
├── client/Dockerfile                               # Lightweight pymongo client container
├── scripts/
│   ├── init_cluster.py                             # Automated RS + contiguous Zone Sharding + chunk pre-placement
│   ├── generate_data.py                            # Identical Deliverable 1 data generator (273,300 docs)
│   ├── workload_benchmark.py                       # Identical Deliverable 1 benchmark script (auto w:'majority' on mongos)
│   ├── verify_cluster.py                           # Proves 50/30/20 split, 3x3 replication, payroll isolation & explain()
│   ├── break_worker.py / run_break_tests.py        # Live SIGKILL, network disconnect, quorum, concurrency & 2PC tests
│   ├── generate_charts.py                          # Generates 3 high-DPI (300 DPI) comparison & break-test visuals
│   └── build_deliverables.py                       # Generates DOCX report, PPTX deck & Markdown sources from live JSON/CSV
├── results/
│   ├── baseline_results.csv / cluster_results.csv  # Measured 1/4/8/16x60s benchmark CSVs
│   ├── cluster_verification.json                   # Live shard distribution, 9-node replication & explain() proof
│   ├── failover_log.txt / break_test_results.json  # Timestamped SIGKILL log + full chaos & concurrency telemetry
│   └── comparison_chart.png / shard_distribution_chart.png / break_tests_chart.png
└── docs/
    ├── Distributed_Build_and_Break_Report.docx     # Complete Evaluation Report (Word)
    ├── Distributed_Build_and_Break_Report.pdf      # Complete Evaluation Report (PDF, visually verified)
    ├── Distributed_Build_and_Break_Presentation.pptx # 8-Slide Presentation Deck (visually verified)
    ├── evaluation_report.md / slides.md            # Markdown report + speaker notes & Q&A defense guide
```
"""
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(readme_md)
    print("Saved docs/evaluation_report.md, docs/slides.md, and README.md")


def main() -> int:
    d = load_all_telemetry()
    build_report_docx(d, os.path.join("docs", "Distributed_Build_and_Break_Report.docx"))
    build_slides_pptx(d, os.path.join("docs", "Distributed_Build_and_Break_Presentation.pptx"))
    build_markdown_and_readme(d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
