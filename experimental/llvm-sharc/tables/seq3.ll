; ModuleID = 'tables/seq3.c'
source_filename = "tables/seq3.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @seq3(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef %4, ptr nocapture noundef %5, ptr nocapture noundef %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8) local_unnamed_addr #0 {
  %10 = load float, ptr %0, align 4, !tbaa !5
  %11 = load i32, ptr %5, align 4, !tbaa !9
  %12 = fcmp ogt float %10, 5.000000e-01
  br i1 %12, label %13, label %19

13:                                               ; preds = %9
  %14 = load float, ptr %6, align 4, !tbaa !5
  %15 = fcmp ogt float %14, 5.000000e-01
  br i1 %15, label %19, label %16

16:                                               ; preds = %13
  %17 = add i32 %11, 1
  %18 = and i32 %17, 2147483647
  br label %19

19:                                               ; preds = %16, %13, %9
  %20 = phi i32 [ %11, %13 ], [ %18, %16 ], [ %11, %9 ]
  store float %10, ptr %6, align 4, !tbaa !5
  %21 = and i32 %20, 7
  %22 = load i32, ptr %2, align 4, !tbaa !9
  %23 = icmp eq i32 %22, 0
  br i1 %23, label %28, label %24

24:                                               ; preds = %19
  %25 = load float, ptr %1, align 4, !tbaa !5
  %26 = zext nneg i32 %21 to i64
  %27 = getelementptr inbounds float, ptr %4, i64 %26
  store float %25, ptr %27, align 4, !tbaa !5
  br label %28

28:                                               ; preds = %24, %19
  %29 = zext nneg i32 %21 to i64
  %30 = getelementptr inbounds float, ptr %3, i64 %29
  %31 = load float, ptr %30, align 4, !tbaa !5
  store float %31, ptr %7, align 4, !tbaa !5
  %32 = getelementptr inbounds float, ptr %4, i64 %29
  %33 = load float, ptr %32, align 4, !tbaa !5
  store float %33, ptr %8, align 4, !tbaa !5
  store i32 %20, ptr %5, align 4, !tbaa !9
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
!9 = !{!10, !10, i64 0}
!10 = !{!"int", !7, i64 0}
