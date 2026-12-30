; ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the NEGATIVE note below is the old reason). Run by llvm_sharc.v11.golden/emulator.
; NEGATIVE (v0.8, hand-written): branch on an unsigned compare of two values
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @icmp_ult_br(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp ult i32 %a, %b
  br i1 %c, label %t, label %e
t:
  %x = add i32 %a, 1
  store i32 %x, ptr %po, align 4
  br label %e2
e:
  store i32 %b, ptr %po, align 4
  br label %e2
e2:
  ret void
}
