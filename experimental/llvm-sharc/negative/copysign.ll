; NEGATIVE (v0.8, hand-written): COPYSIGN is outside contract v0.8
target triple = "x86_64-unknown-linux-gnu"
declare float @llvm.copysign.f32(float, float)
define dso_local void @copysign(ptr %pa, ptr %pb, ptr %po) {
  %a = load float, ptr %pa, align 4
  %b = load float, ptr %pb, align 4
  %m = call float @llvm.copysign.f32(float %a, float %b)
  store float %m, ptr %po, align 4
  ret void
}
