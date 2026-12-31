; ModuleID = 'kernels/chordtab.c'
source_filename = "kernels/chordtab.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

@switch.table.chordtab = private unnamed_addr constant [6 x i32] [i32 7, i32 7, i32 6, i32 8, i32 7, i32 7], align 4
@switch.table.chordtab.1 = private unnamed_addr constant [6 x i32] [i32 4, i32 3, i32 3, i32 4, i32 5, i32 2], align 4

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @chordtab(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef writeonly %2, ptr nocapture noundef writeonly %3) local_unnamed_addr #0 {
  %5 = load i32, ptr %0, align 4, !tbaa !5
  %6 = icmp ult i32 %5, 6
  br i1 %6, label %7, label %14

7:                                                ; preds = %4
  %8 = zext nneg i32 %5 to i64
  %9 = getelementptr inbounds [6 x i32], ptr @switch.table.chordtab, i64 0, i64 %8
  %10 = load i32, ptr %9, align 4
  %11 = zext nneg i32 %5 to i64
  %12 = getelementptr inbounds [6 x i32], ptr @switch.table.chordtab.1, i64 0, i64 %11
  %13 = load i32, ptr %12, align 4
  br label %14

14:                                               ; preds = %4, %7
  %15 = phi i32 [ %10, %7 ], [ 0, %4 ]
  %16 = phi i32 [ %13, %7 ], [ 0, %4 ]
  %17 = load i32, ptr %1, align 4, !tbaa !5
  %18 = and i32 %17, 127
  %19 = add nuw nsw i32 %18, %16
  store i32 %19, ptr %2, align 4, !tbaa !5
  %20 = add nuw nsw i32 %18, %15
  store i32 %20, ptr %3, align 4, !tbaa !5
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
