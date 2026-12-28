; NEGATIVE (v0.10, hand-written): an i64 rotate
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v10_fsh_i64(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %r = call i64 @llvm.fshr.i64(i64 %x, i64 %x, i64 7)
  %y = trunc i64 %r to i32
  store i32 %y, ptr %po, align 4
  ret void
}
declare i64 @llvm.fshr.i64(i64, i64, i64)
