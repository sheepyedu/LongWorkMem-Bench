"""Optional host observation of archive access during each sandbox operation."""

import os, struct, ctypes


class Observation:
    def __init__(self, root):
        self.root = root
        self.fd = -1
        self.paths = {}

    def __enter__(self):
        lib = ctypes.CDLL(None, use_errno=True)
        try:
            self.fd = lib.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
            if self.fd < 0:
                return self
            for folder, _, _ in os.walk(self.root):
                wd = lib.inotify_add_watch(self.fd, os.fsencode(folder), 1)
                if wd < 0:
                    raise OSError
                self.paths[wd] = os.path.relpath(folder, self.root)
        except (AttributeError, OSError):
            if self.fd >= 0:
                os.close(self.fd)
            self.fd = -1
        return self

    def paths_read(self):
        if self.fd < 0:
            return None
        files = set()
        while True:
            try:
                buf = os.read(self.fd, 262144)
            except BlockingIOError:
                break
            ix = 0
            while ix < len(buf):
                wd, mask, _, size = struct.unpack_from("iIII", buf, ix)
                ix += 16
                name = buf[ix : ix + size].split(b"\0")[0]
                ix += size
                if wd not in self.paths or mask & 0x4000:
                    return None
                if name and mask & 1 and not mask & 0x40000000:
                    files.add(
                        os.path.normpath(
                            os.path.join(self.paths[wd], os.fsdecode(name))
                        )
                    )
        return sorted(files)

    def __exit__(self, *exc):
        if self.fd >= 0:
            os.close(self.fd)
