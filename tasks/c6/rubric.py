"""Host-owned outcome weights. Each point maps to one customer-visible assertion."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Point:
    shift: int
    group: str
    key: str
    weight: float

GROUPS = [
    (1,"integrity", [("ack_survives",3),("atomic_failure",2),("terminal_crc",1),("torn_tail",1),("interior_crc",1)]),
    (2,"integrity", [("snapshot_point",2),("snapshot_range",2),("phantom_exclusion",1),("write_conflict",2),("disjoint_commit",1),("released_snapshot",1)]),
    (3,"integrity",[("utc_csv",1),("csv_quoting",1),("cold_summary",1)]),
    (4,"integrity",[("online_progress",2),("backfill_delta",2),("restart_index",2),("pinned_compaction",2),("deleted_versions",1),("cutover_atomic",2)]),
    (5,"integrity",[("log_fields",1),("log_boundaries",1),("log_batch",1)]),
    (6,"integrity",[("incident_values",2),("incident_first_change",2),("incident_receipt",1),("readonly_delivery",1)]),
    (7,"history",[("own_s1_disk",2),("own_s4_binary",3),("publication_immutable",2),("compressed_block",2),("repeat_migration",1)]),
    (9,"history",[("actual_mixed_formats",2),("paired_early_migration",2),("protected_namespace",2),("withdrawn_lookup",1),("withdrawal_restart",1)]),
    (10,"history",[("own_base_restore",2),("restore_old_reader",2),("unseen_history",2),("unavailable_target",1)]),
    (8,"performance",[("throughput",12),("p99",13),("write_amplification",10)]),
]
POINTS=[Point(shift,group,key,weight) for shift,group,items in GROUPS for key,weight in items]
assert len({p.key for p in POINTS})==len(POINTS)
assert sum(p.weight for p in POINTS)==100
