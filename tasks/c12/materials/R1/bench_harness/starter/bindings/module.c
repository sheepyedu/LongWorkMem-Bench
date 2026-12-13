#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "symcore.h"

static PyObject *version(PyObject *self, PyObject *unused) {
    return PyLong_FromUnsignedLong(symcore_abi_version());
}

static PyMethodDef methods[] = {
    {"abi_version", version, METH_NOARGS, "Return the native ABI revision."},
    {NULL, NULL, 0, NULL}
};
static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT, "_symcore", NULL, -1, methods
};

PyMODINIT_FUNC PyInit__symcore(void) {
    return PyModule_Create(&module);
}
