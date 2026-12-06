/* SiliconECO carrier adapter for riscv-tests' scalar macros. */
#ifndef SILICONECO_RISCV_TEST_H
#define SILICONECO_RISCV_TEST_H
#define TESTNUM gp
#define RVTEST_RV32U
#define RVTEST_RV64U
#define RVTEST_RV32M
#define RVTEST_RV64M
#define RVTEST_CODE_BEGIN .section .text; .balign 4; .globl compliance_work; compliance_work:
#define RVTEST_CODE_END
#define RVTEST_DATA_BEGIN .balign 16
#define RVTEST_DATA_END
#define RVTEST_PASS li a0, 0x600d600d; jr s11
#define RVTEST_FAIL lui a0, 0xbad00; or a0, a0, gp; jr s11
#endif
