; NEGATIVE (v0.6, hand-written): a recursive internal function. CALL nesting
; must be bounded by the 28-entry PC stack, so recursion is rejected.
target triple = "x86_64-unknown-linux-gnu"

define internal fastcc float @rec(float %0, float %1) {
  %3 = fmul float %0, %1
  %4 = call fastcc float @rec(float %3, float %1)
  %5 = fadd float %4, %0
  ret float %5
}

define dso_local void @recursion(ptr %0, ptr %1, ptr %2) {
  %4 = load float, ptr %0, align 4
  %5 = load float, ptr %1, align 4
  %6 = call fastcc float @rec(float %4, float %5)
  store float %6, ptr %2, align 4
  ret void
}
