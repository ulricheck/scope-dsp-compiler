; NEGATIVE (v0.8, hand-written): fneg with fast-math flags
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @fneg_nsz(ptr %pa, ptr %pb, ptr %po) {
  %a = load float, ptr %pa, align 4
  %b = load float, ptr %pb, align 4
  %n = fneg nsz float %a
  %m = fmul float %n, %b
  store float %m, ptr %po, align 4
  ret void
}
