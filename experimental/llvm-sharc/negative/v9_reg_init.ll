; contract v0.9 negative case (IR-SUBSET-V9.md): a register-count loop whose induction variable starts at 1
define void @t(ptr %pn, ptr %b, ptr %o) {
entry:
  %n = load i32, ptr %pn, align 4
  %t = add i32 %n, -2
  %c = icmp ult i32 %t, 6
  br i1 %c, label %pre, label %done
pre:
  br label %loop
loop:
  %i = phi i32 [ 1, %pre ], [ %nx, %loop ]
  %ix = zext i32 %i to i64
  %p = getelementptr inbounds float, ptr %b, i64 %ix
  %e = load float, ptr %p, align 4
  %m = fadd float %e, %e
  store float %m, ptr %p, align 4
  %nx = add i32 %i, 1
  %ec = icmp eq i32 %nx, %n
  br i1 %ec, label %post, label %loop
post:
  br label %done
done:
  %r = phi float [ 0.0, %entry ], [ %m, %post ]
  store float %r, ptr %o, align 4
  ret void
}
