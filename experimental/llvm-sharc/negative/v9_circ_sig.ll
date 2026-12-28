; contract v0.9 negative case (IR-SUBSET-V9.md): a circular builtin with a wrong signature
define void @t(ptr %b, ptr %o) {
entry:
  %r = call float @__sharc_circ_read(ptr %b, i64 0)
  store float %r, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i64)
