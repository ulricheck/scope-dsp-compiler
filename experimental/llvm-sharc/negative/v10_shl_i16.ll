; NEGATIVE (v0.10, hand-written): an i16 shift
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_shl_i16(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %t = trunc i32 %a to i16
  %s = shl i16 %t, 3
  %y = sext i16 %s to i32
  store i32 %y, ptr %po, align 4
  ret void
}
