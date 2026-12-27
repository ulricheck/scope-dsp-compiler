; NEGATIVE (v0.8, hand-written): sitofp of an unbounded i32 (FLOAT Rx rounds toward zero, sitofp to nearest)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @sitofp_wide(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %f = sitofp i32 %a to float
  store float %f, ptr %po, align 4
  ret void
}
