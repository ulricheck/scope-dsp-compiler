; NEGATIVE (IR-SUBSET-V11.md, hand-written): an i1 value stored to memory
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_i1_store(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp ult i32 %a, %b
  store i1 %c, ptr %po, align 1
  ret void
}
