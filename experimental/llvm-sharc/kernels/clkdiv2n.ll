; ModuleID = 'kernels/clkdiv2n.c'
source_filename = "kernels/clkdiv2n.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @clkdiv2n(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef %3, ptr nocapture noundef %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef writeonly %9, ptr nocapture noundef writeonly %10) local_unnamed_addr #0 {
  %12 = load i32, ptr %0, align 4, !tbaa !5
  %13 = icmp sgt i32 %12, 0
  br i1 %13, label %14, label %17

14:                                               ; preds = %11
  %15 = load i32, ptr %3, align 4, !tbaa !5
  %16 = icmp eq i32 %15, 0
  br label %17

17:                                               ; preds = %14, %11
  %18 = phi i1 [ false, %11 ], [ %16, %14 ]
  %19 = zext i1 %13 to i32
  store i32 %19, ptr %3, align 4, !tbaa !5
  %20 = load i32, ptr %4, align 4, !tbaa !5
  %21 = zext i1 %18 to i32
  %22 = add i32 %20, %21
  %23 = load i32, ptr %1, align 4, !tbaa !5
  %24 = icmp eq i32 %23, 0
  %25 = select i1 %24, i32 %22, i32 0
  store i32 %25, ptr %4, align 4, !tbaa !5
  %26 = and i32 %25, 1
  %27 = icmp eq i32 %26, 0
  %28 = select i1 %27, float 0.000000e+00, float 1.000000e+01
  store float %28, ptr %5, align 4, !tbaa !9
  %29 = and i32 %25, 2
  %30 = icmp eq i32 %29, 0
  %31 = select i1 %30, float 0.000000e+00, float 1.000000e+01
  store float %31, ptr %6, align 4, !tbaa !9
  %32 = and i32 %25, 4
  %33 = icmp eq i32 %32, 0
  %34 = select i1 %33, float 0.000000e+00, float 1.000000e+01
  store float %34, ptr %7, align 4, !tbaa !9
  %35 = and i32 %25, 8
  %36 = icmp eq i32 %35, 0
  %37 = select i1 %36, float 0.000000e+00, float 1.000000e+01
  store float %37, ptr %8, align 4, !tbaa !9
  %38 = load i32, ptr %2, align 4, !tbaa !5
  %39 = and i32 %38, 31
  %40 = shl nuw i32 1, %39
  %41 = and i32 %40, %25
  %42 = icmp eq i32 %41, 0
  %43 = select i1 %42, i32 0, i32 10
  store i32 %43, ptr %9, align 4, !tbaa !5
  %44 = icmp sgt i32 %25, -1
  %45 = and i32 %25, 3
  %46 = icmp eq i32 %45, 0
  %47 = select i1 %18, i1 %46, i1 false
  %48 = select i1 %47, i32 5, i32 0
  %49 = select i1 %44, i32 %48, i32 7
  store i32 %49, ptr %10, align 4, !tbaa !5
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
