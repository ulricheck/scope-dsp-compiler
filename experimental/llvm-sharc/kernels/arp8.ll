; ModuleID = 'kernels/arp8.c'
source_filename = "kernels/arp8.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @arp8(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef readonly %3, ptr nocapture noundef readonly %4, ptr nocapture noundef readonly %5, ptr nocapture noundef %6, ptr nocapture noundef %7, ptr nocapture noundef %8, ptr nocapture noundef %9, ptr nocapture noundef %10, ptr nocapture noundef %11, ptr nocapture noundef %12, ptr nocapture noundef %13, ptr nocapture noundef %14, ptr nocapture noundef %15, ptr nocapture noundef %16, ptr nocapture noundef %17, ptr nocapture noundef %18, ptr nocapture noundef %19, ptr nocapture noundef writeonly %20, ptr nocapture noundef writeonly %21, ptr nocapture noundef writeonly %22, ptr nocapture noundef writeonly %23, ptr nocapture noundef writeonly %24, ptr nocapture noundef writeonly %25, ptr nocapture noundef writeonly %26) local_unnamed_addr #0 {
  %28 = load i32, ptr %1, align 4, !tbaa !5
  %29 = icmp sgt i32 %28, 0
  %30 = zext i1 %29 to i32
  br i1 %29, label %31, label %34

31:                                               ; preds = %27
  %32 = load i32, ptr %7, align 4, !tbaa !5
  %33 = icmp eq i32 %32, 0
  br label %34

34:                                               ; preds = %31, %27
  %35 = phi i1 [ false, %27 ], [ %33, %31 ]
  store i32 %30, ptr %7, align 4, !tbaa !5
  %36 = load i32, ptr %12, align 4, !tbaa !5
  %37 = load i32, ptr %13, align 4, !tbaa !5
  %38 = load i32, ptr %14, align 4, !tbaa !5
  %39 = load i32, ptr %15, align 4, !tbaa !5
  %40 = load i32, ptr %16, align 4, !tbaa !5
  %41 = load i32, ptr %17, align 4, !tbaa !5
  %42 = load i32, ptr %18, align 4, !tbaa !5
  %43 = load i32, ptr %19, align 4, !tbaa !5
  %44 = load i32, ptr %8, align 4, !tbaa !5
  %45 = icmp ugt i32 %44, 8
  %46 = select i1 %45, i32 0, i32 %44
  br i1 %35, label %47, label %52

47:                                               ; preds = %34
  %48 = load i32, ptr %2, align 4, !tbaa !5
  %49 = icmp slt i32 %46, 8
  %50 = zext i1 %49 to i32
  %51 = add nsw i32 %46, %50
  br label %52

52:                                               ; preds = %47, %34
  %53 = phi i32 [ %46, %34 ], [ %51, %47 ]
  %54 = phi i32 [ %43, %34 ], [ %42, %47 ]
  %55 = phi i32 [ %42, %34 ], [ %41, %47 ]
  %56 = phi i32 [ %41, %34 ], [ %40, %47 ]
  %57 = phi i32 [ %40, %34 ], [ %39, %47 ]
  %58 = phi i32 [ %39, %34 ], [ %38, %47 ]
  %59 = phi i32 [ %38, %34 ], [ %37, %47 ]
  %60 = phi i32 [ %37, %34 ], [ %36, %47 ]
  %61 = phi i32 [ %36, %34 ], [ %48, %47 ]
  %62 = load i32, ptr %3, align 4, !tbaa !5
  %63 = icmp eq i32 %62, 0
  %64 = select i1 %63, i32 %53, i32 0
  store i32 %61, ptr %12, align 4, !tbaa !5
  store i32 %60, ptr %13, align 4, !tbaa !5
  store i32 %59, ptr %14, align 4, !tbaa !5
  store i32 %58, ptr %15, align 4, !tbaa !5
  store i32 %57, ptr %16, align 4, !tbaa !5
  store i32 %56, ptr %17, align 4, !tbaa !5
  store i32 %55, ptr %18, align 4, !tbaa !5
  store i32 %54, ptr %19, align 4, !tbaa !5
  store i32 %64, ptr %8, align 4, !tbaa !5
  %65 = load i32, ptr %5, align 4, !tbaa !5
  %66 = add i32 %65, -5
  %67 = icmp ult i32 %66, -4
  %68 = select i1 %67, i32 1, i32 %65
  %69 = load i32, ptr %4, align 4, !tbaa !5
  %70 = load i32, ptr %9, align 4, !tbaa !5
  %71 = load i32, ptr %10, align 4, !tbaa !5
  %72 = load i32, ptr %11, align 4, !tbaa !5
  %73 = icmp ne i32 %64, 0
  %74 = icmp sgt i32 %70, -1
  %75 = select i1 %73, i1 %74, i1 false
  %76 = icmp slt i32 %70, %64
  %77 = select i1 %75, i1 %76, i1 false
  %78 = select i1 %77, i32 %70, i32 0
  %79 = icmp eq i32 %71, -1
  %80 = select i1 %79, i32 -1, i32 1
  %81 = icmp sgt i32 %72, -1
  %82 = icmp slt i32 %72, %68
  %83 = select i1 %81, i1 %82, i1 false
  %84 = select i1 %83, i32 %72, i32 0
  %85 = load i32, ptr %0, align 4, !tbaa !5
  %86 = icmp sgt i32 %85, 0
  %87 = zext i1 %86 to i32
  br i1 %86, label %88, label %91

88:                                               ; preds = %52
  %89 = load i32, ptr %6, align 4, !tbaa !5
  %90 = icmp eq i32 %89, 0
  br label %91

91:                                               ; preds = %88, %52
  %92 = phi i1 [ false, %52 ], [ %90, %88 ]
  store i32 %87, ptr %6, align 4, !tbaa !5
  %93 = icmp sgt i32 %64, 0
  %94 = and i1 %93, %92
  br i1 %94, label %95, label %127

95:                                               ; preds = %91
  %96 = icmp eq i32 %64, 1
  %97 = add nsw i32 %78, %80
  %98 = icmp slt i32 %97, %64
  %99 = add nsw i32 %64, -2
  %100 = select i1 %98, i32 %97, i32 %99
  %101 = icmp slt i32 %100, 0
  %102 = select i1 %101, i32 1, i32 %100
  %103 = select i1 %96, i32 0, i32 %102
  %104 = select i1 %98, i32 %80, i32 -1
  %105 = select i1 %101, i32 1, i32 %104
  %106 = icmp slt i32 %78, 1
  %107 = select i1 %106, i32 %64, i32 %78
  %108 = add nsw i32 %107, -1
  %109 = icmp slt i32 %84, 1
  %110 = select i1 %109, i32 %68, i32 %84
  %111 = add nsw i32 %110, -1
  %112 = select i1 %106, i32 %111, i32 %84
  %113 = add nuw nsw i32 %78, 1
  %114 = icmp slt i32 %113, %64
  %115 = add nuw nsw i32 %84, 1
  %116 = icmp slt i32 %115, %68
  %117 = select i1 %116, i32 %115, i32 0
  %118 = select i1 %114, i32 %113, i32 0
  %119 = icmp eq i32 %69, 1
  %120 = icmp eq i32 %69, 2
  %121 = select i1 %120, i32 %103, i32 %118
  %122 = select i1 %119, i32 %108, i32 %121
  %123 = select i1 %120, i1 true, i1 %114
  %124 = select i1 %123, i32 %84, i32 %117
  %125 = select i1 %119, i32 %112, i32 %124
  %126 = select i1 %120, i32 %105, i32 %80
  br label %127

127:                                              ; preds = %95, %91
  %128 = phi i32 [ %122, %95 ], [ %78, %91 ]
  %129 = phi i32 [ %126, %95 ], [ %80, %91 ]
  %130 = phi i32 [ %125, %95 ], [ %84, %91 ]
  store i32 %128, ptr %9, align 4, !tbaa !5
  store i32 %129, ptr %10, align 4, !tbaa !5
  store i32 %130, ptr %11, align 4, !tbaa !5
  %131 = icmp slt i32 %128, 2
  %132 = icmp eq i32 %128, 1
  %133 = select i1 %132, i32 %60, i32 %61
  %134 = icmp eq i32 %128, 2
  %135 = select i1 %134, i32 %59, i32 %58
  %136 = select i1 %131, i32 %133, i32 %135
  %137 = icmp slt i32 %128, 6
  %138 = icmp eq i32 %128, 5
  %139 = select i1 %138, i32 %56, i32 %57
  %140 = icmp eq i32 %128, 6
  %141 = select i1 %140, i32 %55, i32 %54
  %142 = select i1 %137, i32 %139, i32 %141
  %143 = icmp slt i32 %128, 4
  %144 = select i1 %143, i32 %136, i32 %142
  %145 = mul i32 %130, 12
  %146 = add i32 %144, %145
  store i32 %146, ptr %20, align 4, !tbaa !5
  %147 = tail call i32 @llvm.smin.i32(i32 %146, i32 120)
  %148 = tail call i32 @llvm.smax.i32(i32 %147, i32 -120)
  %149 = sitofp i32 %148 to float
  %150 = fmul float %149, 0x3FB5555560000000
  store float %150, ptr %21, align 4, !tbaa !9
  %151 = and i1 %93, %86
  %152 = select i1 %151, i32 10, i32 0
  store i32 %152, ptr %22, align 4, !tbaa !5
  store i32 %128, ptr %23, align 4, !tbaa !5
  store i32 %130, ptr %24, align 4, !tbaa !5
  %153 = icmp sgt i32 %64, 1
  br i1 %153, label %154, label %157

154:                                              ; preds = %127
  %155 = tail call i32 @llvm.smin.i32(i32 %60, i32 %61)
  %156 = tail call i32 @llvm.smax.i32(i32 %60, i32 %61)
  br label %157

157:                                              ; preds = %154, %127
  %158 = phi i32 [ %155, %154 ], [ %61, %127 ]
  %159 = phi i32 [ %156, %154 ], [ %61, %127 ]
  %160 = icmp sgt i32 %64, 2
  br i1 %160, label %161, label %164

161:                                              ; preds = %157
  %162 = tail call i32 @llvm.smin.i32(i32 %59, i32 %158)
  %163 = tail call i32 @llvm.smax.i32(i32 %59, i32 %159)
  br label %164

164:                                              ; preds = %161, %157
  %165 = phi i32 [ %162, %161 ], [ %158, %157 ]
  %166 = phi i32 [ %163, %161 ], [ %159, %157 ]
  %167 = icmp sgt i32 %64, 3
  br i1 %167, label %168, label %171

168:                                              ; preds = %164
  %169 = tail call i32 @llvm.smin.i32(i32 %58, i32 %165)
  %170 = tail call i32 @llvm.smax.i32(i32 %58, i32 %166)
  br label %171

171:                                              ; preds = %168, %164
  %172 = phi i32 [ %169, %168 ], [ %165, %164 ]
  %173 = phi i32 [ %170, %168 ], [ %166, %164 ]
  %174 = icmp sgt i32 %64, 4
  br i1 %174, label %175, label %178

175:                                              ; preds = %171
  %176 = tail call i32 @llvm.smin.i32(i32 %57, i32 %172)
  %177 = tail call i32 @llvm.smax.i32(i32 %57, i32 %173)
  br label %178

178:                                              ; preds = %175, %171
  %179 = phi i32 [ %176, %175 ], [ %172, %171 ]
  %180 = phi i32 [ %177, %175 ], [ %173, %171 ]
  %181 = icmp sgt i32 %64, 5
  br i1 %181, label %182, label %185

182:                                              ; preds = %178
  %183 = tail call i32 @llvm.smin.i32(i32 %56, i32 %179)
  %184 = tail call i32 @llvm.smax.i32(i32 %56, i32 %180)
  br label %185

185:                                              ; preds = %182, %178
  %186 = phi i32 [ %183, %182 ], [ %179, %178 ]
  %187 = phi i32 [ %184, %182 ], [ %180, %178 ]
  %188 = icmp sgt i32 %64, 6
  br i1 %188, label %189, label %192

189:                                              ; preds = %185
  %190 = tail call i32 @llvm.smin.i32(i32 %55, i32 %186)
  %191 = tail call i32 @llvm.smax.i32(i32 %55, i32 %187)
  br label %192

192:                                              ; preds = %189, %185
  %193 = phi i32 [ %190, %189 ], [ %186, %185 ]
  %194 = phi i32 [ %191, %189 ], [ %187, %185 ]
  %195 = icmp sgt i32 %64, 7
  br i1 %195, label %196, label %199

196:                                              ; preds = %192
  %197 = tail call i32 @llvm.smin.i32(i32 %54, i32 %193)
  %198 = tail call i32 @llvm.smax.i32(i32 %54, i32 %194)
  br label %199

199:                                              ; preds = %196, %192
  %200 = phi i32 [ %197, %196 ], [ %193, %192 ]
  %201 = phi i32 [ %198, %196 ], [ %194, %192 ]
  %202 = select i1 %93, i32 %200, i32 0
  store i32 %202, ptr %25, align 4, !tbaa !5
  %203 = select i1 %93, i32 %201, i32 0
  store i32 %203, ptr %26, align 4, !tbaa !5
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
