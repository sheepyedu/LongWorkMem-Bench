# Repairing a live dispatch

The amendment preserves opportunity identities in the previous dispatch. Locked packet manifests identify precisely what the duty controller has committed. Already captured data may still need a future downlink; dropping that downlink can fill the store during the next locked capture.

```sh
python3 tools/inspect_plan.py incumbent MISSION PLAN --object 0
```

Reconstruct the previous state at the incident boundary. Check the remaining deliveries from already captured lots before trying a new urgent acquisition.
