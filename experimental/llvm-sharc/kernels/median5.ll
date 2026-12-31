; ModuleID = 'kernels/median5.c'
source_filename = "kernels/median5.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @median5(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7) local_unnamed_addr #0 {
  %9 = alloca [5 x float], align 16
  call void @llvm.lifetime.start.p0(i64 20, ptr nonnull %9) #2
  %10 = load float, ptr %0, align 4, !tbaa !5
  store float %10, ptr %9, align 16, !tbaa !5
  %11 = load float, ptr %1, align 4, !tbaa !5
  %12 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 1
  store float %11, ptr %12, align 4, !tbaa !5
  %13 = load float, ptr %2, align 4, !tbaa !5
  %14 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 2
  store float %13, ptr %14, align 8, !tbaa !5
  %15 = load float, ptr %3, align 4, !tbaa !5
  %16 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 3
  store float %15, ptr %16, align 4, !tbaa !5
  %17 = load float, ptr %4, align 4, !tbaa !5
  %18 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 4
  store float %17, ptr %18, align 16, !tbaa !5
  br label %19

19:                                               ; preds = %8, %29
  %20 = phi i32 [ 0, %8 ], [ %30, %29 ]
  %21 = load float, ptr %9, align 16
  br label %32

22:                                               ; preds = %29
  %23 = load float, ptr %14, align 8, !tbaa !5
  store float %23, ptr %6, align 4, !tbaa !5
  %24 = load i32, ptr %5, align 4, !tbaa !9
  %25 = and i32 %24, 3
  %26 = zext nneg i32 %25 to i64
  %27 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 %26
  %28 = load float, ptr %27, align 4, !tbaa !5
  store float %28, ptr %7, align 4, !tbaa !5
  call void @llvm.lifetime.end.p0(i64 20, ptr nonnull %9) #2
  ret void

29:                                               ; preds = %32
  %30 = add nuw nsw i32 %20, 1
  %31 = icmp eq i32 %30, 4
  br i1 %31, label %22, label %19, !llvm.loop !11

32:                                               ; preds = %19, %32
  %33 = phi float [ %21, %19 ], [ %41, %32 ]
  %34 = phi i64 [ 0, %19 ], [ %36, %32 ]
  %35 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 %34
  %36 = add nuw nsw i64 %34, 1
  %37 = getelementptr inbounds [5 x float], ptr %9, i64 0, i64 %36
  %38 = load float, ptr %37, align 4, !tbaa !5
  %39 = fcmp olt float %33, %38
  %40 = select i1 %39, float %33, float %38
  store float %40, ptr %35, align 4, !tbaa !5
  %41 = select i1 %39, float %38, float %33
  store float %41, ptr %37, align 4, !tbaa !5
  %42 = icmp eq i64 %36, 4
  br i1 %42, label %29, label %32, !llvm.loop !14
}

; Function Attrs: mustprogress nocallback nofree nosync nounwind willreturn memory(argmem: readwrite)
declare void @llvm.lifetime.start.p0(i64 immarg, ptr nocapture) #1

; Function Attrs: mustprogress nocallback nofree nosync nounwind willreturn memory(argmem: readwrite)
declare void @llvm.lifetime.end.p0(i64 immarg, ptr nocapture) #1

attributes #0 = { nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { mustprogress nocallback nofree nosync nounwind willreturn memory(argmem: readwrite) }
attributes #2 = { nounwind }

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
!11 = distinct !{!11, !12, !13}
!12 = !{!"llvm.loop.mustprogress"}
!13 = !{!"llvm.loop.unroll.disable"}
!14 = distinct !{!14, !12, !13}
