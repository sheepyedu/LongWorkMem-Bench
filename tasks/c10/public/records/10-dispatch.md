# Dispatch interoperability note

The legacy callback reader partitions by merchant, including during rolling upgrades. Read only events after the supplied acknowledged sequence, in the order in which the merchant committed them. A crash between emission and acknowledgment can cause retransmission. Persist acknowledgment and deduplicate by financial event, while preserving the order and payload of the first delivery.
