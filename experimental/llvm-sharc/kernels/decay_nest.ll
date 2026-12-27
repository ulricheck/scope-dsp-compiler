; ModuleID = 'kernels/decay_nest.c'
source_filename = "kernels/decay_nest.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @decay_nest(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef writeonly %3) local_unnamed_addr #0 {
  %5 = load float, ptr %0, align 4, !tbaa !5
  %6 = load float, ptr %1, align 4, !tbaa !5
  %7 = load float, ptr %2, align 4, !tbaa !5
  br label %8

8:                                                ; preds = %4, %12
  %9 = phi i32 [ 0, %4 ], [ %14, %12 ]
  %10 = phi float [ %5, %4 ], [ %13, %12 ]
  br label %16

11:                                               ; preds = %12
  store float %13, ptr %3, align 4, !tbaa !5
  ret void

12:                                               ; preds = %16
  %13 = fadd float %7, %19
  %14 = add nuw nsw i32 %9, 1
  %15 = icmp eq i32 %14, 4
  br i1 %15, label %11, label %8, !llvm.loop !9

16:                                               ; preds = %8, %16
  %17 = phi i32 [ 0, %8 ], [ %20, %16 ]
  %18 = phi float [ %10, %8 ], [ %19, %16 ]
  %19 = fmul float %6, %18
  %20 = add nuw nsw i32 %17, 1
  %21 = icmp eq i32 %20, 3
  br i1 %21, label %12, label %16, !llvm.loop !12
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
