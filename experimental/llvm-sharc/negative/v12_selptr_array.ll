; IR-SUBSET-V12.md §1 negative case: a candidate is a param_array slot itself
; (an array is read through DAG addressing, not as one scalar word).
define void @t(ptr %x, ptr %a, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  %p = select i1 %c, ptr %a, ptr %b
  %v = load float, ptr %p, align 4
  store float %v, ptr %o, align 4
  ret void
}
