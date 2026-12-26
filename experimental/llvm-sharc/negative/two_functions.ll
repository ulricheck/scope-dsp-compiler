; NEGATIVE (hand-written): a second function definition (unlinked graph).
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

define void @two(ptr %a, ptr %b, ptr %c, ptr %out) {
  %x = load float, ptr %a, align 4
  call void @helper(ptr %out, float %x)
  ret void
}
define void @helper(ptr %p, float %v) {
  store float %v, ptr %p, align 4
  ret void
}
