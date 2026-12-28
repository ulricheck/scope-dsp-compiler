; contract v0.9 negative case (IR-SUBSET-V9.md): circular step computed in R registers (no R-to-M move)
define void @t(ptr %x, ptr %s, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %sv = load i32, ptr %s, align 4
  %s2 = add i32 %sv, 1
  call void @__sharc_circ_advance(ptr %b, i32 %s2)
  store float %xv, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i32)
declare void @__sharc_circ_write(ptr, float)
declare void @__sharc_circ_advance(ptr, i32)
