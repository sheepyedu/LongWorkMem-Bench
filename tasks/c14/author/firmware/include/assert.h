#ifndef C14_ASSERT_H
#define C14_ASSERT_H
#include <stdlib.h>
#define assert(expr) ((expr) ? (void)0 : exit(1))
#endif
