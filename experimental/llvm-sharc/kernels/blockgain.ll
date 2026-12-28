; ModuleID = 'kernels/blockgain.c'
source_filename = "kernels/blockgain.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @blockgain(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef %3, ptr nocapture noundef %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6) local_unnamed_addr #0 {
  %8 = load float, ptr %1, align 4, !tbaa !5
  %9 = load float, ptr %0, align 4, !tbaa !5
  store float %9, ptr %3, align 4, !tbaa !5
  br label %15

10:                                               ; preds = %15
  %11 = load float, ptr %3, align 4, !tbaa !5
  %12 = getelementptr inbounds float, ptr %2, i64 15
  %13 = load float, ptr %12, align 4, !tbaa !5
  %14 = fmul float %11, %13
  br label %23

15:                                               ; preds = %7, %15
  %16 = phi i64 [ 0, %7 ], [ %20, %15 ]
  %17 = getelementptr inbounds float, ptr %3, i64 %16
  %18 = load float, ptr %17, align 4, !tbaa !5
  %19 = fmul float %8, %18
  store float %19, ptr %17, align 4, !tbaa !5
  %20 = add nuw nsw i64 %16, 1
  %21 = icmp eq i64 %20, 16
  br i1 %21, label %10, label %15, !llvm.loop !9

22:                                               ; preds = %23
  store float %33, ptr %5, align 4, !tbaa !5
  br label %42

23:                                               ; preds = %10, %23
  %24 = phi i64 [ 1, %10 ], [ %34, %23 ]
  %25 = phi float [ %14, %10 ], [ %33, %23 ]
  %26 = getelementptr inbounds float, ptr %3, i64 %24
  %27 = load float, ptr %26, align 4, !tbaa !5
  %28 = and i64 %24, 4294967295
  %29 = xor i64 %28, 15
  %30 = getelementptr inbounds float, ptr %2, i64 %29
  %31 = load float, ptr %30, align 4, !tbaa !5
  %32 = fmul float %27, %31
  %33 = fadd float %25, %32
  %34 = add nuw nsw i64 %24, 1
  %35 = icmp eq i64 %34, 16
  br i1 %35, label %22, label %23, !llvm.loop !12

36:                                               ; preds = %42
  %37 = getelementptr inbounds float, ptr %3, i64 15
  %38 = load float, ptr %37, align 4, !tbaa !5
  %39 = getelementptr inbounds float, ptr %4, i64 99
  %40 = load float, ptr %39, align 4, !tbaa !5
  %41 = fadd float %38, %40
  store float %41, ptr %6, align 4, !tbaa !5
  ret void

42:                                               ; preds = %22, %42
  %43 = phi i64 [ 0, %22 ], [ %49, %42 ]
  %44 = shl nuw nsw i64 %43, 5
  %45 = or disjoint i64 %44, 3
  %46 = getelementptr inbounds float, ptr %4, i64 %45
  %47 = load float, ptr %46, align 4, !tbaa !5
  %48 = fmul float %8, %47
  store float %48, ptr %46, align 4, !tbaa !5
  %49 = add nuw nsw i64 %43, 1
  %50 = icmp eq i64 %49, 4
  br i1 %50, label %36, label %42, !llvm.loop !13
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
