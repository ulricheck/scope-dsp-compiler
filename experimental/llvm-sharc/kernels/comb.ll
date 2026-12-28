; ModuleID = 'kernels/comb.c'
source_filename = "kernels/comb.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nounwind uwtable
define dso_local void @comb(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr noundef %3, ptr nocapture noundef writeonly %4, ptr nocapture noundef writeonly %5) local_unnamed_addr #0 {
  %7 = tail call float @__sharc_circ_read(ptr noundef %3, i32 noundef 0) #2
  %8 = tail call float @__sharc_circ_read(ptr noundef %3, i32 noundef 5) #2
  %9 = load float, ptr %0, align 4, !tbaa !5
  %10 = load float, ptr %1, align 4, !tbaa !5
  %11 = fmul float %7, %10
  %12 = fadd float %9, %11
  tail call void @__sharc_circ_write(ptr noundef %3, float noundef %12) #2
  tail call void @__sharc_circ_advance(ptr noundef %3, i32 noundef -1) #2
  store float %12, ptr %4, align 4, !tbaa !5
  %13 = load float, ptr %2, align 4, !tbaa !5
  %14 = fmul float %8, %13
  store float %14, ptr %5, align 4, !tbaa !5
  ret void
}

declare float @__sharc_circ_read(ptr noundef, i32 noundef) local_unnamed_addr #1

declare void @__sharc_circ_write(ptr noundef, float noundef) local_unnamed_addr #1

declare void @__sharc_circ_advance(ptr noundef, i32 noundef) local_unnamed_addr #1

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
!6 = !{!"float", !7, i64 0}
!7 = !{!"omnipotent char", !8, i64 0}
!8 = !{!"Simple C/C++ TBAA"}
