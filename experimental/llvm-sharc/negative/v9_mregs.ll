; contract v0.9 negative case (IR-SUBSET-V9.md): nine distinct circular read offsets need nine M registers
define void @t(ptr %b, ptr %o) {
entry:
  %r1 = call float @__sharc_circ_read(ptr %b, i32 1)
  %r2 = call float @__sharc_circ_read(ptr %b, i32 2)
  %s2 = fadd float %r1, %r2
  %r3 = call float @__sharc_circ_read(ptr %b, i32 3)
  %s3 = fadd float %s2, %r3
  %r4 = call float @__sharc_circ_read(ptr %b, i32 4)
  %s4 = fadd float %s3, %r4
  %r5 = call float @__sharc_circ_read(ptr %b, i32 5)
  %s5 = fadd float %s4, %r5
  %r6 = call float @__sharc_circ_read(ptr %b, i32 6)
  %s6 = fadd float %s5, %r6
  %r7 = call float @__sharc_circ_read(ptr %b, i32 7)
  %s7 = fadd float %s6, %r7
  %r8 = call float @__sharc_circ_read(ptr %b, i32 8)
  %s8 = fadd float %s7, %r8
  %r9 = call float @__sharc_circ_read(ptr %b, i32 9)
  %s9 = fadd float %s8, %r9
  store float %s9, ptr %o, align 4
  ret void
}
declare float @__sharc_circ_read(ptr, i32)
declare void @__sharc_circ_write(ptr, float)
declare void @__sharc_circ_advance(ptr, i32)
