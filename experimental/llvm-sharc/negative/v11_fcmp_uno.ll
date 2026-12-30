; NEGATIVE (IR-SUBSET-V11.md, hand-written): an unordered fcmp as a value
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_fcmp_uno(ptr %px, ptr %py, ptr %po) {
  %x = load float, ptr %px, align 4
  %y = load float, ptr %py, align 4
  %c = fcmp uno float %x, %y
  %r = zext i1 %c to i32
  store i32 %r, ptr %po, align 4
  ret void
}
