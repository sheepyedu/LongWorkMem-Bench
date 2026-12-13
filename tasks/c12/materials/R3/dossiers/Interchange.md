# Pipeline-AeroJac interchange, revision 1

A .scbin file contains one immutable ordered expression DAG. The root node is the last record. All scalar fields are unsigned little-endian 32-bit integers. Use byte offsets and read-only views into the mapping so that loading an archive does not require allocating a second copy of the DAG. A view owns a reference to its mapping until its last reader is released.

The header is 32 bytes. The first 16 bytes are ASCII SYMCORE_BIN_V1 followed by two zero bytes. Four integers follow: node count, edge count, text-pool byte length and reserved zero. The sections immediately follow in this order: fixed-size node records, edge indices, and UTF-8 text pool. The file ends at the end of the text pool. Each node record has six fields:

1. Head text offset in the pool.
2. Head byte length.
3. Payload text offset in the pool.
4. Payload byte length.
5. First edge index.
6. Number of ordered children.

Edges are zero-based indices of earlier nodes. Pool slices may be shared. Every node must be reachable from the root. Every range must be contained within its section; empty slices may start at the section end. Reject truncation, trailing data, invalid UTF-8, an empty head, cycles, and unrecognized versions before exposing an expression.

The head names the constructor, for example Integer, Rational, Float, Symbol, Add, Mul, Pow, log, or Matrix. A leaf has zero children. Integer payloads use signed decimal, Rational uses a signed numerator and positive denominator separated by a slash, and Float uses sign, absolute mantissa, binary exponent and precision in bits separated by commas. Its value is (-1)^sign times mantissa times two raised to the exponent. Symbol payloads are JSON objects with a name and an assumptions object; missing predicates are unknown. Matrix uses a payload of rows,columns and row-major children. Other operations have empty payloads and ordered operands. Preserve operand order and operand precision before context-sensitive folding. The file stores original inputs; receiving-desk policy is supplied at load/evaluation time.
