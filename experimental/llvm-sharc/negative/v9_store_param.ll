; contract v0.9 negative case (IR-SUBSET-V9.md): a store to a param_array slot
define void @t(ptr %x, ptr %a, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %p = getelementptr inbounds float, ptr %a, i64 2
  store float %xv, ptr %p, align 4
  store float %xv, ptr %o, align 4
  ret void
}
