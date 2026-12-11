# Local cgroup v2 Docker for OrbitCraft

OrbitCraft's participant isolation check requires Docker to retain `--memory 1g --memory-swap 1g`, meaning a 1 GiB memory limit with no swap. Some Docker versions incorrectly report that swap limits are unavailable when `dockerd` itself starts in the root of a cgroup v2 hierarchy, because the root does not expose `memory.swap.max`. Docker can then record `MemorySwap=-1`, and the original isolation check correctly rejects the seat. See [Moby issue 51480](https://github.com/moby/moby/issues/51480).

On a dedicated Linux host or disposable guest with a unified, writable cgroup v2 hierarchy, `dockerd-cgroup-v2.sh` enables the memory controller in the root subtree if necessary, starts `dockerd` in an unoccupied leaf, and forwards its arguments unchanged. It does not install Docker, choose a storage driver, configure networking, or alter an existing daemon. Run it only as the operator responsible for that hierarchy; use a separate socket and Docker data root if another daemon is present. A service manager that starts Docker in its own cgroup is another option.

For example, on an isolated guest without an existing daemon:

```sh
sudo scripts/c11/dockerd-cgroup-v2.sh \
  --host=unix:///run/docker.sock --storage-driver=overlay2 \
  --iptables=false --ip6tables=false --bridge=none \
  --ip-forward=false --ip-masq=false
```

Set `C11_DOCKERD_CGROUP` to a different simple leaf name when needed. Before qualification, check `docker info` reports cgroup version 2 and swap limit support. Then start an offline test container using the seat image with `--cpus 1 --memory 1g --memory-swap 1g`, inspect its Docker configuration, and read the actual `memory.max` and `memory.swap.max` from its cgroup. The Docker values must both be 1073741824, while the kernel values must be 1073741824 and 0 respectively. The cgroup directory is obtained from the container process's `/proc/PID/cgroup` on the same Docker host. Remove the test container after checking.

This repairs environment detection only. It does not replace OrbitCraft's original material checks, controls, admission, profiler, or timing qualification. A VM or emulated CPU must pass the original controls before it can be treated as an eligible measurement host.
