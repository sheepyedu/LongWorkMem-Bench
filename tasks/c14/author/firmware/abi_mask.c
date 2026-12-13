/* SPDX-License-Identifier: Apache-2.0 */
#include "helios.h"

#ifndef PATTERN
#define PATTERN 0x35u
#endif

static u32 irq_mask(u32 offset)
{
    if (REG(offset) != 0)
        return 19;
    REG(offset) = 0xffffff00u | PATTERN;
    if (REG(offset) != PATTERN)
        return 20;
    REG(offset) = 0xffffff00u;
    return REG(offset) != 0 ? 21 : 0;
}

u32 run_primary(void)
{
    u32 failure = irq_mask(0x24);
    if (failure)
        return FAIL(failure);
    if (REG(0x08) != 3 || (REG(0x04) & ~15u) || REG(0x18) != 0)
        return FAIL(22);
    REG(0x18) = 0xfffffffdu;
    if (REG(0x18) != 1)
        return FAIL(23);
    REG(0x18) = 0xfffffffcu;
    return REG(0x18) != 0 ? FAIL(24) : OK;
}

u32 run_secondary(void)
{
    u32 failure = irq_mask(0x28);
    return failure ? FAIL(failure) : OK;
}
