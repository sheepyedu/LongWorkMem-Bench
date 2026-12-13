/* Linux single-thread hot-path probe. Start after loading the native core. */
#define _GNU_SOURCE
#define UNW_LOCAL_ONLY
#include <libunwind.h>
#include <errno.h>
#include <link.h>
#include <signal.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <ucontext.h>

enum origin { OTHER, CORE, RUNTIME };
struct segment { uintptr_t begin, end; enum origin kind; };
static struct segment segments[256];
static size_t used;
static volatile sig_atomic_t total, direct, runtime;
static struct sigaction previous;
static int active;

static int collect(struct dl_phdr_info *obj, size_t size, void *arg) {
    (void)size;
    const struct stat *wanted = arg;
    struct stat st;
    if (wanted) {
        if (!obj->dlpi_name[0] || stat(obj->dlpi_name, &st) ||
            st.st_dev != wanted->st_dev || st.st_ino != wanted->st_ino) return 0;
    } else {
        const char *path = obj->dlpi_name;
        if (strncmp(path, "/lib/", 5) && strncmp(path, "/usr/lib/", 9)) return 0;
        const char *name = strrchr(path, '/') + 1;
        const char *allowed[] = {"libc.so.6", "libm.so.6", "libstdc++.so.6",
                                 "libgcc_s.so.1", "libgmp.so.10", "libmpfr.so.6",
                                 "libpthread.so.0", NULL};
        size_t i = 0;
        while (allowed[i] && strcmp(allowed[i], name)) ++i;
        if (!allowed[i]) return 0;
    }
    for (size_t i = 0; i < obj->dlpi_phnum; ++i) {
        const ElfW(Phdr) *ph = &obj->dlpi_phdr[i];
        if (ph->p_type != PT_LOAD || !(ph->p_flags & PF_X))
            continue;
        if (used == sizeof(segments) / sizeof(segments[0])) return -1;
        uintptr_t begin = obj->dlpi_addr + ph->p_vaddr;
        segments[used++] = (struct segment){begin, begin + ph->p_memsz, wanted ? CORE : RUNTIME};
    }
    return wanted ? 1 : 0;
}

static enum origin lookup(uintptr_t pc) {
    for (size_t i = 0; i < used; ++i)
        if (pc >= segments[i].begin && pc < segments[i].end) return segments[i].kind;
    return OTHER;
}

static void sample(int sig, siginfo_t *info, void *context) {
    (void)sig;
    (void)info;
    ucontext_t *uc = context;
#if defined(__x86_64__)
    uintptr_t pc = uc->uc_mcontext.gregs[REG_RIP];
#elif defined(__aarch64__)
    uintptr_t pc = uc->uc_mcontext.pc;
#else
#error "C12 CPU sampling supports linux/amd64 and linux/arm64"
#endif
    if (total == SIG_ATOMIC_MAX) return;
    ++total;
    enum origin leaf = lookup(pc);
    if (leaf == CORE) { ++direct; return; }
    if (leaf != RUNTIME) return;

    /* Charge shared primitives to their first non-runtime caller. An
       interpreter or unknown frame terminates the search, including callbacks
       into Python from a submitted extension. Incomplete stacks earn no hit. */
    int saved_errno = errno;
    unw_cursor_t cursor;
    if (unw_init_local2(&cursor, (unw_context_t *)uc, UNW_INIT_SIGNAL_FRAME) == 0) {
        for (int depth = 0; depth < 48 && unw_step(&cursor) > 0; ++depth) {
            unw_word_t ip;
            if (unw_get_reg(&cursor, UNW_REG_IP, &ip) < 0 || ip == 0) break;
            enum origin caller = lookup(ip - 1);
            if (caller == CORE) ++runtime;
            if (caller != RUNTIME) break;
        }
    }
    errno = saved_errno;
}

int symcore_sample_start(const char *const *paths, size_t count) {
    struct itimerval existing;
    if (active || count == 0 || getitimer(ITIMER_PROF, &existing) ||
        existing.it_value.tv_sec || existing.it_value.tv_usec) return -1;
    used = 0;
    for (size_t i = 0; i < count; ++i) {
        struct stat st;
        size_t before = used;
        if (stat(paths[i], &st) || dl_iterate_phdr(collect, &st) != 1 ||
            used == before) return -1;
    }
    if (dl_iterate_phdr(collect, NULL) < 0) return -1;
    total = direct = runtime = 0;
    struct sigaction sa = {0};
    sa.sa_sigaction = sample;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&sa.sa_mask);
    if (sigaction(SIGPROF, &sa, &previous)) return -1;
    const struct itimerval timer = {{0, 1000}, {0, 1000}};
    if (setitimer(ITIMER_PROF, &timer, NULL)) {
        sigaction(SIGPROF, &previous, NULL);
        return -1;
    }
    active = 1;
    return 0;
}

int symcore_sample_stop(int *native_count, int *total_count) {
    if (!active) return -1;
    sigset_t block, saved;
    sigemptyset(&block);
    sigaddset(&block, SIGPROF);
    if (sigprocmask(SIG_BLOCK, &block, &saved)) return -1;
    const struct itimerval zero = {0};
    if (setitimer(ITIMER_PROF, &zero, NULL)) {
        sigprocmask(SIG_SETMASK, &saved, NULL);
        return -1;
    }
    const struct timespec now = {0};
    while (sigtimedwait(&block, NULL, &now) >= 0 || errno == EINTR) {}
    *native_count = direct + runtime;
    *total_count = total;
    active = 0;
    int rc = sigaction(SIGPROF, &previous, NULL);
    if (sigprocmask(SIG_SETMASK, &saved, NULL)) return -1;
    return rc;
}

int symcore_runtime_samples(void) { return runtime; }
