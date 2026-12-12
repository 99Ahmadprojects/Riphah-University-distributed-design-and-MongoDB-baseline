#!/usr/bin/env python3
"""
Riphah International University — Automated MongoDB 7.0 Cluster Initializer
(Deliverable 2 & 3: 3 Campus-Aligned Shards x 3-Member Replica Sets + Config RS + Zone Sharding)

Steps performed idempotently:
  1. Wait for cfg + 9 shard members (sm1..3, sl1..3, sf1..3) to accept connections.
  2. Initiate Config Server RS (cfgrs) and 3-member shard Replica Sets (shardM_rs, shardL_rs, shardF_rs).
  3. Wait until every replica set elects a PRIMARY and all members reach PRIMARY/SECONDARY.
  4. Wait for mongos router and register all 3 shards with full 3-member seed lists.
  5. Enable sharding on 'riphah_adbms' with primaryShard='shardM_rs' so unsharded
     'faculty_payroll' is physically isolated exclusively on Main Campus (shardM_rs).
  6. Bind MongoDB Zones ('M' -> shardM_rs, 'L' -> shardL_rs, 'F' -> shardF_rs) and
     configure Zone-Aware Compound Shard Keys on students, courses, and enrollments
     BEFORE loading data so chunks pre-split cleanly onto each campus shard.
"""

from __future__ import annotations

import os
import sys
import time
from typing import List, Tuple

from bson.min_key import MinKey
from bson.max_key import MaxKey
from pymongo import ASCENDING, MongoClient
from pymongo.errors import OperationFailure, PyMongoError

DB_NAME = os.environ.get("MONGO_DB", "riphah_adbms")

CONFIG_RS = ("cfgrs", ["cfg:27017"], True)
SHARD_SETS = [
    ("shardM_rs", ["sm1:27017", "sm2:27017", "sm3:27017"], "M"),
    ("shardL_rs", ["sl1:27017", "sl2:27017", "sl3:27017"], "L"),
    ("shardF_rs", ["sf1:27017", "sf2:27017", "sf3:27017"], "F"),
]


def wait_for_host(host: str, timeout_s: int = 90) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        client = None
        try:
            client = MongoClient(f"mongodb://{host}", directConnection=True, serverSelectionTimeoutMS=2000)
            client.admin.command("ping")
            return
        except Exception:
            time.sleep(1.5)
        finally:
            if client:
                client.close()
    raise TimeoutError(f"Timed out waiting for MongoDB node {host}")


def ensure_replica_set(rs_name: str, hosts: List[str], is_configsvr: bool = False) -> None:
    """Initiate replica set if not already initiated, then wait for PRIMARY + healthy members."""
    for h in hosts:
        wait_for_host(h)

    primary_seed = hosts[0]
    client = MongoClient(f"mongodb://{primary_seed}", directConnection=True, serverSelectionTimeoutMS=5000)
    try:
        try:
            status = client.admin.command("replSetGetStatus")
            print(f"  [OK] Replica set '{rs_name}' already initialized (members={len(status.get('members', []))}).")
        except OperationFailure:
            cfg = {
                "_id": rs_name,
                "members": [{"_id": idx, "host": h} for idx, h in enumerate(hosts)],
            }
            if is_configsvr:
                cfg["configsvr"] = True
            res = client.admin.command("replSetInitiate", cfg)
            print(f"  [INIT] Initiated replica set '{rs_name}' -> ok={res.get('ok')}")
    finally:
        client.close()

    # Wait until 1 PRIMARY and all remaining members are SECONDARY
    deadline = time.time() + 90
    while time.time() < deadline:
        c = None
        try:
            c = MongoClient(f"mongodb://{primary_seed}", directConnection=True, serverSelectionTimeoutMS=3000)
            st = c.admin.command("replSetGetStatus")
            states = [m.get("stateStr") for m in st.get("members", [])]
            primaries = states.count("PRIMARY")
            secondaries = states.count("SECONDARY")
            if primaries == 1 and (primaries + secondaries) == len(hosts):
                summary = ", ".join(f"{m['name']}={m['stateStr']}" for m in st["members"])
                print(f"  [READY] {rs_name}: {summary}")
                return
        except Exception:
            pass
        finally:
            if c:
                c.close()
        time.sleep(2.0)
    raise TimeoutError(f"Replica set '{rs_name}' did not reach healthy PRIMARY/SECONDARY state in time")


def wait_for_mongos(uri: str = "mongodb://mongos:27017", timeout_s: int = 90) -> MongoClient:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        c = None
        try:
            c = MongoClient(uri, serverSelectionTimeoutMS=3000)
            hello = c.admin.command("hello")
            if hello.get("msg") == "isdbgrid":
                print(f"  [READY] Connected to mongos router at {uri}")
                return c
        except Exception:
            if c:
                c.close()
            time.sleep(2.0)
    raise TimeoutError(f"mongos at {uri} did not become ready in time")


def configure_shards_and_zones(mongos: MongoClient) -> None:
    admin = mongos.admin
    existing_shards = {s["_id"] for s in admin.command("listShards").get("shards", [])}

    for rs_name, hosts, zone in SHARD_SETS:
        seed = f"{rs_name}/{','.join(hosts)}"
        if rs_name not in existing_shards:
            res = admin.command("addShard", seed)
            print(f"  [SHARD] Added shard {seed} -> ok={res.get('ok')}")
        else:
            print(f"  [OK] Shard '{rs_name}' already registered.")

        # Bind each shard to its Riphah Campus Zone ('M', 'L', 'F')
        admin.command("addShardToZone", rs_name, zone=zone)
        print(f"  [ZONE] Bound shard '{rs_name}' -> Zone '{zone}'")

    # Enable sharding on riphah_adbms with Main Campus (shardM_rs) as Primary Shard
    # Ensures unsharded 'faculty_payroll' lives PHYSICALLY ONLY on Main Campus!
    try:
        res = admin.command("enableSharding", DB_NAME, primaryShard="shardM_rs")
        print(f"  [DB] Enabled sharding on '{DB_NAME}' (primaryShard='shardM_rs') -> ok={res.get('ok')}")
    except OperationFailure as exc:
        if "already enabled" in str(exc).lower() or exc.code == 23:
            print(f"  [OK] Sharding already enabled on '{DB_NAME}'.")
        else:
            raise

    db = mongos[DB_NAME]

    # Pre-create shard-compatible unique indexes & shard collections with Campus Zones
    shard_specs: List[Tuple[str, str, str, bool]] = [
        # (collection, campus_field, id_field, unique_on_shard_key)
        ("students", "campus", "sid", True),
        ("courses", "campus", "cid", True),
        ("enrollments", "student_campus", "sid", False),
    ]

    for coll_name, c_field, id_field, is_unique_sk in shard_specs:
        ns = f"{DB_NAME}.{coll_name}"
        if is_unique_sk:
            idx_name = f"uq_{c_field}_{id_field}"
            db[coll_name].create_index([(c_field, ASCENDING), (id_field, ASCENDING)], unique=True, name=idx_name)
        else:
            # Derived fragmentation unique PK (student_campus, sid, cid, semester) has shard key as exact prefix!
            db[coll_name].create_index([(c_field, ASCENDING), (id_field, ASCENDING)], name=f"idx_sk_{c_field}_{id_field}")
            db[coll_name].create_index(
                [("student_campus", ASCENDING), ("sid", ASCENDING), ("cid", ASCENDING), ("semester", ASCENDING)],
                unique=True,
                name="uq_derived_pk",
            )

        try:
            admin.command(
                "shardCollection",
                ns,
                key={c_field: 1, id_field: 1},
                unique=is_unique_sk,
            )
            print(f"  [SHARDED] {ns} on {{{c_field}: 1, {id_field}: 1}} (unique={is_unique_sk})")
        except OperationFailure as exc:
            if "already sharded" in str(exc).lower() or exc.code == 23:
                print(f"  [OK] {ns} already sharded.")
            else:
                raise

        # Define CONTIGUOUS, gap-free Campus Zone Key Ranges BEFORE data load!
        # BSON string sort order: "F" < "L" < "M".
        # Using contiguous half-open bounds [MinKey, "L") -> F, ["L", "M") -> L, ["M", MaxKey) -> M
        # eliminates empty boundary gap chunks so prefix queries like {campus: "L", cgpa: {$lt: 2.0}}
        # route strictly to a SINGLE shard (100% fragment pruning, zero scatter-gather)!
        contiguous_zone_bounds = [
            ("F", {c_field: MinKey(), id_field: MinKey()}, {c_field: "L", id_field: MinKey()}),
            ("L", {c_field: "L", id_field: MinKey()}, {c_field: "M", id_field: MinKey()}),
            ("M", {c_field: "M", id_field: MinKey()}, {c_field: MaxKey(), id_field: MaxKey()}),
        ]
        for zone, z_min, z_max in contiguous_zone_bounds:
            admin.command(
                "updateZoneKeyRange",
                ns,
                min=z_min,
                max=z_max,
                zone=zone,
            )
        # Immediately place the empty Zone F & Zone L chunks onto their target shards BEFORE data load
        # so zero chunk migrations (and zero deferred orphan documents) occur during bulk insert!
        for target_shard, sample_key in [
            ("shardF_rs", {c_field: "F", id_field: MinKey()}),
            ("shardL_rs", {c_field: "L", id_field: MinKey()}),
        ]:
            try:
                admin.command("moveChunk", ns, find=sample_key, to=target_shard, _waitForDelete=True)
            except OperationFailure as exc:
                if "already on" not in str(exc).lower():
                    print(f"  [NOTE] moveChunk {ns}->{target_shard}: {exc}")
        print(f"  [ZONES] Configured contiguous gap-free Zones F/L/M ranges & pre-placed chunks on {ns}")

    # Wait briefly for chunk splits from zone ranges to settle
    time.sleep(3.0)
    print("\n=== Cluster Initialization & Zone Sharding Complete ===")


def main() -> int:
    phase = sys.argv[1] if len(sys.argv) > 1 else "all"

    if phase in ("rs", "all"):
        print("\n[Phase 1] Initializing Config Server & 3x3 Shard Replica Sets...")
        ensure_replica_set(CONFIG_RS[0], CONFIG_RS[1], is_configsvr=True)
        for rs_name, hosts, _zone in SHARD_SETS:
            ensure_replica_set(rs_name, hosts, is_configsvr=False)

    if phase in ("sharding", "all"):
        print("\n[Phase 2] Registering Shards & Configuring Campus Zone Sharding via mongos...")
        mongos = wait_for_mongos()
        try:
            configure_shards_and_zones(mongos)
        finally:
            mongos.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
