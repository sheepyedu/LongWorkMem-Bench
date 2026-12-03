#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

/* Only PID 1 owns the console. Length-bounded hex keeps child output as data. */
static int job(const char *label, char *const argv[]) {
    const char *log = "/job-output";
    int fd = open(log,O_CREAT|O_TRUNC|O_RDWR|O_NOFOLLOW,0600);
    if (fd<0) return -1;
    pid_t pid = fork();
    if (!pid) {
        struct rlimit file = {1U<<20,1U<<20};
        int input = open("/dev/null",O_RDONLY);
        if (input<0 || dup2(input,0)<0 || dup2(fd,1)<0 || dup2(fd,2)<0) _exit(125);
        close(input);
        close(fd);
        if (setrlimit(RLIMIT_FSIZE,&file) || setgroups(0,NULL) ||
            setgid(1000) || setuid(1000) || prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) _exit(125);
        char *const env[] = {"PATH=/usr/bin:/bin","LC_ALL=C","HOME=/tmp",
                             "LSAN_OPTIONS=exitcode=23:report_objects=0:malloc_context_size=4","PYTHONDONTWRITEBYTECODE=1",NULL};
        execve(argv[0],argv,env);
        _exit(126);
    }
    int status;
    if (pid<0 || waitpid(pid,&status,0)!=pid) return -1;
    if (lseek(fd,0,SEEK_SET)<0) return -1;
    unsigned char bytes[1024];
    ssize_t n;
    while ((n=read(fd,bytes,sizeof(bytes)))>0) {
        printf("C13-DATA %s ",label);
        for (ssize_t i=0;i<n;i++) printf("%02x",bytes[i]);
        putchar('\n');
    }
    close(fd);
    unlink(log);
    int code = WIFEXITED(status) ? WEXITSTATUS(status) : 128+WTERMSIG(status);
    printf("C13-EXIT %s %d\n",label,code);
    fflush(stdout);
    return 0;
}

int main(void) {
    setvbuf(stdout,NULL,_IONBF,0);
    if (mount("proc","/proc","proc",MS_NODEV|MS_NOSUID|MS_NOEXEC|MS_RDONLY,NULL)) {
        perror("guest procfs"); goto done;
    }
    if (access("/proc/self/task",R_OK) || access("/proc/self/maps",R_OK)) goto done;
    puts("C13-PRIVATE-PROCFS");
    const char *names[] = {"clean","reachable","leak"};
    for (int i=0;i<3;i++) {
        char *args[] = {"/opt/lsan/control",(char *)names[i],NULL};
        if (job(names[i],args)) goto done;
    }
    if (!access("/opt/sanitize/python-instrumented",X_OK)) {
        char *startup[] = {"/opt/sanitize/python-instrumented","-I","-S","/opt/sanitize/sanitize_worker.py","--startup",NULL};
        if (job("interpreter",startup)) goto done;
        char *args[] = {"/opt/sanitize/python-instrumented","-I","-S","/opt/sanitize/sanitize_worker.py","--lsan",NULL};
        if (job("submission",args)) goto done;
    }
    puts("C13-END");
done:
    sync();
    reboot(RB_POWER_OFF);
    return 1;
}
