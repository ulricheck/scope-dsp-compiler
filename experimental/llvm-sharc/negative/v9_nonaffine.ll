; contract v0.9 negative case (IR-SUBSET-V9.md): index i*i is not affine
define void @t(ptr %a, ptr %o) {
entry:
  br label %loop
loop:
  %i = phi i64 [ 0, %entry ], [ %n, %loop ]
  %acc = phi float [ 1.0, %entry ], [ %s, %loop ]
  %q = mul i64 %i, %i
  %p = getelementptr inbounds float, ptr %a, i64 %q
  %e = load float, ptr %p, align 4
  %s = fadd float %acc, %e
  %n = add nuw nsw i64 %i, 1
  %c = icmp eq i64 %n, 3
  br i1 %c, label %done, label %loop
done:
  store float %s, ptr %o, align 4
  ret void
}
