#ifndef C14_STDLIB_H
#define C14_STDLIB_H
#include <stddef.h>
#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1
int abs(int value);
void exit(int status) __attribute__((noreturn));
#endif
