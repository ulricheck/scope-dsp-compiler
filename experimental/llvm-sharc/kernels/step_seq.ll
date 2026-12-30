; ModuleID = 'kernels/step_seq.c'
source_filename = "kernels/step_seq.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @step_seq(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef %3, ptr nocapture noundef %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef writeonly %9, ptr nocapture noundef writeonly %10) local_unnamed_addr #0 {
  %12 = load i32, ptr %0, align 4, !tbaa !5
  %13 = icmp sgt i32 %12, 0
  %14 = zext i1 %13 to i32
  br i1 %13, label %15, label %18

15:                                               ; preds = %11
  %16 = load i32, ptr %3, align 4, !tbaa !5
  %17 = icmp eq i32 %16, 0
  br label %18

18:                                               ; preds = %15, %11
  %19 = phi i1 [ false, %11 ], [ %17, %15 ]
  store i32 %14, ptr %3, align 4, !tbaa !5
  %20 = load i32, ptr %2, align 4, !tbaa !5
  %21 = add i32 %20, -9
  %22 = icmp ult i32 %21, -8
  %23 = select i1 %22, i32 8, i32 %20
  %24 = load i32, ptr %4, align 4, !tbaa !5
  %25 = icmp ult i32 %24, %23
  %26 = select i1 %25, i32 %24, i32 0
  %27 = add nsw i32 %26, 1
  %28 = icmp slt i32 %27, %23
  %29 = select i1 %28, i32 %27, i32 0
  %30 = select i1 %19, i32 %29, i32 %26
  %31 = load i32, ptr %1, align 4, !tbaa !5
  %32 = icmp eq i32 %31, 0
  %33 = select i1 %32, i32 %30, i32 0
  store i32 %33, ptr %4, align 4, !tbaa !5
  %34 = icmp slt i32 %33, 4
  br i1 %34, label %35, label %38

35:                                               ; preds = %18
  %36 = icmp slt i32 %33, 2
  %37 = select i1 %36, float 0.000000e+00, float 5.000000e-01
  br label %41

38:                                               ; preds = %18
  %39 = icmp slt i32 %33, 6
  %40 = select i1 %39, float 1.000000e+00, float -5.000000e-01
  br label %41

41:                                               ; preds = %38, %35
  %42 = phi float [ %37, %35 ], [ %40, %38 ]
  store float %42, ptr %5, align 4, !tbaa !9
  %43 = and i32 %33, 1
  %44 = icmp eq i32 %43, 0
  %45 = select i1 %44, i32 10, i32 0
  store i32 %45, ptr %6, align 4, !tbaa !5
  %46 = icmp eq i32 %33, 0
  %47 = and i1 %19, %46
  %48 = zext i1 %47 to i32
  store i32 %48, ptr %7, align 4, !tbaa !5
  store i32 1, ptr %8, align 4, !tbaa !5
  store float 0.000000e+00, ptr %9, align 4, !tbaa !9
  store i32 -1640531527, ptr %10, align 4, !tbaa !5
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
