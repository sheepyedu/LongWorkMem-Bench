#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sanitizer/lsan_interface.h>
#include <unistd.h>

static pthread_barrier_t ready,finish;
static int keep_live,leak;

static void *worker(void *unused) {
    (void)unused;
    volatile unsigned char *p = malloc(4096);
    if (!p) return (void *)1;
    p[0]=3;
    if (keep_live) {
        pthread_barrier_wait(&ready);
        pthread_barrier_wait(&finish);
    }
    if (p[0]!=3) return (void *)1;
    if (!leak) free((void *)p);
    return NULL;
}

int main(int argc,char **argv) {
    if (argc!=2 || getuid()!=1000) return 4;
    keep_live = !strcmp(argv[1],"reachable");
    leak = !strcmp(argv[1],"leak");
    if (pthread_barrier_init(&ready,NULL,5) || pthread_barrier_init(&finish,NULL,5)) return 5;
    pthread_t t[4];
    for (int i=0;i<4;i++) if (pthread_create(t+i,NULL,worker,NULL)) return 6;
    int reachable_check=0;
    if (keep_live) {
        pthread_barrier_wait(&ready);
        reachable_check=__lsan_do_recoverable_leak_check();
        pthread_barrier_wait(&finish);
    }
    for (int i=0;i<4;i++) {
        void *result;
        if (pthread_join(t[i],&result) || result) return 7;
    }
    printf("uid=%u threads=4 reachable_check=%d\n",(unsigned)getuid(),reachable_check);
    fflush(stdout);
    return reachable_check ? 8 : 0;
}
