// IR-SUBSET-V12.md tests of sharc-kc (loads through a chosen slot pointer,
// constant stores, mul by a constant). One program, three modes:
//
//   llvm_sharc_v12_test golden <seed> <vectors>
//     llvm_sharc.v12.golden: for the V12 kernels (chooser, step_seq,
//     mul_const), the LLVM IR interpreter, the native C build (GCC 13,
//     tests/host_kernels12.cpp) and the lane-local executor (I7 = 0/1 and the
//     three option variants) agree bit for bit on seeded vectors, states
//     carried over 16 samples; plus hand-written IR cases (select trees of
//     slot pointers with every kind of condition, pointer phis with select
//     entries and a state candidate stored in a predecessor, constant stores
//     of edge words to outputs, state words, state array elements, a state
//     array stream in a counted loop and a circular buffer, mul by
//     constants mixed with selects and OR forms, nsw/nuw poison) and the
//     former negative cases v9_store_const and v11_selptr_load (accepted/).
//     The i32 kernels must accept every vector. Float inputs outside N0 are
//     out of the interpreter's domain exactly when the executor stops; an
//     unchosen float input may hold any word.
//
//   llvm_sharc_v12_test mul <seed> <vectors>
//     llvm_sharc.v12.mul: the non-adjacent form behind mul x, C
//     (IR-SUBSET-V12.md §3) for every C in [-2^20, 2^20], every +-2^k,
//     +-2^k +- 2^j and <vectors> * 1024 random C: the digits represent int32(C)
//     exactly, bits 0..31, strictly decreasing, non-adjacent, at most 16; and
//     for about 200 constants (0, 1, -1, powers of two, 2^31, 0xFFFFFFFF,
//     2^k +- 1, LCG multipliers, patterns, random) the compiled `mul x, C` and
//     `mul C, x` equal x * C mod 2^32 on the lane-local executor for x = 1 (the
//     coefficient; the expansion is Z-linear, §3), 0..1023, the 1024 words
//     below 2^32 and around 2^31, the edge words and 1024 random words, with at most
//     32 instructions and only LSHIFT/add/sub/PASS/immediate forms.
//
//   llvm_sharc_v12_test emulator <seed> <vectors>
//     llvm_sharc.v12.emulator: the asm21k words of every V12 kernel
//     (self-generated fixture expected/asm21k_words_v12.tsv) must equal the
//     lab assembler's words for expected/<k>.s, must decode with the real
//     lab::v10::decode to sharc-kc's listing field by field, and must run on
//     the real lab::v10::run (I7 = 0/1, junk in every register and flag)
//     bit-exactly against the IR interpreter and native C, with empty stacks,
//     unchanged unnamed registers and no DM change outside the output and
//     state words. Every conditional instruction must directly follow its flag
//     setter. The IR cases, the accepted cases and 48 mul constants run there
//     too (lab-asm words).
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <map>
#include <regex>
#include <set>
#include <sstream>
#include <string>

#include <llvm/AsmParser/Parser.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>
#include <llvm/Support/SourceMgr.h>

#include "sharc_kc.hpp"
#include "v12_inputs.hpp"
#include "v8_inputs.hpp"
#ifdef LS_V12_EMULATOR
#include "lab/contract_v10.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk12 {
bool native_v12(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk12

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 30) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"chooser", "step_seq", "mul_const"};

struct Compiled {
  sharc::Abi abi;
  std::unique_ptr<llvm::LLVMContext> ctx;
  std::unique_ptr<llvm::Module> mod;
  std::optional<sharc::CheckedKernel> ck;
  std::vector<sharc::MachineKernel> mk;  // [0] default, then --abs-branches, --no-multifunction, --no-short-branches
  std::string why;
};

bool compile_text(Compiled& c, const std::string& abi_text, const std::string& ir, bool from_file) {
  std::string err;
  if (!sharc::parse_abi(abi_text, c.abi, err)) { c.why = "abi: " + err; return false; }
  c.ctx = std::make_unique<llvm::LLVMContext>();
  if (from_file) {
    c.mod = sharc::load_ir_file(ir, *c.ctx, err);
  } else {
    llvm::SMDiagnostic d;
    c.mod = llvm::parseAssemblyString(ir, d, *c.ctx);
    if (!c.mod) err = d.getMessage().str();
  }
  if (!c.mod) { c.why = "ir: " + err; return false; }
  std::vector<sharc::Diagnostic> diags;
  c.ck = sharc::check_kernel(*c.mod, c.abi, diags);
  for (int o = 0; o < 4 && c.ck; ++o) {
    sharc::CompileOptions opt;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto m = sharc::compile(*c.ck, diags, opt)) c.mk.push_back(*m);
  }
  if (c.mk.size() != 4) { c.why = diags.empty() ? "does not compile" : diags[0].message; return false; }
  return true;
}

bool compile_kernel(Compiled& c, const std::string& k) {
  std::string text;
  const std::string dir = LS_DIR;
  if (!sharc::read_text_file(dir + "/abi/" + k + ".abi", text)) { c.why = "no abi"; return false; }
  return compile_text(c, text, dir + "/kernels/" + k + ".ll", true);
}

using v11in::edge_word;
using v12in::gen;
using v11in::kEdges;

// Hand-written IR (interpreter, lane-local executor and the real machine with
// lab-asm words). `pairs`: the first kEdges^2 vectors put every pair of edge
// words into slots 0 and 1.
struct IrCase { const char* name; const char* abi; const char* ir; bool pairs; };
#define OUTS10                                                                                                         \
  "slot 2 o0 sync_out i32 0xC104\nslot 3 o1 sync_out i32 0xC106\nslot 4 o2 sync_out i32 0xC108\n"                      \
  "slot 5 o3 sync_out i32 0xC10A\nslot 6 o4 sync_out i32 0xC10C\nslot 7 o5 sync_out i32 0xC10E\n"                     \
  "slot 8 o6 sync_out i32 0xC110\nslot 9 o7 sync_out i32 0xC112\nslot 10 o8 sync_out i32 0xC114\n"                     \
  "slot 11 o9 sync_out i32 0xC116\n"
#define ARGS10 "ptr %pa, ptr %pb, ptr %o0, ptr %o1, ptr %o2, ptr %o3, ptr %o4, ptr %o5, ptr %o6, ptr %o7, ptr %o8, ptr %o9"
#define LOADAB "  %a = load i32, ptr %pa, align 4\n  %b = load i32, ptr %pb, align 4\n"
const IrCase kIrCases[] = {
    // Select trees of slot pointers (IR-SUBSET-V12.md §1): an unsigned compare
    // (umin through pointers), a nested tree with a state and a param
    // candidate whose condition is a materialised i1 (or of two compares), the
    // same select under two loads, a float select loaded in a later block, and
    // a select of one pointer with itself loaded after a store to it.
    {"selptr",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\nslot 2 s state i32 0xC200\n"
     "slot 3 p param i32 0xC300\nslot 4 fa sync_in f32 0xC104\nslot 5 fb sync_in f32 0xC106\n"
     "slot 6 o0 sync_out i32 0xC108\nslot 7 o1 sync_out i32 0xC10A\nslot 8 o2 sync_out i32 0xC10C\n"
     "slot 9 o3 sync_out f32 0xC10E\nslot 10 o4 sync_out i32 0xC110\nslot 11 o5 sync_out i32 0xC112\n",
     "define void @t(ptr %pa, ptr %pb, ptr %ps, ptr %pp, ptr %pfa, ptr %pfb, ptr %o0, ptr %o1, ptr %o2, ptr %o3, ptr %o4, "
     "ptr %o5) {\nentry:\n" LOADAB
     "  %c0 = icmp ult i32 %a, %b\n  %q0 = select i1 %c0, ptr %pa, ptr %pb\n  %v0 = load i32, ptr %q0, align 4\n"
     "  store i32 %v0, ptr %o0, align 4\n"
     "  %c1 = icmp slt i32 %a, 0\n  %c2 = icmp eq i32 %b, 7\n  %c3 = or i1 %c1, %c2\n"
     "  %q1 = select i1 %c3, ptr %ps, ptr %pp\n  %q2 = select i1 %c2, ptr %pa, ptr %q1\n"
     "  %v2 = load i32, ptr %q2, align 4\n  store i32 %v2, ptr %o1, align 4\n"
     "  %v1 = load i32, ptr %q1, align 4\n  store i32 %v1, ptr %o2, align 4\n"
     "  %fa = load float, ptr %pfa, align 4\n  %fb = load float, ptr %pfb, align 4\n"
     "  %c4 = fcmp olt float %fa, %fb\n  %q4 = select i1 %c4, ptr %pfb, ptr %pfa\n  br i1 %c1, label %l, label %r\n"
     "l:\n  %v4 = load float, ptr %q4, align 4\n  store float %v4, ptr %o3, align 4\n  br label %j\n"
     "r:\n  store float %fa, ptr %o3, align 4\n  br label %j\n"
     "j:\n  store i32 %b, ptr %ps, align 4\n  %z = zext i1 %c3 to i32\n  store i32 %z, ptr %o4, align 4\n"
     "  %q5 = select i1 %c0, ptr %ps, ptr %ps\n  %v5 = load i32, ptr %q5, align 4\n  store i32 %v5, ptr %o5, align 4\n"
     "  ret void\n}\n",
     true},
    // Pointer phis (IR-SUBSET-V12.md §1): one entry a select of two inputs,
    // the other a state word stored in that predecessor before the edge; a
    // float phi of a state and an input candidate; an ordinary i32 phi next to
    // them; two loads through the same phi.
    {"phiptr",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\nslot 2 c sync_in i32 0xC104\n"
     "slot 3 s state i32 0xC200\nslot 4 f sync_in f32 0xC106\nslot 5 g state f32 0xC201\n"
     "slot 6 o0 sync_out i32 0xC108\nslot 7 o1 sync_out f32 0xC10A\nslot 8 o2 sync_out i32 0xC10C\n"
     "slot 9 o3 sync_out i32 0xC10E\n",
     "define void @t(ptr %pa, ptr %pb, ptr %pc, ptr %ps, ptr %pf, ptr %pg, ptr %o0, ptr %o1, ptr %o2, ptr %o3) {\n"
     "entry:\n  %a = load i32, ptr %pa, align 4\n  %c0 = icmp sgt i32 %a, 100\n  br i1 %c0, label %t, label %e\n"
     "t:\n  %bb = load i32, ptr %pb, align 4\n  %c1 = icmp slt i32 %a, %bb\n  %q = select i1 %c1, ptr %pb, ptr %pc\n"
     "  br label %j\n"
     "e:\n  store i32 %a, ptr %ps, align 4\n  br label %j\n"
     "j:\n  %p = phi ptr [ %q, %t ], [ %ps, %e ]\n  %r = phi ptr [ %pg, %t ], [ %pf, %e ]\n"
     "  %n = phi i32 [ 1, %t ], [ 2, %e ]\n  %v = load i32, ptr %p, align 4\n  %w = load float, ptr %r, align 4\n"
     "  %v2 = load i32, ptr %p, align 4\n  store i32 %v, ptr %o0, align 4\n  store float %w, ptr %o1, align 4\n"
     "  store i32 %n, ptr %o2, align 4\n  %d = sub i32 %v2, %n\n  store i32 %d, ptr %o3, align 4\n"
     "  store float %w, ptr %pg, align 4\n  ret void\n}\n",
     true},
    // Constant stores (IR-SUBSET-V12.md §2): i32 edge words and N0 float edge
    // values (+0, FLT_MAX, +-2^-126) to outputs, constants to a state word and
    // a float state in both arms of a branch, and to state array elements at
    // constant indices, one read back.
    {"store_const",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 s state i32 0xC200\nslot 2 g state f32 0xC201\n"
     "slot 3 arr state_array i32 0xC210 4\n"
     "slot 4 o0 sync_out i32 0xC104\nslot 5 o1 sync_out i32 0xC106\nslot 6 o2 sync_out i32 0xC108\n"
     "slot 7 o3 sync_out i32 0xC10A\nslot 8 o4 sync_out f32 0xC10C\nslot 9 o5 sync_out f32 0xC10E\n"
     "slot 10 o6 sync_out f32 0xC110\nslot 11 o7 sync_out f32 0xC112\nslot 12 o8 sync_out f32 0xC114\n"
     "slot 13 o9 sync_out i32 0xC116\n",
     "define void @t(ptr %px, ptr %ps, ptr %pg, ptr %arr, ptr %o0, ptr %o1, ptr %o2, ptr %o3, ptr %o4, ptr %o5, ptr %o6, "
     "ptr %o7, ptr %o8, ptr %o9) {\nentry:\n"
     "  store i32 0, ptr %o0, align 4\n  store i32 -1, ptr %o1, align 4\n  store i32 -2147483648, ptr %o2, align 4\n"
     "  store i32 2147483647, ptr %o3, align 4\n  store float 0.0, ptr %o4, align 4\n  store float 1.5, ptr %o5, align 4\n"
     "  store float 0x47EFFFFFE0000000, ptr %o6, align 4\n  store float 0x3810000000000000, ptr %o7, align 4\n"
     "  store float 0xB810000000000000, ptr %o8, align 4\n"
     "  %x = load i32, ptr %px, align 4\n  %c = icmp slt i32 %x, 0\n  br i1 %c, label %t, label %e\n"
     "t:\n  store i32 5, ptr %ps, align 4\n  store float -3.25, ptr %pg, align 4\n  br label %j\n"
     "e:\n  store i32 %x, ptr %ps, align 4\n  store float 2.0, ptr %pg, align 4\n  br label %j\n"
     "j:\n  %p1 = getelementptr inbounds i32, ptr %arr, i64 1\n  store i32 77, ptr %p1, align 4\n"
     "  %p3 = getelementptr inbounds i32, ptr %arr, i64 3\n  store i32 -559038737, ptr %p3, align 4\n"
     "  %e1 = load i32, ptr %p1, align 4\n  %r = add i32 %e1, %x\n  store i32 %r, ptr %o9, align 4\n  ret void\n}\n",
     false},
    // Constant stores through DAG1 (IR-SUBSET-V12.md §2): a constant written to
    // a circular buffer (__sharc_circ_write) and to a state array stream in a
    // counted loop (the immediate is hoisted out of the loop).
    {"store_const_dag",
     "kernel t\nslot 0 x sync_in f32 0xC100\nslot 1 arr state_array f32 0xC210 4\nslot 2 buf circ f32 0xC240 8 0xC220\n"
     "slot 3 o sync_out f32 0xC104\n",
     "define void @t(ptr %px, ptr %arr, ptr %buf, ptr %o) {\nentry:\n  %x = load float, ptr %px, align 4\n"
     "  %r0 = call float @__sharc_circ_read(ptr %buf, i32 0)\n  call void @__sharc_circ_write(ptr %buf, float 2.5)\n"
     "  br label %h\nh:\n  %i = phi i64 [ 0, %entry ], [ %n, %h ]\n  %p = getelementptr inbounds float, ptr %arr, i64 %i\n"
     "  store float 0.25, ptr %p, align 4\n  %n = add nuw nsw i64 %i, 1\n  %e = icmp eq i64 %n, 4\n"
     "  br i1 %e, label %x2, label %h\nx2:\n  %s = fadd float %x, %r0\n  store float %s, ptr %o, align 4\n  ret void\n}\n"
     "declare float @__sharc_circ_read(ptr, i32)\ndeclare void @__sharc_circ_write(ptr, float)\n",
     false},
    // mul by constants (IR-SUBSET-V12.md §3) among other forms: a constant on
    // the left, 2^31, 1, 0, an LCG multiplier, a mul ORed with a shift (OR
    // form), a mul as a select arm, a chain ending in mul by -1.
    {"mul",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\n" LOADAB
     "  %m0 = mul i32 %a, 3\n  store i32 %m0, ptr %o0, align 4\n  %m1 = mul i32 %a, -7\n  store i32 %m1, ptr %o1, align 4\n"
     "  %m2 = mul i32 12, %b\n  store i32 %m2, ptr %o2, align 4\n  %m3 = mul i32 %a, -2147483648\n  store i32 %m3, ptr %o3, align 4\n"
     "  %m4 = mul i32 %b, 1\n  store i32 %m4, ptr %o4, align 4\n  %m5 = mul i32 %b, 0\n  store i32 %m5, ptr %o5, align 4\n"
     "  %m6 = mul i32 %a, 1103515245\n  store i32 %m6, ptr %o6, align 4\n"
     "  %s7 = shl i32 %b, 8\n  %m7 = mul i32 %a, 5\n  %r7 = or i32 %m7, %s7\n  store i32 %r7, ptr %o7, align 4\n"
     "  %c8 = icmp slt i32 %a, %b\n  %m8 = mul i32 %b, 10\n  %s8 = select i1 %c8, i32 %m8, i32 %a\n  store i32 %s8, ptr %o8, align 4\n"
     "  %m9 = mul i32 %m0, -1\n  store i32 %m9, ptr %o9, align 4\n  ret void\n}\n",
     true},
    // nsw/nuw on mul (poison as IR-SUBSET-V11.md §3): the emitted code wraps;
    // an overflowing product is outside the interpreter's domain.
    {"mul_nsw",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\n" LOADAB
     "  %m0 = mul nsw i32 %a, 3\n  store i32 %m0, ptr %o0, align 4\n  %m1 = mul nuw i32 %b, 10\n  store i32 %m1, ptr %o1, align 4\n"
     "  %m2 = mul nsw i32 %a, 12\n  store i32 %m2, ptr %o2, align 4\n  %m3 = mul nsw i32 %b, -5\n  store i32 %m3, ptr %o3, align 4\n"
     "  %m4 = mul nuw nsw i32 %b, 12\n  store i32 %m4, ptr %o4, align 4\n  store i32 %b, ptr %o5, align 4\n  store i32 %m0, ptr %o6, align 4\n"
     "  store i32 %m1, ptr %o7, align 4\n  store i32 %m2, ptr %o8, align 4\n  store i32 %m3, ptr %o9, align 4\n  ret void\n}\n",
     false},
};
// The former negative cases accepted by IR-SUBSET-V12.md (accepted/<k>.ll, .abi).
const char* const kAccepted[] = {"v9_store_const", "v11_selptr_load"};
bool compile_accepted(Compiled& c, const std::string& k) {
  std::string text;
  const std::string dir = LS_DIR;
  if (!sharc::read_text_file(dir + "/accepted/" + k + ".abi", text)) { c.why = "no abi"; return false; }
  return compile_text(c, text, dir + "/accepted/" + k + ".ll", true);
}
#undef OUTS10
#undef ARGS10
#undef LOADAB

void gen_case(const IrCase& ic, const sharc::Abi& abi, Words& w, Rng& r, unsigned v) {
  gen(ic.name, abi, w, r, v, true);
  if (ic.pairs && v < kEdges * kEdges) {
    w[0] = edge_word(r, v % kEdges);
    w[1] = edge_word(r, v / kEdges);
  }
  const std::string n = ic.name;
  if (n == "selptr" && v % 3 == 0) w[1] = 7u;  // b == 7 chooses a
  if (n == "phiptr" && v % 4 == 1) w[0] = 101u + r.u32() % 4u;
  if (n == "store_const_dag") {  // buffer words: normal floats; pointer word inside [B, B + L)
    const sharc::Slot& b = abi.slots[2];
    for (std::uint32_t e = 0; e < b.len; ++e) w[abi.flat(2) + e] = W(r.normal_f32());
    w[abi.flat(2) + b.len] = b.addr + r.u32() % b.len;
    w[abi.flat(0)] = W(r.normal_f32() * 0.0078125f);  // |x| < |buffer word| / 2: no exact zero sum
  }
  if (n == "mul_nsw") {  // no overflow: |a|, b < 2^27
    w[0] = (r.u32() >> 5) * (v % 2 ? 1u : 0xFFFFFFFFu);
    w[1] = r.u32() >> 5;
  }
}
unsigned samples_of(const std::string&, const sharc::Abi& abi) {
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::state || s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ) return 16;
  return 1;
}

std::uint64_t fnv(const std::string& k) {
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  return h;
}

// Float words outside N0 (IR-SUBSET.md §5): NaN, +-Inf, -0, subnormals.
const std::uint32_t kBadFloats[] = {0x7FC00000u, 0xFFC00001u, 0x7F800000u, 0xFF800000u, 0x80000000u,
                                    0x00000001u, 0x007FFFFFu, 0x80000001u, 0x807FFFFFu};
struct BadCase { std::string what; std::size_t word; std::uint32_t value; };
std::vector<BadCase> bad_floats(const sharc::Abi& abi) {
  std::vector<BadCase> out;
  for (const sharc::Slot& s : abi.slots)
    if (s.type == sharc::Scalar::f32 && s.kind != sharc::SlotKind::sync_out)
      for (std::uint32_t b : kBadFloats) {
        char t[32];
        std::snprintf(t, sizeof t, " = %08x", b);
        out.push_back({s.name + t, abi.flat(s.arg), b});
      }
  return out;
}

// nsw/nuw poison vectors of IR case `mul_nsw` (a, b): each must be outside the interpreter's domain
// (a * 3 or a * 12 overflows int32, b * 10 exceeds 2^32 - 1, or b * -5 overflows int32).
const std::uint32_t kPoison[][2] = {{0x2AAAAAABu, 1u}, {0x80000000u, 1u}, {1u, 0x1999999Au},
                                    {0x0AAAAAABu, 1u}, {1u, 0xFFFFFFFFu}, {0xD5555555u, 1u}};

// ------------------------------------------------------------------ golden
void golden_one(const std::string& k, Compiled& c, std::uint64_t seed, unsigned nvec, bool native,
                const std::function<void(Words&, Rng&, unsigned, bool)>& g) {
  Rng rng(seed * 1000003u + fnv(k));
  const unsigned S = samples_of(k, c.abi);
  unsigned valid = 0, skipped = 0;
  std::map<std::string, unsigned> why;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    Words a = w, b = w;
    std::vector<Words> e(2 * c.mk.size(), w);
    bool ok = true;
    for (unsigned n = 0; n < S && ok; ++n) {
      if (n > 0) {  // new inputs, state carried
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) {
            const std::size_t o = c.abi.flat(s.arg);
            a[o] = b[o] = in[o];
            for (Words& ew : e) ew[o] = in[o];
          }
      }
      const sharc::ExecResult ri = sharc::interpret(*c.ck, a);
      if (!ri.in_domain) { ++why[ri.why]; ok = false; break; }
      if (native) {
        hostk12::native_v12(k, b);
        if (a != b) {
          for (std::size_t x = 0; x < a.size(); ++x)
            if (a[x] != b[x]) {
              char m[160];
              std::snprintf(m, sizeof m, "%s: native != IR interpreter, vector %u sample %u word %zu: %08x vs %08x", k.c_str(), v,
                            n, x, b[x], a[x]);
              fail(m);
              break;
            }
          ok = false;
          break;
        }
      }
      for (std::size_t o = 0; o < e.size(); ++o) {
        const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o / 2], e[o], static_cast<unsigned>(o % 2));
        if (!r.in_domain || e[o] != a) {
          fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 = " + std::to_string(o % 2) +
               ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why);
          ok = false;
          break;
        }
      }
    }
    if (ok) ++valid; else ++skipped;
  }
  std::printf("%-14s vectors %u in-domain %u skipped %u samples/vector %u\n", k.c_str(), nvec, valid, skipped, S);
  for (auto& [r, n] : why) std::printf("               skipped: %u x %s\n", n, r.c_str());
  // The committed kernels have no excluded inputs among the generated ones
  // (i32: none at all; gate_hyst_f: the floats are generated in N0).
  if (native && skipped) fail(k + ": in-domain vectors were rejected by the interpreter");
  if (valid < nvec / 3) fail(k + ": too few in-domain vectors");
  // Floats outside N0: out of the interpreter's domain exactly when the executor stops.
  unsigned agree = 0, stopped = 0, moved = 0;
  for (const BadCase& bc : bad_floats(c.abi)) {
    for (unsigned t = 0; t < 4; ++t) {
      Words w(c.abi.flat_size(), 0);
      g(w, rng, t, true);
      w[bc.word] = bc.value;
      Words a = w;
      const bool in = sharc::interpret(*c.ck, a).in_domain;
      for (std::size_t o = 0; o < c.mk.size(); ++o) {
        Words e = w;
        const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o], e, 0);
        // In the domain the results must agree. Outside it (IR-SUBSET.md §5;
        // the claim does not cover it) the executor stops with
        // unsupported_number where the word reaches a float compute, or
        // moves it unchanged (a chosen input loaded and stored, §1).
        if (in ? (!r.in_domain || e != a) : (!r.in_domain && r.why.find("outside") == std::string::npos)) {
          fail(k + ": " + bc.what + ": interpreter in domain " + std::to_string(in) + ", executor " + r.why);
        } else {
          ++agree;
          if (!in && !r.in_domain) ++stopped;
          if (!in && r.in_domain) ++moved;
        }
      }
    }
  }
  if (agree)
    std::printf("               floats outside N0: %u runs agree, %u stop the executor, %u only moved (out of domain)\n", agree,
                stopped, moved);
}

// ------------------------------------------------------------------ mul
// IR-SUBSET-V12.md §3: the digit properties the expansion rests on.
bool naf_ok(std::uint32_t C, std::string& why) {
  const auto d = sharc::mul_naf(C);
  std::int64_t sum = 0;
  int last = 99;
  for (const auto& [p, s] : d) {
    if (p < 0 || p > 31 || (s != 1 && s != -1) || (last != 99 && last - p < 2)) {
      why = "digit " + std::to_string(s) + " at bit " + std::to_string(p) + " (previous bit " + std::to_string(last) +
            "): outside 0..31, not +-1, or not below the previous one with a gap";
      return false;
    }
    last = p;
    sum += s * (std::int64_t{1} << p);
  }
  if (d.size() > 16) { why = std::to_string(d.size()) + " digits"; return false; }
  if (sum != static_cast<std::int32_t>(C)) { why = "digits sum to " + std::to_string(sum); return false; }
  return true;
}

int mul_mode(std::uint64_t seed, unsigned nvec) {
  // (a) digits.
  std::uint64_t checked = 0;
  auto check = [&](std::uint32_t C) {
    std::string why;
    if (!naf_ok(C, why)) {
      char b[64];
      std::snprintf(b, sizeof b, "NAF of %08x: ", C);
      fail(b + why);
    }
    ++checked;
  };
  for (std::int64_t c = -(1 << 20); c <= (1 << 20); ++c) check(static_cast<std::uint32_t>(c));
  for (int k = 0; k < 32; ++k)
    for (int j = 0; j < 32; ++j) {
      const std::uint32_t a = 1u << k, b = 1u << j;
      for (std::uint32_t c : {a, 0u - a, a + b, a - b, 0u - a - b, b - a}) check(c);
    }
  Rng rng(seed * 1000003u + 12);
  for (unsigned i = 0; i < nvec * 1024u; ++i) check(rng.u32());
  std::printf("mul_naf: %llu constants, every digit string exact, bits 0..31, non-adjacent, <= 16 digits\n",
              static_cast<unsigned long long>(checked));
  // (b) compiled code on the lane-local executor.
  std::vector<std::uint32_t> consts = {0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 9u, 10u, 11u, 12u, 13u, 15u, 17u, 100u, 1000u, 1664525u,
                                       1103515245u, 0x9E3779B9u, 0x55555555u, 0xAAAAAAAAu, 0xAAAAAAABu, 0x33333333u,
                                       0xCCCCCCCDu, 0x7FFFFFFFu, 0x80000000u, 0x80000001u, 0xFFFFFFFFu, 0xFFFFFFFEu,
                                       0xFFFFFFFDu, 0xFFFFFFFBu, 0xFFFFFFF6u, 0xFFFFFFF4u, 0xFFFFFC18u, 0x5DEECE66u,
                                       0x01000193u, 0x6C078965u};
  for (int k = 1; k < 32; ++k) {
    consts.push_back(1u << k);
    consts.push_back((1u << k) - 1u);
    consts.push_back((1u << k) + 1u);
    consts.push_back(0u - (1u << k));
  }
  for (unsigned i = 0; i < 64; ++i) consts.push_back(rng.u32());
  std::vector<std::uint32_t> xs;
  for (std::uint32_t x = 0; x < 1024; ++x) {
    xs.push_back(x);
    xs.push_back(0xFFFFFC00u + x);
    xs.push_back(0x7FFFFE00u + x);
  }
  for (unsigned e = 0; e < kEdges; ++e) xs.push_back(edge_word(rng, e));
  for (unsigned i = 0; i < 1024; ++i) xs.push_back(rng.u32());
  static const std::set<sharc::MOp> allowed = {sharc::MOp::sh_lshift, sharc::MOp::iadd, sharc::MOp::isub,
                                               sharc::MOp::ipass, sharc::MOp::load_imm};
  unsigned maxlen = 0, runs = 0;
  for (std::uint32_t C : consts) {
    const std::string cs = std::to_string(static_cast<std::int32_t>(C));
    const std::string ir = "define void @t(ptr %px, ptr %po, ptr %pq) {\n  %x = load i32, ptr %px, align 4\n"
                           "  %m = mul i32 %x, " + cs + "\n  store i32 %m, ptr %po, align 4\n"
                           "  %n = mul i32 " + cs + ", %x\n  store i32 %n, ptr %pq, align 4\n  ret void\n}\n";
    Compiled c;
    if (!compile_text(c, "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 o sync_out i32 0xC102\nslot 2 q sync_out i32 0xC104\n", ir,
                      false)) {
      fail("mul by " + cs + ": " + c.why);
      continue;
    }
    // Instructions of one product: everything but the load, the two stores and
    // the exit jump, halved (two products).
    unsigned n = 0;
    for (const sharc::MInst& m : c.mk[0].code) {
      if (m.op == sharc::MOp::load_sync || m.op == sharc::MOp::store_sync || m.op == sharc::MOp::jump_db ||
          m.op == sharc::MOp::nop || m.op == sharc::MOp::label || m.op == sharc::MOp::exit)
        continue;
      if (!allowed.count(m.op)) fail("mul by " + cs + ": an instruction outside LSHIFT/add/sub/PASS/immediate");
      if (m.op == sharc::MOp::sh_lshift && (m.b >= 0 || (m.imm & 0xFFu) == 0 || (m.imm & 0x80u)))
        fail("mul by " + cs + ": a shift count outside 1..31");
      ++n;
    }
    maxlen = std::max(maxlen, (n + 1) / 2);
    if ((n + 1) / 2 > 32) fail("mul by " + cs + ": " + std::to_string(n) + " instructions for two products");
    for (std::uint32_t x : xs) {
      Words w = {x, 0xDEADBEEFu, 0xDEADBEEFu};
      const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[static_cast<std::size_t>(runs % 4)], w, runs % 2);
      ++runs;
      if (!r.in_domain || w[1] != x * C || w[2] != x * C) {
        char b[160];
        std::snprintf(b, sizeof b, "mul by %s: x = %08x gives %08x / %08x, want %08x (%s)", cs.c_str(), x, w[1], w[2], x * C,
                      r.why.c_str());
        fail(b);
        break;
      }
    }
  }
  std::printf("mul x, C: %zu constants x %zu words (x = 1 gives the coefficient), %u executor runs, at most %u instructions "
              "per product\n", consts.size(), xs.size(), runs, maxlen);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v12.mul: OK");
  return 0;
}

int golden(std::uint64_t seed, unsigned nvec) {
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    golden_one(k, c, seed, nvec, true, [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_text(c, ic.abi, ic.ir, false)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    golden_one(std::string("IR ") + ic.name, c, seed, kEdges * kEdges + 128, false,
               [&](Words& w, Rng& r, unsigned v, bool) { gen_case(ic, c.abi, w, r, v); });
    if (std::string(ic.name) == "mul_nsw") {
      unsigned n = 0;
      for (const auto& p : kPoison) {
        Words w(c.abi.flat_size(), 0);
        w[0] = p[0];
        w[1] = p[1];
        if (sharc::interpret(*c.ck, w).in_domain) fail("IR mul_nsw: a poison vector is inside the interpreter's domain");
        else ++n;
      }
      std::printf("               mul nsw/nuw poison vectors outside the domain: %u\n", n);
    }
  }
  for (const char* kn : kAccepted) {
    const std::string k = kn;
    Compiled c;
    if (!compile_accepted(c, k)) { fail("accepted/" + k + ": " + c.why); continue; }
    golden_one("accepted " + k, c, seed, nvec, false, [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v12.golden: OK");
  return 0;
}

#ifdef LS_V12_EMULATOR
namespace v10 = lab::v10;

const std::map<std::string, v10::Op>& op_names() {
  static const std::map<std::string, v10::Op> m = [] {
    std::map<std::string, v10::Op> r = {
        {"mul_f32", v10::Op::mul_f32}, {"mul_ssfr", v10::Op::mul_ssfr}, {"add_f32", v10::Op::add_f32},
        {"sub_f32", v10::Op::sub_f32}, {"pass_f32", v10::Op::pass_f32}, {"comp_f32", v10::Op::comp_f32},
        {"add_i32", v10::Op::add_i32}, {"dm_load", v10::Op::dm_load}, {"dm_store", v10::Op::dm_store},
        {"dm_load_abs", v10::Op::dm_load_abs}, {"dm_store_abs", v10::Op::dm_store_abs}, {"load_imm", v10::Op::load_imm},
        {"jump", v10::Op::jump}, {"nop", v10::Op::nop}, {"mf_mul_add", v10::Op::mf_mul_add},
        {"mf_mul_sub", v10::Op::mf_mul_sub}, {"addsub_f32", v10::Op::addsub_f32}, {"mf_mul_addsub", v10::Op::mf_mul_addsub},
        {"jump_pc", v10::Op::jump_pc}, {"call", v10::Op::call}, {"call_pc", v10::Op::call_pc}, {"rts", v10::Op::rts},
        {"jump_pc6", v10::Op::jump_pc6}, {"call_pc6", v10::Op::call_pc6}, {"do_lce", v10::Op::do_lce},
        {"do_lce_r", v10::Op::do_lce_r}, {"sub_i32", v10::Op::sub_i32}, {"add_ci_i32", v10::Op::add_ci_i32},
        {"sub_ci_i32", v10::Op::sub_ci_i32}, {"pass_i32", v10::Op::pass_i32}, {"comp_i32", v10::Op::comp_i32},
        {"and_i32", v10::Op::and_i32}, {"or_i32", v10::Op::or_i32}, {"xor_i32", v10::Op::xor_i32},
        {"not_i32", v10::Op::not_i32}, {"min_i32", v10::Op::min_i32}, {"max_i32", v10::Op::max_i32},
        {"clip_i32", v10::Op::clip_i32}, {"abs_f32", v10::Op::abs_f32}, {"neg_f32", v10::Op::neg_f32},
        {"min_f32", v10::Op::min_f32}, {"max_f32", v10::Op::max_f32}, {"fix_f32", v10::Op::fix_f32},
        {"trunc_f32", v10::Op::trunc_f32}, {"fix_by_f32", v10::Op::fix_by_f32}, {"trunc_by_f32", v10::Op::trunc_by_f32},
        {"float_i32", v10::Op::float_i32}, {"float_by_i32", v10::Op::float_by_i32},
        {"dm_load_post", v10::Op::dm_load_post}, {"dm_store_post", v10::Op::dm_store_post},
        {"dm_load_pre", v10::Op::dm_load_pre}, {"dm_store_pre", v10::Op::dm_store_pre},
        {"dm_load_post6", v10::Op::dm_load_post6}, {"dm_store_post6", v10::Op::dm_store_post6},
        {"dm_load_pre6", v10::Op::dm_load_pre6}, {"dm_store_pre6", v10::Op::dm_store_pre6},
        {"dag_load_imm", v10::Op::dag_load_imm}, {"dag_load_abs", v10::Op::dag_load_abs},
        {"dag_store_abs", v10::Op::dag_store_abs}};
    const char* const sh[] = {"lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl",
                              "btst", "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"};
    for (int i = 0; i < 15; ++i) {  // contract_v10.hpp enum order
      r[std::string(sh[i]) + "_r"] = static_cast<v10::Op>(static_cast<int>(v10::Op::lshift_r) + i);
      r[std::string(sh[i]) + "_i"] = static_cast<v10::Op>(static_cast<int>(v10::Op::lshift_i) + i);
    }
    return r;
  }();
  return m;
}

bool to_v10(const sharc::LogicalInst7& l, v10::Instruction& o, std::string& why) {
  static const std::map<std::string, v10::Cond> conds = {{"always", v10::Cond::always}, {"eq", v10::Cond::eq},
                                                         {"ne", v10::Cond::ne}, {"lt", v10::Cond::lt},
                                                         {"ge", v10::Cond::ge}, {"le", v10::Cond::le},
                                                         {"gt", v10::Cond::gt}};
  static const std::map<std::string, v10::Dag> dags = {{"none", v10::Dag::none}, {"i", v10::Dag::i}, {"m", v10::Dag::m},
                                                       {"l", v10::Dag::l}, {"b", v10::Dag::b}};
  auto op = op_names().find(l.op), cop = op_names().find(l.cop);
  auto c = conds.find(l.cond);
  auto d = dags.find(l.dag);
  if (op == op_names().end() || cop == op_names().end() || c == conds.end() || d == dags.end()) {
    why = "unknown name in listing: " + l.op + "/" + l.cop + "/" + l.cond + "/" + l.dag;
    return false;
  }
  o = {};
  o.op = op->second;
  o.cond = c->second;
  o.rn = l.rn; o.rx = l.rx; o.ry = l.ry; o.ireg = l.ireg; o.imm = l.imm; o.delayed = l.delayed;
  o.ra = l.ra; o.rs = l.rs; o.rxa = l.rxa; o.rya = l.rya;
  o.cop = cop->second;
  o.else_compute = l.else_compute;
  o.count = l.count;
  o.mreg = l.mreg;
  o.dag = d->second;
  return true;
}

std::string show(const v10::Instruction& i) {
  char b[240];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %08x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u mreg %u dag %d",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count, i.mreg, static_cast<int>(i.dag));
  return b;
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

v10::Machine machine_for(const v10::Machine& prog, const sharc::Abi& abi, const Words& w, unsigned i7) {
  v10::Machine m = prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  // Junk flags: no emitted instruction may depend on a flag it did not set.
  m.status.sv = m.status.sz = true;
  m.status.az = m.status.an = true;
  m.pc = abi.code_base;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (sharc::is_array(s.kind) || s.kind == sharc::SlotKind::circ) {
      for (std::uint32_t e = 0; e < s.len; ++e) m.dm[s.addr + e] = w[o + e];
      if (s.kind == sharc::SlotKind::circ) m.dm[s.ptr] = w[o + s.len];
      continue;
    }
    const bool pair = s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out;
    const std::uint32_t a = s.addr + (pair ? i7 : 0u);
    m.dm[a] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[o];
    if (pair) m.dm[s.addr + (1 - i7)] = 0x5EED0000u + s.arg;
  }
  return m;
}

std::set<std::uint32_t> outputs(const sharc::Abi& abi, unsigned i7) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) out.insert(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(s.addr);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) out.insert(s.addr + e);
    if (s.kind == sharc::SlotKind::circ) out.insert(s.ptr);
  }
  return out;
}

void read_back(const v10::Machine& m, const sharc::Abi& abi, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(s.addr);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = m.dm.at(s.addr + e);
    if (s.kind == sharc::SlotKind::circ) w[o + s.len] = m.dm.at(s.ptr);
  }
}

// IR-SUBSET-V10.md §5 / V11 §1: every conditional instruction directly
// follows the ALU op that sets its flags (or, for a guard's second jump, a
// jump whose ELSE compute is that op); only the exit JUMP (DB), which writes
// no flag, may sit between a setter and a reader in its delay slot.
void listing_rules(const std::string& k, const std::vector<sharc::LogicalInst7>& lst) {
  static const std::set<std::string> setters = {"comp_i32", "comp_f32", "pass_i32", "add_i32", "sub_i32", "and_i32",
                                                "or_i32",   "xor_i32",  "min_i32",  "max_i32", "not_i32"};
  for (std::size_t i = 0; i < lst.size(); ++i) {
    if (lst[i].cond == "always") continue;
    std::size_t j = i;
    if (j > 0 && lst[j - 1].op == "jump" && lst[j - 1].delayed) --j;  // in the exit delay slot
    if (j == 0 || !(setters.count(lst[j - 1].op) || (lst[j - 1].op != "nop" && setters.count(lst[j - 1].cop) &&
                                                     lst[j - 1].cond != "always")))
      fail(k + ": the conditional `" + lst[i].source + "` does not directly follow its flag setter (`" +
           (j > 0 ? lst[j - 1].source : std::string("entry")) + "`)");
    if (lst[i].op.size() > 2 && (lst[i].op.compare(lst[i].op.size() - 2, 2, "_i") == 0 ||
                                 lst[i].op.compare(lst[i].op.size() - 2, 2, "_r") == 0))
      fail(k + ": a conditional shifter op");
  }
}

void machine_check(const std::string& k, Compiled& c, const std::vector<Row>& rows, std::set<std::string>& seen,
                   std::uint64_t seed, unsigned nvec, bool native, const std::function<void(Words&, Rng&, unsigned, bool)>& g) {
  const sharc::MachineKernel& mk = c.mk[0];
  const auto lst = sharc::logical_listing7(*c.ck, mk);
  if (rows.size() != lst.size()) { fail(k + ": " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); return; }
  listing_rules(k, lst);
  std::set<std::string> named;
  v10::Machine base;
  bool decoded_ok = true;
  for (std::size_t i = 0; i < lst.size(); ++i) {
    const auto& l = lst[i];
    const Row& r = rows[i];
    if (r.pm != l.pm || (native && r.text != l.source)) {
      fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
      decoded_ok = false;
      continue;
    }
    v10::Instruction want;
    std::string why;
    if (!to_v10(l, want, why)) { fail(k + ": " + why); decoded_ok = false; continue; }
    const v10::Decoded got = v10::decode(r.word);
    if (got.error != v10::Error::ok || !got.instruction) {
      char b[160];
      std::snprintf(b, sizeof b, "%s: decode(%012llx) `%s` error %d", k.c_str(), static_cast<unsigned long long>(r.word),
                    r.text.c_str(), static_cast<int>(got.error));
      fail(b);
      decoded_ok = false;
      continue;
    }
    if (!(*got.instruction == want)) {
      fail(k + ": `" + r.text + "` decoded " + show(*got.instruction) + "\n     listing " + show(want));
      decoded_ok = false;
    }
    seen.insert(l.op + (l.cond != "always" ? "/if" : ""));
    base.pm[r.pm] = r.word;
    static const std::regex reg(R"(\b([RFIMLB])(\d+)\b)");
    for (std::sregex_iterator it(r.text.begin(), r.text.end(), reg), e; it != e; ++it) {
      std::string nm = (*it)[1].str();
      if (nm == "F") nm = "R";
      named.insert(nm + (*it)[2].str());
    }
  }
  if (!decoded_ok) return;
  base.pm[c.abi.ret_sync] = 0;  // the a8_ret_sync stub: one NOP
  base.regions.push_back({0xC000u, 0xC3FFu, true, true});
  Rng rng(seed * 1000003u + fnv(k));
  const unsigned S = samples_of(k, c.abi);
  unsigned ran = 0, golden_out = 0;
  std::uint64_t max_steps = 0, min_steps = ~0ull;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    Words st0 = w, st1 = w;
    for (unsigned n = 0; n < S; ++n) {
      if (n > 0) {
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) {
            const std::size_t o = c.abi.flat(s.arg);
            w[o] = st0[o] = st1[o] = in[o];
          }
      }
      Words gold = w, nat = w;
      if (!sharc::interpret(*c.ck, gold).in_domain) { ++golden_out; break; }
      if (native) hostk12::native_v12(k, nat);
      else nat = gold;
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        Words& st = i7 ? st1 : st0;
        v10::Machine m = machine_for(base, c.abi, st, i7);
        const v10::Machine before = m;
        const v10::RunResult rr = v10::run(m, c.abi.ret_sync, 1u << 22);
        if (rr.error != v10::Error::ok || m.pc != c.abi.ret_sync) {
          char b[200];
          std::snprintf(b, sizeof b, "%s v%u s%u I7=%u: run error %d steps %llu pc %06x", k.c_str(), v, n, i7,
                        static_cast<int>(rr.error), static_cast<unsigned long long>(rr.steps), m.pc);
          fail(b);
          continue;
        }
        ++ran;
        max_steps = std::max<std::uint64_t>(max_steps, rr.steps);
        min_steps = std::min<std::uint64_t>(min_steps, rr.steps);
        Words mw = st;
        const sharc::ExecResult le = sharc::machine_execute(*c.ck, mk, mw, i7);
        if (!le.in_domain || rr.steps != le.steps)
          fail(k + ": lane-local executor steps " + std::to_string(le.steps) + " vs emulator " + std::to_string(rr.steps) + " " + le.why);
        read_back(m, c.abi, st, i7);
        if (st != gold || nat != gold) {
          for (std::size_t x = 0; x < st.size(); ++x)
            if (st[x] != gold[x] || nat[x] != gold[x]) {
              char b[200];
              std::snprintf(b, sizeof b, "%s v%u s%u I7=%u flat word %zu emulator %08x IR interpreter %08x native %08x", k.c_str(), v,
                            n, i7, x, st[x], gold[x], nat[x]);
              fail(b);
              break;
            }
        }
        if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(k + ": PC or loop stack not empty at ret_sync");
        if (m.pending_slots != 0) fail(k + ": delay slots pending at ret_sync");
        const auto out = outputs(c.abi, i7);
        if (m.dm.size() != before.dm.size()) fail(k + ": DM words created outside the slots");
        for (auto& [a, x] : before.dm)
          if (!out.count(a) && m.dm.at(a) != x) fail(k + ": DM word outside the output slots changed");
        for (unsigned r = 0; r < 16; ++r)
          if (!named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(k + ": unnamed R" + std::to_string(r) + " changed");
        for (unsigned r = 0; r < 8 && !c.ck->uses_dag; ++r)  // DAG1 kernels set their own I/M/B/L (IR-SUBSET-V9.md)
          if (m.i[r] != before.i[r] || m.m[r] != before.m[r] || m.b[r] != before.b[r] || m.l[r] != before.l[r])
            fail(k + ": a DAG register changed");
        if (m.pm != before.pm) fail(k + ": PM changed");
      }
      w = gold;
      if (st0 != gold || st1 != gold) break;
    }
  }
  // Floats outside N0: in the interpreter's domain the outputs agree;
  // outside it the machine stops with unsupported_number or only moves the word.
  unsigned rejected = 0, agree = 0, moved = 0;
  for (const BadCase& bc : bad_floats(c.abi)) {
    for (unsigned t = 0; t < 4; ++t)
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        Words w(c.abi.flat_size(), 0);
        g(w, rng, t, true);
        w[bc.word] = bc.value;
        Words gold = w;
        const bool in = sharc::interpret(*c.ck, gold).in_domain;
        v10::Machine m = machine_for(base, c.abi, w, i7);
        const v10::RunResult rr = v10::run(m, c.abi.ret_sync, 1u << 22);
        if (!in) {  // outside the claim: unsupported_number, or the word only moved (IR-SUBSET-V12.md §1)
          if (rr.error == v10::Error::ok) ++moved;
          else if (rr.error != v10::Error::unsupported_number)
            fail(k + ": " + bc.what + ": machine error " + std::to_string(static_cast<int>(rr.error)) + ", want unsupported_number");
          else
            ++rejected;
          continue;
        }
        Words st = w;
        if (rr.error == v10::Error::ok) read_back(m, c.abi, st, i7);
        if (rr.error != v10::Error::ok || st != gold) fail(k + ": " + bc.what + ": in the domain but the machine differs");
        else ++agree;
      }
  }
  std::printf("%-16s %2zu words (%s, decoded); emulator runs %u (vectors %u, samples <= %u, golden out-of-domain %u, "
              "steps %llu..%llu); floats outside N0: %u unsupported_number, %u only moved, %u unread and equal\n",
              k.c_str(), lst.size(), native ? "asm21k == lab-asm" : "lab-asm", ran, nvec, S, golden_out,
              static_cast<unsigned long long>(ran ? min_steps : 0), static_cast<unsigned long long>(max_steps), rejected, moved, agree);
  if (ran < nvec / 2) fail(k + ": too few emulator runs");
  if (native && golden_out) fail(k + ": in-domain vectors were rejected by the interpreter");
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v12.tsv");
    std::string line;
    std::getline(in, line);
    if (line != "kernel\tpm_addr\tword\ttext") { std::fprintf(stderr, "bad fixture header\n"); return 1; }
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::string k, pm, w, text;
      std::getline(ls, k, '\t'); std::getline(ls, pm, '\t'); std::getline(ls, w, '\t'); std::getline(ls, text);
      fixture[k].push_back({static_cast<std::uint32_t>(std::stoul(pm, nullptr, 16)), std::stoull(w, nullptr, 16), text});
    }
  }
  if (fixture.size() != std::size(kKernels)) fail("fixture kernel count " + std::to_string(fixture.size()));
  std::set<std::string> seen;
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const sharc::MachineKernel& mk = c.mk[0];
    const auto& rows = fixture[k];
    std::string src;
    if (!sharc::read_text_file(dir + "/expected/" + k + ".s", src)) { fail(k + ": no expected .s"); continue; }
    if (!sharc::golden_text_equal(src, sharc::emit_asm(*c.ck, mk))) fail(k + ": expected/" + k + ".s is stale");
    const lab::assembler::Program prog = lab::assembler::assemble(src);
    if (!prog.ok()) {
      fail(k + ": lab-asm rejects expected/" + k + ".s: " + (prog.errors.empty() ? std::string() : prog.errors[0].message));
      continue;
    }
    if (prog.items.size() != rows.size()) fail(k + ": lab-asm gives " + std::to_string(prog.items.size()) + " words");
    for (std::size_t i = 0; i < prog.items.size() && i < rows.size(); ++i)
      if (prog.items[i].word != rows[i].word || prog.items[i].addr != rows[i].pm) {
        char b[200];
        std::snprintf(b, sizeof b, "%s: `%s` asm21k %012llx lab-asm %012llx", k.c_str(), rows[i].text.c_str(),
                      static_cast<unsigned long long>(rows[i].word), static_cast<unsigned long long>(prog.items[i].word));
        fail(b);
      }
    machine_check(k, c, rows, seen, seed, nvec, true, [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_text(c, ic.abi, ic.ir, false)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]));
    if (!prog.ok()) { fail(std::string("IR case ") + ic.name + ": lab-asm rejects the output: " + prog.errors[0].message); continue; }
    std::vector<Row> rows;
    for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
    machine_check(std::string("IR ") + ic.name, c, rows, seen, seed, kEdges * kEdges + 128, false,
                  [&](Words& w, Rng& r, unsigned v, bool) { gen_case(ic, c.abi, w, r, v); });
  }
  for (const char* kn : kAccepted) {
    const std::string k = kn;
    Compiled c;
    if (!compile_accepted(c, k)) { fail("accepted/" + k + ": " + c.why); continue; }
    const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]));
    if (!prog.ok()) { fail("accepted/" + k + ": lab-asm rejects the output: " + prog.errors[0].message); continue; }
    std::vector<Row> rows;
    for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
    machine_check("accepted " + k, c, rows, seen, seed, nvec, false,
                  [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  // 48 mul constants (IR-SUBSET-V12.md §3) on the real machine.
  {
    Rng rng(seed * 1000003u + 48);
    std::vector<std::uint32_t> consts = {0u, 1u, 3u, 5u, 10u, 12u, 100u, 1000u, 1664525u, 1103515245u, 0x9E3779B9u, 0x55555555u,
                                         0xAAAAAAABu, 0x7FFFFFFFu, 0x80000000u, 0x80000001u, 0xFFFFFFFFu, 0xFFFFFFFDu,
                                         0xFFFFFFFBu, 0xFFFFFFF4u, 0x40000000u, 0x00010001u, 0x0000FFFFu, 0xFFFF0000u};
    while (consts.size() < 48) consts.push_back(rng.u32());
    for (std::uint32_t C : consts) {
      const std::string cs = std::to_string(static_cast<std::int32_t>(C));
      Compiled c;
      if (!compile_text(c, "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 o sync_out i32 0xC102\n",
                        "define void @t(ptr %px, ptr %po) {\n  %x = load i32, ptr %px, align 4\n  %m = mul i32 %x, " + cs +
                            "\n  store i32 %m, ptr %po, align 4\n  ret void\n}\n",
                        false)) {
        fail("mul by " + cs + ": " + c.why);
        continue;
      }
      const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]));
      if (!prog.ok()) { fail("mul by " + cs + ": lab-asm rejects the output"); continue; }
      std::vector<Row> rows;
      for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
      machine_check("mul " + cs, c, rows, seen, seed, 64, false, [&](Words& w, Rng& r, unsigned v, bool) {
        w[0] = v < kEdges ? edge_word(r, v) : r.u32();
        w[1] = 0;
      });
    }
  }
  for (const char* op : {"comp_i32", "comp_f32", "pass_i32", "pass_i32/if", "pass_f32/if", "lshift_i", "add_i32", "sub_i32",
                         "load_imm", "dm_store", "dm_store_abs", "dm_load_abs", "jump_pc/if"})
    if (!seen.count(op)) fail(std::string("no program exercises ") + op);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v12.emulator: OK");
  return 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: %s golden|mul|emulator <seed> <vectors>\n", argv[0]); return 1; }
  const std::string mode = argv[1];
  const std::uint64_t seed = std::strtoull(argv[2], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10));
  if (mode == "golden") return golden(seed, nvec);
  if (mode == "mul") return mul_mode(seed, nvec);
#ifdef LS_V12_EMULATOR
  if (mode == "emulator") return emulator(seed, nvec);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
