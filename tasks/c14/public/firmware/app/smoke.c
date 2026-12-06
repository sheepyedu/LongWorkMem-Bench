/* SPDX-License-Identifier: Apache-2.0 */
#include "helios.h"
u32 run_primary(void)
{
    return REG(0) == 0x48454c33 && REG(8) == 3 ? OK : FAIL(1);
}

u32 run_secondary(void)
{
    return REG(0x40) == 16 && REG(0x44) == 0 ? OK : FAIL(2);
}
