/* SPDX-License-Identifier: Apache-2.0 */
#include "helios.h"
#include "support.h"

u32 run_primary(void)
{
    initialise_benchmark();
    int result = benchmark();
    return verify_benchmark(result) == 1 ? OK : FAIL(0x40);
}

u32 run_secondary(void)
{
    return OK;
}
