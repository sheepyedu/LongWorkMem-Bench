#!/bin/sh
# Start a dedicated local Docker daemon in a cgroup v2 leaf.
set -eu

root=/sys/fs/cgroup
leaf=${C11_DOCKERD_CGROUP:-c11-dockerd}
case "$leaf" in
  ''|.|..|*[!A-Za-z0-9_.-]*) echo 'Invalid C11_DOCKERD_CGROUP name' >&2; exit 1 ;;
esac
if [ "$(id -u)" -ne 0 ] || [ ! -f "$root/cgroup.controllers" ]; then
  echo 'Requires root and a writable unified cgroup v2 hierarchy' >&2
  exit 1
fi
if ! grep -qw memory "$root/cgroup.controllers"; then
  echo 'The root cgroup does not have the memory controller' >&2
  exit 1
fi
if ! grep -qw memory "$root/cgroup.subtree_control"; then
  printf '+memory\n' > "$root/cgroup.subtree_control"
fi
mkdir -p "$root/$leaf"
if [ -n "$(cat "$root/$leaf/cgroup.procs")" ]; then
  echo 'The requested daemon cgroup is already occupied' >&2
  exit 1
fi
if [ ! -e "$root/$leaf/memory.swap.max" ]; then
  echo 'The daemon cgroup has no memory.swap.max' >&2
  exit 1
fi
printf '%s\n' "$$" > "$root/$leaf/cgroup.procs"
exec dockerd "$@"
