; IR-SUBSET-V12.md §1 negative case: a load through a pointer phi after a store
; to one of its candidates in the same block (the candidates are loaded in the
; predecessors, before that store).
define void @t(ptr %x, ptr %a, ptr %s, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  br i1 %c, label %l, label %j
l:
  br label %j
j:
  %p = phi ptr [ %s, %l ], [ %a, %entry ]
  store float %xv, ptr %s, align 4
  %v = load float, ptr %p, align 4
  store float %v, ptr %o, align 4
  ret void
}
