/* SPDX-License-Identifier: Apache-2.0 */
    .option norvc
    .section .text.reset,"ax"
    .globl _start
_start:
    li sp, 0x2000f800
    call authenticate_image
    beqz a0, failed
    mv s0, a0
    la t2, permit_hart1
    li t0, 0x40000000
    lw t1, 4(t0)
    andi t1, t1, 1
    bnez t1, cold_hold
    j permit_hart1
failed:
    wfi
    j failed
    .org 0xc0
cold_hold:
    j cold_hold
    nop
permit_hart1:
    li t0, 0x40000000
    li t1, 3
    sw t1, 8(t0)
    fence.i
    jr s0

    .section .text.secondary,"ax"
hart1_reset:
    li sp, 0x2000fc00
    li t0, 0x40000000
    lw t1, 12(t0)
    fence.i
    jr t1
