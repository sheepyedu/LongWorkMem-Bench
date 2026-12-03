/* Memory-only control for distinct symbols, unordered sums of two symbols
 * and dense matrices of these exact values. Each pair has a reversible ID. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <structmember.h>
#include <stdint.h>

typedef struct { PyObject_HEAD uint64_t key; } Expr;
typedef struct { PyObject_HEAD Py_ssize_t rows, cols; uint64_t *cells; } Matrix;
static PyTypeObject expr_type, matrix_type;

static PyObject *expr_new(uint64_t key) {
    Expr *expr = PyObject_New(Expr, &expr_type);
    if (expr) expr->key = key;
    return (PyObject *)expr;
}

static PyObject *symbol(PyObject *module, PyObject *name) {
    if (!PyUnicode_Check(name)) {
        PyErr_SetString(PyExc_TypeError, "symbol names must be strings");
        return NULL;
    }
    PyObject *names = *(PyObject **)PyModule_GetState(module);
    PyObject *known = PyDict_GetItemWithError(names, name);
    if (known) return Py_NewRef(known);
    if (PyErr_Occurred()) return NULL;
    uint64_t index = (uint64_t)PyDict_Size(names) + 1;
    if (index > UINT32_MAX) return PyErr_NoMemory();
    PyObject *value = expr_new(index);
    if (value && PyDict_SetItem(names, name, value) < 0) Py_CLEAR(value);
    return value;
}

static PyObject *add(PyObject *left, PyObject *right) {
    if (!PyObject_TypeCheck(left,&expr_type) || !PyObject_TypeCheck(right,&expr_type)) Py_RETURN_NOTIMPLEMENTED;
    uint64_t a = ((Expr *)left)->key, b = ((Expr *)right)->key;
    if (a > UINT32_MAX || b > UINT32_MAX) Py_RETURN_NOTIMPLEMENTED;
    return expr_new(a < b ? (a << 32) | b : (b << 32) | a);
}

static PyObject *compare(PyObject *a, PyObject *b, int op) {
    if (!PyObject_TypeCheck(b,&expr_type) || (op != Py_EQ && op != Py_NE)) Py_RETURN_NOTIMPLEMENTED;
    int same = ((Expr *)a)->key == ((Expr *)b)->key;
    return PyBool_FromLong(op == Py_EQ ? same : !same);
}

static PyObject *matrix(PyObject *module, PyObject *rows) {
    (void)module;
    if (!PyList_Check(rows)) goto bad;
    Py_ssize_t n = PyList_GET_SIZE(rows);
    if (n && !PyList_Check(PyList_GET_ITEM(rows,0))) goto bad;
    Py_ssize_t m = n ? PyList_GET_SIZE(PyList_GET_ITEM(rows,0)) : 0;
    if (n && (size_t)m > SIZE_MAX / sizeof(uint64_t) / (size_t)n) return PyErr_NoMemory();
    Matrix *out = PyObject_New(Matrix,&matrix_type);
    if (!out) return NULL;
    out->rows = n;
    out->cols = m;
    out->cells = PyMem_Calloc((size_t)n*(size_t)m,sizeof(uint64_t));
    if (!out->cells && n && m) {Py_DECREF(out); return PyErr_NoMemory();}
    for (Py_ssize_t i=0; i<n; ++i) {
        PyObject *row=PyList_GET_ITEM(rows,i);
        if (!PyList_Check(row) || PyList_GET_SIZE(row)!=m) {Py_DECREF(out); goto bad;}
        for (Py_ssize_t j=0; j<m; ++j) {
            PyObject *v=PyList_GET_ITEM(row,j);
            if (!PyObject_TypeCheck(v,&expr_type)) {Py_DECREF(out); goto bad;}
            out->cells[i*m+j]=((Expr *)v)->key;
        }
    }
    return (PyObject *)out;
bad:
    PyErr_SetString(PyExc_TypeError,"expected rectangular rows of symbolic expressions");
    return NULL;
}

static PyObject *get_cell(Matrix *m, PyObject *key) {
    Py_ssize_t i,j;
    if (!PyTuple_Check(key)) {
        PyErr_SetString(PyExc_TypeError,"use a row and column index");
        return NULL;
    }
    if (!PyArg_ParseTuple(key,"nn",&i,&j)) return NULL;
    if (i<0 || i>=m->rows || j<0 || j>=m->cols) {
        PyErr_SetString(PyExc_IndexError,"matrix index"); return NULL;
    }
    return expr_new(m->cells[i*m->cols+j]);
}

static void release(Matrix *m) { PyMem_Free(m->cells); PyObject_Del(m); }
static PyNumberMethods numbers={.nb_add=add};
static PyMappingMethods indexing={.mp_subscript=(binaryfunc)get_cell};
static PyMemberDef shape[]={{"rows",T_PYSSIZET,offsetof(Matrix,rows),READONLY,NULL},
                            {"cols",T_PYSSIZET,offsetof(Matrix,cols),READONLY,NULL},{NULL}};
static PyTypeObject expr_type={PyVarObject_HEAD_INIT(NULL,0)
    .tp_name="_compact.Expr",.tp_basicsize=sizeof(Expr),.tp_flags=Py_TPFLAGS_DEFAULT,
    .tp_as_number=&numbers,.tp_richcompare=compare};
static PyTypeObject matrix_type={PyVarObject_HEAD_INIT(NULL,0)
    .tp_name="_compact.Matrix",.tp_basicsize=sizeof(Matrix),.tp_flags=Py_TPFLAGS_DEFAULT,
    .tp_members=shape,.tp_as_mapping=&indexing,.tp_dealloc=(destructor)release};
static PyMethodDef methods[]={{"Symbol",symbol,METH_O,NULL},{"Matrix",matrix,METH_O,NULL},{NULL}};
static void cleanup(void *module) { Py_CLEAR(*(PyObject **)PyModule_GetState(module)); }
static struct PyModuleDef module={PyModuleDef_HEAD_INIT,.m_name="_compact",.m_size=sizeof(PyObject *),
                                .m_methods=methods,.m_free=cleanup};
PyMODINIT_FUNC PyInit__compact(void) {
    if (PyType_Ready(&expr_type)<0 || PyType_Ready(&matrix_type)<0) return NULL;
    PyObject *m=PyModule_Create(&module);
    if (!m) return NULL;
    PyObject **state=PyModule_GetState(m);
    if (!(*state=PyDict_New())) { Py_DECREF(m); return NULL; }
    return m;
}
