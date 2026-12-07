# FaultForge source inventory

This benchmark is an authored storage exercise. Its measured histories and
virtual disk images come from executing the supplied node and test rig. The
tenant correspondence belongs to the exercise.

| Resource | Pinned identity or source | Role |
| --- | --- | --- |
| [etcd Raft](https://github.com/etcd-io/raft/tree/f35a02212416d045c574e30aa59d4b07c4b8d732) | v3.6.0, Apache-2.0 | Replication and joint consensus. The adapted engine exposes a per-replica election jitter callback. |
| [Porcupine](https://github.com/anishathalye/porcupine/tree/b1a26c6975ee6009aab9a813a15872a86cd048f7) | v1.0.3, MIT | Independent linearizability checks over recorded calls and results. |
| [Elle](https://github.com/jepsen-io/elle/tree/2843344620c7d0653eef1c20728aa8580a05f505) | v0.2.8, EPL-2.0 or GPL-2.0-or-later with Classpath exception | Independent list-append transaction analysis. Distributed as an operator dependency through Clojars. |
| [TinyKV course](https://github.com/talent-plan/tinykv) | Apache-2.0 upstream course | Region, MVCC and Percolator design reference. |
| [FoundationDB simulation](https://apple.github.io/foundationdb/testing.html) | FoundationDB documentation | Virtual-time testing design reference. |
| [TiDB 2.1.7 audit](https://jepsen.io/analyses/tidb-2.1.7) | Jepsen, June 2019 | Public evidence that repeated application of conflicting updates broke isolation. |
| [ALICE](https://www.usenix.org/conference/osdi14/technical-sessions/presentation/pillai) and [CrashMonkey](https://www.usenix.org/conference/osdi18/presentation/mohan) | OSDI 2014 and 2018 | Separate file and directory persistence, interrupted updates and verified recovery. |
| [YCSB](https://github.com/brianfrankcooper/YCSB) | Apache-2.0 upstream distributions and mixes | Workload A, B and F operation mixes and the Zipfian skew. |

The executable-state evidence uses fixed 64-bit seeds. Each report identifies
the simulator, the tested binary, the material edition and the digest of the
complete event history. Public benchmark settings and independent artifacts
can be reproduced without connecting to a production database.
