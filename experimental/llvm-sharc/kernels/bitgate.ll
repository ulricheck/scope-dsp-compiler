; ModuleID = 'kernels/bitgate.c'
source_filename = "kernels/bitgate.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @bitgate(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef writeonly %9, ptr nocapture noundef %10, ptr nocapture noundef writeonly %11, ptr nocapture noundef writeonly %12) local_unnamed_addr #0 {
  %14 = load i32, ptr %4, align 4, !tbaa !5
  %15 = load i32, ptr %5, align 4, !tbaa !5
  %16 = xor i32 %15, %14
  %17 = load float, ptr %0, align 4, !tbaa !9
  %18 = load float, ptr %1, align 4, !tbaa !9
  %19 = load float, ptr %2, align 4, !tbaa !9
  %20 = load float, ptr %3, align 4, !tbaa !9
  %21 = and i32 %16, 1
  %22 = icmp eq i32 %21, 0
  %23 = select i1 %22, float 0.000000e+00, float %17
  %24 = and i32 %16, 2
  %25 = icmp eq i32 %24, 0
  %26 = select i1 %25, float 0.000000e+00, float %18
  %27 = and i32 %16, 16384
  %28 = icmp eq i32 %27, 0
  %29 = select i1 %28, float 0.000000e+00, float %19
  %30 = and i32 %16, 1073741824
  %31 = icmp eq i32 %30, 0
  %32 = select i1 %31, float 0.000000e+00, float %20
  %33 = and i32 %16, 256
  %34 = icmp eq i32 %33, 0
  %35 = select i1 %34, float %32, float %23
  %36 = select i1 %34, float %23, float %32
  store float %36, ptr %6, align 4, !tbaa !9
  store float %26, ptr %7, align 4, !tbaa !9
  store float %29, ptr %8, align 4, !tbaa !9
  store float %35, ptr %9, align 4, !tbaa !9
  %37 = load i32, ptr %10, align 4, !tbaa !5
  %38 = and i32 %16, 16
  %39 = icmp eq i32 %38, 0
  %40 = icmp slt i32 %37, 1000
  %41 = zext i1 %40 to i32
  %42 = add nsw i32 %37, %41
  %43 = select i1 %39, i32 %42, i32 0
  store i32 %43, ptr %10, align 4, !tbaa !5
  %44 = and i32 %16, 1048576
  %45 = icmp eq i32 %44, 0
  %46 = select i1 %45, i32 -3, i32 10
  store i32 %46, ptr %11, align 4, !tbaa !5
  %47 = lshr i32 %16, 25
  %48 = and i32 %47, 1
  store i32 %48, ptr %12, align 4, !tbaa !5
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
