; ModuleID = 'q31_pan.c'
source_filename = "q31_pan.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nounwind uwtable
define dso_local void @q31_pan(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef writeonly %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6) local_unnamed_addr #0 {
  %8 = load i32, ptr %0, align 4, !tbaa !5
  %9 = tail call float @__sharc_float_q31(i32 noundef %8) #2
  %10 = load float, ptr %1, align 4, !tbaa !9
  %11 = fsub float 1.000000e+00, %10
  %12 = fmul float %9, %11
  %13 = tail call i32 @__sharc_fix_q31(float noundef %12) #2
  store i32 %13, ptr %4, align 4, !tbaa !5
  %14 = fmul float %9, %10
  %15 = tail call i32 @__sharc_fix_q31(float noundef %14) #2
  store i32 %15, ptr %5, align 4, !tbaa !5
  %16 = load i32, ptr %3, align 4, !tbaa !5
  %17 = load i32, ptr %2, align 4, !tbaa !5
  %18 = tail call float @__sharc_float_by(i32 noundef %17, i32 noundef %16) #2
  %19 = fmul float %10, %18
  %20 = sub i32 0, %16
  %21 = tail call i32 @__sharc_fix_by(float noundef %19, i32 noundef %20) #2
  store i32 %21, ptr %6, align 4, !tbaa !5
  ret void
}

declare float @__sharc_float_q31(i32 noundef) local_unnamed_addr #1

declare i32 @__sharc_fix_q31(float noundef) local_unnamed_addr #1

declare float @__sharc_float_by(i32 noundef, i32 noundef) local_unnamed_addr #1

declare i32 @__sharc_fix_by(float noundef, i32 noundef) local_unnamed_addr #1

attributes #0 = { nounwind uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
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
