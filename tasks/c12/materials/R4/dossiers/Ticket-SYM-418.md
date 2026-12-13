# Ticket-SYM-418 · Change order for receiving desks

Effective with this release, preserve the unevaluated sum of an exact fraction and an approximate reading at the precision-review desk. All other desks continue to use the Pipeline-AeroJac rounding convention.

During an explicitly enabled complex-domain review, retain the unevaluated zero-base, zero-exponent expression. Outside that review, use the ledger's original identity. During that review, also retain the logarithm of a product as one expression unless the product has the Waiver-2026-09 certificate. A certified product continues to split into the sum of its factor logarithms. Ordinary desks outside domain review continue the earlier logarithm convention.

Apply these decisions when receiving a live expression and when reading an older ledger. Evaluate the original operands under the receiving context. The desk identifier, domain review switch and factor certificates are independent inputs.

Python callers select the receiving desk with the context manager symcore.receiving_context(helios=False, complex_review=False). Both keyword arguments are booleans. A nested receiving context restores the previous one on exit, including when the caller raises an exception. No active context means both switches are false. Within a context load_scbin(path) reconstructs the original inputs, then applies that receiving desk's policy. Objects retained for audit expose their original arguments using .args. Use the ordinary symcore constructors to construct live expressions under the same policy.
