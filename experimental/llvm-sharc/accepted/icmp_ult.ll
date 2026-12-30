; ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the NEGATIVE note below is the old reason). Run by llvm_sharc.v11.golden/emulator.
; NEGATIVE (v0.8, hand-written): unsigned compare of two values (COMP is signed)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @icmp_ult(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp ult i32 %a, %b
  %s = select i1 %c, i32 %a, i32 %b
  store i32 %s, ptr %po, align 4
  ret void
}
