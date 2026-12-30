; NEGATIVE (IR-SUBSET-V11.md, hand-written): integer arithmetic on i1 values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_i1_add(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp ult i32 %a, %b
  %d = icmp eq i32 %a, 7
  %s = add i1 %c, %d
  %r = zext i1 %s to i32
  store i32 %r, ptr %po, align 4
  ret void
}
