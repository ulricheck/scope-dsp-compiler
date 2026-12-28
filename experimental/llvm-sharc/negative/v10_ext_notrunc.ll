; NEGATIVE (v0.10, hand-written): sext of a non-trunc i16 value
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_ext_notrunc(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %t = trunc i32 %a to i16
  %u = trunc i32 %b to i16
  %c = icmp slt i32 %a, %b
  %m = select i1 %c, i16 %t, i16 %u
  %y = sext i16 %m to i32
  store i32 %y, ptr %po, align 4
  ret void
}
