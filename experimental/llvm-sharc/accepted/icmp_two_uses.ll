; ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the NEGATIVE note below is the old reason). Run by llvm_sharc.v11.golden/emulator.
; NEGATIVE (v0.8, hand-written): an integer compare with two select users
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @icmp_two_uses(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %c = icmp slt i32 %a, %b
  %s = select i1 %c, i32 %a, i32 %b
  %u = select i1 %c, i32 %b, i32 %a
  %r = xor i32 %s, %u
  store i32 %r, ptr %po, align 4
  ret void
}
