; ACCEPTED since IR-SUBSET-V12.md (moved from negative/): §1 load through a chosen pointer / §2 constant store.
; IR-SUBSET-V11.md §7 negative case: `*out = (*level > 0.0f) ? *a : *b` at
; clang-18 -O1. InstCombine sinks the two loads into one load of a pointer phi,
; SimplifyCFG turns the phi into a select of pointers; the load through it is
; rejected (loading both inputs into locals first is accepted).
define void @t(ptr %a, ptr %b, ptr %level, ptr %out) {
entry:
  %l = load float, ptr %level, align 4
  %c = fcmp ogt float %l, 0.0
  %p = select i1 %c, ptr %a, ptr %b
  %v = load float, ptr %p, align 4
  store float %v, ptr %out, align 4
  ret void
}
