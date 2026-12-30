; ModuleID = 'kernels/trigmask.c'
source_filename = "kernels/trigmask.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @trigmask(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef %9) local_unnamed_addr #0 {
  %11 = load i32, ptr %0, align 4, !tbaa !5
  %12 = load i32, ptr %4, align 4, !tbaa !5
  %13 = xor i32 %12, -1
  %14 = and i32 %11, %13
  store i32 %11, ptr %4, align 4, !tbaa !5
  %15 = load i32, ptr %3, align 4, !tbaa !5
  %16 = and i32 %15, 31
  %17 = load i32, ptr %2, align 4, !tbaa !5
  %18 = load i32, ptr %1, align 4, !tbaa !5
  %19 = shl nuw i32 1, %16
  %20 = and i32 %19, %14
  %21 = icmp ne i32 %20, 0
  %22 = and i32 %17, 4
  %23 = icmp eq i32 %22, 0
  br i1 %23, label %28, label %24

24:                                               ; preds = %10
  %25 = lshr i32 %18, %16
  %26 = and i32 %25, 1
  %27 = select i1 %21, i32 %26, i32 0
  br label %37

28:                                               ; preds = %10
  %29 = zext i1 %21 to i32
  %30 = and i32 %17, 8
  %31 = icmp eq i32 %30, 0
  br i1 %31, label %37, label %32

32:                                               ; preds = %28
  %33 = or i32 %19, 1
  %34 = and i32 %33, %14
  %35 = icmp ne i32 %34, 0
  %36 = zext i1 %35 to i32
  br label %37

37:                                               ; preds = %28, %32, %24
  %38 = phi i32 [ %27, %24 ], [ %36, %32 ], [ %29, %28 ]
  store i32 %38, ptr %7, align 4, !tbaa !5
  %39 = icmp eq i32 %38, 0
  %40 = select i1 %39, i32 0, i32 10
  store i32 %40, ptr %5, align 4, !tbaa !5
  %41 = and i32 %17, 1
  %42 = icmp eq i32 %41, 0
  br i1 %42, label %43, label %47

43:                                               ; preds = %37
  %44 = and i32 %17, 2
  %45 = icmp eq i32 %44, 0
  %46 = select i1 %45, float 2.500000e-01, float -5.000000e+00
  br label %47

47:                                               ; preds = %37, %43
  %48 = phi float [ %46, %43 ], [ 5.000000e+00, %37 ]
  store float %48, ptr %6, align 4, !tbaa !9
  %49 = and i32 %18, %19
  %50 = icmp eq i32 %49, 0
  %51 = select i1 %50, i32 -1, i32 %16
  store i32 %51, ptr %8, align 4, !tbaa !5
  %52 = load i32, ptr %9, align 4, !tbaa !5
  %53 = and i32 %17, 64
  %54 = icmp eq i32 %53, 0
  %55 = add i32 %52, 3
  %56 = select i1 %54, i32 %55, i32 0
  %57 = select i1 %39, i32 %52, i32 %56
  store i32 %57, ptr %9, align 4, !tbaa !5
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
