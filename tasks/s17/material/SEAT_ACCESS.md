# Checking access and reading the ledger

A train can carry a rider only if an assigned passenger service and its onward connections can reach the rider's destination. A branch can retain its own trains after the connecting line loses its cars. Before moving a line's last assigned train, use `preview_network` with the planned `orders` and `"access_from":["S14"]` or another open origin. `passenger_access.destinations` lists the stops reachable on the draft timetable, including transfers. `trains_without_track_access` lists assigned vehicles unable to reach any track on their pattern from their current position or in-progress leg. This check uses current track and patterns. A listed destination may still need more seats than the timetable offers.

Divide an `overload_half_person_minutes` or `outside_half_person_minutes` value by two for person-minutes. A slice's `completed` value includes arrivals from earlier slices. Use the open board for the current number of stations. Treat zero faults and zero crowding as separate observations.

A gate that re-trips at the moment its previous closure expires extends the same continuous outage. The operating ledger records each trigger and its next scheduled reopening.
