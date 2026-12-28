; contract v0.9 negative case (IR-SUBSET-V9.md): an inner-loop access indexed by the outer induction variable
define void @t(ptr %a, ptr %o) {
entry:
  br label %outer
outer:
  %i = phi i64 [ 0, %entry ], [ %in, %olatch ]
  %acc = phi float [ 1.0, %entry ], [ %s, %olatch ]
  br label %inner
inner:
  %j = phi i64 [ 0, %outer ], [ %jn, %inner ]
  %acc2 = phi float [ %acc, %outer ], [ %s2, %inner ]
  %ij = add nuw nsw i64 %i, %j
  %p = getelementptr inbounds float, ptr %a, i64 %ij
  %e = load float, ptr %p, align 4
  %s2 = fadd float %acc2, %e
  %jn = add i64 %j, 1
  %jc = icmp eq i64 %jn, 4
  br i1 %jc, label %olatch, label %inner
olatch:
  %s = phi float [ %s2, %inner ]
  %in = add i64 %i, 1
  %ic = icmp eq i64 %in, 3
  br i1 %ic, label %done, label %outer
done:
  store float %s, ptr %o, align 4
  ret void
}
