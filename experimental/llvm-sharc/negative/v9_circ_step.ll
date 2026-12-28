; contract v0.9 negative case (IR-SUBSET-V9.md): circular advance by -16 with L = 16
define void @t(ptr %x, ptr %s, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  call void @__sharc_circ_write(ptr %b, float %xv)
  call void @__sharc_circ_advance(ptr %b, i32 -16)
  store float %xv, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i32)
declare void @__sharc_circ_write(ptr, float)
declare void @__sharc_circ_advance(ptr, i32)
