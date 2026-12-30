; NEGATIVE (IR-SUBSET-V11.md, hand-written): zext of an i1 to i64
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_zext_i1_i64(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp ult i32 %a, %b
  %z = zext i1 %c to i64
  %r = trunc i64 %z to i32
  store i32 %r, ptr %po, align 4
  ret void
}
