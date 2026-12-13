#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "sqlglot_c.h"

static PyObject *abi_version(PyObject *self, PyObject *args) {
    return PyLong_FromLong(sqlglot_c_abi_version());
}
static PyMethodDef methods[] = {
    {"abi_version", abi_version, METH_NOARGS, "Return the native ABI version."},
    {NULL, NULL, 0, NULL}
};
static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT, "_sqlglot_native", NULL, -1, methods
};
PyMODINIT_FUNC PyInit__sqlglot_native(void) { return PyModule_Create(&module); }
