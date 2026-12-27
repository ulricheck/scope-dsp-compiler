; NEGATIVE (v0.8, hand-written): compare of i64 values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @icmp_i64(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = zext i32 %b to i64
  %c = icmp slt i64 %x, %y
  %s = select i1 %c, i32 %a, i32 %b
  store i32 %s, ptr %po, align 4
  ret void
}
