; NEGATIVE (v0.8, hand-written): arithmetic shift (shifter)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @ashr(ptr %pa, ptr %pb, ptr %po) {
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %y = ashr i32 %a, 3
  store i32 %y, ptr %po, align 4
  ret void
}
