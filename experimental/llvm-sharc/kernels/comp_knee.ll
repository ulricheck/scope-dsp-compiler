; ModuleID = 'kernels/comp_knee.c'
source_filename = "kernels/comp_knee.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @comp_knee(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef writeonly %4) local_unnamed_addr #0 {
  %6 = load float, ptr %0, align 4, !tbaa !5
  %7 = load float, ptr %1, align 4, !tbaa !5
  %8 = load float, ptr %3, align 4, !tbaa !5
  %9 = fcmp ogt float %6, %7
  br i1 %9, label %10, label %15

10:                                               ; preds = %5
  %11 = load float, ptr %2, align 4, !tbaa !5
  %12 = fsub float %6, %7
  %13 = fmul float %12, %11
  %14 = fadd float %7, %13
  br label %15

15:                                               ; preds = %10, %5
  %16 = phi float [ %14, %10 ], [ %6, %5 ]
  %17 = fmul float %8, %16
  store float %17, ptr %4, align 4, !tbaa !5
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
