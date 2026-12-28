; contract v0.9 negative case (IR-SUBSET-V9.md): circular read offset 16 with L = 16
define void @t(ptr %x, ptr %s, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %r = call float @__sharc_circ_read(ptr %b, i32 16)
  store float %r, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i32)
declare void @__sharc_circ_write(ptr, float)
declare void @__sharc_circ_advance(ptr, i32)
