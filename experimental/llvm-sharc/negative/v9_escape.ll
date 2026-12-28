; contract v0.9 negative case (IR-SUBSET-V9.md): an array element address escapes into memory
define void @t(ptr %a, ptr %o) {
entry:
  %p = getelementptr inbounds float, ptr %a, i64 2
  store ptr %p, ptr %o, align 4
  ret void
}
