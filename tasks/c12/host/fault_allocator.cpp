// Linked only into the private fault-injection rebuild. The target linker wraps
// references from submitted object files. The interpreter and libc use their
// normal allocators, so they can deliver a failure back through the binding.
#include <Python.h>
#include <atomic>
#include <cerrno>
#include <cstdlib>
#include <new>

static std::atomic<unsigned long> calls, target;
static std::atomic<bool> active, fired;

extern "C" void c12_arm(unsigned long nth) {
    calls=0;
    target=nth;
    fired=false;
    active=true;
}
extern "C" unsigned long c12_disarm() {
    active=false;
    return calls.load();
}
extern "C" bool c12_fired() { return fired.load(); }

static bool fail() {
    if (!active || ++calls!=target) return false;
    fired=true;
    errno=ENOMEM;
    return true;
}

extern "C" void *__wrap_malloc(size_t n) { return fail() ? nullptr : std::malloc(n); }
extern "C" void *__wrap_calloc(size_t n,size_t s) { return fail() ? nullptr : std::calloc(n,s); }
extern "C" void *__wrap_realloc(void *p,size_t s) { return fail() ? nullptr : std::realloc(p,s); }
extern "C" void *__wrap_aligned_alloc(size_t a,size_t n) { return fail() ? nullptr : std::aligned_alloc(a,n); }
extern "C" int __wrap_posix_memalign(void **p,size_t a,size_t n) {
    return fail() ? ENOMEM : posix_memalign(p,a,n);
}

extern "C" void *__wrap__Znwm(size_t n) {
    if (fail()) throw std::bad_alloc();
    return ::operator new(n);
}
extern "C" void *__wrap__Znam(size_t n) {
    if (fail()) throw std::bad_alloc();
    return ::operator new[](n);
}
extern "C" void *__wrap__ZnwmRKSt9nothrow_t(size_t n,const std::nothrow_t &tag) {
    return fail() ? nullptr : ::operator new(n,tag);
}
extern "C" void *__wrap__ZnamRKSt9nothrow_t(size_t n,const std::nothrow_t &tag) {
    return fail() ? nullptr : ::operator new[](n,tag);
}

#define PY_ALLOCATORS(prefix) \
extern "C" void *__wrap_##prefix##Malloc(size_t n) { return fail() ? nullptr : prefix##Malloc(n); } \
extern "C" void *__wrap_##prefix##Calloc(size_t n,size_t s) { return fail() ? nullptr : prefix##Calloc(n,s); } \
extern "C" void *__wrap_##prefix##Realloc(void *p,size_t s) { return fail() ? nullptr : prefix##Realloc(p,s); }
PY_ALLOCATORS(PyMem_)
PY_ALLOCATORS(PyMem_Raw)
PY_ALLOCATORS(PyObject_)
