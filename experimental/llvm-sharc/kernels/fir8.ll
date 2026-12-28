; ModuleID = 'kernels/fir8.c'
source_filename = "kernels/fir8.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nounwind uwtable
define dso_local void @fir8(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr noundef %2, ptr nocapture noundef %3, ptr nocapture noundef writeonly %4) local_unnamed_addr #0 {
  %6 = load float, ptr %0, align 4, !tbaa !5
  tail call void @__sharc_circ_write(ptr noundef %2, float noundef %6) #2
  tail call void @__sharc_circ_advance(ptr noundef %2, i32 noundef 1) #2
  br label %8

7:                                                ; preds = %8
  store float %17, ptr %4, align 4, !tbaa !5
  ret void

8:                                                ; preds = %5, %8
  %9 = phi i64 [ 0, %5 ], [ %18, %8 ]
  %10 = phi float [ 0.000000e+00, %5 ], [ %17, %8 ]
  %11 = tail call float @__sharc_circ_read(ptr noundef %2, i32 noundef 0) #2
  %12 = getelementptr inbounds float, ptr %3, i64 %9
  store float %11, ptr %12, align 4, !tbaa !5
  tail call void @__sharc_circ_advance(ptr noundef %2, i32 noundef 1) #2
  %13 = getelementptr inbounds float, ptr %1, i64 %9
  %14 = load float, ptr %13, align 4, !tbaa !5
  %15 = load float, ptr %12, align 4, !tbaa !5
  %16 = fmul float %14, %15
  %17 = fadd float %10, %16
  %18 = add nuw nsw i64 %9, 1
  %19 = icmp eq i64 %18, 8
  br i1 %19, label %7, label %8, !llvm.loop !9
}

declare void @__sharc_circ_write(ptr noundef, float noundef) local_unnamed_addr #1

declare void @__sharc_circ_advance(ptr noundef, i32 noundef) local_unnamed_addr #1

declare float @__sharc_circ_read(ptr noundef, i32 noundef) local_unnamed_addr #1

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
!9 = distinct !{!9, !10, !11}
!10 = !{!"llvm.loop.mustprogress"}
!11 = !{!"llvm.loop.unroll.disable"}
