; NEGATIVE (v0.8, hand-written): unsigned conversion has no v0.8 form
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @uitofp(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %f = uitofp i32 %a to float
  store float %f, ptr %po, align 4
  ret void
}
