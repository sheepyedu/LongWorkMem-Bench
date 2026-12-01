/* Offline participant entrypoint: bounded newline-delimited MCP over one local socket. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <sys/resource.h>

static int isolation_probe(void) {
    struct sockaddr_in peer = {.sin_family = AF_INET, .sin_port = htons(443)};
    inet_pton(AF_INET, "192.0.2.1", &peer.sin_addr);
    int fd = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
    int no_route = fd < 0 || (connect(fd, (struct sockaddr *)&peer, sizeof(peer)) < 0 &&
                                  (errno == ENETUNREACH || errno == EPERM || errno == EACCES));
    if (fd >= 0) close(fd);
    int marker = open("/link/test-write", O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (marker >= 0) { close(marker); unlink("/link/test-write"); return 3; }
    if (!no_route || access("/private/referee-canary", F_OK) == 0 ||
        access("/proc/1/root", F_OK) == 0 || access("/engine", F_OK) == 0 ||
        access("/bin/sh", F_OK) == 0 || getenv("OPENAI_API_KEY") || getenv("AFFORDABLE_ROUTER_API_KEY")) return 4;
    puts("{\"private_canary_absent\":true,\"no_proc_root\":true,\"no_shell\":true,\"no_route\":true,\"link_readonly\":true,\"credential_env_absent\":true}");
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--inspect") == 0) return isolation_probe();
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un addr = {.sun_family = AF_UNIX};
    strcpy(addr.sun_path, "/link/board.sock");
    if (fd < 0 || connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) return 2;
    FILE *reply = fdopen(dup(fd), "r");
    FILE *request = fdopen(fd, "w");
    if (!request || !reply) return 2;
    char *line = NULL;
    size_t cap = 0;
    ssize_t n;
    while ((n = getline(&line, &cap, stdin)) >= 0) {
        if (n > 256 * 1024 || n < 2 || line[n-1] != '\n') return 5;
        if (fwrite(line, 1, n, request) != (size_t)n || fflush(request)) return 6;
        n = getline(&line, &cap, reply);
        if (n <= 0 || n > 4 * 1024 * 1024) return 7;
        /* An empty upstream line acknowledges a JSON-RPC notification. */
        if (n != 1 && (fwrite(line, 1, n, stdout) != (size_t)n || fflush(stdout))) return 8;
    }
    free(line);
    fclose(request);
    fclose(reply);
    struct rusage usage;
    if (!getrusage(RUSAGE_SELF, &usage)) fprintf(stderr, "seat_ru_maxrss_kib %ld\n", usage.ru_maxrss);
    return 0;
}
