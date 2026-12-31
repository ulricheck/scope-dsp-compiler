; ModuleID = 'accepted/switch.c'
source_filename = "accepted/switch.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @switch_k(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef writeonly %2) local_unnamed_addr #0 {
  %4 = load float, ptr %1, align 4, !tbaa !5
  %5 = load i32, ptr %0, align 4, !tbaa !9
  switch i32 %5, label %13 [
    i32 0, label %6
    i32 1, label %8
    i32 5, label %11
  ]

6:                                                ; preds = %3
  %7 = fmul float %4, 2.000000e+00
  br label %13

8:                                                ; preds = %3
  %9 = fmul float %4, 3.000000e+00
  %10 = fadd float %9, 1.000000e+00
  br label %13

11:                                               ; preds = %3
  %12 = fadd float %4, 9.000000e+00
  br label %13

13:                                               ; preds = %3, %11, %8, %6
  %14 = phi float [ %4, %3 ], [ %12, %11 ], [ %10, %8 ], [ %7, %6 ]
  store float %14, ptr %2, align 4, !tbaa !5
  ret void
}

attributes #0 = { mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }

!llvm.module.flags = !{!0, !1, !2, !3}
!llvm.ident = !{!4}

!0 = !{i32 1, !"wchar_size", i32 4}
!1 = !{i32 8, !"PIC Level", i32 2}
!2 = !{i32 7, !"PIE Level", i32 2}
!3 = !{i32 7, !"uwtable", i32 2}
!4 = !{!"Ubuntu clang version 18.1.3 (1ubuntu1)"}
!5 = !{!6, !6, i64 0}
!6 = !{!"float", !7, i64 0}
!7 = !{!"omnipotent char", !8, i64 0}
!8 = !{!"Simple C/C++ TBAA"}
!9 = !{!10, !10, i64 0}
!10 = !{!"int", !7, i64 0}
