"""Restrict each disposable measurement process before loading any candidate code."""
import ctypes
import errno
import os


def isolate_process():
    libc = ctypes.CDLL(None, use_errno=True)
    # PR_SET_DUMPABLE prevents same-UID sibling inspection in the shared PID namespace.
    if libc.prctl(4, 0, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "prctl")
    lib = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    lib.seccomp_init.argtypes = (ctypes.c_uint32,)
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_release.argtypes = (ctypes.c_void_p,)
    lib.seccomp_rule_add.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint)
    lib.seccomp_syscall_resolve_name.argtypes = (ctypes.c_char_p,)
    lib.seccomp_load.argtypes = (ctypes.c_void_p,)
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise MemoryError("seccomp")
    try:
        # One single-threaded sample. The independent parallel safety trial exercises threads.
        denied = ("clone clone3 fork vfork execve execveat kill tkill tgkill pidfd_open "
                  "pidfd_send_signal pidfd_getfd ptrace process_vm_readv process_vm_writev "
                  "socket socketpair unshare setns mount umount2 io_uring_setup")
        for name in denied.split():
            nr = lib.seccomp_syscall_resolve_name(name.encode())
            if nr >= 0 and lib.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, nr, 0):
                raise RuntimeError("seccomp rule failed")
        if lib.seccomp_load(ctx):
            raise RuntimeError("seccomp load failed")
    finally:
        lib.seccomp_release(ctx)
