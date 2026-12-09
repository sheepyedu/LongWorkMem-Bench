# Internal benchmark TLS renewal

A 24-hour certificate expired on the internal link shared by the queue, model gateway and archive receiver. The worker-side clients held their trust settings in memory. New connection attempts failed certificate validation until the endpoints and clients loaded the renewed certificate. The model server was a separate process.

## Hourly check

Run the probe for each TLS listener from its authorized worker host. Use the same hostname or IP address and trust file as the actual client.

```sh
python3 scripts/check_tls_expiry.py "$LINK_HOST" "$LINK_PORT" --cafile "$LINK_TRUST_PEM"
```

The probe completes a verified TLS handshake and closes the connection. It sends no application requests, credentials or payloads. A verified leaf includes a SHA256 fingerprint, UTC expiry and the remaining seconds. The default warning horizon is 7 days, including exactly 7 days remaining. Use `--warn-days` to change it.

| Status | Exit code | Meaning |
| --- | ---: | --- |
| `ok` | 0 | Verified leaf is outside the warning horizon. |
| `expiring` | 1 | Verified leaf is inside the warning horizon. |
| `expired` | 2 | TLS rejects the certificate chain as expired, or the verified leaf expired by the time it was inspected. |
| `offline` | 2 | The connection could not be completed. |
| `verification_error` | 2 | The trust file or TLS validation failed for another reason. |

A failed verification does not supply trusted certificate metadata. Record the failure and use the authenticated management route to inspect the certificate on disk.

## Renew within the existing trust boundary

1. Record the verified certificate fingerprint and expiry, listener identities, active lease ownership and archive progress. Preserve original archives and partial results with their checksums. Reconcile a suspected stale lease against the authoritative queue and exact worker identity before releasing or reassigning it.
2. Stage the renewal on the service host. Verify its chain, validity, expected SAN and public-key match to the authorized server key. Copy only the public certificate or trust anchor to clients over the existing authenticated management connection and compare its SHA256. Keep the previous certificate, launcher and queue recovery evidence for rollback.
3. Coordinate the switch so each TLS listener and each long-lived client loads its new TLS context. Protect in-flight work and preserve the existing queue identity and leases. A self-signed renewal can fail against an already loaded old pin even with the same key. Keep hostname and chain verification enabled throughout.
4. From the worker host, verify the new served fingerprints and expiry. Confirm read-only gateway and receiver checks using the existing authentication and verify a request without authentication is rejected. Confirm original worker or replacement lease identities and archive progress before resuming dispatch. Keep provider tests free of inference requests.
5. Record the UTC change time, deployed fingerprint, new expiry, listener identities, authentic check outcomes, queue or lease reconciliation, and archive custody. Restore the saved launcher and last valid trusted certificate if rollback is needed. If the previous certificate has expired, use a verified renewal to restore secure communication.
