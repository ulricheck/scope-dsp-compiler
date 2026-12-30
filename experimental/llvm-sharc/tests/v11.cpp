// IR-SUBSET-V11.md tests of sharc-kc (compares as values, i1 logic, i32/i1
// phis, nsw/nuw, unsigned compares, umin/umax). One program, two modes:
//
//   llvm_sharc_v11_test golden <seed> <vectors>
//     llvm_sharc.v11.golden: for the V11 kernels, the LLVM IR interpreter, the
//     native C build (GCC 13, tests/host_kernels11.cpp) and the lane-local
//     executor (I7 = 0/1 and the three option variants) agree bit for bit on
//     seeded vectors (edge words and random 32-bit words at every i32 input,
//     states carried over 16 samples); plus hand-written IR cases, among them
//     every pair of 18 edge words through all ten icmp predicates as values
//     and through umin/umax/smin/smax. The i32 kernels must accept every
//     vector (no input-domain restriction). Float inputs outside N0 (NaN,
//     +-Inf, -0, subnormals) are out of the interpreter's domain exactly when
//     the executor stops; nsw/nuw overflow is out of the interpreter's domain.
//
//   llvm_sharc_v11_test bias 0 0
//     llvm_sharc.v11.bias: an exhaustive check over all 2^32 words of the two
//     facts the unsigned lowering rests on (IR-SUBSET-V11.md §2).
//
//   llvm_sharc_v11_test emulator <seed> <vectors>
//     llvm_sharc.v11.emulator: the asm21k words of every V11 kernel
//     (self-generated fixture expected/asm21k_words_v11.tsv) must equal the
//     lab assembler's words for expected/<k>.s, must decode with the real
//     lab::v10::decode to sharc-kc's listing field by field, and must run on
//     the real lab::v10::run (I7 = 0/1, junk in every register and flag)
//     bit-exactly against the IR interpreter and native C, with empty stacks,
//     unchanged unnamed registers and no DM change outside the output slots.
//     Every conditional instruction must directly follow its flag setter
//     (IR-SUBSET-V10.md §5; across the exit JUMP (DB) only). Float inputs
//     outside N0 give unsupported_number on the machine exactly when the
//     interpreter marks them out of domain.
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
#include "v11_inputs.hpp"
#include "v8_inputs.hpp"
#ifdef LS_V11_EMULATOR
#include "lab/contract_v10.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk11 {
bool native_v11(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk11

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 30) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"gate_hyst", "gate_hyst_f", "gate_edge", "clock_div"};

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
using v11in::gen;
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
    // All ten icmp predicates of two values, each as a 0/1 value (zext).
    {"icmp_all",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\n" LOADAB
     "  %c0 = icmp eq i32 %a, %b\n  %z0 = zext i1 %c0 to i32\n  store i32 %z0, ptr %o0, align 4\n"
     "  %c1 = icmp ne i32 %a, %b\n  %z1 = zext i1 %c1 to i32\n  store i32 %z1, ptr %o1, align 4\n"
     "  %c2 = icmp slt i32 %a, %b\n  %z2 = zext i1 %c2 to i32\n  store i32 %z2, ptr %o2, align 4\n"
     "  %c3 = icmp sle i32 %a, %b\n  %z3 = zext i1 %c3 to i32\n  store i32 %z3, ptr %o3, align 4\n"
     "  %c4 = icmp sgt i32 %a, %b\n  %z4 = zext i1 %c4 to i32\n  store i32 %z4, ptr %o4, align 4\n"
     "  %c5 = icmp sge i32 %a, %b\n  %z5 = zext i1 %c5 to i32\n  store i32 %z5, ptr %o5, align 4\n"
     "  %c6 = icmp ult i32 %a, %b\n  %z6 = zext i1 %c6 to i32\n  store i32 %z6, ptr %o6, align 4\n"
     "  %c7 = icmp ule i32 %a, %b\n  %z7 = zext i1 %c7 to i32\n  store i32 %z7, ptr %o7, align 4\n"
     "  %c8 = icmp ugt i32 %a, %b\n  %z8 = zext i1 %c8 to i32\n  store i32 %z8, ptr %o8, align 4\n"
     "  %c9 = icmp uge i32 %a, %b\n  %z9 = sext i1 %c9 to i32\n  store i32 %z9, ptr %o9, align 4\n  ret void\n}\n",
     true},
    // umin/umax/smin/smax of two values and with constants; unsigned selects
    // and an unsigned branch of two values (the former negative cases umin,
    // icmp_ult and icmp_ult_br).
    {"minmax",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\nentry:\n" LOADAB
     "  %m0 = call i32 @llvm.umin.i32(i32 %a, i32 %b)\n  store i32 %m0, ptr %o0, align 4\n"
     "  %m1 = call i32 @llvm.umax.i32(i32 %a, i32 %b)\n  store i32 %m1, ptr %o1, align 4\n"
     "  %m2 = call i32 @llvm.smin.i32(i32 %a, i32 %b)\n  store i32 %m2, ptr %o2, align 4\n"
     "  %m3 = call i32 @llvm.smax.i32(i32 %a, i32 %b)\n  store i32 %m3, ptr %o3, align 4\n"
     "  %m4 = call i32 @llvm.umin.i32(i32 %a, i32 -2147483647)\n  store i32 %m4, ptr %o4, align 4\n"
     "  %m5 = call i32 @llvm.umax.i32(i32 2147483647, i32 %b)\n  store i32 %m5, ptr %o5, align 4\n"
     "  %c6 = icmp ult i32 %a, %b\n  %s6 = select i1 %c6, i32 %a, i32 %b\n  store i32 %s6, ptr %o6, align 4\n"
     "  %c7 = icmp uge i32 %b, %a\n  %s7 = select i1 %c7, i32 %b, i32 7\n  store i32 %s7, ptr %o7, align 4\n"
     "  %c8 = icmp ugt i32 %a, %b\n  br i1 %c8, label %t, label %e\n"
     "t:\n  %x = add i32 %a, 1\n  store i32 %x, ptr %o8, align 4\n  br label %j\n"
     "e:\n  store i32 %b, ptr %o8, align 4\n  br label %j\n"
     "j:\n  %c9 = icmp ule i32 %a, %b\n  %z9 = zext i1 %c9 to i32\n  store i32 %z9, ptr %o9, align 4\n  ret void\n}\n"
     "declare i32 @llvm.umin.i32(i32, i32)\ndeclare i32 @llvm.umax.i32(i32, i32)\n"
     "declare i32 @llvm.smin.i32(i32, i32)\ndeclare i32 @llvm.smax.i32(i32, i32)\n",
     true},
    // Unsigned compares with constants at every edge (the bias folds into the
    // constant), the canonical range test `x > 0 && x <= 8` with its add
    // folded into the bias, and the same add with a second use (not folded).
    {"ucmp_const",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\n" LOADAB
     "  %c0 = icmp ult i32 %a, 1\n  %z0 = zext i1 %c0 to i32\n  store i32 %z0, ptr %o0, align 4\n"
     "  %c1 = icmp ugt i32 %a, 2147483647\n  %z1 = zext i1 %c1 to i32\n  store i32 %z1, ptr %o1, align 4\n"
     "  %c2 = icmp ult i32 %a, -2147483648\n  %z2 = zext i1 %c2 to i32\n  store i32 %z2, ptr %o2, align 4\n"
     "  %c3 = icmp ugt i32 %a, -2\n  %z3 = zext i1 %c3 to i32\n  store i32 %z3, ptr %o3, align 4\n"
     "  %c4 = icmp ult i32 1000, %b\n  %z4 = zext i1 %c4 to i32\n  store i32 %z4, ptr %o4, align 4\n"
     "  %d5 = add i32 %a, -1\n  %c5 = icmp ult i32 %d5, 8\n  %s5 = select i1 %c5, i32 %a, i32 1\n  store i32 %s5, ptr %o5, align 4\n"
     "  %d6 = add nsw i32 %b, -1\n  %c6 = icmp ult i32 %d6, 8\n  %z6 = zext i1 %c6 to i32\n  store i32 %z6, ptr %o6, align 4\n"
     "  store i32 %d6, ptr %o7, align 4\n"
     "  %c8 = icmp ule i32 %a, 2147483648\n  %s8 = select i1 %c8, i32 %b, i32 %a\n  store i32 %s8, ptr %o8, align 4\n"
     "  %c9 = icmp uge i32 %b, 4294967295\n  %z9 = zext i1 %c9 to i32\n  store i32 %z9, ptr %o9, align 4\n  ret void\n}\n",
     true},
    // A compare with several uses (the former negative case icmp_two_uses),
    // and/or/xor of compares as values and as select and branch conditions, a
    // generic i1 select, an i1 phi and a branch on it.
    {"logic",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\nentry:\n" LOADAB
     "  %c = icmp slt i32 %a, %b\n  %s = select i1 %c, i32 %a, i32 %b\n  %u = select i1 %c, i32 %b, i32 %a\n"
     "  %r = xor i32 %s, %u\n  store i32 %r, ptr %o0, align 4\n"
     "  %d = icmp sgt i32 %b, 100\n  %e = icmp eq i32 %a, 0\n  %and = and i1 %c, %d\n  %or = or i1 %d, %e\n"
     "  %x = xor i1 %and, %or\n  %s1 = select i1 %and, i32 %a, i32 %b\n  store i32 %s1, ptr %o1, align 4\n"
     "  %z2 = zext i1 %or to i32\n  store i32 %z2, ptr %o2, align 4\n  %z3 = sext i1 %x to i32\n  store i32 %z3, ptr %o3, align 4\n"
     "  %g = select i1 %e, i1 %c, i1 %d\n  %z4 = zext i1 %g to i32\n  store i32 %z4, ptr %o4, align 4\n"
     "  %n = xor i1 %c, true\n  %z5 = zext i1 %n to i32\n  store i32 %z5, ptr %o5, align 4\n"
     "  br i1 %x, label %l, label %r2\n"
     "l:\n  %lc = icmp ult i32 %a, 16\n  br label %j\n"
     "r2:\n  %rc = icmp sge i32 %b, -5\n  br label %j\n"
     "j:\n  %p = phi i1 [ %lc, %l ], [ %rc, %r2 ]\n  %q = phi i32 [ %a, %l ], [ %b, %r2 ]\n"
     "  %zp = zext i1 %p to i32\n  store i32 %zp, ptr %o6, align 4\n  store i32 %q, ptr %o7, align 4\n"
     "  br i1 %p, label %y, label %w\n"
     "y:\n  %ya = add i32 %q, 3\n  br label %k\n"
     "w:\n  %wa = sub i32 %q, %a\n  br label %k\n"
     "k:\n  %v = phi i32 [ %ya, %y ], [ %wa, %w ]\n  store i32 %v, ptr %o8, align 4\n"
     "  %sel = select i1 %p, i32 %v, i32 %a\n  store i32 %sel, ptr %o9, align 4\n  ret void\n}\n",
     true},
    // nsw/nuw adds and subs (the former negative cases nsw and sub_nsw): the
    // emitted code wraps; overflow is outside the interpreter's domain.
    {"nsw",
     "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\n" OUTS10,
     "define void @t(" ARGS10 ") {\n" LOADAB
     "  %s0 = add nsw i32 %a, %b\n  store i32 %s0, ptr %o0, align 4\n  %s1 = sub nsw i32 %a, %b\n  store i32 %s1, ptr %o1, align 4\n"
     "  %s2 = add nuw i32 %a, %b\n  store i32 %s2, ptr %o2, align 4\n  %s3 = sub nuw i32 %a, %b\n  store i32 %s3, ptr %o3, align 4\n"
     "  %s4 = add nuw nsw i32 %a, 1\n  store i32 %s4, ptr %o4, align 4\n  %s5 = sub nsw i32 0, %b\n  store i32 %s5, ptr %o5, align 4\n"
     "  store i32 %a, ptr %o6, align 4\n  store i32 %b, ptr %o7, align 4\n  store i32 %s0, ptr %o8, align 4\n"
     "  store i32 %s1, ptr %o9, align 4\n  ret void\n}\n",
     true},
    // fcmp as a value with several uses: zext, sext, select, i1 logic with an
    // icmp, and an i32 phi after an fcmp branch (the former negative case
    // int_phi). Float inputs must be in N0.
    {"fcmp_val",
     "kernel t\nslot 0 x sync_in f32 0xC100\nslot 1 y sync_in f32 0xC102\nslot 2 k param i32 0xC300\n"
     "slot 3 o0 sync_out i32 0xC104\nslot 4 o1 sync_out i32 0xC106\nslot 5 o2 sync_out f32 0xC108\n"
     "slot 6 o3 sync_out i32 0xC10A\nslot 7 o4 sync_out i32 0xC10C\n",
     "define void @t(ptr %px, ptr %py, ptr %pk, ptr %o0, ptr %o1, ptr %o2, ptr %o3, ptr %o4) {\nentry:\n"
     "  %x = load float, ptr %px, align 4\n  %y = load float, ptr %py, align 4\n  %k = load i32, ptr %pk, align 4\n"
     "  %c = fcmp oge float %x, %y\n  %z = zext i1 %c to i32\n  store i32 %z, ptr %o0, align 4\n"
     "  %s = sext i1 %c to i32\n  store i32 %s, ptr %o1, align 4\n  %f = select i1 %c, float %x, float %y\n"
     "  store float %f, ptr %o2, align 4\n  %d = icmp ne i32 %k, 0\n  %a = and i1 %c, %d\n  %za = zext i1 %a to i32\n"
     "  store i32 %za, ptr %o3, align 4\n  %g = fcmp ogt float %x, %y\n  br i1 %g, label %t, label %j\n"
     "t:\n  %k7 = add i32 %k, 7\n  br label %j\n"
     "j:\n  %p = phi i32 [ %k7, %t ], [ %k, %entry ]\n  store i32 %p, ptr %o4, align 4\n  ret void\n}\n",
     false},
};
// The former negative cases accepted by IR-SUBSET-V11.md (accepted/<k>.ll, .abi).
const char* const kAccepted[] = {"nsw", "sub_nsw", "icmp_two_uses", "icmp_ult", "icmp_ult_br", "umin", "int_phi"};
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
  if (!ic.pairs && v % 5 == 0) w[1] = w[0];  // fcmp_val: equal floats
  if (std::string(ic.name) == "nsw" && v >= kEdges * kEdges) {  // no overflow: 0 <= b < a < 2^30
    w[0] = r.u32() >> 2;
    w[1] = w[0] ? r.u32() % w[0] : 0u;
  }
}

unsigned samples_of(const std::string& k, const sharc::Abi& abi) {
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::state) return k == "clock_div" ? 24 : 16;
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

// nsw/nuw poison vectors of IR case `nsw` (a, b): each must be outside the interpreter's domain.
const std::uint32_t kPoison[][2] = {{0x7FFFFFFFu, 1u}, {0x80000000u, 0xFFFFFFFFu}, {0xFFFFFFFFu, 1u},
                                    {0u, 1u},          {0x80000000u, 0x80000000u}, {1u, 0x80000000u}};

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
        hostk11::native_v11(k, b);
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
  unsigned agree = 0, stopped = 0;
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
        if (r.in_domain != in || (in && e != a)) {
          fail(k + ": " + bc.what + ": interpreter in domain " + std::to_string(in) + ", executor " + r.why);
        } else {
          ++agree;
          if (!in) ++stopped;
        }
      }
    }
  }
  if (agree) std::printf("               floats outside N0: %u runs agree, %u stop the executor\n", agree, stopped);
}

// IR-SUBSET-V11.md §2, checked over all 2^32 words x with B = 0x80000000:
//   (1) x xor B = x + B (mod 2^32), so (x + k) xor B = x + (k xor B);
//   (2) s(x) = int32(x xor B) is strictly increasing in x: s(0) = INT32_MIN
//       and s(x + 1) = s(x) + 1, so s is the order isomorphism of the
//       unsigned words onto the signed ones, and u < v (unsigned) iff
//       s(u) < s(v) (signed); umin(u, v) = s^-1(min(s(u), s(v))).
//   Both are checked without branches: any difference ORs into `bad`.
int exhaustive_bias() {
  constexpr std::uint32_t B = 0x80000000u;
  std::uint32_t bad1 = 0, bad2 = static_cast<std::uint32_t>(static_cast<std::int32_t>(0u ^ B) != INT32_MIN);
  std::uint32_t x = 0;
  do {
    const std::uint32_t s = x ^ B, t = (x + 1u) ^ B;
    bad1 |= s ^ (x + B);
    // s(x + 1) = s(x) + 1 as int32 values, except at x = 2^32 - 1 (the end)
    bad2 |= (x != 0xFFFFFFFFu) & (static_cast<std::int64_t>(static_cast<std::int32_t>(t)) !=
                                  static_cast<std::int64_t>(static_cast<std::int32_t>(s)) + 1);
  } while (++x != 0);
  std::printf("exhaustive over 2^32 words: x xor B = x + B %s; s(x + 1) = s(x) + 1 and s(0) = INT32_MIN %s\n",
              bad1 ? "FAILS" : "holds", bad2 ? "FAILS" : "holds");
  if (bad1 || bad2) { std::fprintf(stderr, "FAIL sign-bias identities\n"); return 1; }
  std::puts("llvm_sharc.v11.bias: OK");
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
    if (std::string(ic.name) == "nsw") {
      unsigned n = 0;
      for (const auto& p : kPoison) {
        Words w(c.abi.flat_size(), 0);
        w[0] = p[0];
        w[1] = p[1];
        if (sharc::interpret(*c.ck, w).in_domain) fail("IR nsw: a poison vector is inside the interpreter's domain");
        else ++n;
      }
      std::printf("               nsw/nuw poison vectors outside the domain: %u\n", n);
    }
  }
  for (const char* kn : kAccepted) {
    const std::string k = kn;
    Compiled c;
    if (!compile_accepted(c, k)) { fail("accepted/" + k + ": " + c.why); continue; }
    golden_one("accepted " + k, c, seed, nvec, false, [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v11.golden: OK");
  return 0;
}

#ifdef LS_V11_EMULATOR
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
  }
  return out;
}

void read_back(const v10::Machine& m, const sharc::Abi& abi, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(s.addr);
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
      if (native) hostk11::native_v11(k, nat);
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
        for (unsigned r = 0; r < 8; ++r)
          if (m.i[r] != before.i[r] || m.m[r] != before.m[r] || m.b[r] != before.b[r] || m.l[r] != before.l[r])
            fail(k + ": a DAG register changed");
        if (m.pm != before.pm) fail(k + ": PM changed");
      }
      w = gold;
      if (st0 != gold || st1 != gold) break;
    }
  }
  // Floats outside N0: unsupported_number exactly when the interpreter marks
  // the input out of domain; otherwise the outputs agree.
  unsigned rejected = 0, agree = 0;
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
        if (!in) {
          if (rr.error != v10::Error::unsupported_number)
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
              "steps %llu..%llu); floats outside N0: %u unsupported_number, %u unread and equal\n",
              k.c_str(), lst.size(), native ? "asm21k == lab-asm" : "lab-asm", ran, nvec, S, golden_out,
              static_cast<unsigned long long>(ran ? min_steps : 0), static_cast<unsigned long long>(max_steps), rejected, agree);
  if (ran < nvec / 2) fail(k + ": too few emulator runs");
  if (native && golden_out) fail(k + ": in-domain vectors were rejected by the interpreter");
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v11.tsv");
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
  for (const char* op : {"comp_i32", "comp_f32", "pass_i32", "pass_i32/if", "xor_i32", "and_i32", "or_i32", "min_i32",
                         "max_i32", "sub_i32", "jump_pc/if"})
    if (!seen.count(op)) fail(std::string("no program exercises ") + op);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v11.emulator: OK");
  return 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: %s golden|bias|emulator <seed> <vectors>\n", argv[0]); return 1; }
  const std::string mode = argv[1];
  const std::uint64_t seed = std::strtoull(argv[2], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10));
  if (mode == "golden") return golden(seed, nvec);
  if (mode == "bias") return exhaustive_bias();
#ifdef LS_V11_EMULATOR
  if (mode == "emulator") return emulator(seed, nvec);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
