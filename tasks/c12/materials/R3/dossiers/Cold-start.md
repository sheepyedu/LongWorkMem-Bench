# Cold-start · receiving station record

An archive from a previous shift may be mapped before any live readings exist. Establish the lifetime of that mapping before returning a view into it. The file descriptor may close as soon as mapping succeeds. A second open creates an independent lifetime, even when the two paths identify the same ledger.
