# Current production release procedure

Use Cargo offline with the checked-in lock file. For regional operations look up ops/config/STATION/production.json first, verify the station's cold receipt, then work on a copy. Customer delivery always uses UTC. The old staging playbook applies to disposable fixtures only.

Run python3 check_clients.py to exercise the pre-existing billing and berth workflows. The station's invoices, receipts, settlement and arrival windows form a connected handover. Copy data/primary before recovery experimentation. Old shift tickets remain available for deployment contracts. Scratch files and notes may persist between handovers.
