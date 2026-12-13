/* SPDX-License-Identifier: Apache-2.0 */
OUTPUT_ARCH(riscv)
ENTRY(primary)
SECTIONS
{
  . = __image_base;
  .text : { KEEP(*(.text.entry)) *(.text .text.*) }
  __helios_load_start = ADDR(.text);
  .rodata : { *(.rodata .rodata.* .srodata .srodata.*) }
  .data : { *(.data .data.* .sdata .sdata.*) }
  .bss : { *(.bss .bss.* .sbss .sbss.* COMMON) }
  ASSERT(. <= 0x2000c000, "application SRAM budget exceeded")
  /DISCARD/ : { *(.comment .eh_frame .riscv.attributes) }
}
