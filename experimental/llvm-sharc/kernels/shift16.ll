; ModuleID = 'kernels/shift16.c'
source_filename = "kernels/shift16.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128"
target triple = "x86_64-unknown-linux-gnu"

; Function Attrs: mustprogress nofree norecurse nosync nounwind willreturn memory(argmem: readwrite) uwtable
define dso_local void @shift16(ptr nocapture noundef readonly %0, ptr nocapture noundef readonly %1, ptr nocapture noundef readonly %2, ptr nocapture noundef %3, ptr nocapture noundef %4, ptr nocapture noundef %5, ptr nocapture noundef %6, ptr nocapture noundef %7, ptr nocapture noundef %8, ptr nocapture noundef %9, ptr nocapture noundef %10, ptr nocapture noundef %11, ptr nocapture noundef %12, ptr nocapture noundef %13, ptr nocapture noundef %14, ptr nocapture noundef %15, ptr nocapture noundef %16, ptr nocapture noundef %17, ptr nocapture noundef %18, ptr nocapture noundef %19, ptr nocapture noundef writeonly %20, ptr nocapture noundef writeonly %21, ptr nocapture noundef writeonly %22, ptr nocapture noundef writeonly %23, ptr nocapture noundef writeonly %24, ptr nocapture noundef writeonly %25, ptr nocapture noundef writeonly %26, ptr nocapture noundef writeonly %27, ptr nocapture noundef writeonly %28, ptr nocapture noundef writeonly %29, ptr nocapture noundef writeonly %30, ptr nocapture noundef writeonly %31, ptr nocapture noundef writeonly %32, ptr nocapture noundef writeonly %33, ptr nocapture noundef writeonly %34, ptr nocapture noundef writeonly %35, ptr nocapture noundef writeonly %36, ptr nocapture noundef writeonly %37, ptr nocapture noundef writeonly %38) local_unnamed_addr #0 {
  %40 = load i32, ptr %0, align 4, !tbaa !5
  %41 = icmp sgt i32 %40, 0
  %42 = zext i1 %41 to i32
  br i1 %41, label %43, label %46

43:                                               ; preds = %39
  %44 = load i32, ptr %3, align 4, !tbaa !5
  %45 = icmp eq i32 %44, 0
  br label %46

46:                                               ; preds = %43, %39
  %47 = phi i1 [ false, %39 ], [ %45, %43 ]
  %48 = load i32, ptr %2, align 4, !tbaa !5
  %49 = icmp eq i32 %48, 0
  store i32 %42, ptr %3, align 4, !tbaa !5
  %50 = load i32, ptr %4, align 4, !tbaa !5
  %51 = load i32, ptr %5, align 4, !tbaa !5
  %52 = load i32, ptr %6, align 4, !tbaa !5
  %53 = load i32, ptr %7, align 4, !tbaa !5
  %54 = load i32, ptr %8, align 4, !tbaa !5
  %55 = load i32, ptr %9, align 4, !tbaa !5
  %56 = load i32, ptr %10, align 4, !tbaa !5
  %57 = load i32, ptr %11, align 4, !tbaa !5
  %58 = load i32, ptr %12, align 4, !tbaa !5
  %59 = load i32, ptr %13, align 4, !tbaa !5
  %60 = load i32, ptr %14, align 4, !tbaa !5
  %61 = load i32, ptr %15, align 4, !tbaa !5
  %62 = load i32, ptr %16, align 4, !tbaa !5
  %63 = load i32, ptr %17, align 4, !tbaa !5
  %64 = load i32, ptr %18, align 4, !tbaa !5
  %65 = load i32, ptr %19, align 4, !tbaa !5
  %66 = select i1 %49, i1 %47, i1 false
  %67 = select i1 %49, i32 %50, i32 0
  br i1 %66, label %68, label %70

68:                                               ; preds = %46
  %69 = load i32, ptr %1, align 4, !tbaa !5
  br label %70

70:                                               ; preds = %46, %68
  %71 = phi i32 [ %67, %46 ], [ %69, %68 ]
  %72 = select i1 %47, i32 %50, i32 %51
  %73 = select i1 %49, i32 %72, i32 0
  %74 = select i1 %47, i32 %51, i32 %52
  %75 = select i1 %49, i32 %74, i32 0
  %76 = select i1 %47, i32 %52, i32 %53
  %77 = select i1 %49, i32 %76, i32 0
  %78 = select i1 %47, i32 %53, i32 %54
  %79 = select i1 %49, i32 %78, i32 0
  %80 = select i1 %47, i32 %54, i32 %55
  %81 = select i1 %49, i32 %80, i32 0
  %82 = select i1 %47, i32 %55, i32 %56
  %83 = select i1 %49, i32 %82, i32 0
  %84 = select i1 %47, i32 %56, i32 %57
  %85 = select i1 %49, i32 %84, i32 0
  %86 = select i1 %47, i32 %57, i32 %58
  %87 = select i1 %49, i32 %86, i32 0
  %88 = select i1 %47, i32 %58, i32 %59
  %89 = select i1 %49, i32 %88, i32 0
  %90 = select i1 %47, i32 %59, i32 %60
  %91 = select i1 %49, i32 %90, i32 0
  %92 = select i1 %47, i32 %60, i32 %61
  %93 = select i1 %49, i32 %92, i32 0
  %94 = select i1 %47, i32 %61, i32 %62
  %95 = select i1 %49, i32 %94, i32 0
  %96 = select i1 %47, i32 %62, i32 %63
  %97 = select i1 %49, i32 %96, i32 0
  %98 = select i1 %47, i32 %63, i32 %64
  %99 = select i1 %49, i32 %98, i32 0
  %100 = select i1 %47, i32 %64, i32 %65
  %101 = select i1 %49, i32 %100, i32 0
  store i32 %71, ptr %4, align 4, !tbaa !5
  store i32 %73, ptr %5, align 4, !tbaa !5
  store i32 %75, ptr %6, align 4, !tbaa !5
  store i32 %77, ptr %7, align 4, !tbaa !5
  store i32 %79, ptr %8, align 4, !tbaa !5
  store i32 %81, ptr %9, align 4, !tbaa !5
  store i32 %83, ptr %10, align 4, !tbaa !5
  store i32 %85, ptr %11, align 4, !tbaa !5
  store i32 %87, ptr %12, align 4, !tbaa !5
  store i32 %89, ptr %13, align 4, !tbaa !5
  store i32 %91, ptr %14, align 4, !tbaa !5
  store i32 %93, ptr %15, align 4, !tbaa !5
  store i32 %95, ptr %16, align 4, !tbaa !5
  store i32 %97, ptr %17, align 4, !tbaa !5
  store i32 %99, ptr %18, align 4, !tbaa !5
  store i32 %101, ptr %19, align 4, !tbaa !5
  store i32 %71, ptr %20, align 4, !tbaa !5
  store i32 %73, ptr %21, align 4, !tbaa !5
  store i32 %75, ptr %22, align 4, !tbaa !5
  store i32 %77, ptr %23, align 4, !tbaa !5
  store i32 %79, ptr %24, align 4, !tbaa !5
  store i32 %81, ptr %25, align 4, !tbaa !5
  store i32 %83, ptr %26, align 4, !tbaa !5
  store i32 %85, ptr %27, align 4, !tbaa !5
  store i32 %87, ptr %28, align 4, !tbaa !5
  store i32 %89, ptr %29, align 4, !tbaa !5
  store i32 %91, ptr %30, align 4, !tbaa !5
  store i32 %93, ptr %31, align 4, !tbaa !5
  store i32 %95, ptr %32, align 4, !tbaa !5
  store i32 %97, ptr %33, align 4, !tbaa !5
  store i32 %99, ptr %34, align 4, !tbaa !5
  store i32 %101, ptr %35, align 4, !tbaa !5
  %102 = add i32 %75, %73
  %103 = add i32 %102, %77
  %104 = add i32 %103, %79
  %105 = add i32 %104, %81
  %106 = add i32 %105, %83
  %107 = add i32 %106, %85
  %108 = add i32 %107, %87
  %109 = add i32 %108, %89
  %110 = add i32 %109, %91
  %111 = add i32 %110, %93
  %112 = add i32 %111, %95
  %113 = add i32 %112, %97
  %114 = add i32 %113, %99
  %115 = add i32 %114, %101
  %116 = add i32 %115, %71
  store i32 %116, ptr %36, align 4, !tbaa !5
  %117 = xor i32 %75, %73
  %118 = xor i32 %117, %77
  %119 = xor i32 %118, %79
  %120 = xor i32 %119, %81
  %121 = xor i32 %120, %83
  %122 = xor i32 %121, %85
  %123 = xor i32 %122, %87
  %124 = xor i32 %123, %89
  %125 = xor i32 %124, %91
  %126 = xor i32 %125, %93
  %127 = xor i32 %126, %95
  %128 = xor i32 %127, %97
  %129 = xor i32 %128, %99
  %130 = xor i32 %129, %101
  %131 = xor i32 %130, %71
  store i32 %131, ptr %37, align 4, !tbaa !5
  %132 = and i32 %71, 1
  %133 = shl i32 %73, 1
  %134 = and i32 %133, 2
  %135 = shl i32 %75, 2
  %136 = and i32 %135, 4
  %137 = shl i32 %77, 3
  %138 = and i32 %137, 8
  %139 = shl i32 %79, 4
  %140 = and i32 %139, 16
  %141 = shl i32 %81, 5
  %142 = and i32 %141, 32
  %143 = shl i32 %83, 6
  %144 = and i32 %143, 64
  %145 = shl i32 %85, 7
  %146 = and i32 %145, 128
  %147 = shl i32 %87, 8
  %148 = and i32 %147, 256
  %149 = shl i32 %89, 9
  %150 = and i32 %149, 512
  %151 = shl i32 %91, 10
  %152 = and i32 %151, 1024
  %153 = shl i32 %93, 11
  %154 = and i32 %153, 2048
  %155 = shl i32 %95, 12
  %156 = and i32 %155, 4096
  %157 = shl i32 %97, 13
  %158 = and i32 %157, 8192
  %159 = shl i32 %99, 14
  %160 = and i32 %159, 16384
  %161 = shl i32 %101, 15
  %162 = and i32 %161, 32768
  %163 = or disjoint i32 %136, %134
  %164 = or disjoint i32 %163, %138
  %165 = or disjoint i32 %164, %140
  %166 = or disjoint i32 %165, %142
  %167 = or disjoint i32 %166, %144
  %168 = or i32 %167, %146
  %169 = or i32 %168, %148
  %170 = or i32 %169, %150
  %171 = or i32 %170, %152
  %172 = or i32 %171, %154
  %173 = or i32 %172, %156
  %174 = or i32 %173, %158
  %175 = or i32 %174, %160
  %176 = or i32 %175, %162
  %177 = or i32 %176, %132
  store i32 %177, ptr %38, align 4, !tbaa !5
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
