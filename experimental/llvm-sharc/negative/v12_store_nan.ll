; IR-SUBSET-V12.md §2 negative case: a NaN constant is outside the numeric domain.
define void @t(ptr %x, ptr %o, ptr %o2) {
entry:
  %xv = load float, ptr %x, align 4
  store float %xv, ptr %o, align 4
  store float 0x7FF8000000000000, ptr %o2, align 4
  ret void
}
