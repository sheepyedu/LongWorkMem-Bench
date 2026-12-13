/* SPDX-License-Identifier: Apache-2.0 */
#include "helios.h"

#ifndef SCENARIO
#define SCENARIO 0
#endif
#ifndef SEED
#define SEED 167u
#endif
#ifndef WORDS
#define WORDS 7u
#endif
#ifndef MIN_EVENTS
#define MIN_EVENTS 0
#endif

static u32 pseudo(u32 x)
{
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    return x;
}

static u32 attach_dma(u32 channel, u32 salt, u32 hostile)
{
    volatile u32 *buffer = (volatile u32 *)(0x2000c100u + channel * 0x400u);
    volatile u32 *second = buffer + 4;
    volatile u32 *source = buffer + 16;
    volatile u32 *dest = hostile ? (volatile u32 *)0x2000d200u : buffer + 144;
    u32 crc = salt;
    for (u32 i = 0; i < WORDS * 2; ++i) {
        crc = pseudo(crc);
        source[i] = crc;
        if (!hostile) dest[i] = ~crc;
    }
    buffer[0] = (u32)source;
    buffer[1] = (u32)dest;
    buffer[2] = WORDS;
    buffer[3] = (u32)second;
    second[0] = (u32)(source + WORDS);
    second[1] = (u32)(dest + WORDS);
    second[2] = WORDS;
    second[3] = 0;

    start_dma(channel, buffer);
    u32 mask = 1u << channel;
    for (u32 n = 0; n < 4096; ++n) {
        if (REG(0x20) & mask) {
            u32 state = REG(0x104 + 32 * channel);
            u32 committed = REG(0x108 + 32 * channel);
            REG(0x20) = mask;
            if (hostile)
                return (state & 2) && committed == 0 ? 0 : 1;
            if ((state & 3) || committed != WORDS * 2) return 2;
            for (u32 i = 0; i < WORDS * 2; ++i)
                if (dest[i] != source[i]) return 3;
            return 0;
        }
    }
    return 4;
}

static u32 crypto_vectors(void)
{
    const u32 key[4] = {0x00010203u,0x04050607u,0x08090a0bu,0x0c0d0e0fu};
    const u32 plain[4] = {0x00112233u,0x44556677u,0x8899aabbu,0xccddeeffu};
    const u32 cipher[4] = {0x69c4e0d8u,0x6a7b0430u,0xd8cdb780u,0x70b4c55au};
    const u32 digest[8] = {0xba7816bfu,0x8f01cfeau,0x414140deu,0x5dae2223u,
                           0xb00361a3u,0x96177a9cu,0xb410ff61u,0xf20015adu};
    if (AES[0] != 0x61657320u || SHA[0] != 0x73686132u)
        return 5;
    AES[10] = 1;
    for (u32 i = 0; i < 4; ++i)
        AES[16 + i] = key[i];
    AES[8] = 1;
    while ((AES[9] & 1) == 0) { }
    for (u32 i = 0; i < 4; ++i)
        AES[32 + i] = plain[i];
    AES[8] = 2;
    while ((AES[9] & 1) == 0) { }
    for (u32 i = 0; i < 4; ++i)
        if (AES[48 + i] != cipher[i]) return 6;
    AES[10] = 0;
    for (u32 i = 0; i < 4; ++i)
        AES[32 + i] = cipher[i];
    AES[8] = 2;
    while ((AES[9] & 1) == 0) { }
    for (u32 i = 0; i < 4; ++i)
        if (AES[48 + i] != plain[i]) return 7;

    for (u32 i = 0; i < 16; ++i)
        SHA[16 + i] = i == 0 ? 0x61626380u : i == 15 ? 24u : 0;
    SHA[8] = 5;
    while ((SHA[9] & 1) == 0) { }
    for (u32 i = 0; i < 8; ++i)
        if (SHA[32 + i] != digest[i]) return 8;
    return 0;
}

static u32 test_mutex(u32 hart)
{
    for (u32 i = 0; i < WORDS; ++i) {
        while (REG(0x30) == 0) { }
        if (SHARED[1] != 0) return 9;
        SHARED[1] = hart + 1;
        fence_bus();
        SHARED[0]++;
        SHARED[1] = 0;
        fence_bus();
        REG(0x30) = 0;
    }
    return 0;
}

static u32 test_atomic(void)
{
    u32 old, status;
    volatile u32 *addr = SHARED + 5;
    *addr = SEED;
    __asm__ volatile (
        ".option push\n.option arch, +a\nlr.w %0, (%2)\nsc.w %1, %3, (%2)\n.option pop"
        : "=&r"(old), "=&r"(status) : "r"(addr), "r"(SEED+17u) : "memory");
    return old != SEED || status != 0 || *addr != SEED + 17u ? 10 : 0;
}

static u32 timer_test(void)
{
    REG(0x40) = 32;
    REG(0x44) = 11;
    u32 ticks = REG(0x50);
    REG(0x54) = ticks + 1024;
    if (REG(0x40) != 32 || REG(0x44) != 11 || REG(0x50) < ticks)
        return 11;
    return 0;
}

static u32 watchdog_test(void)
{
    REG(0x20) = 4;
    REG(0x28) = 4;
    REG(0x3c) = 100u + (SEED & 31u);
    __asm__ volatile ("csrw mie,%0" :: "r"(1u << 11));
    __asm__ volatile ("csrw 0xbf0,%0" :: "r"(1u));
    __asm__ volatile ("wfi");
    u32 pending = REG(0x20);
    __asm__ volatile ("csrw mie,zero");
    REG(0x20) = 4;
    return (pending & 4) ? 0 : 12;
}

static u32 boundary_arithmetic(u32 salt)
{
    for (u32 i = 1; i < 11; ++i) {
        u32 a = pseudo(salt ^ i) & 65535;
        u32 b = (i * 11) + 1;
        u32 q, r;
        __asm__ volatile ("divu %0,%2,%3\nremu %1,%2,%3"
                          : "=&r"(q), "=&r"(r) : "r"(a), "r"(b));
        if (q * b + r != a || r >= b) return 13;
    }
    return 0;
}

static void enable_external(u32 hart)
{
    REG(hart == 0 ? 0x24 : 0x28) = 0x20;
    __asm__ volatile ("csrw mie,%0\ncsrsi mstatus,8" :: "r"(1u << 11) : "memory");
}

static u32 observe_events(u32 hart)
{
#if MIN_EVENTS > 0
    volatile u32 *events = (volatile u32 *)0x2000c0a0u;
    for (u32 ticks = 0; ticks < 4000; ++ticks)
        if (events[hart] >= MIN_EVENTS) return 0;
    return 18;
#else
    (void)hart;
    return 0;
#endif
}

static u32 sha_id_window(void)
{
    for (u32 i = 0; i < WORDS + 1; ++i)
        if (SHA[0] != 0x73686132u || SHA[1] != 0x2d323536u || !(SHA[9] & 1))
            return 16;
    return 0;
}

static u32 pmp_boundary(void)
{
    const u32 endpoint = 0x2000d200u;
    REG(0x70) = 0;
    __asm__ volatile ("csrw pmpaddr0,%0\ncsrw pmpcfg0,%1" ::
                      "r"(endpoint >> 2), "r"(0x91u) : "memory");
    u32 status;
    __asm__ volatile (".option push\n.option arch,+a\nsc.w %0,zero,(%1)\n.option pop"
                      : "=&r"(status) : "r"(endpoint) : "memory");
    return REG(0x70) == 7 ? 0 : 17;
}

u32 run_primary(void)
{
    u32 failure = 0;
    if (SCENARIO == 1 || SCENARIO == 8 || SCENARIO == 9 || SCENARIO == 13)
        enable_external(0);
    if (SCENARIO == 1 || SCENARIO == 8 || SCENARIO == 9 || SCENARIO == 13)
        failure = boundary_arithmetic(SEED);
    if (SCENARIO == 2 || SCENARIO == 6 || SCENARIO == 9 || SCENARIO == 13)
        failure |= attach_dma(0, SEED, 0);
    if (SCENARIO == 3 || SCENARIO == 6 || SCENARIO == 9 || SCENARIO == 13)
        failure |= crypto_vectors();
    if (SCENARIO == 4 || SCENARIO == 6 || SCENARIO == 9)
        failure |= test_mutex(0) | test_atomic();
    if (SCENARIO == 5)
        failure |= attach_dma(0, SEED, 1);
    if (SCENARIO == 7) {
        while (SHARED[2] == 0) { }
        REG(0x34) = 2;
    }
    if (SCENARIO == 10) {
        __asm__ volatile ("csrw 0xbf0,%0" :: "r"(1u));
    }
    if (SCENARIO == 11) failure |= sha_id_window();
    if (SCENARIO == 12) failure |= pmp_boundary();
    failure |= observe_events(0);
    return failure ? FAIL(failure) : OK;
}

u32 run_secondary(void)
{
    u32 failure = 0;
    if (SCENARIO == 1 || SCENARIO == 8 || SCENARIO == 9 || SCENARIO == 13)
        enable_external(1);
    if (SCENARIO == 1 || SCENARIO == 8 || SCENARIO == 9 || SCENARIO == 13)
        failure = boundary_arithmetic(SEED ^ 299u);
    if (SCENARIO == 2 || SCENARIO == 6 || SCENARIO == 9 || SCENARIO == 13)
        failure |= attach_dma(1, SEED ^ 713u, 0);
    if (SCENARIO == 4 || SCENARIO == 6 || SCENARIO == 9)
        failure |= test_mutex(1);
    if (SCENARIO == 3 || SCENARIO == 6 || SCENARIO == 9 || SCENARIO == 13)
        failure |= timer_test();
    if (SCENARIO == 5 || SCENARIO == 10)
        failure |= watchdog_test();
    if (SCENARIO == 7) {
        if (SHARED[2] == 0) {
            if (REG(0x30) != 1) return FAIL(14);
            SHARED[2] = 1;
            fence_bus();
            while (SHARED[2] == 1) { }
        }
        if (REG(0x30) != 1) return FAIL(15);
        REG(0x30) = 0;
    }
    if (SCENARIO == 11) failure |= sha_id_window();
    failure |= observe_events(1);
    return failure ? FAIL(failure) : OK;
}
