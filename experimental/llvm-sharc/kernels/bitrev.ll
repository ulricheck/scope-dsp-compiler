; ModuleID = 'kernels/bitrev.c'
source_filename = "kernels/bitrev.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @bitrev(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef %4, ptr nocapture noundef %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef writeonly %9) local_unnamed_addr #0 {
  %11 = load i32, ptr %0, align 4, !tbaa !5
  %12 = icmp sgt i32 %11, 0
  %13 = zext i1 %12 to i32
  br i1 %12, label %14, label %18

14:                                               ; preds = %10
  %15 = load i32, ptr %4, align 4, !tbaa !5
  %16 = icmp eq i32 %15, 0
  %17 = zext i1 %16 to i32
  br label %18

18:                                               ; preds = %14, %10
  %19 = phi i32 [ 0, %10 ], [ %17, %14 ]
  store i32 %13, ptr %4, align 4, !tbaa !5
  %20 = load i32, ptr %5, align 4, !tbaa !5
  %21 = add i32 %20, %19
  %22 = and i32 %21, 15
  %23 = load i32, ptr %1, align 4, !tbaa !5
  %24 = icmp eq i32 %23, 0
  %25 = select i1 %24, i32 %22, i32 0
  store i32 %25, ptr %5, align 4, !tbaa !5
  %26 = icmp ult i32 %25, 8
  %27 = select i1 %26, i32 -425540480, i32 -139209327
  %28 = shl nuw nsw i32 %25, 2
  %29 = and i32 %28, 28
  %30 = lshr i32 %27, %29
  %31 = and i32 %30, 15
  store i32 %31, ptr %8, align 4, !tbaa !5
  %32 = load i32, ptr %2, align 4, !tbaa !5
  %33 = shl nuw nsw i32 1, %31
  %34 = and i32 %33, %32
  %35 = icmp eq i32 %34, 0
  %36 = select i1 %35, i32 0, i32 10
  store i32 %36, ptr %6, align 4, !tbaa !5
  %37 = load i32, ptr %3, align 4, !tbaa !5
  %38 = and i32 %33, %37
  %39 = icmp eq i32 %38, 0
  %40 = select i1 %39, float 5.000000e+00, float 8.000000e+00
  store float %40, ptr %7, align 4, !tbaa !9
  br label %42

41:                                               ; preds = %42
  store i32 %50, ptr %9, align 4, !tbaa !5
  ret void

42:                                               ; preds = %18, %42
  %43 = phi i32 [ 0, %18 ], [ %54, %42 ]
  %44 = phi i32 [ %32, %18 ], [ %51, %42 ]
  %45 = phi i32 [ 1, %18 ], [ %53, %42 ]
  %46 = phi i32 [ 0, %18 ], [ %50, %42 ]
  %47 = and i32 %44, 1
  %48 = icmp eq i32 %47, 0
  %49 = select i1 %48, i32 0, i32 %45
  %50 = add nsw i32 %49, %46
  %51 = lshr i32 %44, 1
  %52 = shl nsw i32 %45, 1
  %53 = or disjoint i32 %52, 1
  %54 = add nuw nsw i32 %43, 1
  %55 = icmp eq i32 %54, 16
  br i1 %55, label %41, label %42, !llvm.loop !11
}

attributes #0 = { nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }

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
!11 = distinct !{!11, !12, !13}
!12 = !{!"llvm.loop.mustprogress"}
!13 = !{!"llvm.loop.unroll.disable"}
