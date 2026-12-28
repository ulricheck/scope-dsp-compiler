; NEGATIVE (v0.10, hand-written): count leading zeros (LEFTZ is outside the v0.10 subset)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_ctlz(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %y = call i32 @llvm.ctlz.i32(i32 %a, i1 false)
  store i32 %y, ptr %po, align 4
  ret void
}
declare i32 @llvm.ctlz.i32(i32, i1)
