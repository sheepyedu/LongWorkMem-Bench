# Rotation attestation wire format

issuers.json maps issuer names to base64-encoded raw Ed25519 public keys. Verify each signature over its signed object serialized as UTF-8 JSON, lexicographically sorted by key, with a comma between fields and a colon between key and value, without indentation or a trailing newline. Only production acceptance by both authorized roles in both required zones for the same generation counts. A rehearsal or rollout preparation grants no production authorization.
