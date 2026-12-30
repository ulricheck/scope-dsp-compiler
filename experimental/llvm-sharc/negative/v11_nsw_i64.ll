; NEGATIVE (IR-SUBSET-V11.md, hand-written): nsw on an i64 add (the carry chain wraps)
target triple = "x86_64-unknown-linux-gnu"

define dso_local void @v11_nsw_i64(ptr %pa, ptr %pb, ptr %po) {
entry:
  %a = load i32, ptr %pa, align 4
  %b = load i32, ptr %pb, align 4
  %x = zext i32 %a to i64
  %y = zext i32 %b to i64
  %s = add nsw i64 %x, %y
  %t = trunc i64 %s to i32
  store i32 %t, ptr %po, align 4
  ret void
}
