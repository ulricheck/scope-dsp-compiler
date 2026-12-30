; IR-SUBSET-V12.md §3 negative case: mul of two non-constant i32 values (no
; integer multiply in any contract).
define void @t(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %m = mul nsw i32 %a, %b
  store i32 %m, ptr %po, align 4
  ret void
}
