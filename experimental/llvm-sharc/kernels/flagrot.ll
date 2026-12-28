; ModuleID = 'kernels/flagrot.c'
source_filename = "kernels/flagrot.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @flagrot(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef writeonly %2, ptr nocapture noundef writeonly %3, ptr nocapture noundef writeonly %4, ptr nocapture noundef writeonly %5, ptr nocapture noundef writeonly %6, ptr nocapture noundef writeonly %7, ptr nocapture noundef writeonly %8) local_unnamed_addr #0 {
  %10 = load i32, ptr %0, align 4, !tbaa !5
  %11 = load i32, ptr %1, align 4, !tbaa !5
  %12 = or i32 %10, 8
  store i32 %12, ptr %2, align 4, !tbaa !5
  %13 = and i32 %10, -131073
  store i32 %13, ptr %3, align 4, !tbaa !5
  %14 = xor i32 %10, -2147483648
  store i32 %14, ptr %4, align 4, !tbaa !5
  %15 = tail call i32 @llvm.fshl.i32(i32 %10, i32 %10, i32 7)
  store i32 %15, ptr %5, align 4, !tbaa !5
  %16 = tail call i32 @llvm.fshl.i32(i32 %10, i32 %10, i32 %11)
  store i32 %16, ptr %6, align 4, !tbaa !5
  %17 = tail call i32 @llvm.fshr.i32(i32 %10, i32 %10, i32 %11)
  store i32 %17, ptr %7, align 4, !tbaa !5
  %18 = lshr i32 %10, 9
  %19 = or i32 %14, %18
  store i32 %19, ptr %8, align 4, !tbaa !5
  ret void
}

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.fshl.i32(i32, i32, i32) #1

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.fshr.i32(i32, i32, i32) #1

attributes #0 = { mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }
attributes #1 = { nocallback nofree nosync nounwind speculatable willreturn memory(none) }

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
