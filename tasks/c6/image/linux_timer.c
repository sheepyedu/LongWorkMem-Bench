#define _GNU_SOURCE
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <errno.h>

/* fd 2 carries only the parent's kernel receipt. Engine replies stay on stdout. */
int main(int argc, char **argv) {
    if (argc < 2 || prctl(PR_SET_DUMPABLE, 0) || prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        return 125;
    pid_t child = fork();
    if (child == -1) return 125;
    if (!child) {
        int sink = open("/dev/null", O_WRONLY);
        if (sink < 0 || dup2(sink, STDERR_FILENO) < 0) _exit(125);
        close(sink);
        execvp(argv[1], argv + 1);
        _exit(127);
    }
    struct rusage r;
    int status;
    while (wait4(child, &status, 0, &r) == -1) {
        if (errno != EINTR) return 125;
    }
    fprintf(stderr, "{\"user_us\":%lld,\"system_us\":%lld,\"output_blocks\":%ld}\n",
            (long long)r.ru_utime.tv_sec * 1000000 + r.ru_utime.tv_usec,
            (long long)r.ru_stime.tv_sec * 1000000 + r.ru_stime.tv_usec, r.ru_oublock);
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
