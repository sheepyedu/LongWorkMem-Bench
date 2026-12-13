/* SPDX-License-Identifier: Apache-2.0 */
typedef unsigned int u32;
#define MMIO ((volatile u32 *)0x40000000)
#define SHA ((volatile u32 *)0x41000000)
#define IMAGE ((const u32 *)0x20000000)

static u32 big_endian(u32 w)
{
    return (w << 24) | ((w & 0xff00u) << 8) | ((w >> 8) & 0xff00u) | (w >> 24);
}

static void wait_sha(void)
{
    while ((SHA[9] & 1) == 0) { }
}

u32 __attribute__((section(".text.authenticate_image"))) authenticate_image(void)
{
    const u32 *header = IMAGE;
    u32 length = header[3];
    u32 primary = header[4];
    u32 secondary = header[5];
    if (header[2] != 0x48454c33 || length < 32 || length > 0xc000 || (length & 3) ||
        primary < 0x20000020 || primary >= 0x20000000 + length || (primary & 1) ||
        secondary < 0x20000020 || secondary >= 0x20000000 + length || (secondary & 1))
        return 0;
    u32 limit = (length + 72) & ~63u;
    for (u32 base = 0; base < limit; base += 64) {
        wait_sha();
        for (u32 i = 0; i < 16; ++i) {
            u32 offset = base + (i << 2);
            u32 word = offset < length ? big_endian(IMAGE[offset >> 2]) :
                       offset == length ? 0x80000000u :
                       offset == limit - 4 ? length << 3 : 0;
            SHA[16 + i] = word;
        }
        SHA[8] = base == 0 ? 5 : 6;
    }
    wait_sha();
    u32 difference = 0;
    for (u32 i = 0; i < 8; ++i)
        difference |= SHA[32 + i] ^ MMIO[32 + i];
    if (difference)
        return 0;
    MMIO[3] = secondary;
    MMIO[2] = 1;
    return primary;
}
