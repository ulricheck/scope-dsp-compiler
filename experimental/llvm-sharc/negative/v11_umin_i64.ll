; NEGATIVE (IR-SUBSET-V11.md, hand-written): llvm.umin of i64 values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_umin_i64(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = zext i32 %b to i64
  %m = call i64 @llvm.umin.i64(i64 %x, i64 %y)
  %r = trunc i64 %m to i32
  store i32 %r, ptr %po, align 4
  ret void
}
declare i64 @llvm.umin.i64(i64, i64)
