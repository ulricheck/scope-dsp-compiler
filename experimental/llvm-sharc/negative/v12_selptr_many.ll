; IR-SUBSET-V12.md §1 negative case: nine candidates (at most eight).
define void @t(ptr %k, ptr %a0, ptr %a1, ptr %a2, ptr %a3, ptr %a4, ptr %a5, ptr %a6, ptr %a7, ptr %a8, ptr %o) {
entry:
  %kv = load i32, ptr %k, align 4
  %c0 = icmp eq i32 %kv, 0
  %c1 = icmp eq i32 %kv, 1
  %c2 = icmp eq i32 %kv, 2
  %c3 = icmp eq i32 %kv, 3
  %c4 = icmp eq i32 %kv, 4
  %c5 = icmp eq i32 %kv, 5
  %c6 = icmp eq i32 %kv, 6
  %c7 = icmp eq i32 %kv, 7
  %p7 = select i1 %c7, ptr %a7, ptr %a8
  %p6 = select i1 %c6, ptr %a6, ptr %p7
  %p5 = select i1 %c5, ptr %a5, ptr %p6
  %p4 = select i1 %c4, ptr %a4, ptr %p5
  %p3 = select i1 %c3, ptr %a3, ptr %p4
  %p2 = select i1 %c2, ptr %a2, ptr %p3
  %p1 = select i1 %c1, ptr %a1, ptr %p2
  %p0 = select i1 %c0, ptr %a0, ptr %p1
  %v = load i32, ptr %p0, align 4
  store i32 %v, ptr %o, align 4
  ret void
}
