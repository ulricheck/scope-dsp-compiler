; NEGATIVE (v0.7, hand-written): a conditional branch inside a counted loop
; body. Branches while a loop is active are unsupported_state (DOMAIN_V7 §3).
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @loop_branch(ptr %0, ptr %1, ptr %2, ptr %3) {
  %5 = load float, ptr %0, align 4
  %6 = load float, ptr %2, align 4
  %7 = load float, ptr %1, align 4
  br label %head
exit:
  store float %y, ptr %3, align 4
  ret void
head:
  %i = phi i32 [ 0, %4 ], [ %in, %join ]
  %v = phi float [ %5, %4 ], [ %y, %join ]
  %c = fcmp ogt float %v, %6
  br i1 %c, label %then, label %join
then:
  %d = fsub float %v, %6
  %e = fmul float %7, %d
  br label %join
join:
  %m = phi float [ %e, %then ], [ %v, %head ]
  %y = fmul float %7, %m
  %in = add i32 %i, 1
  %t = icmp eq i32 %in, 4
  br i1 %t, label %exit, label %head
}
