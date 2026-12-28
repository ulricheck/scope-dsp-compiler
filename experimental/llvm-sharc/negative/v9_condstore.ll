; contract v0.9 negative case (IR-SUBSET-V9.md): a store to an array stream in a conditional block
define void @t(ptr %g, ptr %b, ptr %o) {
entry:
  %gv = load float, ptr %g, align 4
  br label %loop
loop:
  %i = phi i64 [ 0, %entry ], [ %n, %latch ]
  %p = getelementptr inbounds float, ptr %b, i64 %i
  %e = load float, ptr %p, align 4
  %c0 = fcmp olt float %e, %gv
  br i1 %c0, label %then, label %latch
then:
  store float %gv, ptr %p, align 4
  br label %latch
latch:
  %n = add nuw nsw i64 %i, 1
  %c = icmp eq i64 %n, 8
  br i1 %c, label %done, label %loop
done:
  store float %gv, ptr %o, align 4
  ret void
}
