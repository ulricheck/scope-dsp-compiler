; ModuleID = 'kernels/clock_div.c'
source_filename = "kernels/clock_div.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @clock_div(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef %4, ptr nocapture noundef %5, ptr nocapture noundef %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef writeonly %9, ptr nocapture noundef writeonly %10) local_unnamed_addr #0 {
  %12 = load i32, ptr %3, align 4, !tbaa !5
  %13 = add i32 %12, -1
  %14 = icmp ult i32 %13, 8
  %15 = select i1 %14, i32 %12, i32 1
  %16 = load i32, ptr %0, align 4, !tbaa !5
  %17 = icmp sgt i32 %16, 0
  br i1 %17, label %18, label %21

18:                                               ; preds = %11
  %19 = load i32, ptr %4, align 4, !tbaa !5
  %20 = icmp eq i32 %19, 0
  br label %21

21:                                               ; preds = %18, %11
  %22 = phi i1 [ false, %11 ], [ %20, %18 ]
  %23 = load i32, ptr %5, align 4, !tbaa !5
  %24 = icmp ult i32 %23, %15
  %25 = select i1 %24, i32 %23, i32 0
  br i1 %22, label %26, label %33

26:                                               ; preds = %21
  %27 = load i32, ptr %2, align 4, !tbaa !5
  %28 = icmp eq i32 %27, 0
  br i1 %28, label %33, label %29

29:                                               ; preds = %26
  %30 = add nsw i32 %25, 1
  %31 = icmp slt i32 %30, %15
  %32 = select i1 %31, i32 %30, i32 0
  br label %33

33:                                               ; preds = %29, %26, %21
  %34 = phi i32 [ %32, %29 ], [ %25, %26 ], [ %25, %21 ]
  %35 = load i32, ptr %1, align 4, !tbaa !5
  %36 = icmp eq i32 %35, 0
  %37 = select i1 %36, i32 %34, i32 0
  %38 = zext i1 %22 to i32
  %39 = zext i1 %17 to i32
  %40 = zext i1 %14 to i32
  store i32 %39, ptr %4, align 4, !tbaa !5
  store i32 %37, ptr %5, align 4, !tbaa !5
  %41 = load i32, ptr %6, align 4, !tbaa !5
  %42 = add i32 %41, %38
  store i32 %42, ptr %6, align 4, !tbaa !5
  %43 = icmp eq i32 %37, 0
  %44 = select i1 %22, i1 %43, i1 false
  %45 = zext i1 %44 to i32
  store i32 %45, ptr %7, align 4, !tbaa !5
  %46 = tail call i32 @llvm.umin.i32(i32 %42, i32 1000)
  store i32 %46, ptr %8, align 4, !tbaa !5
  %47 = tail call i32 @llvm.umax.i32(i32 %42, i32 4)
  store i32 %47, ptr %9, align 4, !tbaa !5
  store i32 %40, ptr %10, align 4, !tbaa !5
  ret void
}

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.umin.i32(i32, i32) #1

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.umax.i32(i32, i32) #1

attributes #0 = { mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { nocallback nofree nosync nounwind speculatable willreturn memory(none) }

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
