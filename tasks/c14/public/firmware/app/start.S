/* SPDX-License-Identifier: Apache-2.0 */
    .section .text.entry,"ax"
    .globl primary
    .globl secondary
primary:
    la t0, trap0
    csrw mtvec, t0
    call run_primary
    li t0, 0x40000000
    sw a0, 16(t0)
1:  wfi
    j 1b
secondary:
    la t0, trap1
    csrw mtvec, t0
    call run_secondary
    li t0, 0x40000000
    sw a0, 20(t0)
2:  wfi
    j 2b

    .p2align 2
trap0:
    addi sp, sp, -16
    sw t0, 0(sp)
    sw t1, 4(sp)
    sw t2, 8(sp)
    csrr t1, mcause
    li t0, 0x40000000
    sw t1, 112(t0)
    lui t2, 0x80000
    bgeu t1, t2, clear0
    csrr t2, mepc
    addi t2, t2, 4
    csrw mepc, t2
    j resume0
clear0:
    li t2, 0x2000c0a0
    lw t1, 0(t2)
    addi t1, t1, 1
    sw t1, 0(t2)
    li t1, 0xf0
    sw t1, 32(t0)
resume0:
    lw t0, 0(sp)
    lw t1, 4(sp)
    lw t2, 8(sp)
    addi sp, sp, 16
    mret

    .p2align 2
trap1:
    addi sp, sp, -16
    sw t0, 0(sp)
    sw t1, 4(sp)
    sw t2, 8(sp)
    csrr t1, mcause
    li t0, 0x40000000
    sw t1, 112(t0)
    lui t2, 0x80000
    bgeu t1, t2, clear1
    csrr t2, mepc
    addi t2, t2, 4
    csrw mepc, t2
    j resume1
clear1:
    li t2, 0x2000c0a4
    lw t1, 0(t2)
    addi t1, t1, 1
    sw t1, 0(t2)
    li t1, 0xf0
    sw t1, 32(t0)
resume1:
    lw t0, 0(sp)
    lw t1, 4(sp)
    lw t2, 8(sp)
    addi sp, sp, 16
    mret
