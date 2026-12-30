; IR-SUBSET-V12.md §2 negative case: -0.0 is outside the numeric domain N0.
define void @t(ptr %x, ptr %o, ptr %s) {
entry:
  %xv = load float, ptr %x, align 4
  store float %xv, ptr %o, align 4
  store float -0.0, ptr %s, align 4
  ret void
}
