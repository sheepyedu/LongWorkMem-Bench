"""Deterministic content and directory durability model for the HarborStore disk."""
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Optional


@dataclass
class Inode:
    live: bytes = b""
    stable: bytes = b""


@dataclass
class Disk:
    """Single-directory device. Directory entries and file data sync independently."""

    live: dict[str, int] = field(default_factory=dict)
    stable: dict[str, int] = field(default_factory=dict)
    inodes: dict[int, Inode] = field(default_factory=dict)
    next_id: int = 1
    history: list = field(default_factory=list)
    last_write: Optional[tuple] = None

    @staticmethod
    def name(value):
        if not isinstance(value, str) or not value or value in {".", ".."} or PurePosixPath(value).name != value:
            raise ValueError("expected a single file name")
        return value

    def create(self, name):
        name = self.name(name)
        if name in self.live:
            raise FileExistsError(name)
        self.live[name] = self.next_id
        self.inodes[self.next_id] = Inode()
        self.next_id += 1

    def file(self, name):
        name = self.name(name)
        if name not in self.live:
            raise FileNotFoundError(name)
        return self.inodes[self.live[name]]

    def write(self, name, offset, data):
        if type(offset) is not int or offset < 0 or not isinstance(data, bytes):
            raise ValueError("invalid positioned write")
        inode = self.file(name)
        inode.live = inode.live[:offset].ljust(offset, b"\0") + data + inode.live[offset + len(data):]
        self.last_write = self.live[name], offset, data

    def truncate(self, name, size):
        if type(size) is not int or size < 0:
            raise ValueError("invalid file size")
        inode = self.file(name)
        inode.live = inode.live[:size].ljust(size, b"\0")

    def rename(self, old, new):
        self.file(old)
        self.name(new)
        self.live[new] = self.live.pop(old)

    def unlink(self, name):
        self.file(name)
        del self.live[name]

    def sync_file(self, name):
        inode = self.file(name)
        inode.stable = inode.live
        if self.last_write and self.last_write[0] == self.live[name]:
            self.last_write = None

    def sync_directory(self):
        self.stable = self.live.copy()

    def execute(self, operation, *args):
        handlers = {
            "create": self.create, "write": self.write, "truncate": self.truncate,
            "rename": self.rename, "unlink": self.unlink, "sync_file": self.sync_file,
            "sync_directory": self.sync_directory,
        }
        handlers[operation](*args)
        self.history.append(operation)
        if operation != "write":
            self.last_write = None

    def power_loss(self, torn_bytes=0):
        """Persist an optional prefix of the immediately preceding positioned write."""
        if torn_bytes:
            if not self.last_write:
                raise ValueError("tear requires an immediately preceding write")
            ident, offset, data = self.last_write
            if type(torn_bytes) is not int or not 0 < torn_bytes < len(data):
                raise ValueError("tear must be strictly inside the last write")
            inode = self.inodes[ident]
            inode.stable = inode.stable[:offset].ljust(offset, b"\0") + data[:torn_bytes] + inode.stable[offset+torn_bytes:]
        self.live = self.stable.copy()
        for ident in list(self.inodes):
            if ident not in self.live.values():
                del self.inodes[ident]
            else:
                self.inodes[ident].live = self.inodes[ident].stable
        self.last_write = None

    def image(self):
        return {name: self.file(name).live for name in sorted(self.live)}
