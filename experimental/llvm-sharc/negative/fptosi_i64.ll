; NEGATIVE (v0.8, hand-written): fptosi to i64
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @fptosi_i64(ptr %pa, ptr %pb, ptr %po) {
  %a = load float, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %i = fptosi float %a to i64
  %t = trunc i64 %i to i32
  store i32 %t, ptr %po, align 4
  ret void
}
