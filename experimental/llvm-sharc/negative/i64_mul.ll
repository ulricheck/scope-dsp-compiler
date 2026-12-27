; NEGATIVE (v0.8, hand-written): i64 multiply
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @i64_mul(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = zext i32 %b to i64
  %m = mul i64 %x, %y
  %t = trunc i64 %m to i32
  store i32 %t, ptr %po, align 4
  ret void
}
