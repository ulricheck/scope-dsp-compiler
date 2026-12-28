; NEGATIVE (v0.10, hand-written): a shift of two constants (not folded)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_shift_const(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %y = lshr i32 -16, 2
  store i32 %y, ptr %po, align 4
  ret void
}
