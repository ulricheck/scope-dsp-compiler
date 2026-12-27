; NEGATIVE (v0.8, hand-written): shift by other than 32 needs the shifter
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @shl_31(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = shl i64 %x, 31
  %t = trunc i64 %y to i32
  store i32 %t, ptr %po, align 4
  ret void
}
