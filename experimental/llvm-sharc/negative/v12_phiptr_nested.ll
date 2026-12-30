; IR-SUBSET-V12.md §1 negative case: a pointer phi inside a select of pointers
; (a phi is accepted only as the root of the address of a load in its block).
define void @t(ptr %x, ptr %a, ptr %b, ptr %d, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  br i1 %c, label %l, label %j
l:
  br label %j
j:
  %p = phi ptr [ %a, %l ], [ %b, %entry ]
  %e = fcmp ogt float %xv, 1.0
  %q = select i1 %e, ptr %p, ptr %d
  %v = load float, ptr %q, align 4
  store float %v, ptr %o, align 4
  ret void
}
