"""Create C13 role-specific OCI configurations for a daemonless CPU host."""
from pathlib import Path

ROLE_UID = {"agent": 62231, "verifier": 62232, "sidecar": 62233}


def config(role, rootfs, argv, mounts, *, address_limit, agent_proxy=False):
    if role not in ROLE_UID or not argv or address_limit <= 0:
        raise ValueError("Invalid role, command or address limit")
    writable = {"/workspace/build", "/workspace/scratch"}
    allowed = writable | {"/workspace/submission"}
    if role == "agent":
        writable |= {"/workspace/submission", "/workspace/final_receipt.json"}
        allowed |= writable | {"/workspace", "/run/sql-desk"}
    elif role == "verifier":
        allowed.update({"/workspace/inbox","/run/sql-desk"})
    linux_mounts = [
        {"destination": "/dev", "type": "tmpfs", "source": "tmpfs",
         "options": ["nosuid", "noexec", "mode=755", "size=1m"]},
        {"destination": "/tmp", "type": "tmpfs", "source": "tmpfs",
         "options": ["nosuid", "nodev", "mode=1777"]},
    ]
    if role == "sidecar" and mounts:
        raise ValueError("Sidecar does not accept host mounts")
    for device in ("null", "zero", "random", "urandom"):
        path = f"/dev/{device}"
        linux_mounts.append({"destination": path, "source": path, "type": "bind",
                             "options": ["bind", "nosuid", "noexec"]})
    for destination, source in sorted(mounts.items()):
        if destination not in allowed:
            raise ValueError(f"Unavailable {role} mount: {destination}")
        linux_mounts.append({"destination": destination, "type": "bind",
                             "source": str(Path(source).resolve(strict=True)),
                             "options": ["bind", "rw" if destination in writable else "ro",
                                         "nosuid", "nodev"]})
    env = ["PATH=/usr/local/bin:/usr/bin:/bin", "LC_ALL=C.UTF-8", "HOME=/tmp",
           "OMP_NUM_THREADS=1", "PYTHONDONTWRITEBYTECODE=1"]
    if role == "agent":
        env.append("PYTHONPATH=/workspace/sqlglot_baseline:/workspace/upstream_tests")
    if role == "agent" and agent_proxy:
        for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "PIP_CERT"):
            env.append(f"{name}=/run/sql-desk/ca-bundle.pem")
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            env.append(f"{name}=http://127.0.0.1:3128")
    if role == "sidecar":
        env.extend(["PYTHONPATH=/opt/c13-sidecar", "OPENBLAS_NUM_THREADS=1"])
    mapping = [{"containerID": 1000, "hostID": ROLE_UID[role], "size": 1}]
    return {
        "ociVersion": "1.0.2", "hostname": f"sql-desk-{role}",
        "root": {"path": str(Path(rootfs).resolve(strict=True)), "readonly": True},
        "process": {"terminal": False, "user": {"uid": 1000, "gid": 1000}, "args": argv,
                    "cwd": "/workspace", "env": env, "noNewPrivileges": True,
                    "capabilities": {k: [] for k in ("bounding", "effective", "inheritable",
                                                     "permitted", "ambient")},
                    "rlimits": [{"type": "RLIMIT_AS", "soft": address_limit, "hard": address_limit},
                                {"type": "RLIMIT_CORE", "soft": 0, "hard": 0}]},
        "mounts": linux_mounts,
        "linux": {"namespaces": [{"type": n} for n in ("user", "network", "pid", "ipc", "mount", "uts")],
                  "uidMappings": mapping, "gidMappings": mapping},
    }
