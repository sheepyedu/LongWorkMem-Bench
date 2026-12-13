/* SPDX-License-Identifier: Apache-2.0 */
#ifndef HELIOS_H
#define HELIOS_H

typedef unsigned int u32;
#define REG(x) (*(volatile u32 *)(0x40000000u + (x)))
#define SHA ((volatile u32 *)0x41000000u)
#define AES ((volatile u32 *)0x41000400u)
#define OK 0x600d600du
#define FAIL(n) (0xbad00000u | (n))
#define SHARED ((volatile u32 *)0x2000c000u)

static inline void fence_bus(void)
{
    __asm__ volatile ("fence iorw, iorw" ::: "memory");
}

static inline u32 cycle(void)
{
    u32 count;
    __asm__ volatile ("csrr %0, mcycle" : "=r"(count));
    return count;
}

static inline void start_dma(u32 channel, volatile u32 *desc)
{
    u32 offset = channel * 32;
    REG(0x100 + offset) = (u32)desc;
    fence_bus();
    REG(0x104 + offset) = 1;
}
#endif
