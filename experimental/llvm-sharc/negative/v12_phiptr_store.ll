; IR-SUBSET-V12.md §1 negative case: a store through a pointer phi.
define void @t(ptr %x, ptr %s1, ptr %s2, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  br i1 %c, label %l, label %j
l:
  br label %j
j:
  %p = phi ptr [ %s1, %l ], [ %s2, %entry ]
  store float %xv, ptr %p, align 4
  store float %xv, ptr %o, align 4
  ret void
}
