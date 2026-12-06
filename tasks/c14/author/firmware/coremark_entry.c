/* SPDX-License-Identifier: Apache-2.0 */
#include <stddef.h>
#include "coremark.h"
#include "helios.h"

volatile ee_s32 seed1_volatile, seed2_volatile, seed3_volatile, seed4_volatile, seed5_volatile;
int ee_printf(const char *format, ...)
{
    (void)format;
    return 0;
}

u32 run_primary(void)
{
    static union { ee_u32 align; ee_u8 bytes[2000]; } workspace;
    u32 start = cycle();
    core_results r = {0};
    r.seed1 = r.seed2 = 0x3415;
    r.seed3 = 0x66;
    r.size = 666;
    r.iterations = 1;
    r.execs = 7;
    for (unsigned i = 0; i < 3; ++i)
        r.memblock[i+1] = &workspace.bytes[666*i];
    r.list = core_list_init(r.size, r.memblock[1], r.seed1);
    core_init_matrix(r.size, r.memblock[2], r.seed1 | (r.seed2 << 16), &r.mat);
    core_init_state(r.size, r.seed1, r.memblock[3]);
    ee_u16 crc = core_bench_list(&r, 1);
    r.crc = crcu16(crc, r.crc);
    crc = core_bench_list(&r, -1);
    r.crc = crcu16(crc, r.crc);
    REG(0x2c) = cycle() - start;
    return r.crc == 0xe3c1 && r.crcmatrix == 0x0747 && r.crcstate == 0x8d84 ? OK : FAIL(0x41);
}

u32 run_secondary(void)
{
    return OK;
}
