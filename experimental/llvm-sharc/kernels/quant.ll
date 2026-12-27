; ModuleID = 'quant.c'
source_filename = "quant.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nounwind uwtable
define dso_local void @quant(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8) local_unnamed_addr #0 {
  %10 = load float, ptr %0, align 4, !tbaa !5
  %11 = load float, ptr %1, align 4, !tbaa !5
  %12 = fmul float %10, %11
  %13 = fptosi float %12 to i32
  store i32 %13, ptr %5, align 4, !tbaa !9
  %14 = tail call i32 @__sharc_fix(float noundef %12) #4
  store i32 %14, ptr %6, align 4, !tbaa !9
  %15 = load float, ptr %0, align 4, !tbaa !5
  %16 = load i32, ptr %4, align 4, !tbaa !9
  %17 = tail call i32 @__sharc_trunc_by(float noundef %15, i32 noundef %16) #4
  store i32 %17, ptr %7, align 4, !tbaa !9
  %18 = tail call i32 @llvm.smax.i32(i32 %13, i32 -16777216)
  %19 = tail call i32 @llvm.smin.i32(i32 %18, i32 16777216)
  %20 = sitofp i32 %19 to float
  %21 = load float, ptr %2, align 4, !tbaa !5
  %22 = fmul float %21, %20
  %23 = load i32, ptr %3, align 4, !tbaa !9
  %24 = icmp sgt i32 %19, %23
  br i1 %24, label %25, label %33

25:                                               ; preds = %9
  %26 = tail call float @llvm.fabs.f32(float %22)
  %27 = fsub float %26, %21
  %28 = fmul float %27, 5.000000e-01
  %29 = fadd float %21, %28
  %30 = fmul float %29, 7.500000e-01
  %31 = fmul float %22, 2.500000e-01
  %32 = fadd float %31, %30
  br label %33

33:                                               ; preds = %9, %25
  %34 = phi float [ %32, %25 ], [ %22, %9 ]
  store float %34, ptr %8, align 4, !tbaa !5
  ret void
}

declare i32 @__sharc_fix(float noundef) local_unnamed_addr #1

declare i32 @__sharc_trunc_by(float noundef, i32 noundef) local_unnamed_addr #1

; Function Attrs: mustprogress nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare float @llvm.fabs.f32(float) #2

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.smax.i32(i32, i32) #3

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.smin.i32(i32, i32) #3

attributes #0 = { nounwind uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #2 = { mustprogress nocallback nofree nosync nounwind speculatable willreturn memory(none) }
attributes #3 = { nocallback nofree nosync nounwind speculatable willreturn memory(none) }
attributes #4 = { nounwind }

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
