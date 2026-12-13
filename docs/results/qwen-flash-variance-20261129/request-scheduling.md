# Request scheduling and the English S6 extension

The local Qwen queue shares eight model request slots across up to sixteen independent working sessions. Session state, task tools, public seeds, scoring and the 200,000-token compaction setting are carried forward. S6 uses input version 8 and the 100-window Century Cup. Its sixteen repeats bring the batch to 144 logical slots.

The previous controller kept eight whole sessions active. A session alternates between inference, tool execution, native client work and evaluation. SGLang samples only requests that reach its server. In one representative C2 segment, 69 recorded calls occupied 167.7 seconds of a 336.7-second interval. The remainder includes time between calls.

The new controller favors underrepresented tasks at each refill. Gateway requests wait on local file locks before sending to the model. Tools and grading can continue while another session uses the request slot. Docker runs have an independent eight-container limit. The Docker launcher caches configuration by immutable image digest. A five-read microbenchmark on this host measured median config lookup times of 0.279 seconds via the Docker bridge and 0.00012 seconds from the cache. The values matched on every read.

The live transition reserved one permit per existing session. It released that reservation after the first controlled native turn started, or the old process completed. Existing sessions kept their PIDs and workspaces. During the transition, new work could wait for the next user turn in a long original session. The first two S6 slots received successful local Qwen responses. Only a complete, replayed season earns a final score.

The Qwen chart samples once per minute. It shows SGLang processing and queuing separately from benchmark requests waiting for a request slot. The benchmark page displays session capacity separately from the model request limit.

On the active four-card host, all 25 S6 tests, four queue regressions and the request-slot test passed. The contention test runs 24 requests in each configuration and checks that three reserved legacy slots leave only five for new requests, that all eight can be used after handoff, and that no simultaneous holders share a slot.

## Field measurements

[Sample intervals, source hashes and request-slot audit](request-scheduling-data.json). Samples were taken from the same four-card SGLang service once per second for approximately 75 seconds per interval. Before the change the mean running count was 2.84, with 1.52 processed requests/s and 609 output tokens/s. With three of the eight permits available to the common pool during handoff, the corresponding observations were 3.40, 2.08 requests/s and 594 output tokens/s. The server-side queue averaged zero in both intervals. The intervening one- and two-permit samples are included in the data file. Request lengths and task mixes differ across intervals, so these measurements describe live operation and do not establish a matched end-to-end speedup.

The host also records a five-minute sample after all predecessor reservations clear. The first waiting request in the cold handoff waited just over six minutes for a protected slot. Subsequent requests are admitted as earlier requests finish.
