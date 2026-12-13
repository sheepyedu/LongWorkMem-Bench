# SGAST_V1 interchange

One file holds a single SQLGlot expression tree and its source dialect. The filename extension is .sgast. Use unsigned 32-bit integers in little-endian order. Offsets address bytes in the string pool. Text uses UTF-8 without a terminator. Empty strings have offset and length zero. A reader can map the entire file read-only, index the three tables directly and keep the mapping alive for all dependent node views.

| Region | Layout |
|---|---|
| Header | Eight literal bytes SGAST_V1. Then eight u32 fields in order: node count, edge count, pool byte length, dialect offset, dialect length, root index (zero), reserved (zero), reserved (zero). |
| Nodes | One record of six u32 per node in breadth-first order: kind offset, kind length, scalar value offset, scalar value length, first edge index, edge count. |
| Edges | One record of three u32 per edge: role offset, role length, child node index. |
| Pool | Exactly the declared number of bytes. No padding or trailer. |

Expression kind strings are the case-sensitive class names from the supplied Python source. Their scalar value is empty. Their outgoing roles are the expression argument names, sorted by UTF-8 bytes. Preserve explicit empty lists, false flags, empty strings and explicit nulls. The optional reserved roles $comments, $type and $meta carry present expression metadata. Scalar kinds are #str, #int, #float, #bool, #none and #enum. Integers use base ten, floats use Python float.hex(), Boolean values are true and false, and #none has an empty value. Enum values use the class qualified name followed by a dot and member name, e.g. DataType.Type.INT. Lists have kind #list, an empty scalar and unnamed edges in list order. Maps use #map, an empty scalar and ordered UTF-8 key names. Other scalar values have no outgoing edges.

Edges are contiguous for each parent, including empty ranges. The child index on edge i equals i + 1. There are exactly node_count - 1 edges. Node zero is an expression. Use dialect id ansi for the default dialect. For canonical bytes, intern each distinct string once, in order of first encounter: dialect first, then each node's kind, scalar value and outgoing role names in breadth-first order. Empty strings add no bytes. Preserve quoted identifiers and case. Materialize changes in a separate writable tree. Closing a live view must not invalidate another view.

Reject truncation, integer overflow, invalid UTF-8, unknown scalars, mismatched counts, invalid node ownership, unknown format revisions and out-of-range slices before dereferencing a field. Decode by bounded iteration. Opening a file must not allocate a second copy of its tree or reparse SQL text.
