; NEGATIVE (v0.8, hand-written): unsigned conversion has no v0.8 form
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @fptoui(ptr %pa, ptr %pb, ptr %po) {
  %a = load float, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %i = fptoui float %a to i32
  store i32 %i, ptr %po, align 4
  ret void
}
