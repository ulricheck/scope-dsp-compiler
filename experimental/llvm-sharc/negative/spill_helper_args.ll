; NEGATIVE (hand-written, IR-SUBSET-V13.md §7): at max_regs 3 a three-argument helper leaves no spillable value.
define internal float @h(float %x, float %y, float %z) {
  %m = fmul float %x, %y
  %s = fadd float %m, %z
  ret float %s
}
define void @t(ptr %pa, ptr %pb, ptr %pc, ptr %o0) {
  %a = load float, ptr %pa, align 4
  %b = load float, ptr %pb, align 4
  %c = load float, ptr %pc, align 4
  %r = call float @h(float %a, float %b, float %c)
  store float %r, ptr %o0, align 4
  ret void
}
