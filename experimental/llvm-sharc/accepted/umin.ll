; ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the NEGATIVE note below is the old reason). Run by llvm_sharc.v11.golden/emulator.
; NEGATIVE (v0.8, hand-written): unsigned min (MIN is signed)
target triple = "x86_64-unknown-linux-gnu"
declare i32 @llvm.umin.i32(i32, i32)
define dso_local void @umin(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %m = call i32 @llvm.umin.i32(i32 %a, i32 %b)
  store i32 %m, ptr %po, align 4
  ret void
}
