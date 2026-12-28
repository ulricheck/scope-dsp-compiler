; contract v0.9 negative case (IR-SUBSET-V9.md): a plain load from a circular buffer slot
define void @t(ptr %x, ptr %s, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %p = getelementptr inbounds float, ptr %b, i64 3
  %r = load float, ptr %p, align 4
  store float %r, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i32)
declare void @__sharc_circ_write(ptr, float)
declare void @__sharc_circ_advance(ptr, i32)
