#include <Python.h>
#include <sanitizer/lsan_interface.h>
#include <stdio.h>
#include <string.h>

int main(int argc,char **argv) {
    if (argc<4 || strcmp(argv[1],"-I") || strcmp(argv[2],"-S")) return 125;
    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.allocator=PYMEM_ALLOCATOR_MALLOC;
    PyStatus status=Py_PreInitialize(&pre);
    if (PyStatus_Exception(status)) Py_ExitStatusException(status);
    PyConfig cfg;
    PyConfig_InitIsolatedConfig(&cfg);
    cfg.parse_argv=0;
    cfg.site_import=0;
    cfg.write_bytecode=0;
    status=PyConfig_SetBytesString(&cfg,&cfg.program_name,argv[0]);
    if (!PyStatus_Exception(status)) status=PyConfig_SetBytesArgv(&cfg,argc-3,argv+3);
    if (!PyStatus_Exception(status)) status=Py_InitializeFromConfig(&cfg);
    PyConfig_Clear(&cfg);
    if (PyStatus_Exception(status)) Py_ExitStatusException(status);
    FILE *script=fopen(argv[3],"r");
    if (!script) return 125;
    int rc=PyRun_SimpleFileEx(script,argv[3],1);
    PyGC_Collect();
    /* CPython still owns its immortal objects here. Check all tracked
       allocations after the workload stack has unwound and GC has run. */
    __lsan_do_leak_check();
    if (Py_FinalizeEx()<0) return 120;
    return rc ? 1 : 0;
}
