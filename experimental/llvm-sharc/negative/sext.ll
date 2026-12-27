; NEGATIVE (v0.8, hand-written): sign extension to i64 (no sign-fill without the shifter)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @sext(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = sext i32 %a to i64
  %y = lshr i64 %x, 32
  %t = trunc i64 %y to i32
  store i32 %t, ptr %po, align 4
  ret void
}
