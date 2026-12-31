; ModuleID = 'kernels/modesel.c'
source_filename = "kernels/modesel.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @modesel(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef writeonly %3, ptr nocapture noundef writeonly %4) local_unnamed_addr #0 {
  %6 = load float, ptr %1, align 4, !tbaa !5
  %7 = load float, ptr %2, align 4, !tbaa !5
  %8 = load i32, ptr %0, align 4, !tbaa !9
  switch i32 %8, label %25 [
    i32 0, label %26
    i32 1, label %9
    i32 2, label %11
    i32 3, label %13
    i32 4, label %15
    i32 5, label %19
    i32 6, label %22
    i32 7, label %24
  ]

9:                                                ; preds = %5
  %10 = fmul float %6, %7
  br label %26

11:                                               ; preds = %5
  %12 = fneg float %6
  br label %26

13:                                               ; preds = %5
  %14 = fmul float %6, 5.000000e-01
  br label %26

15:                                               ; preds = %5
  %16 = fcmp olt float %6, 0.000000e+00
  %17 = fneg float %6
  %18 = select i1 %16, float %17, float %6
  br label %26

19:                                               ; preds = %5
  %20 = fcmp olt float %6, %7
  %21 = select i1 %20, float %6, float %7
  br label %26

22:                                               ; preds = %5
  %23 = fmul float %7, %7
  br label %26

24:                                               ; preds = %5
  br label %26

25:                                               ; preds = %5
  br label %26

26:                                               ; preds = %5, %25, %24, %22, %19, %15, %13, %11, %9
  %27 = phi float [ 0.000000e+00, %25 ], [ 2.000000e+00, %24 ], [ %23, %22 ], [ %21, %19 ], [ %18, %15 ], [ %14, %13 ], [ %12, %11 ], [ %10, %9 ], [ %6, %5 ]
  %28 = phi i32 [ 0, %25 ], [ 128, %24 ], [ 64, %22 ], [ 32, %19 ], [ 16, %15 ], [ 8, %13 ], [ 4, %11 ], [ 2, %9 ], [ 1, %5 ]
  store float %27, ptr %3, align 4, !tbaa !5
  store i32 %28, ptr %4, align 4, !tbaa !9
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
