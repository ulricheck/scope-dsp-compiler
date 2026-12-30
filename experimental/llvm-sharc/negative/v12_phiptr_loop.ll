; IR-SUBSET-V12.md §1 negative case: a pointer phi in a counted loop header
; (its back edge would load a candidate at the latch).
define void @t(ptr %a, ptr %b, ptr %o) {
entry:
  br label %h
h:
  %i = phi i32 [ 0, %entry ], [ %n, %h ]
  %acc = phi float [ 0.0, %entry ], [ %s, %h ]
  %p = phi ptr [ %a, %entry ], [ %b, %h ]
  %v = load float, ptr %p, align 4
  %s = fadd float %acc, %v
  %n = add nuw nsw i32 %i, 1
  %e = icmp eq i32 %n, 4
  br i1 %e, label %x, label %h
x:
  store float %s, ptr %o, align 4
  ret void
}
