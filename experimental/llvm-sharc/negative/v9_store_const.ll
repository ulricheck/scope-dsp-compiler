; contract v0.9 negative case (IR-SUBSET-V9.md): a constant stored into an array element
define void @t(ptr %b, ptr %o) {
entry:
  %p = getelementptr inbounds float, ptr %b, i64 1
  store float 1.0, ptr %p, align 4
  %e = load float, ptr %b, align 4
  store float %e, ptr %o, align 4
  ret void
}
