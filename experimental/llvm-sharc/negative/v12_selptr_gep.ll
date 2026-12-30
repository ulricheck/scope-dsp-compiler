; IR-SUBSET-V12.md §1 negative case: one candidate of a chosen pointer is an
; element of a state array with a variable index (not a scalar slot argument).
define void @t(ptr %x, ptr %k, ptr %b, ptr %o) {
entry:
  %xv = load float, ptr %x, align 4
  %kv = load i32, ptr %k, align 4
  %i = and i32 %kv, 7
  %ix = zext i32 %i to i64
  %p1 = getelementptr inbounds float, ptr %b, i64 %ix
  %c = fcmp olt float %xv, 0.0
  %p = select i1 %c, ptr %p1, ptr %x
  %v = load float, ptr %p, align 4
  store float %v, ptr %o, align 4
  ret void
}
