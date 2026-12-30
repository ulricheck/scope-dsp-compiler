; NEGATIVE (IR-SUBSET-V11.md, hand-written): llvm.umin of i16 values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_umin_i16(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = trunc i32 %a to i16
  %y = trunc i32 %b to i16
  %m = call i16 @llvm.umin.i16(i16 %x, i16 %y)
  %r = zext i16 %m to i32
  store i32 %r, ptr %po, align 4
  ret void
}
declare i16 @llvm.umin.i16(i16, i16)
