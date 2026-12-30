; ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the NEGATIVE note below is the old reason). Run by llvm_sharc.v11.golden/emulator.
; NEGATIVE (v0.4, hand-written): an integer value merged at a join (phi i32).
; Phi copies are float PASS operations; contract v0.7 has no integer register
; copy, so only float phis are supported.
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @int_phi(ptr %0, ptr %1, ptr %2, ptr %3) {
  %5 = load float, ptr %0, align 4
  %6 = load float, ptr %1, align 4
  %7 = load i32, ptr %2, align 4
  %8 = fcmp ogt float %5, %6
  br i1 %8, label %9, label %11
9:
  %10 = add i32 %7, 7
  br label %11
11:
  %12 = phi i32 [ %10, %9 ], [ %7, %4 ]
  store i32 %12, ptr %3, align 4
  ret void
}
