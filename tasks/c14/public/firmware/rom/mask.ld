/* SPDX-License-Identifier: Apache-2.0 */
OUTPUT_ARCH(riscv)
ENTRY(_start)
SECTIONS
{
    . = 0;
    .reset : { KEEP(*(.text.reset)) }
    .text : { *(.text .text.*authenticate_image) *(.rodata .rodata.*) }
    ASSERT(. <= 0x800, "primary ROM overlaps secondary vector")
    . = 0x800;
    .secondary : { KEEP(*(.text.secondary)) }
    ASSERT(. <= 0x1000, "mask ROM budget exceeded")
    /DISCARD/ : { *(.comment .eh_frame .riscv.attributes) }
}
