# Native ARM benchmark relay

The C7, C9 and C10 operators can serve one benchmark trial through a restricted SSH forward. Each trial uses its own server identity and enrolled runner key. The SSH service permits a single loopback destination. The HTTP handler serves the readiness probe, the matching Qwen chat endpoint, and the validated trial receipt.

The controller opens a new raw TCP lease before the current one expires. Its authenticated probe advertises the next address. The runner verifies the new port through the same pinned SSH host key before switching. Existing sockets continue on their original connection. Controller telemetry contains HTTP status counts and byte totals. A RankLab worker can also send its current phase and bounded receipt counts over the same authenticated connection.

Start the controller with a private directory containing an ephemeral `provider.key`. It writes the public endpoint description and host key. Enroll the ephemeral `runner.pub` from the intended verified workflow run. Start the runner proxy with the endpoint description, the enrolled runner private key, and the pinned known-hosts file.

```sh
python3 pinggy_lease.py /path/to/private-trial --task C7 --trial trial-01 --model-port 18701
python3 lease_proxy.py --address address.json --key runner.key \
    --known-hosts pinned-known-hosts --host-key-alias ranklab-controller --listen-port 18780
```

Run local checks with `python3 -m unittest -v test_lease_proxy`. An end-to-end synthetic test also exercised overlapping Pinggy leases with encrypted SSH, two application requests, and an in-flight request crossing the renewal.
