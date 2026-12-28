; NEGATIVE (v0.10, hand-written): an i64 arithmetic shift by 32
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_ashr_i64(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %h = shl i64 %x, 32
  %r = ashr i64 %h, 32
  %y = trunc i64 %r to i32
  store i32 %y, ptr %po, align 4
  ret void
}
