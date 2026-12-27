; NEGATIVE (v0.8, hand-written): select of i64 values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @select_i64(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = zext i32 %b to i64
  %c = icmp slt i32 %a, %b
  %s = select i1 %c, i64 %x, i64 %y
  %t = trunc i64 %s to i32
  store i32 %t, ptr %po, align 4
  ret void
}
