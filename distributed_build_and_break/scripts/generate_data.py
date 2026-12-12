#!/usr/bin/env python3
"""
Riphah International University — Reproducible Data Generator (Deliverable 1 & 2)

Generates the exact multi-campus dataset from the Riphah University ADBMS design:
  - students        :  30,000 documents (50% Main 'M', 30% Lahore 'L', 20% Faisalabad 'F')
  - courses         :     900 documents (450 M, 270 L, 180 F)
  - enrollments     : 240,000 documents (120k M, 72k L, 48k F; 95% local, 5% cross-campus)
  - faculty_public  :   1,200 documents (Vertical Fragment 1: public directory)
  - faculty_payroll :   1,200 documents (Vertical Fragment 2: confidential payroll, Main-only)
  ---------------------------------------------------------------------------
  TOTAL             : 273,300 documents (>= 200,000 project requirement)

Usage:
  python scripts/generate_data.py --uri mongodb://localhost:27017 --db riphah_adbms --seed 42
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from pymongo import ASCENDING, MongoClient

# Exact Riphah University schema constants
CAMPUS_SPLITS = [
    ("M", "Main", 0.50),
    ("L", "Lahore", 0.30),
    ("F", "Faisalabad", 0.20),
]

TOTAL_STUDENTS = 30_000
TOTAL_COURSES = 900
ENROLLMENTS_PER_STUDENT = 8  # 30,000 * 8 = 240,000 enrollments
TOTAL_FACULTY = 1_200

# 15 distinct degree programs (matches Section 6.2 of Riphah Design Report)
PROGRAMS = [
    "BSCS", "BSSE", "BSAI", "BSDS", "BSCY",
    "BBA", "BSIT", "PharmD", "DPT", "MBBS",
    "BDS", "BS-EE", "BS-ME", "LLB", "MSCS",
]

DEPARTMENTS = [
    "Computing", "Software Engineering", "AI & Data Science", "Management Sciences",
    "Pharmacy", "Rehabilitation Sciences", "Medicine", "Electrical Engineering",
    "Mechanical Engineering", "Law",
]

SEMESTERS = ["Spring-2025", "Fall-2025", "Spring-2026", "Fall-2026"]
COMPLETED_GRADES = ["A", "A-", "B+", "B", "B-", "C+", "C", "D", "F"]
GRADE_WEIGHTS = [16, 14, 18, 20, 12, 8, 6, 4, 2]

FIRST_NAMES = [
    "Ahmad", "Ali", "Ayesha", "Bilal", "Danish", "Eman", "Faisal", "Fatima",
    "Hamza", "Hasnain", "Hina", "Ibrahim", "Kashan", "Khadija", "Maham", "Mariam",
    "Mir", "Muhammad", "Nadia", "Omar", "Rabia", "Saad", "Sana", "Shahid",
    "Sinwan", "Tariq", "Usman", "Waqas", "Zain", "Zoya",
]

LAST_NAMES = [
    "Abbasi", "Ahmed", "Akram", "Aslam", "Awan", "Butt", "Chaudhry", "Farooq",
    "Gillani", "Haider", "Hussain", "Iqbal", "Javed", "Khan", "Malik", "Mehmood",
    "Mirza", "Nadeem", "Qureshi", "Raza", "Rehman", "Saif", "Shah", "Shahid",
    "Sheikh", "Siddiqui", "Tariq", "Zafar", "Zaman", "Zubair",
]

COURSE_PREFIXES = [
    "Advanced", "Applied", "Distributed", "Foundations of", "Introduction to",
    "Modern", "Principles of", "Systems", "Computational", "Clinical",
]

COURSE_TOPICS = [
    "Database Systems", "Operating Systems", "Computer Networks", "Machine Learning",
    "Software Architecture", "Cloud Computing", "Data Structures", "Cyber Security",
    "Algorithms", "Financial Accounting", "Pharmacology", "Circuit Analysis",
    "Thermodynamics", "Constitutional Law", "Artificial Intelligence",
    "Human-Computer Interaction", "Compiler Construction", "Embedded Systems",
]


def campus_counts(total: int) -> List[Tuple[str, int]]:
    """Compute exact 50/30/20 integer counts summing to total."""
    counts = []
    assigned = 0
    for idx, (code, _name, share) in enumerate(CAMPUS_SPLITS):
        if idx < len(CAMPUS_SPLITS) - 1:
            n = int(round(total * share))
            assigned += n
        else:
            n = total - assigned
        counts.append((code, n))
    return counts


def generate_courses(rng: random.Random) -> Tuple[List[dict], Dict[str, List[str]]]:
    """Generate 900 deterministic courses: 450 M, 270 L, 180 F."""
    courses: List[dict] = []
    by_campus: Dict[str, List[str]] = {"M": [], "L": [], "F": []}
    cid_num = 1
    for campus_code, count in campus_counts(TOTAL_COURSES):
        for i in range(count):
            cid = f"C{cid_num:04d}"
            dept = DEPARTMENTS[i % len(DEPARTMENTS)]
            prefix = COURSE_PREFIXES[(cid_num + i) % len(COURSE_PREFIXES)]
            topic = COURSE_TOPICS[(cid_num * 3 + i) % len(COURSE_TOPICS)]
            credits = 4 if (cid_num % 5 == 0) else 3
            courses.append({
                "cid": cid,
                "title": f"{prefix} {topic} ({cid})",
                "credits": credits,
                "dept": dept,
                "campus": campus_code,
                "enrolled_seats": 0,          # Populated from Fall-2026 enrollments
                "initial_enrolled_seats": 0,  # Preserved for clean benchmark resets
                "capacity": 0,                # Populated as initial_enrolled_seats + headroom
            })
            by_campus[campus_code].append(cid)
            cid_num += 1
    return courses, by_campus


def generate_students(rng: random.Random) -> Tuple[List[dict], Dict[str, List[str]]]:
    """Generate 30,000 deterministic students: 15,000 M, 9,000 L, 6,000 F."""
    students: List[dict] = []
    by_campus: Dict[str, List[str]] = {"M": [], "L": [], "F": []}
    sid_num = 1
    for campus_code, count in campus_counts(TOTAL_STUDENTS):
        for i in range(count):
            sid = f"S{sid_num:05d}"
            fname = FIRST_NAMES[rng.randrange(len(FIRST_NAMES))]
            lname = LAST_NAMES[rng.randrange(len(LAST_NAMES))]
            program = PROGRAMS[i % len(PROGRAMS)]

            # Exact 80% Active, 15% Graduated, 5% Suspended
            r_status = i % 20
            if r_status < 16:
                status = "Active"
            elif r_status < 19:
                status = "Graduated"
            else:
                status = "Suspended"

            # ~12% below CGPA 2.0 so Q1 (CGPA < 2.0) returns realistic advising cohorts
            if rng.random() < 0.12:
                cgpa = round(rng.uniform(1.15, 1.99), 2)
            else:
                cgpa = round(rng.uniform(2.00, 4.00), 2)

            students.append({
                "sid": sid,
                "name": f"{fname} {lname}",
                "program": program,
                "campus": campus_code,
                "cgpa": cgpa,
                "status": status,
            })
            by_campus[campus_code].append(sid)
            sid_num += 1
    return students, by_campus


def generate_faculty(rng: random.Random, now_utc: datetime) -> Tuple[List[dict], List[dict]]:
    """Generate 1,200 vertically fragmented faculty records (public + payroll)."""
    faculty_public: List[dict] = []
    faculty_payroll: List[dict] = []
    fid_num = 1
    for campus_code, count in campus_counts(TOTAL_FACULTY):
        for i in range(count):
            fid = f"F{fid_num:04d}"
            fname = FIRST_NAMES[rng.randrange(len(FIRST_NAMES))]
            lname = LAST_NAMES[rng.randrange(len(LAST_NAMES))]
            dept = DEPARTMENTS[i % len(DEPARTMENTS)]
            email_slug = f"{fname.lower()}.{lname.lower()}.{fid_num}"
            phone = f"+92-3{rng.randint(0,4)}{rng.randint(0,9)}-{rng.randint(1000000,9999999)}"
            faculty_public.append({
                "fid": fid,
                "name": f"Dr. {fname} {lname}",
                "dept": dept,
                "campus": campus_code,
                "phone": phone,
                "email": f"{email_slug}@riphah.edu.pk",
            })

            salary = rng.randrange(120_000, 480_000, 5_000)
            bank_acct = f"PK{rng.randint(10,99)}RIPH{rng.randint(100000000000, 999999999999)}"
            faculty_payroll.append({
                "fid": fid,
                "salary": salary,
                "bank_account": bank_acct,
                "pay_grade": f"BPS-{rng.randint(18, 21)}",
                "updated_at": now_utc,
            })
            fid_num += 1
    return faculty_public, faculty_payroll


def stream_enrollments(
    students: List[dict],
    courses_by_campus: Dict[str, List[str]],
    rng: random.Random,
    now_utc: datetime,
    batch_size: int = 5000,
):
    """
    Yield batches of enrollment documents (240,000 total) and track Fall-2026 seat counts.
    Guarantees:
      - Exact 8 enrollments per student (2 per semester across 4 semesters).
      - Exact 95.0% local-campus (228,000) and 5.0% cross-campus electives (12,000).
      - Unique (student_campus, sid, cid, semester) keys.
    """
    other_campuses = {
        "M": ["L", "F"],
        "L": ["M", "F"],
        "F": ["M", "L"],
    }
    fall_2026_counts: Counter = Counter()
    batch: List[dict] = []

    for idx, st in enumerate(students):
        sid = st["sid"]
        st_campus = st["campus"]
        local_pool = courses_by_campus[st_campus]

        # Exactly 2 out of every 5 students (40%) take 1 cross-campus elective out of 8 courses:
        # 0.40 * (1/8) = 0.0500 (exact 5.00% cross-campus overall and per campus!)
        has_cross_elective = (idx % 5) in (0, 2)
        local_needed = 7 if has_cross_elective else 8
        chosen_local = rng.sample(local_pool, local_needed)

        course_pairs: List[Tuple[str, str]] = [(cid, st_campus) for cid in chosen_local]
        if has_cross_elective:
            remote_campus = other_campuses[st_campus][idx % 2]
            remote_cid = rng.choice(courses_by_campus[remote_campus])
            course_pairs.append((remote_cid, remote_campus))

        # Assign 2 courses to each of the 4 semesters
        for e_idx, (cid, course_campus) in enumerate(course_pairs):
            semester = SEMESTERS[e_idx // 2]
            is_current = (semester == "Fall-2026")
            grade = "IP" if is_current else rng.choices(COMPLETED_GRADES, weights=GRADE_WEIGHTS, k=1)[0]
            if is_current:
                fall_2026_counts[cid] += 1

            batch.append({
                "sid": sid,
                "student_campus": st_campus,
                "cid": cid,
                "course_campus": course_campus,
                "semester": semester,
                "grade": grade,
                "is_cross_campus": (st_campus != course_campus),
                "is_benchmark": False,
                "updated_at": now_utc,
            })

            if len(batch) >= batch_size:
                yield batch, fall_2026_counts
                batch = []

    if batch:
        yield batch, fall_2026_counts


def insert_in_batches(collection, docs: List[dict], batch_size: int = 5000) -> None:
    for start in range(0, len(docs), batch_size):
        collection.insert_many(docs[start : start + batch_size], ordered=False)


def create_indexes(db) -> None:
    """
    Create indexes aligned with both single-node query efficiency AND Deliverable 2
    MongoDB Zone Sharding requirements (shard key as exact prefix of unique indexes).
    """
    # students: shard key {campus: 1, sid: 1}
    db.students.create_index([("campus", ASCENDING), ("sid", ASCENDING)], unique=True, name="uq_campus_sid")
    db.students.create_index([("sid", ASCENDING)], name="idx_sid")
    db.students.create_index([("campus", ASCENDING), ("cgpa", ASCENDING)], name="idx_campus_cgpa")
    db.students.create_index([("status", ASCENDING), ("program", ASCENDING)], name="idx_status_program")

    # courses: shard key {campus: 1, cid: 1}
    db.courses.create_index([("campus", ASCENDING), ("cid", ASCENDING)], unique=True, name="uq_campus_cid")
    db.courses.create_index([("cid", ASCENDING)], name="idx_cid")

    # enrollments: derived shard key {student_campus: 1, sid: 1}
    db.enrollments.create_index(
        [
            ("student_campus", ASCENDING),
            ("sid", ASCENDING),
            ("cid", ASCENDING),
            ("semester", ASCENDING),
        ],
        unique=True,
        name="uq_derived_pk",
    )
    db.enrollments.create_index([("cid", ASCENDING), ("semester", ASCENDING)], name="idx_cid_semester")
    db.enrollments.create_index([("is_benchmark", ASCENDING)], name="idx_is_benchmark")

    # faculty_public & faculty_payroll (Vertical Fragmentation on FID)
    db.faculty_public.create_index([("fid", ASCENDING)], unique=True, name="uq_faculty_pub_fid")
    db.faculty_public.create_index([("campus", ASCENDING), ("dept", ASCENDING)], name="idx_faculty_campus_dept")
    db.faculty_payroll.create_index([("fid", ASCENDING)], unique=True, name="uq_faculty_pay_fid")


def verify_dataset(db) -> None:
    """Verify exact cardinalities, fragmentation properties, and seat invariants."""
    counts = {
        "students": db.students.count_documents({}),
        "courses": db.courses.count_documents({}),
        "enrollments": db.enrollments.count_documents({}),
        "faculty_public": db.faculty_public.count_documents({}),
        "faculty_payroll": db.faculty_payroll.count_documents({}),
    }
    total_docs = sum(counts.values())

    print("\n=== Dataset Verification Summary ===")
    for name, c in counts.items():
        print(f"  {name:<18}: {c:>9,} documents")
    print(f"  {'TOTAL':<18}: {total_docs:>9,} documents (requirement >= 200,000)")

    # Campus horizontal fragmentation check (50 / 30 / 20)
    print("\n  Campus Distribution (Completeness & Disjointness Check):")
    for coll, field in [("students", "campus"), ("courses", "campus"), ("enrollments", "student_campus")]:
        agg = list(db[coll].aggregate([{"$group": {"_id": f"${field}", "n": {"$sum": 1}}}]))
        by_c = {row["_id"]: row["n"] for row in agg}
        invalid = set(by_c.keys()) - {"M", "L", "F"}
        assert not invalid, f"Invalid campus codes in {coll}: {invalid}"
        assert sum(by_c.values()) == counts[coll], f"Completeness failed for {coll}"
        print(
            f"    {coll:<13}: M={by_c.get('M', 0):>7,} | L={by_c.get('L', 0):>6,} | F={by_c.get('F', 0):>6,}"
        )

    # Local vs Cross-Campus enrollment ratio
    cross = db.enrollments.count_documents({"is_cross_campus": True})
    local = db.enrollments.count_documents({"is_cross_campus": False})
    cross_pct = (cross / counts["enrollments"]) * 100.0
    print(f"\n  Enrollment Locality : Local={local:,} ({100 - cross_pct:.2f}%), Cross-Campus={cross:,} ({cross_pct:.2f}%)")

    # Vertical fragmentation lossless reconstruction check
    joined = list(
        db.faculty_public.aggregate([
            {"$lookup": {"from": "faculty_payroll", "localField": "fid", "foreignField": "fid", "as": "pay"}},
            {"$match": {"pay": {"$size": 1}}},
            {"$count": "matched"},
        ])
    )
    matched = joined[0]["matched"] if joined else 0
    assert matched == TOTAL_FACULTY, f"Lossless join check failed: {matched} != {TOTAL_FACULTY}"
    print(f"  Vertical Join Check : {matched:,} / {TOTAL_FACULTY:,} faculty_public <-> faculty_payroll matched (100% lossless)")

    # Course capacity invariant check
    oversold = db.courses.count_documents({"$expr": {"$gt": ["$enrolled_seats", "$capacity"]}})
    assert oversold == 0, f"Course seat capacity violated on {oversold} courses!"
    assert total_docs >= 200_000, f"Total documents {total_docs} < 200,000!"
    print(f"  Seat Invariant Check: {oversold} oversold courses (PASS)")
    print("  ALL DATA VERIFICATION CHECKS PASSED!\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Riphah University reproducible MongoDB data generator")
    parser.add_argument("--uri", default=os.environ.get("MONGO_URI", "mongodb://localhost:27017"))
    parser.add_argument("--db", default=os.environ.get("MONGO_DB", "riphah_adbms"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--keep-collections",
        action="store_true",
        help="Clear documents with delete_many({}) instead of drop() (preserves sharding metadata in Deliverable 2)",
    )
    parser.add_argument("--batch-size", type=int, default=5000)
    args = parser.parse_args()

    t0 = time.perf_counter()
    print(f"Connecting to {args.uri} (database: {args.db}, seed: {args.seed})...")
    client = MongoClient(args.uri, serverSelectionTimeoutMS=15000)
    client.admin.command("ping")
    db = client[args.db]

    collections = ["students", "courses", "enrollments", "faculty_public", "faculty_payroll"]
    if args.keep_collections:
        print("Clearing existing documents (preserving sharded collection metadata)...")
        for coll in collections:
            db[coll].delete_many({})
    else:
        print("Dropping existing collections for a clean reproducible load...")
        for coll in collections:
            db[coll].drop()

    rng = random.Random(args.seed)
    now_utc = datetime.now(timezone.utc)

    print("Generating deterministic Riphah University dataset...")
    courses, courses_by_campus = generate_courses(rng)
    students, _ = generate_students(rng)
    faculty_public, faculty_payroll = generate_faculty(rng, now_utc)

    print("Creating indexes...")
    create_indexes(db)

    print(f"Inserting {len(students):,} students...")
    insert_in_batches(db.students, students, args.batch_size)

    print(f"Inserting {len(faculty_public):,} faculty_public and {len(faculty_payroll):,} faculty_payroll docs...")
    insert_in_batches(db.faculty_public, faculty_public, args.batch_size)
    insert_in_batches(db.faculty_payroll, faculty_payroll, args.batch_size)

    print(f"Generating & inserting {TOTAL_STUDENTS * ENROLLMENTS_PER_STUDENT:,} enrollments in batches of {args.batch_size:,}...")
    fall_2026_counts: Counter = Counter()
    inserted_enrollments = 0
    for batch, counts_ref in stream_enrollments(students, courses_by_campus, rng, now_utc, args.batch_size):
        db.enrollments.insert_many(batch, ordered=False)
        inserted_enrollments += len(batch)
        fall_2026_counts = counts_ref
        if inserted_enrollments % 60_000 == 0:
            print(f"  ... {inserted_enrollments:,} enrollments loaded")

    # Populate exact Fall-2026 enrolled seats and realistic registration capacity on courses
    for course in courses:
        initial = int(fall_2026_counts.get(course["cid"], 0))
        course["enrolled_seats"] = initial
        course["initial_enrolled_seats"] = initial
        # Generous capacity headroom so 60s high-concurrency benchmarks measure DB throughput cleanly,
        # while still enforcing real atomic seat-limit checks ($lt: [enrolled_seats, capacity]).
        course["capacity"] = initial + 1000

    print(f"Inserting {len(courses):,} courses with exact Fall-2026 seat counts...")
    insert_in_batches(db.courses, courses, args.batch_size)

    verify_dataset(db)
    elapsed = time.perf_counter() - t0
    print(f"Data generation and verification completed in {elapsed:.2f} seconds.")
    client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
