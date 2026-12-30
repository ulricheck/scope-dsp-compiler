; ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the NEGATIVE note below is the old reason). Run by llvm_sharc.v11.golden/emulator.
; NEGATIVE (v0.8, hand-written): sub nsw (SHARC sub wraps)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @sub_nsw(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %d = sub nsw i32 %a, %b
  store i32 %d, ptr %po, align 4
  ret void
}
