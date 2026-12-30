; ModuleID = 'kernels/mul_const.c'
source_filename = "kernels/mul_const.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @mul_const(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef %3, ptr nocapture noundef writeonly %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8, ptr nocapture noundef writeonly %9) local_unnamed_addr #0 {
  %11 = load i32, ptr %0, align 4, !tbaa !5
  %12 = and i32 %11, 15
  %13 = mul nuw nsw i32 %12, 12
  %14 = load i32, ptr %1, align 4, !tbaa !5
  %15 = and i32 %14, 15
  %16 = add nuw nsw i32 %13, %15
  store i32 %16, ptr %4, align 4, !tbaa !5
  %17 = load i32, ptr %2, align 4, !tbaa !5
  %18 = mul i32 %17, 3
  store i32 %18, ptr %5, align 4, !tbaa !5
  %19 = mul i32 %17, 10
  store i32 %19, ptr %6, align 4, !tbaa !5
  %20 = mul i32 %17, -5
  store i32 %20, ptr %8, align 4, !tbaa !5
  %21 = mul i32 %17, 1000
  store i32 %21, ptr %9, align 4, !tbaa !5
  %22 = load i32, ptr %3, align 4, !tbaa !5
  %23 = mul i32 %22, 1664525
  %24 = add i32 %23, 1013904223
  store i32 %24, ptr %3, align 4, !tbaa !5
  %25 = lshr i32 %24, 9
  store i32 %25, ptr %7, align 4, !tbaa !5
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
