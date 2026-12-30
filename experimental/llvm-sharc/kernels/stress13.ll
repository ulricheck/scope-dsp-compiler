; ModuleID = 'kernels/stress13.c'
source_filename = "kernels/stress13.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable
define dso_local void @stress13(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef readonly %6, ptr nocapture noundef readonly %7, ptr nocapture noundef readonly %8, ptr nocapture noundef readonly %9, ptr nocapture noundef readonly %10, ptr nocapture noundef readonly %11, ptr nocapture noundef readonly %12, ptr nocapture noundef readonly %13, ptr nocapture noundef readonly %14, ptr nocapture noundef readonly %15, ptr nocapture noundef readonly %16, ptr nocapture noundef readonly %17, ptr nocapture noundef readonly %18, ptr nocapture noundef %19, ptr nocapture noundef %20, ptr nocapture noundef writeonly %21, ptr nocapture noundef writeonly %22, ptr nocapture noundef writeonly %23, ptr nocapture noundef writeonly %24, ptr nocapture noundef writeonly %25, ptr nocapture noundef writeonly %26, ptr nocapture noundef writeonly %27, ptr nocapture noundef writeonly %28) local_unnamed_addr #0 {
  %30 = load float, ptr %0, align 4, !tbaa !5
  %31 = load float, ptr %1, align 4, !tbaa !5
  %32 = load float, ptr %2, align 4, !tbaa !5
  %33 = load float, ptr %3, align 4, !tbaa !5
  %34 = load float, ptr %4, align 4, !tbaa !5
  %35 = load float, ptr %5, align 4, !tbaa !5
  %36 = load float, ptr %6, align 4, !tbaa !5
  %37 = load float, ptr %7, align 4, !tbaa !5
  %38 = load i32, ptr %8, align 4, !tbaa !9
  %39 = load i32, ptr %9, align 4, !tbaa !9
  %40 = load i32, ptr %10, align 4, !tbaa !9
  %41 = load i32, ptr %11, align 4, !tbaa !9
  %42 = load i32, ptr %12, align 4, !tbaa !9
  %43 = load i32, ptr %13, align 4, !tbaa !9
  %44 = load float, ptr %14, align 4, !tbaa !5
  %45 = load float, ptr %15, align 4, !tbaa !5
  %46 = load i32, ptr %16, align 4, !tbaa !9
  %47 = load i32, ptr %17, align 4, !tbaa !9
  br label %51

48:                                               ; preds = %51
  %49 = load i32, ptr %18, align 4, !tbaa !9
  %50 = icmp sgt i32 %49, 0
  br i1 %50, label %102, label %115

51:                                               ; preds = %29, %51
  %52 = phi float [ %30, %29 ], [ %69, %51 ]
  %53 = phi float [ %31, %29 ], [ %72, %51 ]
  %54 = phi float [ %32, %29 ], [ %75, %51 ]
  %55 = phi float [ %33, %29 ], [ %78, %51 ]
  %56 = phi float [ %34, %29 ], [ %81, %51 ]
  %57 = phi float [ %35, %29 ], [ %84, %51 ]
  %58 = phi float [ %36, %29 ], [ %87, %51 ]
  %59 = phi float [ %37, %29 ], [ %90, %51 ]
  %60 = phi i32 [ %38, %29 ], [ %91, %51 ]
  %61 = phi i32 [ %39, %29 ], [ %93, %51 ]
  %62 = phi i32 [ %40, %29 ], [ %94, %51 ]
  %63 = phi i32 [ %41, %29 ], [ %96, %51 ]
  %64 = phi i32 [ %42, %29 ], [ %98, %51 ]
  %65 = phi i32 [ %43, %29 ], [ %99, %51 ]
  %66 = phi i32 [ 0, %29 ], [ %100, %51 ]
  %67 = fmul float %52, 5.000000e-01
  %68 = fmul float %53, 2.500000e-01
  %69 = fadd float %68, %67
  %70 = fmul float %53, 5.000000e-01
  %71 = fmul float %54, 1.250000e-01
  %72 = fsub float %70, %71
  %73 = fmul float %54, 7.500000e-01
  %74 = fmul float %55, 1.250000e-01
  %75 = fadd float %74, %73
  %76 = fmul float %55, 5.000000e-01
  %77 = fmul float %56, 2.500000e-01
  %78 = fsub float %76, %77
  %79 = fmul float %56, 6.250000e-01
  %80 = fmul float %57, 2.500000e-01
  %81 = fadd float %80, %79
  %82 = fmul float %57, 5.000000e-01
  %83 = fmul float %58, 3.750000e-01
  %84 = fadd float %83, %82
  %85 = fmul float %58, 7.500000e-01
  %86 = fmul float %59, 1.250000e-01
  %87 = fsub float %85, %86
  %88 = fmul float %59, 5.000000e-01
  %89 = fmul float %52, 2.500000e-01
  %90 = fadd float %88, %89
  %91 = add i32 %60, %61
  %92 = shl i32 %62, 3
  %93 = xor i32 %61, %92
  %94 = sub i32 %62, %63
  %95 = lshr i32 %64, 5
  %96 = xor i32 %63, %95
  %97 = shl i32 %65, 1
  %98 = add i32 %64, %97
  %99 = xor i32 %60, %65
  %100 = add nuw nsw i32 %66, 1
  %101 = icmp eq i32 %100, 6
  br i1 %101, label %48, label %51, !llvm.loop !11

102:                                              ; preds = %48
  %103 = fadd float %81, %69
  %104 = fadd float %44, %103
  %105 = fsub float %72, %84
  %106 = fmul float %45, %75
  %107 = fadd float %87, %106
  %108 = fmul float %44, %90
  %109 = fsub float %78, %108
  %110 = xor i32 %96, %46
  %111 = xor i32 %110, %91
  %112 = add i32 %93, %98
  %113 = sub i32 %47, %99
  %114 = add i32 %113, %94
  br label %128

115:                                              ; preds = %48
  %116 = fsub float %69, %90
  %117 = fmul float %45, %87
  %118 = fadd float %117, %72
  %119 = fsub float %75, %84
  %120 = fadd float %44, %119
  %121 = fmul float %81, %78
  %122 = add i32 %99, %47
  %123 = add i32 %122, %91
  %124 = xor i32 %98, %46
  %125 = xor i32 %124, %93
  %126 = shl i32 %96, 2
  %127 = xor i32 %94, %126
  br label %128

128:                                              ; preds = %115, %102
  %129 = phi float [ %104, %102 ], [ %116, %115 ]
  %130 = phi float [ %105, %102 ], [ %118, %115 ]
  %131 = phi float [ %107, %102 ], [ %120, %115 ]
  %132 = phi float [ %109, %102 ], [ %121, %115 ]
  %133 = phi i32 [ %111, %102 ], [ %123, %115 ]
  %134 = phi i32 [ %112, %102 ], [ %125, %115 ]
  %135 = phi i32 [ %114, %102 ], [ %127, %115 ]
  store float %129, ptr %21, align 4, !tbaa !5
  store float %130, ptr %22, align 4, !tbaa !5
  store float %131, ptr %23, align 4, !tbaa !5
  store float %132, ptr %24, align 4, !tbaa !5
  store i32 %133, ptr %25, align 4, !tbaa !9
  store i32 %134, ptr %26, align 4, !tbaa !9
  store i32 %135, ptr %27, align 4, !tbaa !9
  %136 = xor i32 %134, %133
  %137 = xor i32 %136, %135
  %138 = icmp sgt i32 %137, 0
  %139 = zext i1 %138 to i32
  store i32 %139, ptr %28, align 4, !tbaa !9
  %140 = load float, ptr %19, align 4, !tbaa !5
  %141 = fmul float %140, 5.000000e-01
  %142 = fmul float %129, 2.500000e-01
  %143 = fadd float %142, %141
  store float %143, ptr %19, align 4, !tbaa !5
  %144 = load i32, ptr %20, align 4, !tbaa !9
  %145 = xor i32 %144, %133
  %146 = add i32 %145, %134
  store i32 %146, ptr %20, align 4, !tbaa !9
  ret void
}

attributes #0 = { nofree norecurse nosync nounwind memory(argmem: readwrite) uwtable "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="x86-64" "target-features"="+cmov,+cx8,+fxsr,+mmx,+sse,+sse2,+x87" "tune-cpu"="generic" }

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
!11 = distinct !{!11, !12, !13}
!12 = !{!"llvm.loop.mustprogress"}
!13 = !{!"llvm.loop.unroll.disable"}
