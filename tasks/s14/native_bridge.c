/* The network namespace has only loopback. Native Codex reaches the host's
 * fixed Responses broker through this socket, without a provider secret. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

static int pump(int client) {
    int upstream = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un path = {.sun_family = AF_UNIX};
    strcpy(path.sun_path, "/model/provider.sock");
    if (upstream < 0 || connect(upstream, (struct sockaddr *)&path, sizeof(path))) return 2;
    struct pollfd pair[2] = {{.fd = client, .events = POLLIN}, {.fd = upstream, .events = POLLIN}};
    char buffer[65536];
    while (pair[0].events || pair[1].events) {
        if (poll(pair, 2, -1) < 0) { if (errno == EINTR) continue; return 3; }
        for (int i = 0; i < 2; ++i) {
            if (!pair[i].events || !(pair[i].revents & (POLLIN | POLLHUP | POLLERR))) continue;
            int to = i ? client : upstream;
            ssize_t n = read(pair[i].fd, buffer, sizeof(buffer));
            if (n <= 0) {
                shutdown(to, SHUT_WR);
                pair[i].events = 0;
                pair[i].fd = -1;
                continue;
            }
            for (ssize_t off = 0; off < n;) {
                ssize_t got = write(to, buffer + off, (size_t)(n - off));
                if (got <= 0) return 4;
                off += got;
            }
        }
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 2) return 1;
    int listener = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in here = {.sin_family = AF_INET, .sin_port = htons(8788),
                               .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    if (bind(listener, (struct sockaddr *)&here, sizeof(here)) || listen(listener, 32)) {
        perror("loopback"); return 2;
    }
    pid_t broker = fork();
    if (broker < 0) return 3;
    if (!broker) {
        signal(SIGCHLD, SIG_IGN);
        signal(SIGPIPE, SIG_IGN);
        close(STDIN_FILENO);
        close(STDOUT_FILENO);
        for (;;) {
            int fd = accept(listener, NULL, NULL);
            if (fd < 0) { if (errno == EINTR) continue; return 4; }
            pid_t stream = fork();
            if (stream == 0) { close(listener); _exit(pump(fd)); }
            close(fd);
        }
    }
    close(listener);
    execv("/codex", argv + 1);
    perror("codex");
    return 5;
}
