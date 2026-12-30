; ModuleID = 'kernels/chord4.c'
source_filename = "kernels/chord4.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @chord4(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef readonly %6, ptr nocapture noundef readonly %7, ptr nocapture noundef readonly %8, ptr nocapture noundef readonly %9, ptr nocapture noundef readonly %10, ptr nocapture noundef readonly %11, ptr nocapture noundef readonly %12, ptr nocapture noundef readonly %13, ptr nocapture noundef readonly %14, ptr nocapture noundef readonly %15, ptr nocapture noundef readonly %16, ptr nocapture noundef readonly %17, ptr nocapture noundef readonly %18, ptr nocapture noundef readonly %19, ptr nocapture noundef readonly %20, ptr nocapture noundef %21, ptr nocapture noundef %22, ptr nocapture noundef writeonly %23, ptr nocapture noundef writeonly %24, ptr nocapture noundef writeonly %25, ptr nocapture noundef writeonly %26, ptr nocapture noundef writeonly %27, ptr nocapture noundef writeonly %28, ptr nocapture noundef writeonly %29, ptr nocapture noundef writeonly %30, ptr nocapture noundef writeonly %31, ptr nocapture noundef writeonly %32, ptr nocapture noundef writeonly %33, ptr nocapture noundef writeonly %34) local_unnamed_addr #0 {
  %36 = load i32, ptr %2, align 4, !tbaa !5
  %37 = load i32, ptr %0, align 4, !tbaa !5
  %38 = icmp sgt i32 %37, 0
  br i1 %38, label %39, label %42

39:                                               ; preds = %35
  %40 = load i32, ptr %21, align 4, !tbaa !5
  %41 = icmp eq i32 %40, 0
  br label %42

42:                                               ; preds = %39, %35
  %43 = phi i32 [ 0, %35 ], [ 10, %39 ]
  %44 = phi i1 [ false, %35 ], [ %41, %39 ]
  %45 = zext i1 %38 to i32
  %46 = add i32 %36, -5
  %47 = icmp ult i32 %46, -4
  %48 = select i1 %47, i32 4, i32 %36
  store i32 %45, ptr %21, align 4, !tbaa !5
  %49 = load i32, ptr %22, align 4, !tbaa !5
  %50 = icmp sgt i32 %49, -1
  %51 = icmp slt i32 %49, %48
  %52 = select i1 %50, i1 %51, i1 false
  %53 = select i1 %52, i32 %49, i32 0
  %54 = add nuw nsw i32 %53, 1
  %55 = icmp slt i32 %54, %48
  %56 = select i1 %55, i32 %54, i32 0
  %57 = select i1 %44, i32 %56, i32 %53
  %58 = load i32, ptr %1, align 4, !tbaa !5
  %59 = icmp eq i32 %58, 0
  %60 = select i1 %59, i32 %57, i32 0
  store i32 %60, ptr %22, align 4, !tbaa !5
  %61 = load i32, ptr %5, align 4, !tbaa !5
  %62 = load i32, ptr %6, align 4, !tbaa !5
  %63 = load i32, ptr %7, align 4, !tbaa !5
  %64 = load i32, ptr %8, align 4, !tbaa !5
  %65 = load i32, ptr %9, align 4, !tbaa !5
  %66 = load i32, ptr %10, align 4, !tbaa !5
  %67 = load i32, ptr %11, align 4, !tbaa !5
  %68 = load i32, ptr %12, align 4, !tbaa !5
  %69 = load i32, ptr %13, align 4, !tbaa !5
  %70 = load i32, ptr %14, align 4, !tbaa !5
  %71 = load i32, ptr %15, align 4, !tbaa !5
  %72 = load i32, ptr %16, align 4, !tbaa !5
  %73 = load i32, ptr %17, align 4, !tbaa !5
  %74 = load i32, ptr %18, align 4, !tbaa !5
  %75 = load i32, ptr %19, align 4, !tbaa !5
  %76 = load i32, ptr %20, align 4, !tbaa !5
  %77 = load i32, ptr %3, align 4, !tbaa !5
  %78 = icmp slt i32 %60, 2
  %79 = icmp eq i32 %60, 1
  %80 = select i1 %79, i32 %65, i32 %61
  %81 = icmp eq i32 %60, 2
  %82 = select i1 %81, i32 %69, i32 %73
  %83 = select i1 %78, i32 %80, i32 %82
  %84 = add i32 %77, %83
  %85 = select i1 %79, i32 %66, i32 %62
  %86 = select i1 %81, i32 %70, i32 %74
  %87 = select i1 %78, i32 %85, i32 %86
  %88 = add i32 %77, %87
  %89 = select i1 %79, i32 %67, i32 %63
  %90 = select i1 %81, i32 %71, i32 %75
  %91 = select i1 %78, i32 %89, i32 %90
  %92 = add i32 %91, %77
  %93 = select i1 %79, i32 %68, i32 %64
  %94 = select i1 %81, i32 %72, i32 %76
  %95 = select i1 %78, i32 %93, i32 %94
  %96 = add i32 %95, %77
  %97 = load i32, ptr %4, align 4, !tbaa !5
  %98 = icmp ugt i32 %97, 3
  %99 = select i1 %98, i32 0, i32 %97
  %100 = icmp sgt i32 %99, 0
  %101 = add i32 %84, 12
  %102 = select i1 %100, i32 %101, i32 %84
  %103 = icmp sgt i32 %99, 1
  %104 = add i32 %88, 12
  %105 = select i1 %103, i32 %104, i32 %88
  %106 = icmp sgt i32 %99, 2
  %107 = add i32 %92, 12
  %108 = select i1 %106, i32 %107, i32 %92
  store i32 %102, ptr %23, align 4, !tbaa !5
  store i32 %105, ptr %24, align 4, !tbaa !5
  store i32 %108, ptr %25, align 4, !tbaa !5
  store i32 %96, ptr %26, align 4, !tbaa !5
  %109 = tail call i32 @llvm.smin.i32(i32 %102, i32 120)
  %110 = tail call i32 @llvm.smax.i32(i32 %109, i32 -120)
  %111 = sitofp i32 %110 to float
  %112 = fmul float %111, 0x3FB5555560000000
  store float %112, ptr %27, align 4, !tbaa !9
  %113 = tail call i32 @llvm.smin.i32(i32 %105, i32 120)
  %114 = tail call i32 @llvm.smax.i32(i32 %113, i32 -120)
  %115 = sitofp i32 %114 to float
  %116 = fmul float %115, 0x3FB5555560000000
  store float %116, ptr %28, align 4, !tbaa !9
  %117 = tail call i32 @llvm.smin.i32(i32 %108, i32 120)
  %118 = tail call i32 @llvm.smax.i32(i32 %117, i32 -120)
  %119 = sitofp i32 %118 to float
  %120 = fmul float %119, 0x3FB5555560000000
  store float %120, ptr %29, align 4, !tbaa !9
  %121 = tail call i32 @llvm.smin.i32(i32 %96, i32 120)
  %122 = tail call i32 @llvm.smax.i32(i32 %121, i32 -120)
  %123 = sitofp i32 %122 to float
  %124 = fmul float %123, 0x3FB5555560000000
  store float %124, ptr %30, align 4, !tbaa !9
  store i32 %60, ptr %31, align 4, !tbaa !5
  store i32 %43, ptr %32, align 4, !tbaa !5
  %125 = tail call i32 @llvm.smin.i32(i32 %102, i32 %105)
  %126 = tail call i32 @llvm.smax.i32(i32 %102, i32 %105)
  %127 = tail call i32 @llvm.smin.i32(i32 %108, i32 %125)
  %128 = tail call i32 @llvm.smax.i32(i32 %108, i32 %126)
  %129 = tail call i32 @llvm.smin.i32(i32 %96, i32 %127)
  %130 = tail call i32 @llvm.smax.i32(i32 %96, i32 %128)
  %131 = sub i32 %130, %129
  store i32 %131, ptr %33, align 4, !tbaa !5
  %132 = add nuw nsw i32 %60, 1
  %133 = icmp slt i32 %132, %48
  %134 = select i1 %133, i32 %132, i32 0
  %135 = icmp slt i32 %134, 2
  %136 = icmp eq i32 %134, 1
  %137 = select i1 %136, i32 %65, i32 %61
  %138 = icmp eq i32 %134, 2
  %139 = select i1 %138, i32 %69, i32 %73
  %140 = select i1 %135, i32 %137, i32 %139
  %141 = add i32 %77, %140
  store i32 %141, ptr %34, align 4, !tbaa !5
  ret void
}

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.smin.i32(i32, i32) #1

; Function Attrs: nocallback nofree nosync nounwind speculatable willreturn memory(none)
declare i32 @llvm.smax.i32(i32, i32) #1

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
!9 = !{!10, !10, i64 0}
!10 = !{!"float", !7, i64 0}
