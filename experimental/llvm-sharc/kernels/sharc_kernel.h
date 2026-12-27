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
/* Contract v0.8 conversions and CLIP (include/lab/DOMAIN_V8.md sections 2
 * and 4). Their semantics are not C's; each maps to one instruction and is
 * defined exactly, with its input domain, in IR-SUBSET-V8.md section 4.
 * A host definition for golden runs is in tests/host_kernels.cpp.
 *   __sharc_float_q31(x)  = FLOAT Rx BY -31   x * 2^-31, round toward zero
 *   __sharc_fix_q31(f)    = FIX Fx BY 31      f * 2^31, round to nearest even
 *   __sharc_float(x)      = FLOAT Rx          round toward zero
 *   __sharc_float_by(x,s) = FLOAT Rx BY Ry    x * 2^s, round toward zero
 *   __sharc_fix(f)        = FIX Fx            round to nearest even
 *   __sharc_fix_by(f,s)   = FIX Fx BY Ry      f * 2^s, round to nearest even
 *   __sharc_trunc_by(f,s) = TRUNC Fx BY Ry    f * 2^s, round toward zero
 *   __sharc_clip(x,y)     = CLIP Rx BY Ry     x limited to [-|y|, |y|] */
float __sharc_float_q31(int32_t x);
int32_t __sharc_fix_q31(float f);
float __sharc_float(int32_t x);
float __sharc_float_by(int32_t x, int32_t s);
int32_t __sharc_fix(float f);
int32_t __sharc_fix_by(float f, int32_t s);
int32_t __sharc_trunc_by(float f, int32_t s);
int32_t __sharc_clip(int32_t x, int32_t y);
#endif
