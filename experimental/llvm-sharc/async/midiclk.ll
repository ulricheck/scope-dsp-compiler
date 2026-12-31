; ModuleID = 'async/midiclk.c'
source_filename = "async/midiclk.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @midiclk(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef %2, ptr nocapture noundef %3, ptr nocapture noundef writeonly %4, ptr nocapture noundef writeonly %5) local_unnamed_addr #0 {
  %7 = load i32, ptr %0, align 4, !tbaa !5
  %8 = load i32, ptr %1, align 4, !tbaa !5
  %9 = load i32, ptr %3, align 4, !tbaa !5
  %10 = load i32, ptr %2, align 4, !tbaa !5
  %11 = xor i32 %10, %7
  %12 = icmp slt i32 %11, 0
  br i1 %12, label %13, label %20

13:                                               ; preds = %6
  %14 = and i32 %7, 16711680
  switch i32 %14, label %20 [
    i32 16252928, label %15
    i32 16384000, label %19
  ]

15:                                               ; preds = %13
  %16 = add nsw i32 %9, 1
  %17 = icmp slt i32 %16, %8
  br i1 %17, label %20, label %18

18:                                               ; preds = %15
  br label %20

19:                                               ; preds = %13
  br label %20

20:                                               ; preds = %18, %15, %19, %13, %6
  %21 = phi float [ 0.000000e+00, %6 ], [ 1.000000e+00, %18 ], [ 0.000000e+00, %15 ], [ 0.000000e+00, %19 ], [ 0.000000e+00, %13 ]
  %22 = phi i32 [ %9, %6 ], [ 0, %18 ], [ %16, %15 ], [ 0, %19 ], [ %9, %13 ]
  store i32 %7, ptr %2, align 4, !tbaa !5
  store i32 %22, ptr %3, align 4, !tbaa !5
  store float %21, ptr %4, align 4, !tbaa !9
  store i32 %22, ptr %5, align 4, !tbaa !5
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
!6 = !{!"int", !7, i64 0}
!7 = !{!"omnipotent char", !8, i64 0}
!8 = !{!"Simple C/C++ TBAA"}
!9 = !{!10, !10, i64 0}
!10 = !{!"float", !7, i64 0}
