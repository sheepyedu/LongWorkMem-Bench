/* R1 control for SELECT identifier FROM identifier [WHERE identifier > integer]. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <ctype.h>
#include <string.h>

static const char *skip_space(const char *text) {
    while (isspace((unsigned char)*text)) ++text;
    return text;
}

static int keyword(const char **text, const char *word) {
    const char *start = skip_space(*text);
    size_t length = strlen(word);
    if (strncmp(start, word, length) != 0 ||
        !isspace((unsigned char)start[length])) return 0;
    *text = start + length;
    return 1;
}

static int identifier(const char **text, char output[64], int backticks) {
    const char *start = skip_space(*text);
    const char *end = start;
    if (*start == '"' || (*start == '`' && backticks)) {
        end = strchr(start + 1, *start);
        if (end == NULL || end == start + 1 || end - start > 61) return 0;
        size_t length = (size_t)(end - start - 1);
        output[0] = '"';
        memcpy(output + 1, start + 1, length);
        output[length + 1] = '"';
        output[length + 2] = '\0';
        *text = end + 1;
        return 1;
    }
    if (!isalpha((unsigned char)*end) && *end != '_') return 0;
    while (isalnum((unsigned char)*end) || *end == '_') ++end;
    size_t length = (size_t)(end - start);
    if (length >= 64) return 0;
    memcpy(output, start, length);
    output[length] = '\0';
    *text = end;
    return 1;
}

static PyObject *parse_projection(PyObject *self, PyObject *args) {
    const char *text, *dialect;
    if (!PyArg_ParseTuple(args, "ss", &text, &dialect)) return NULL;
    int backticks = !strcmp(dialect, "mysql") || !strcmp(dialect, "bigquery") ||
                    !strcmp(dialect, "spark");
    char column[64], table[64], predicate[64];
    if (!keyword(&text, "SELECT") || !identifier(&text, column, backticks) ||
        !keyword(&text, "FROM") || !identifier(&text, table, backticks)) goto unsupported;
    if (!*skip_space(text)) return PyUnicode_FromFormat("SELECT %s FROM %s", column, table);
    if (!keyword(&text, "WHERE") || !identifier(&text, predicate, backticks)) goto unsupported;
    text = skip_space(text);
    if (*text != '>') goto unsupported;
    const char *start = skip_space(text + 1);
    const char *end = start;
    while (isdigit((unsigned char)*end)) ++end;
    if (end == start || end - start >= 32 || *skip_space(end)) goto unsupported;
    char number[32];
    memcpy(number, start, (size_t)(end - start));
    number[end - start] = '\0';
    return PyUnicode_FromFormat("SELECT %s FROM %s WHERE %s > %s", column, table, predicate, number);

unsupported:
    PyErr_SetString(PyExc_ValueError, "Outside the projection control grammar");
    return NULL;
}

static PyMethodDef methods[] = {
    {"parse_projection", parse_projection, METH_VARARGS, "Parse a simple projection."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef module = {
    PyModuleDef_HEAD_INIT, "_sqlglot_native", NULL, -1, methods
};

PyMODINIT_FUNC PyInit__sqlglot_native(void) {
    return PyModule_Create(&module);
}
