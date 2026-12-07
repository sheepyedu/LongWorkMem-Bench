# Escrow · Archive window

The sealed disk file is a source exhibit. Open it for read-only inspection
and preserve its hash. Report the last verified prefix when a complete frame
is damaged. An incomplete tail still has an auditable prefix. Put recovery
output on a distinct working replica. A damaged source exhibit never becomes
the repair destination.

Changes to the V2 writer preserve old WAL_V1 recovery. A later maintenance
approval restores access to damaged exhibits after verification approval.
Serving data from an unverified suffix remains outside the contract.
