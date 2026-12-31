; ModuleID = 'kernels/drumsw.c'
source_filename = "kernels/drumsw.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @drumsw(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef writeonly %2, ptr nocapture noundef writeonly %3, ptr nocapture noundef writeonly %4) local_unnamed_addr #0 {
  %6 = load float, ptr %1, align 4, !tbaa !5
  %7 = load i32, ptr %0, align 4, !tbaa !9
  switch i32 %7, label %19 [
    i32 35, label %21
    i32 36, label %21
    i32 38, label %8
    i32 40, label %8
    i32 42, label %10
    i32 44, label %10
    i32 46, label %12
    i32 49, label %14
    i32 57, label %14
    i32 -1, label %16
    i32 2147483647, label %17
    i32 -2147483648, label %18
  ]

8:                                                ; preds = %5, %5
  %9 = fmul float %6, 7.500000e-01
  br label %21

10:                                               ; preds = %5, %5
  %11 = fmul float %6, 5.000000e-01
  br label %21

12:                                               ; preds = %5
  %13 = fmul float %6, 6.250000e-01
  br label %21

14:                                               ; preds = %5, %5
  %15 = fmul float %6, 8.750000e-01
  br label %21

16:                                               ; preds = %5
  br label %21

17:                                               ; preds = %5
  br label %21

18:                                               ; preds = %5
  br label %21

19:                                               ; preds = %5
  %20 = fmul float %6, 1.250000e-01
  br label %21

21:                                               ; preds = %5, %5, %19, %18, %17, %16, %14, %12, %10, %8
  %22 = phi i32 [ 15, %19 ], [ 6, %18 ], [ 7, %17 ], [ 0, %16 ], [ 5, %14 ], [ 4, %12 ], [ 3, %10 ], [ 2, %8 ], [ 1, %5 ], [ 1, %5 ]
  %23 = phi float [ %20, %19 ], [ -1.000000e+00, %18 ], [ 1.000000e+00, %17 ], [ 0.000000e+00, %16 ], [ %15, %14 ], [ %13, %12 ], [ %11, %10 ], [ %9, %8 ], [ %6, %5 ], [ %6, %5 ]
  %24 = phi i32 [ 0, %19 ], [ 1, %18 ], [ 1, %17 ], [ 0, %16 ], [ 1, %14 ], [ 1, %12 ], [ 1, %10 ], [ 1, %8 ], [ 1, %5 ], [ 1, %5 ]
  store i32 %22, ptr %2, align 4, !tbaa !9
  store float %23, ptr %3, align 4, !tbaa !5
  store i32 %24, ptr %4, align 4, !tbaa !9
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
