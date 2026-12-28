; contract v0.9 negative case (IR-SUBSET-V9.md): the step param also used as data
define void @t(ptr %s, ptr %b, ptr %o) {
entry:
  %sv = load i32, ptr %s, align 4
  call void @__sharc_circ_advance(ptr %b, i32 %sv)
  %f = add i32 %sv, 1
  store i32 %f, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i32)
declare void @__sharc_circ_write(ptr, float)
declare void @__sharc_circ_advance(ptr, i32)
