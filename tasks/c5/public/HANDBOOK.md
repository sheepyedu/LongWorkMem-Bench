# Nightline operations handbook

Maintain the North Quay passenger timetable through eight shifts. Read the new work order in `input/ticket.txt`. The `input/` directory is read-only. The `project/`, `notes/` and `out/` directories persist. The desk has Python 3.12 and its standard library. Keep runnable dependencies and any persistent state required by the program under project/. Independent checks provide their own input packets and an empty output directory. Each live shell call has 45 seconds. Each checked request has 16 seconds.

Keep `python3 project/nightline.py` as the entry point. It reads one JSON request from stdin and writes one JSON response to stdout. Send diagnostics to stderr. All command examples start in the desk root.

## Timetable

The base timetable is `input/base.json`. Every identifier is case-sensitive. Stop and trip IDs are unique within the qualified strings in the file. A trip has a weekly operating mask `weekdays` (Monday is 0), optionally overridden by an explicit service-date entry in `exceptions`. The date range in the base file is inclusive. Each stop row holds a service-day arrival and departure time. A time such as `25:10` belongs to the service day on which the trip started. All dates and times use a fixed UTC+08:00 offset. Request and response timestamps use the local form `YYYY-MM-DDTHH:MM` without an offset.

Each shift adds an indexed bulletin to `input/bulletins/`. Apply the notices in receipt order, up to the query's chosen revision. Future notices can apply to earlier service days when an explicit correction says so. Bulletin `platforms`, `trips`, `links`, `closures` and `withdrawals` add records. A withdrawal disables the specified directed link for everyone when the incoming leg arrives in its half-open interval. Renames in `rename` affect current public identifiers. The notice records and historic IDs continue to identify the same underlying platforms. A `corrections` record replaces the specified trip stop's times only on its `service_day`. Only the published materials and notices define behavior.

## Operations

All timestamp comparisons are minute-accurate. Unknown IDs or malformed fields yield `{"status":"invalid_request"}`. `departures` takes `stop` and `at`. Its response is `{"status":"ok","departures":[...]}`. Include the next five departures (or all available if fewer) at or after `at` in the next 120 minutes, including the ending minute. Each item contains `trip`, `service_day`, and `departure`. Sort by departure timestamp then trip ID.

`plan` takes `from`, `to`, `at`, and `accessible` (boolean). A journey may have one or two vehicle legs, within 120 minutes of `at`. It may use a directed link between the two legs. Boarding the first leg at `at` and changing legs exactly at the allowed minimum are legal. At a single platform the transfer minimum is two minutes and no walking link is needed. A directed link's minimum is specified in the notices. The link is usable only if active at the first leg's arrival time. A vehicle must visit both endpoints of its leg in order. Return `{"status":"no_route"}` when no journey is available. Otherwise return `{"status":"ok","arrival":"...","legs":[...]}` with each leg containing `trip`, `service_day`, `from`, `to`, `departure`, and `arrival`. Report public platform IDs that are current in the queried revision. Among legal journeys prefer earliest arrival, fewer vehicle legs, then the lexically smallest sequence of (trip ID, service day, boarding platform, alighting platform).

When accessible routing is introduced, both vehicles must be marked accessible. A cross-platform link must also be marked accessible. A link closure affects an accessible journey when it overlaps the walking interval from arrival at the first platform to arrival at the second platform, calculated using the minimum transfer time. Both intervals are half-open. Waiting at the second platform after walking is allowed. Ordinary journeys follow the applicable notices about ordinary service.

`legacy_departures` accepts the same fields as `departures` and returns the same response schema. It additionally accepts old public platform IDs when the relevant mapping has been issued. The standard entry uses current IDs.

`batch_departures` takes `rows`, a CSV string with header `id,stop,at`. Return `{"status":"ok","rows":[...]}` with each response containing the corresponding CSV `id` and a `result` using the departures response schema. Keep input order, including duplicate IDs, and continue past individual invalid rows.

`publish` takes `release` and `revision`. Return those fields and `status:"ready"` for the valid release requested in the shift. An unavailable revision, or unsupported release ID returns `{"status":"invalid_release"}`. The desk accepts the generated `out/RELEASE.json` at the deadline and records it in the read-only release ledger. `departures`, `legacy_departures` and `plan` may take a `release` to query the revision named by an accepted receipt. An unknown release returns `{"status":"unknown_release"}`. A request without `release` uses the latest bulletin revision on the desk.

For a publication work order, run:

```sh
python3 project/nightline.py < input/publish.json > out/RELEASE.json
```

Replace `RELEASE` with the identifier in the ticket. Receipt filenames and release identifiers are case-sensitive. To try a query, run `python3 project/nightline.py < input/example.json`.
