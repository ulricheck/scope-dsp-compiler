; contract v0.9 negative case (IR-SUBSET-V9.md): eight address streams in one loop would need I7
define void @t(ptr %a0, ptr %a1, ptr %a2, ptr %a3, ptr %a4, ptr %a5, ptr %a6, ptr %a7, ptr %o) {
entry:
  br label %loop
loop:
  %i = phi i64 [ 0, %entry ], [ %n, %loop ]
  %acc = phi float [ 1.0, %entry ], [ %s, %loop ]
  %p0 = getelementptr inbounds float, ptr %a0, i64 %i
  %e0 = load float, ptr %p0, align 4
  %t0 = fadd float %acc, %e0
  %p1 = getelementptr inbounds float, ptr %a1, i64 %i
  %e1 = load float, ptr %p1, align 4
  %t1 = fadd float %t0, %e1
  %p2 = getelementptr inbounds float, ptr %a2, i64 %i
  %e2 = load float, ptr %p2, align 4
  %t2 = fadd float %t1, %e2
  %p3 = getelementptr inbounds float, ptr %a3, i64 %i
  %e3 = load float, ptr %p3, align 4
  %t3 = fadd float %t2, %e3
  %p4 = getelementptr inbounds float, ptr %a4, i64 %i
  %e4 = load float, ptr %p4, align 4
  %t4 = fadd float %t3, %e4
  %p5 = getelementptr inbounds float, ptr %a5, i64 %i
  %e5 = load float, ptr %p5, align 4
  %t5 = fadd float %t4, %e5
  %p6 = getelementptr inbounds float, ptr %a6, i64 %i
  %e6 = load float, ptr %p6, align 4
  %t6 = fadd float %t5, %e6
  %p7 = getelementptr inbounds float, ptr %a7, i64 %i
  %e7 = load float, ptr %p7, align 4
  %s = fadd float %t6, %e7
  %n = add nuw nsw i64 %i, 1
  %c = icmp eq i64 %n, 8
  br i1 %c, label %done, label %loop
done:
  store float %s, ptr %o, align 4
  ret void
}
