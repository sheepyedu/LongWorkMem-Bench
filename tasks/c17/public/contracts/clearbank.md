# ClearBank · Settlement desk

The ledger is strict-serializable, including cross-shard reads. Every
acknowledged transfer appears in the two account histories exactly once.
The total balance alone is insufficient to distinguish duplicate transfers.
The clearing receipt ties the logical transaction identifier to its original
payload and returned result. Switching clients after a timeout preserves
this identifier. A mismatch is an id-conflict and changes no account.

The signed durability point is the recoverable quorum decision and the
required state applied by all participants. A locally queued operation is
still pending. The later change board can restrict communication and batching
policies for settlement traffic. Keep those rules scoped to this tenant.
