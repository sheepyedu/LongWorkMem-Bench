# Partner conformance · revision 1

Return JSON envelope fields payload and signature. Sign UTF-8 canonical JSON of the payload (sorted keys, compact separators, literal Unicode). The test partner uses HMAC-SHA256 with the fixture key civil-fixture-contract-v1. Preserve JSON null, false, zero and unrecognized extension fields exactly. The sequence starts at one for each tenant and merchant. A retry preserves the accepted payload and signature.
