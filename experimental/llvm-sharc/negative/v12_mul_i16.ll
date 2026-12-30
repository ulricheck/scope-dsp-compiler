; IR-SUBSET-V12.md §3 negative case: an i16 mul by a constant (only i32).
define void @t(ptr %pa, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %t = trunc i32 %a to i16
  %m = mul i16 %t, 3
  %e = sext i16 %m to i32
  store i32 %e, ptr %po, align 4
  ret void
}
