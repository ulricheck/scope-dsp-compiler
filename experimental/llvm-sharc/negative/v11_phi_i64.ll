; NEGATIVE (IR-SUBSET-V11.md, hand-written): an i64 phi
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_phi_i64(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = zext i32 %b to i64
  %c = icmp slt i32 %a, %b
  br i1 %c, label %t, label %j
t:
  br label %j
j:
  %p = phi i64 [ %x, %t ], [ %y, %entry ]
  %r = trunc i64 %p to i32
  store i32 %r, ptr %po, align 4
  ret void
}
