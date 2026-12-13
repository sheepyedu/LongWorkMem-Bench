#include <Python.h>

const char *__asan_default_options(void) {
    /* Leak detection is a separate run. Keep address and UB diagnostics active. */
    return "detect_leaks=0";
}

#ifdef C13_ASAN_PTHREAD
#include <pthread.h>

struct invocation { int argc; char **argv; int result; };

static void *run_python(void *ptr) {
    struct invocation *args = ptr;
    args->result = Py_BytesMain(args->argc,args->argv);
    return NULL;
}

int main(int argc, char **argv) {
    /* ASan can determine pthread bounds through libpthread on DSW. The main
       thread stack would require procfs, especially when C++ throws. */
    pthread_t thread;
    struct invocation args = {argc,argv,125};
    if (pthread_create(&thread,NULL,run_python,&args) || pthread_join(thread,NULL))
        return 125;
    return args.result;
}
#else
int main(int argc, char **argv) {
    return Py_BytesMain(argc, argv);
}
#endif
