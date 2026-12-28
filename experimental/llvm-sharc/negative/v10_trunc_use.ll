; NEGATIVE (v0.10, hand-written): a trunc to i8 used other than by sext/zext to i32
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_trunc_use(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %t = trunc i32 %a to i8
  %u = trunc i32 %b to i8
  %s = add i8 %t, %u
  %y = zext i8 %s to i32
  store i32 %y, ptr %po, align 4
  ret void
}
