; ModuleID = 'kernels/biquad.c'
source_filename = "kernels/biquad.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @biquad(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef %6, ptr nocapture noundef %7, ptr nocapture noundef %8, ptr nocapture noundef %9, ptr nocapture noundef writeonly %10) local_unnamed_addr #0 {
  %12 = load float, ptr %0, align 4, !tbaa !5
  %13 = load float, ptr %6, align 4, !tbaa !5
  %14 = load float, ptr %7, align 4, !tbaa !5
  %15 = load float, ptr %8, align 4, !tbaa !5
  %16 = load float, ptr %9, align 4, !tbaa !5
  %17 = load float, ptr %1, align 4, !tbaa !5
  %18 = fmul float %12, %17
  %19 = load float, ptr %2, align 4, !tbaa !5
  %20 = fmul float %13, %19
  %21 = fadd float %18, %20
  %22 = load float, ptr %3, align 4, !tbaa !5
  %23 = fmul float %14, %22
  %24 = load float, ptr %4, align 4, !tbaa !5
  %25 = fmul float %15, %24
  %26 = fsub float %23, %25
  %27 = fadd float %21, %26
  %28 = load float, ptr %5, align 4, !tbaa !5
  %29 = fmul float %16, %28
  %30 = fsub float %27, %29
  store float %13, ptr %7, align 4, !tbaa !5
  store float %12, ptr %6, align 4, !tbaa !5
  store float %15, ptr %9, align 4, !tbaa !5
  store float %30, ptr %8, align 4, !tbaa !5
  store float %30, ptr %10, align 4, !tbaa !5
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
!6 = !{!"float", !7, i64 0}
!7 = !{!"omnipotent char", !8, i64 0}
!8 = !{!"Simple C/C++ TBAA"}
