; IR-SUBSET-V12.md §1 negative case: a candidate is a sync_out slot (write-only).
define void @t(ptr %x, ptr %a, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %c = fcmp olt float %xv, 0.0
  %p = select i1 %c, ptr %a, ptr %o
  %v = load float, ptr %p, align 4
  store float %v, ptr %o, align 4
  ret void
}
