; contract v0.9 negative case (IR-SUBSET-V9.md): an i8 offset of 6 bytes is not a word
define void @t(ptr %a, ptr %o) {
entry:
  %p = getelementptr inbounds i8, ptr %a, i64 6
  %e = load float, ptr %p, align 4
  store float %e, ptr %o, align 4
  ret void
}
