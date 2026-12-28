; contract v0.9 negative case (IR-SUBSET-V9.md): a store through a selected (conditional) address
define void @t(ptr %x, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  %p1 = getelementptr inbounds float, ptr %b, i64 1
  %p2 = getelementptr inbounds float, ptr %b, i64 2
  %p = select i1 %c, ptr %p1, ptr %p2
  store float %xv, ptr %p, align 4
  store float %xv, ptr %o, align 4
  ret void
}
