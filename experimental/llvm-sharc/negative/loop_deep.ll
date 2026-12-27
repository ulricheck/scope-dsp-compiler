; ModuleID = 'negative/loop_deep.c'
source_filename = "negative/loop_deep.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @loop_deep(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef writeonly %2) local_unnamed_addr #0 {
  %4 = load float, ptr %0, align 4, !tbaa !5
  %5 = load float, ptr %1, align 4, !tbaa !5
  br label %7

6:                                                ; preds = %11
  store float %52, ptr %2, align 4, !tbaa !5
  ret void

7:                                                ; preds = %3, %11
  %8 = phi i32 [ 0, %3 ], [ %12, %11 ]
  %9 = phi float [ %4, %3 ], [ %52, %11 ]
  %10 = fadd float %5, %9
  br label %14

11:                                               ; preds = %18
  %12 = add nuw nsw i32 %8, 1
  %13 = icmp eq i32 %12, 3
  br i1 %13, label %6, label %7, !llvm.loop !9

14:                                               ; preds = %7, %18
  %15 = phi i32 [ 0, %7 ], [ %19, %18 ]
  %16 = phi float [ %10, %7 ], [ %52, %18 ]
  %17 = fadd float %5, %16
  br label %21

18:                                               ; preds = %25
  %19 = add nuw nsw i32 %15, 1
  %20 = icmp eq i32 %19, 3
  br i1 %20, label %11, label %14, !llvm.loop !12

21:                                               ; preds = %14, %25
  %22 = phi i32 [ 0, %14 ], [ %26, %25 ]
  %23 = phi float [ %17, %14 ], [ %52, %25 ]
  %24 = fadd float %5, %23
  br label %28

25:                                               ; preds = %32
  %26 = add nuw nsw i32 %22, 1
  %27 = icmp eq i32 %26, 3
  br i1 %27, label %18, label %21, !llvm.loop !13

28:                                               ; preds = %21, %32
  %29 = phi i32 [ 0, %21 ], [ %33, %32 ]
  %30 = phi float [ %24, %21 ], [ %52, %32 ]
  %31 = fadd float %5, %30
  br label %35

32:                                               ; preds = %39
  %33 = add nuw nsw i32 %29, 1
  %34 = icmp eq i32 %33, 3
  br i1 %34, label %25, label %28, !llvm.loop !14

35:                                               ; preds = %28, %39
  %36 = phi i32 [ 0, %28 ], [ %40, %39 ]
  %37 = phi float [ %31, %28 ], [ %52, %39 ]
  %38 = fadd float %5, %37
  br label %42

39:                                               ; preds = %46
  %40 = add nuw nsw i32 %36, 1
  %41 = icmp eq i32 %40, 3
  br i1 %41, label %32, label %35, !llvm.loop !15

42:                                               ; preds = %35, %46
  %43 = phi i32 [ 0, %35 ], [ %47, %46 ]
  %44 = phi float [ %38, %35 ], [ %52, %46 ]
  %45 = fadd float %5, %44
  br label %49

46:                                               ; preds = %49
  %47 = add nuw nsw i32 %43, 1
  %48 = icmp eq i32 %47, 3
  br i1 %48, label %39, label %42, !llvm.loop !16

49:                                               ; preds = %42, %49
  %50 = phi i32 [ 0, %42 ], [ %53, %49 ]
  %51 = phi float [ %45, %42 ], [ %52, %49 ]
  %52 = fmul float %5, %51
  %53 = add nuw nsw i32 %50, 1
  %54 = icmp eq i32 %53, 3
  br i1 %54, label %46, label %49, !llvm.loop !17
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
!6 = !{!"float", !7, i64 0}
!7 = !{!"omnipotent char", !8, i64 0}
!8 = !{!"Simple C/C++ TBAA"}
!9 = distinct !{!9, !10, !11}
!10 = !{!"llvm.loop.mustprogress"}
!11 = !{!"llvm.loop.unroll.disable"}
!12 = distinct !{!12, !10, !11}
!13 = distinct !{!13, !10, !11}
!14 = distinct !{!14, !10, !11}
!15 = distinct !{!15, !10, !11}
!16 = distinct !{!16, !10, !11}
!17 = distinct !{!17, !10, !11}
