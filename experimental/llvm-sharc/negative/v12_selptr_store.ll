; IR-SUBSET-V12.md §1 negative case: a store through a select of two scalar
; slot pointers (a conditional store) stays rejected.
define void @t(ptr %x, ptr %s1, ptr %s2, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  %p = select i1 %c, ptr %s1, ptr %s2
  store float %xv, ptr %p, align 4
  store float %xv, ptr %o, align 4
  ret void
}
