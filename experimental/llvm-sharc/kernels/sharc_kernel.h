/* SHARC Lab A8 -- original kernel conventions (no vendor or g21k code).
 * Every kernel is `void name(<pointer per slot>)`. Each pointer names one
 * 32-bit slot of the restricted kernel ABI (research/llvm/MEMORY-MODEL.md);
 * its role and DM address come from the matching .abi manifest, not from C.
 * Only *p (offset 0) may be accessed. */
#ifndef SHARC_KERNEL_H
#define SHARC_KERNEL_H
#include <stdint.h>
/* 1.31 signed fractional multiply, Rn = Rx * Ry (SSFR) (contract v0.2
 * mul_ssfr, DOMAIN_V2). The compiler maps calls to this exact symbol;
 * a host definition for golden runs is in tests/host_builtins.c. */
int32_t __sharc_mul_ssfr(int32_t x, int32_t y);
#endif
