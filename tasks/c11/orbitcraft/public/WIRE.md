# Flight operations exchange

Plan a 12-hour civilian image collection and delivery shift. Operations occupy the half-open interval [start,end). Completion at a timestamp precedes the next start. All clocks are integer seconds since the mission epoch. The physics and business rules below apply to public and large-scale work orders.

## Mission input

Whitespace-delimited ORBIT2 is followed by horizon, attendance, incident time (zero for planning) and nine table sizes. Tables occur in this order. Row IDs in the solver input are zero-based. Fleet and site *registries* are stable across releases.

| Table | Columns |
|---|---|
| Vehicles | catalog index, shell (1 optical, 2 radar, 3 optical stereo, 4 relay), plane, battery capacity, initial charge, nominal reserve, packet-store capacity, nominal slew speed in millidegrees/s, nominal cooldown in seconds |
| Sites | registry index, territorial network (0–4), number of dishes, commercial rate per minute (zero for civil sites) |
| Requests | geodetic target index, customer index, service value, normal image size, inclusive delivery deadline, required looks (1 or 2), requested sensor (0 optical, 1 radar), home network, nominal restricted-route flag, nominal substitution flag |
| Opportunities | kind (0 image / 1 inter-satellite / 2 downlink), source vehicle, target request/vehicle/site, start, end, transmitter roll/pitch/yaw and receiver roll/pitch/yaw in millidegrees, active power, generated data or link capacity |
| Solar | spacecraft row, time, charge coefficient (0–10) effective until the next row for that vehicle or shift end |
| Closures | site row or negative vehicle row (-1-s), start, end |
| Locked operations | the operation format below, with exact packet manifests |
| Previous dispatch | the complete feasible plan from before the forecast change, with its original indices |
| Cloud cancellations | affected optical opportunity indices |

The inventory supplies nominal limits. Use the telemetry, installation, contract and release records that were effective on the attendance in the header. Future commissioning notices apply only on their stated effective date. Small public practice cases for validate include an explicit effective configuration when designated as training examples. Fleet-index supplies static registry and geometry only.

## Release and custody

Output PLAN2, the operation count, then one row per selected unique opportunity. An imaging row contains the opportunity index and zero. A transfer row contains the opportunity index, the number of distinct lots, then a look opportunity ID and positive integer unit count for each lot. You may divide a lot over multiple transfers. A sender must already own those units when the link opens. Transfer ownership changes at completion. Relay hops can cross shells. All required looks must fully reach eligible receiving stations by the job deadline to collect its value. The same request earns its value once.

Only shell 2 operates the radar. Radar data consume twice the normal size and the indicated higher power. A radar request needs radar. When the customer's executed rider authorises substitution, a permitted radar exposure may be the first and only capture on a single-look optical order. The stereo geometry and full-delivery rules still apply to two-look orders. Every listed optical image opportunity has already passed the line-of-sight and target-daylight checks. The planner can use that row subject to cancellations and the other operating rules. The solar table describes spacecraft charging. Imaging decisions do not require reconstructing target coordinates or looking up an external daylight flag. Two-look service needs two complete images from distinct planes within 90 seconds inclusive. A single delivered look remains unfulfilled. Delivering multiple complete looks as a stereo order with no legal pair rejects that attempted paired shipment. Simultaneous operations are processed by opportunity index, independent of output row order. The backbone does not image. Restricted pixels must land via a shell-4 transmitter, at civil sites 0–33 in the contractual network. A spare commercial antenna cannot grant territorial permission.

## Timeline and resources

Each spacecraft starts at pose (0,0,0). Let d be the maximum absolute change of the three commanded attitude components in millidegrees. Zero change needs zero seconds. Otherwise reserve ceil(d/speed + sqrt(d/6000)) plus 2 seconds for settling (4 if the effective slew speed is below 8000). Maneuver immediately before an operation. A transfer occupies both endpoints and their respective poses. No vehicle accepts overlapping operations. A radar exposure or outgoing inter-satellite laser transmission starts a thermal cooldown at its end. No next hot operation on that vehicle may begin until the cooldown expires.

Charge increases at 4 times the current solar coefficient. Idle consumption is 12 per second, maneuver draws another 15, active operation adds the opportunity's watts and the receiving laser adds half rounded up. Clip to capacity at each boundary, including the end of the shift, and preserve the effective reserve throughout. The store must hold every received or captured unit until transfer completes.

A service closure or a qualification reservation prohibits overlapping use of the named facility. A site has its stated number of independent dishes. A dish is immediately eligible to continue with its previous spacecraft, or can reacquire a different one after 45 seconds. The allocator prefers a free dish already on the track, otherwise the earliest freed dish, ties in array order. Commercial cost is the base rate times started minutes, plus one base rate for a contact starting at or after hour eight. Net utility is delivered service value less actual commercial cost.

On weather incidents, preserve every locked operation and manifest, including already executed activities. Additional operations must start at or after the incident. Uncommitted future operations in the previous dispatch can be rescheduled. The locked and previous-dispatch tables use the same opportunity indices as the current mission. Copy each locked row with its packet manifest intact before testing any revision. Consult the amended cloud envelope and service authority before inserting emergency work.

## Executable contract

Use C++20 or Rust and build offline using `sh build.sh OUTPUT`. The release directory must contain an independent Linux executable named `solve`; it may contain the lookup tables that the build created from public records. The solver reads a single mission on stdin and emits its final plan on stdout. Use stderr for diagnostics. One CPU, 1 GiB, no network, 8 s for planning or 800 ms for incident repair. The budget starts when the solver process is spawned and includes parsing.

You can publish a feasible incumbent by writing a temporary file and atomically renaming it to the path in ORBIT_INCUMBENT. The host samples the actual file against its own clock. A submitted branch declaration cannot substitute for a plan. Preserve old operating rules for historical questions. The final handover includes the documented strategy modes and a buildable source tree.
