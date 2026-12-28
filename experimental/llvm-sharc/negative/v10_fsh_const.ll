; NEGATIVE (v0.10, hand-written): a rotate of constants (not folded)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_fsh_const(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %y = call i32 @llvm.fshl.i32(i32 5, i32 5, i32 3)
  store i32 %y, ptr %po, align 4
  ret void
}
declare i32 @llvm.fshl.i32(i32, i32, i32)
