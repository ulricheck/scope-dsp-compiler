; NEGATIVE (IR-SUBSET-V11.md, hand-written): a compare of two i1 values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_icmp_i1(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp slt i32 %a, %b
  %d = icmp sgt i32 %a, 0
  %e = icmp ult i1 %c, %d
  %r = zext i1 %e to i32
  store i32 %r, ptr %po, align 4
  ret void
}
