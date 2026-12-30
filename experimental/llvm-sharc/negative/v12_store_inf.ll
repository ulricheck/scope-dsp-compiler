; IR-SUBSET-V12.md §2 negative case: +Inf stored into a state array element.
define void @t(ptr %b, ptr %o) {
entry:
  %p = getelementptr inbounds float, ptr %b, i64 2
  store float 0x7FF0000000000000, ptr %p, align 4
  %e = load float, ptr %b, align 4
  store float %e, ptr %o, align 4
  ret void
}
