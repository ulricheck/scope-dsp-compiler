; NEGATIVE (hand-written, IR-SUBSET-V13.md §7): 17 live loads exceed R0-R15 and the .abi declares no spill area.
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

define void @pressure(ptr %a0, ptr %a1, ptr %a2, ptr %a3, ptr %a4, ptr %a5, ptr %a6, ptr %a7, ptr %a8, ptr %a9, ptr %a10, ptr %a11, ptr %a12, ptr %a13, ptr %a14, ptr %a15, ptr %a16, ptr %out) {
  %v0 = load float, ptr %a0, align 4
  %v1 = load float, ptr %a1, align 4
  %v2 = load float, ptr %a2, align 4
  %v3 = load float, ptr %a3, align 4
  %v4 = load float, ptr %a4, align 4
  %v5 = load float, ptr %a5, align 4
  %v6 = load float, ptr %a6, align 4
  %v7 = load float, ptr %a7, align 4
  %v8 = load float, ptr %a8, align 4
  %v9 = load float, ptr %a9, align 4
  %v10 = load float, ptr %a10, align 4
  %v11 = load float, ptr %a11, align 4
  %v12 = load float, ptr %a12, align 4
  %v13 = load float, ptr %a13, align 4
  %v14 = load float, ptr %a14, align 4
  %v15 = load float, ptr %a15, align 4
  %v16 = load float, ptr %a16, align 4
  %s1 = fadd float %v0, %v1
  %s2 = fadd float %s1, %v2
  %s3 = fadd float %s2, %v3
  %s4 = fadd float %s3, %v4
  %s5 = fadd float %s4, %v5
  %s6 = fadd float %s5, %v6
  %s7 = fadd float %s6, %v7
  %s8 = fadd float %s7, %v8
  %s9 = fadd float %s8, %v9
  %s10 = fadd float %s9, %v10
  %s11 = fadd float %s10, %v11
  %s12 = fadd float %s11, %v12
  %s13 = fadd float %s12, %v13
  %s14 = fadd float %s13, %v14
  %s15 = fadd float %s14, %v15
  %s16 = fadd float %s15, %v16
  store float %s16, ptr %out, align 4
  ret void
}
