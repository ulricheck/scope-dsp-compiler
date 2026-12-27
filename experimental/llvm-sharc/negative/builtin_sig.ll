; NEGATIVE (v0.8, hand-written): a v0.8 builtin with the wrong signature
target triple = "x86_64-unknown-linux-gnu"
declare i32 @__sharc_fix_q31(i32)
define dso_local void @builtin_sig(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %r = call i32 @__sharc_fix_q31(i32 %a)
  store i32 %r, ptr %po, align 4
  ret void
}
