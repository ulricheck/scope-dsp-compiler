; NEGATIVE (v0.10, hand-written): an i32 shift by 32 is poison
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_shl_32(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %y = shl i32 %a, 32
  store i32 %y, ptr %po, align 4
  ret void
}
