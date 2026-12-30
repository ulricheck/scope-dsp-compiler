; ModuleID = 'kernels/chooser.c'
source_filename = "kernels/chooser.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(read, argmem: readwrite, inaccessiblemem: none) uwtable
define dso_local void @chooser(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef readonly %6, ptr nocapture noundef readonly %7, ptr nocapture noundef readonly %8, ptr nocapture noundef %9, ptr nocapture noundef writeonly %10, ptr nocapture noundef writeonly %11, ptr nocapture noundef writeonly %12, ptr nocapture noundef writeonly %13, ptr nocapture noundef writeonly %14, ptr nocapture noundef writeonly %15) local_unnamed_addr #0 {
  %17 = load float, ptr %5, align 4, !tbaa !5
  %18 = fcmp ogt float %17, 0.000000e+00
  %19 = select i1 %18, ptr %0, ptr %1
  %20 = load float, ptr %19, align 4, !tbaa !5
  store float %20, ptr %10, align 4, !tbaa !5
  %21 = load i32, ptr %4, align 4, !tbaa !9
  %22 = icmp slt i32 %21, 0
  %23 = icmp sgt i32 %21, 9
  %24 = select i1 %23, ptr %1, ptr %2
  %25 = select i1 %22, ptr %0, ptr %24
  %26 = load float, ptr %25, align 4, !tbaa !5
  store float %26, ptr %11, align 4, !tbaa !5
  %27 = fcmp ogt float %17, 1.000000e+00
  br i1 %27, label %34, label %28

28:                                               ; preds = %16
  %29 = fcmp olt float %17, -1.000000e+00
  br i1 %29, label %34, label %30

30:                                               ; preds = %28
  %31 = load i32, ptr %6, align 4, !tbaa !9
  %32 = icmp sgt i32 %31, 3
  %33 = select i1 %32, ptr %2, ptr %3
  br label %34

34:                                               ; preds = %30, %28, %16
  %35 = phi ptr [ %7, %16 ], [ %8, %28 ], [ %8, %30 ]
  %36 = phi ptr [ %0, %16 ], [ %9, %28 ], [ %9, %30 ]
  %37 = phi ptr [ %0, %16 ], [ %1, %28 ], [ %33, %30 ]
  %38 = load float, ptr %37, align 4, !tbaa !5
  store float %38, ptr %12, align 4, !tbaa !5
  %39 = icmp ult i32 %21, 4
  %40 = select i1 %39, ptr %7, ptr %8
  %41 = load i32, ptr %40, align 4, !tbaa !9
  store i32 %41, ptr %13, align 4, !tbaa !9
  %42 = load i32, ptr %35, align 4, !tbaa !9
  %43 = load float, ptr %36, align 4, !tbaa !5
  store float %43, ptr %9, align 4, !tbaa !5
  store float %43, ptr %14, align 4, !tbaa !5
  store i32 %42, ptr %15, align 4, !tbaa !9
  ret void
}

attributes #0 = { mustprogress nofree norecurse nosync nounwind willreturn memory(read, argmem: readwrite, inaccessiblemem: none) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }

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
