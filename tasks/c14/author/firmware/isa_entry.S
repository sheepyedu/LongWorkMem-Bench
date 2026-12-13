/* SPDX-License-Identifier: Apache-2.0 */
    .section .text
    .globl run_primary
    .globl run_secondary
run_primary:
    .if HART_SELECT == 0
    mv s11, ra
    j compliance_work
    .else
    li a0, 0x600d600d
    ret
    .endif
run_secondary:
    .if HART_SELECT == 1
    mv s11, ra
    j compliance_work
    .else
    li a0, 0x600d600d
    ret
    .endif
