; ModuleID = 'kernels/wavelut.c'
source_filename = "kernels/wavelut.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

@wavelut.scale = internal unnamed_addr constant [8 x i32] [i32 0, i32 2, i32 4, i32 5, i32 7, i32 9, i32 11, i32 12], align 16

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @wavelut(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8) local_unnamed_addr #0 {
  %10 = alloca [8 x i32], align 16
  %11 = alloca [2 x float], align 4
  call void @llvm.lifetime.start.p0(i64 32, ptr nonnull %10) #2
  call void @llvm.lifetime.start.p0(i64 8, ptr nonnull %11) #2
  %12 = load i32, ptr %0, align 4, !tbaa !5
  %13 = load i32, ptr %1, align 4, !tbaa !5
  br label %35

14:                                               ; preds = %35
  %15 = load float, ptr %2, align 4, !tbaa !9
  store float %15, ptr %11, align 4, !tbaa !9
  %16 = load float, ptr %3, align 4, !tbaa !9
  %17 = getelementptr inbounds [2 x float], ptr %11, i64 0, i64 1
  store float %16, ptr %17, align 4, !tbaa !9
  %18 = load i32, ptr %4, align 4, !tbaa !5
  %19 = and i32 %18, 7
  %20 = zext nneg i32 %19 to i64
  %21 = getelementptr inbounds [8 x i32], ptr %10, i64 0, i64 %20
  %22 = load i32, ptr %21, align 4, !tbaa !5
  store i32 %22, ptr %5, align 4, !tbaa !5
  %23 = add i32 %18, 3
  %24 = and i32 %23, 7
  %25 = zext nneg i32 %24 to i64
  %26 = getelementptr inbounds [8 x i32], ptr %10, i64 0, i64 %25
  %27 = load i32, ptr %26, align 4, !tbaa !5
  store i32 %27, ptr %6, align 4, !tbaa !5
  %28 = getelementptr inbounds [8 x i32], ptr @wavelut.scale, i64 0, i64 %20
  %29 = load i32, ptr %28, align 4, !tbaa !5
  store i32 %29, ptr %7, align 4, !tbaa !5
  %30 = and i32 %18, 1
  %31 = zext nneg i32 %30 to i64
  %32 = getelementptr inbounds [2 x float], ptr %11, i64 0, i64 %31
  %33 = load float, ptr %32, align 4, !tbaa !9
  store float %33, ptr %8, align 4, !tbaa !9
  %34 = add i32 %18, 1
  store i32 %34, ptr %4, align 4, !tbaa !5
  call void @llvm.lifetime.end.p0(i64 8, ptr nonnull %11) #2
  call void @llvm.lifetime.end.p0(i64 32, ptr nonnull %10) #2
  ret void

35:                                               ; preds = %9, %35
  %36 = phi i64 [ 0, %9 ], [ %40, %35 ]
  %37 = phi i32 [ %12, %9 ], [ %39, %35 ]
  %38 = getelementptr inbounds [8 x i32], ptr %10, i64 0, i64 %36
  store i32 %37, ptr %38, align 4, !tbaa !5
  %39 = add i32 %37, %13
  %40 = add nuw nsw i64 %36, 1
  %41 = icmp eq i64 %40, 8
  br i1 %41, label %14, label %35, !llvm.loop !11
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
!6 = !{!"int", !7, i64 0}
!7 = !{!"omnipotent char", !8, i64 0}
!8 = !{!"Simple C/C++ TBAA"}
!9 = !{!10, !10, i64 0}
!10 = !{!"float", !7, i64 0}
!11 = distinct !{!11, !12, !13}
!12 = !{!"llvm.loop.mustprogress"}
!13 = !{!"llvm.loop.unroll.disable"}
