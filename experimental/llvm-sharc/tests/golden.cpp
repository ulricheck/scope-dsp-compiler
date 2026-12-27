// llvm_sharc.golden: for every kernel and deterministic seeded vectors,
//   native C (GCC 13, strict FP)  ==  LLVM IR interpreter  ==  lane-local
//   executor of the scheduled SHARC code (I7 = 0 and I7 = 1),
// bit for bit, over S samples with persistent state. Vectors that leave the
// numeric domain (IR-SUBSET.md section 5) are counted and skipped. Fails in
// Release (no assert). Usage: llvm_sharc_golden_test <seed> <vectors>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <map>
#include <string>

#include <llvm/AsmParser/Parser.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/Support/SourceMgr.h>
#include <llvm/IR/Module.h>

#include "sharc_kc.hpp"
#include "v8_inputs.hpp"

namespace hostk {
extern bool ssfr_excluded;
void gain_f32(const float*, const float*, float*);
void attenuverter(const float*, const float*, float*);
void mixer2(const float*, const float*, const float*, float*);
void muladd(const float*, const float*, const float*, float*);
void onepole(const float*, const float*, float*, float*);
void phase_acc(const float*, float*, float*);
void phase_u32(const std::uint32_t*, std::uint32_t*, std::uint32_t*);
void gain_q31(const std::int32_t*, const std::int32_t*, std::int32_t*);
bool native_v7(const std::string&, std::vector<std::uint32_t>&);
bool native_v8(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk

namespace {

struct Rng {  // xorshift64*, deterministic
  std::uint64_t s;
  explicit Rng(std::uint64_t seed) : s(seed ? seed : 1) {}
  std::uint64_t next() { s ^= s >> 12; s ^= s << 25; s ^= s >> 27; return s * 2685821657736338717ull; }
  std::uint32_t u32() { return static_cast<std::uint32_t>(next() >> 32); }
  float unit() { return static_cast<float>(u32() >> 8) * (1.0f / 16777216.0f); }  // [0,1), exact
  float normal_f32() {  // random sign, exponent in [-6, 6], random mantissa
    const std::uint32_t sign = u32() & 1u;
    const std::uint32_t exp = 127u - 6u + (u32() % 13u);
    return std::bit_cast<float>((sign << 31) | (exp << 23) | (u32() & 0x7fffffu));
  }
};

using Words = std::vector<std::uint32_t>;
float F(std::uint32_t w) { return std::bit_cast<float>(w); }
std::uint32_t W(float f) { return std::bit_cast<std::uint32_t>(f); }

// Native call through the slot word vector (argument order = slot order).
void native(const std::string& k, Words& w) {
  float f[4];
  for (std::size_t i = 0; i < w.size() && i < 4; ++i) f[i] = F(w[i]);
  if (k == "gain_f32") hostk::gain_f32(&f[0], &f[1], &f[2]);
  else if (k == "attenuverter") hostk::attenuverter(&f[0], &f[1], &f[2]);
  else if (k == "mixer2") hostk::mixer2(&f[0], &f[1], &f[2], &f[3]);
  else if (k == "muladd") hostk::muladd(&f[0], &f[1], &f[2], &f[3]);
  else if (k == "onepole") hostk::onepole(&f[0], &f[1], &f[2], &f[3]);
  else if (k == "phase_acc") hostk::phase_acc(&f[0], &f[1], &f[2]);
  else if (k == "phase_u32") { hostk::phase_u32(&w[0], &w[1], &w[2]); return; }
  else if (k == "gain_q31") {
    std::int32_t a = static_cast<std::int32_t>(w[0]), b = static_cast<std::int32_t>(w[1]), o = 0;
    hostk::gain_q31(&a, &b, &o);
    w[2] = static_cast<std::uint32_t>(o);
    return;
  } else if (hostk::native_v7(k, w)) {
    return;
  } else { std::fprintf(stderr, "no native kernel %s\n", k.c_str()); std::exit(1); }
  for (std::size_t i = 0; i < w.size() && i < 4; ++i) w[i] = W(f[i]);
}

// Input generator per kernel and slot (documents the tested ranges).
std::uint32_t gen(const std::string& k, const sharc::Slot& s, Rng& r) {
  if (k == "pow_n" && s.name == "n") {  // guard edges, small counts, any 32-bit word
    static const std::uint32_t edge[] = {0u, 1u, 2u, 65535u, 65536u, 0xffffffffu, 0x80000000u, 0x7fffffffu, 0xffff0001u};
    const std::uint32_t c = r.u32() % 32u;
    return c == 0 ? edge[r.u32() % 9u] : c < 24 ? 1u + r.u32() % 40u : r.u32();
  }
  if (s.type == sharc::Scalar::i32) return r.u32();
  if (k == "pow_n" && s.name == "g") return W(1.0f + (r.unit() - 0.5f) * (1.0f / 4096.0f));
  if ((k == "smooth8" && s.name == "k") || (k == "decay_nest" && s.name == "a")) return W(r.unit() * 2.0f - 1.0f);
  if (k == "biquad" && s.name.size() == 2 && (s.name[0] == 'a' || s.name[0] == 'b')) return W(r.unit() - 0.5f);
  if (k == "phase_acc") return W(s.name == "dp" ? r.unit() * 0.5f : r.unit());
  if (k == "onepole" && s.name == "k") return W(r.unit());
  if (k == "attenuverter" && s.name == "att") return W(r.unit() * 2.0f - 1.0f);
  return W(r.normal_f32());
}

int failures = 0;
void fail(const std::string& k, unsigned v, unsigned n, const std::string& what) {
  if (failures < 20) std::fprintf(stderr, "FAIL %s vector %u sample %u: %s\n", k.c_str(), v, n, what.c_str());
  ++failures;
}


// Every fcmp predicate of IR-SUBSET.md section 6 in a select whose false
// operand stays live after the select (exercises the COMP/IF-cond mapping,
// UM Table 3-4, and the tied-register liveness rule). IR interpreter vs
// lane-local executor, with equal, ordered and sign-mixed operand pairs.
int predicate_tests(Rng& rng) {
  const char* preds[] = {"oeq", "ueq", "one", "une", "olt", "ult", "ole", "ule", "ogt", "ugt", "oge", "uge"};
  const char* abi_text =
      "kernel sel\nslot 0 a sync_in f32 0xC100\nslot 1 b sync_in f32 0xC102\n"
      "slot 2 out sync_out f32 0xC104\nslot 3 out2 sync_out f32 0xC106\n";
  sharc::Abi abi;
  std::string err;
  if (!sharc::parse_abi(abi_text, abi, err)) return 1;
  int bad = 0;
  for (const char* p : preds) {
    for (int swap = 0; swap < 2; ++swap) {
      std::string ir = std::string("define void @sel(ptr %a, ptr %b, ptr %out, ptr %out2) {\n"
                       "  %x = load float, ptr %a, align 4\n  %y = load float, ptr %b, align 4\n"
                       "  %k = fmul float %x, %x\n  %c = fcmp ") + p + " float %x, %y\n" +
                       (swap ? "  %s = select i1 %c, float %y, float %k\n" : "  %s = select i1 %c, float %k, float %y\n") +
                       "  store float %s, ptr %out, align 4\n  %t = fmul float %y, %x\n"
                       "  store float %t, ptr %out2, align 4\n  ret void\n}\n";
      llvm::LLVMContext ctx;
      llvm::SMDiagnostic d;
      auto mod = llvm::parseAssemblyString(ir, d, ctx);
      std::vector<sharc::Diagnostic> diags;
      auto ck = mod ? sharc::check_kernel(*mod, abi, diags) : std::nullopt;
      auto mk = ck ? sharc::compile(*ck, diags) : std::nullopt;
      if (!mk) { std::fprintf(stderr, "FAIL predicate %s does not compile\n", p); ++bad; continue; }
      for (int v = 0; v < 400; ++v) {
        Words w(4, 0);
        w[0] = W(rng.normal_f32());
        w[1] = (v % 4 == 0) ? w[0] : (v % 4 == 1) ? (w[0] ^ 0x80000000u) : W(rng.normal_f32());
        Words a = w, b = w;
        if (!sharc::interpret(*ck, a).in_domain) continue;
        if (!sharc::machine_execute(*ck, *mk, b, v & 1).in_domain || a != b) {
          std::fprintf(stderr, "FAIL predicate %s swap %d: a=%08x b=%08x interp %08x/%08x exec %08x/%08x\n", p, swap, w[0], w[1],
                       a[2], a[3], b[2], b[3]);
          ++bad;
          break;
        }
      }
    }
  }
  std::printf("predicates    12 x 2 select forms checked%s\n", bad ? " (FAILURES)" : "");
  return bad;
}

// Every fcmp predicate as a conditional branch, in a diamond (jump on the
// condition) and in a triangle (jump over the then-block on the negated
// condition), with both operand orders. IR interpreter vs lane-local
// executor, for all three option variants as well.
int branch_predicate_tests(Rng& rng) {
  const char* preds[] = {"oeq", "ueq", "one", "une", "olt", "ult", "ole", "ule", "ogt", "ugt", "oge", "uge"};
  const char* abi_text =
      "kernel br\nslot 0 a sync_in f32 0xC100\nslot 1 b sync_in f32 0xC102\nslot 2 out sync_out f32 0xC104\n";
  sharc::Abi abi;
  std::string err;
  if (!sharc::parse_abi(abi_text, abi, err)) return 1;
  int bad = 0;
  for (const char* p : preds) {
    for (int form = 0; form < 4; ++form) {
      const bool tri = form & 1, swap = form & 2;
      const std::string cmp = std::string("  %c = fcmp ") + p + (swap ? " float %y, %x\n" : " float %x, %y\n");
      std::string ir = "define void @br(ptr %a, ptr %b, ptr %out) {\nentry:\n"
                       "  %x = load float, ptr %a, align 4\n  %y = load float, ptr %b, align 4\n" + cmp;
      if (tri)
        ir += "  br i1 %c, label %then, label %join\nthen:\n  %t = fmul float %x, %y\n  %u = fadd float %t, %x\n"
              "  br label %join\njoin:\n  %r = phi float [ %u, %then ], [ %y, %entry ]\n";
      else
        ir += "  br i1 %c, label %then, label %else\nthen:\n  %t = fmul float %x, %y\n  br label %join\n"
              "else:\n  %e = fadd float %x, %y\n  %e2 = fmul float %e, %y\n  br label %join\n"
              "join:\n  %r = phi float [ %t, %then ], [ %e2, %else ]\n";
      ir += "  store float %r, ptr %out, align 4\n  ret void\n}\n";
      llvm::LLVMContext ctx;
      llvm::SMDiagnostic d;
      auto mod = llvm::parseAssemblyString(ir, d, ctx);
      std::vector<sharc::Diagnostic> diags;
      auto ck = mod ? sharc::check_kernel(*mod, abi, diags) : std::nullopt;
      std::vector<sharc::MachineKernel> mks;
      for (int o = 0; o < 4 && ck; ++o) {
        sharc::CompileOptions opt;
        if (o == 1) opt.pcrel = false;
        if (o == 2) opt.multifunction = false;
        if (o == 3) opt.short_branches = false;
        if (auto mk = sharc::compile(*ck, diags, opt)) mks.push_back(*mk);
      }
      if (mks.size() != 4) { std::fprintf(stderr, "FAIL branch predicate %s form %d does not compile\n", p, form); ++bad; continue; }
      for (int v = 0; v < 400; ++v) {
        Words w(3, 0);
        w[0] = W(rng.normal_f32());
        w[1] = (v % 4 == 0) ? w[0] : (v % 4 == 1) ? (w[0] ^ 0x80000000u) : W(rng.normal_f32());
        Words a = w;
        if (!sharc::interpret(*ck, a).in_domain) continue;
        for (std::size_t o = 0; o < mks.size(); ++o) {
          Words b = w;
          if (!sharc::machine_execute(*ck, mks[o], b, static_cast<unsigned>(v & 1)).in_domain || a != b) {
            std::fprintf(stderr, "FAIL branch predicate %s form %d option %zu: a=%08x b=%08x interp %08x exec %08x\n", p, form,
                         o, w[0], w[1], a[2], b[2]);
            ++bad;
            v = 400;
            break;
          }
        }
      }
    }
  }
  std::printf("branches      12 x 4 branch forms x 4 option sets checked%s\n", bad ? " (FAILURES)" : "");
  return bad;
}

// An internal helper with a branch (Type 9 ELSE fold) and a counted loop
// ending just before its RTS, called twice (IR-SUBSET-V7.md §4). IR
// interpreter vs lane-local executor for all option sets. Not in the asm21k
// fixture, so not run on the lab emulator.
int helper_cfg_test(Rng& rng) {
  const char* ir =
      "define internal fastcc float @h(float %x, float %k) {\n"
      "entry:\n"
      "  %c = fcmp ogt float %x, %k\n"
      "  br i1 %c, label %big, label %pre\n"
      "big:\n"
      "  %d = fsub float %x, %k\n"
      "  %e = fmul float %d, %k\n"
      "  br label %pre\n"
      "pre:\n"
      "  %s = phi float [ %e, %big ], [ %x, %entry ]\n"
      "  br label %loop\n"
      "loop:\n"
      "  %i = phi i32 [ 0, %pre ], [ %in, %loop ]\n"
      "  %v = phi float [ %s, %pre ], [ %w, %loop ]\n"
      "  %w = fmul float %v, %k\n"
      "  %in = add i32 %i, 1\n"
      "  %t = icmp eq i32 %in, 3\n"
      "  br i1 %t, label %exit, label %loop\n"
      "exit:\n"
      "  ret float %w\n"
      "}\n"
      "define void @hk(ptr %a, ptr %b, ptr %k, ptr %oa, ptr %ob) {\n"
      "  %x = load float, ptr %a, align 4\n"
      "  %y = load float, ptr %b, align 4\n"
      "  %kk = load float, ptr %k, align 4\n"
      "  %r1 = call fastcc float @h(float %x, float %kk)\n"
      "  store float %r1, ptr %oa, align 4\n"
      "  %r2 = call fastcc float @h(float %y, float %kk)\n"
      "  store float %r2, ptr %ob, align 4\n"
      "  ret void\n"
      "}\n"
      ;
  const char* abi_text =
      "kernel hk\ncode_base 0x9000\nret_sync 0x8192\nslot 0 a sync_in f32 0xC100\nslot 1 b sync_in f32 0xC102\n"
      "slot 2 k param f32 0xC300\nslot 3 oa sync_out f32 0xC104\nslot 4 ob sync_out f32 0xC106\n";
  sharc::Abi abi;
  std::string err;
  if (!sharc::parse_abi(abi_text, abi, err)) return 1;
  llvm::LLVMContext ctx;
  llvm::SMDiagnostic d;
  auto mod = llvm::parseAssemblyString(ir, d, ctx);
  std::vector<sharc::Diagnostic> diags;
  auto ck = mod ? sharc::check_kernel(*mod, abi, diags) : std::nullopt;
  std::vector<sharc::MachineKernel> mks;
  for (int o = 0; o < 4 && ck; ++o) {
    sharc::CompileOptions opt;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto mk = sharc::compile(*ck, diags, opt)) mks.push_back(*mk);
  }
  if (mks.size() != 4) { std::fprintf(stderr, "FAIL helper_cfg does not compile\n"); return 1; }
  int bad = 0;
  unsigned ran = 0;
  for (int v = 0; v < 2000 && !bad; ++v) {
    Words w(5, 0);
    w[0] = W(rng.normal_f32());
    w[1] = W(rng.normal_f32());
    w[2] = W(rng.unit() * 2.0f - 1.0f);
    if (v % 8 == 0) w[2] = w[0] + 1u;  // threshold edge
    Words a = w;
    if (!sharc::interpret(*ck, a).in_domain) continue;
    ++ran;
    for (std::size_t o = 0; o < mks.size(); ++o) {
      Words b = w;
      if (!sharc::machine_execute(*ck, mks[o], b, static_cast<unsigned>(v & 1)).in_domain || a != b) {
        std::fprintf(stderr, "FAIL helper_cfg option %zu: a=%08x b=%08x k=%08x\n", o, w[0], w[1], w[2]);
        ++bad;
        break;
      }
    }
  }
  if (ran < 1000) { std::fprintf(stderr, "FAIL helper_cfg: too few in-domain vectors (%u)\n", ran); ++bad; }
  std::printf("helper_cfg    %u vectors x 4 option sets checked%s\n", ran, bad ? " (FAILURES)" : "");
  return bad;
}

}  // namespace

// Contract v0.8 lowering paths through hand-written IR (IR interpreter vs
// lane-local executor, 4 option sets, both I7 values): every icmp predicate
// that COMP(Rx, Ry) expresses in an i32 select, a float select and a branch
// (diamond and triangle, both operand orders); the MIN/MAX select patterns;
// IF-conditional v0.8 computes on the true and the false side; i64 logic and
// add/sub with constant halves; llvm.abs at INT_MIN; sitofp proven by a mask;
// and the two former negative cases fneg/clamp (now accepted).
int v8_ir_case(const std::string& name, const std::string& ir, const std::string& abi_text, Rng& rng,
               const std::function<void(Words&, Rng&, int)>& g, unsigned min_valid) {
  sharc::Abi abi;
  std::string err;
  if (!sharc::parse_abi(abi_text, abi, err)) { std::fprintf(stderr, "FAIL v8 %s abi: %s\n", name.c_str(), err.c_str()); return 1; }
  llvm::LLVMContext ctx;
  llvm::SMDiagnostic d;
  auto mod = llvm::parseAssemblyString(ir, d, ctx);
  std::vector<sharc::Diagnostic> diags;
  auto ck = mod ? sharc::check_kernel(*mod, abi, diags) : std::nullopt;
  std::vector<sharc::MachineKernel> mks;
  for (int o = 0; o < 4 && ck; ++o) {
    sharc::CompileOptions opt;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto mk = sharc::compile(*ck, diags, opt)) mks.push_back(*mk);
  }
  if (mks.size() != 4) {
    const std::string why = !mod ? d.getMessage().str() : diags.empty() ? std::string() : diags[0].message;
    std::fprintf(stderr, "FAIL v8 %s does not compile: %s\n", name.c_str(), why.c_str());
    return 1;
  }
  unsigned valid = 0;
  for (int v = 0; v < 600; ++v) {
    Words w(abi.slots.size(), 0);
    g(w, rng, v);
    Words a = w;
    if (!sharc::interpret(*ck, a).in_domain) continue;
    ++valid;
    for (std::size_t o = 0; o < mks.size(); ++o) {
      Words b = w;
      const sharc::ExecResult r = sharc::machine_execute(*ck, mks[o], b, static_cast<unsigned>(v & 1));
      if (!r.in_domain || a != b) {
        std::fprintf(stderr, "FAIL v8 %s option %zu vector %d: %s in %08x %08x out %08x vs %08x\n", name.c_str(), o, v,
                     r.why.c_str(), w[0], w[1], a.back(), b.back());
        return 1;
      }
    }
  }
  if (valid < min_valid) { std::fprintf(stderr, "FAIL v8 %s: only %u in-domain vectors\n", name.c_str(), valid); return 1; }
  return 0;
}

int v8_ir_tests(Rng& rng) {
  int bad = 0, n = 0;
  const std::string abi_ii = "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\nslot 2 out sync_out i32 0xC104\n";
  const std::string abi_ff = "kernel t\nslot 0 a sync_in f32 0xC100\nslot 1 b sync_in f32 0xC102\nslot 2 out sync_out f32 0xC104\n";
  const std::string abi_if = "kernel t\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\nslot 2 out sync_out f32 0xC104\n";
  auto ints = [](Words& w, Rng& r, int v) {
    static const std::uint32_t e[] = {0u, 1u, 0xffffffffu, 0x7fffffffu, 0x80000000u};
    w[0] = v % 7 < 5 ? e[v % 5] : r.u32();
    w[1] = v % 3 == 0 ? w[0] : v % 3 == 1 ? r.u32() : (v % 2 ? w[0] + 1u : w[0] - 1u);
  };
  auto floats = [](Words& w, Rng& r, int v) {
    w[0] = W(r.normal_f32());
    w[1] = v % 4 == 0 ? w[0] : v % 4 == 1 ? (w[0] ^ 0x80000000u) : W(r.normal_f32());
  };
  const char* preds[] = {"eq", "ne", "slt", "sle", "sgt", "sge"};
  const std::string hdr = "define void @t(ptr %pa, ptr %pb, ptr %po) {\nentry:\n";
  const std::string li = "  %a = load i32, ptr %pa, align 4\n  %b = load i32, ptr %pb, align 4\n";
  for (const char* p : preds) {
    for (int sw = 0; sw < 2; ++sw) {
      const std::string cmp = std::string("  %c = icmp ") + p + (sw ? " i32 %b, %a\n" : " i32 %a, %b\n");
      // i32 select whose false value stays live (copy with PASS Rx)
      bad += v8_ir_case(std::string("isel_") + p, hdr + li + "  %k = xor i32 %a, %b\n" + cmp +
                        "  %s = select i1 %c, i32 %a, i32 %k\n  %r = add i32 %s, %k\n  store i32 %r, ptr %po, align 4\n  ret void\n}\n",
                        abi_ii, rng, ints, 300);
      // float values selected by an integer compare
      bad += v8_ir_case(std::string("fsel_") + p, hdr + li + cmp +
                        "  %fa = call float @__sharc_float_q31(i32 %a)\n  %fb = call float @__sharc_float_q31(i32 %b)\n"
                        "  %s = select i1 %c, float %fa, float %fb\n  %r = call i32 @__sharc_fix_by(float %s, i32 30)\n"
                        "  store i32 %r, ptr %po, align 4\n  ret void\n}\n"
                        "declare float @__sharc_float_q31(i32)\ndeclare i32 @__sharc_fix_by(float, i32)\n",
                        abi_ii, rng, ints, 300);
      // branches: diamond and triangle
      for (int tri = 0; tri < 2; ++tri) {
        std::string ir = hdr + li + cmp + "  br i1 %c, label %then, label %" + (tri ? "join" : "else") + "\nthen:\n"
                         "  %t1 = sub i32 %a, %b\n  %t2 = and i32 %t1, 255\n  %t3 = sitofp i32 %t2 to float\n  br label %join\n";
        if (!tri) ir += "else:\n  %e1 = or i32 %a, 65535\n  %e2 = call float @__sharc_float(i32 %e1)\n  br label %join\n";
        ir += std::string("join:\n  %r = phi float [ %t3, %then ], [ ") + (tri ? "1.0, %entry" : "%e2, %else") +
              " ]\n  store float %r, ptr %po, align 4\n  ret void\n}\ndeclare float @__sharc_float(i32)\n";
        bad += v8_ir_case(std::string("ibr_") + p + (tri ? "_tri" : "_dia"), ir, abi_if, rng, ints, 200);
      }
      n += 4;
    }
  }
  // MIN/MAX select patterns (8 forms)
  for (const char* p : {"slt", "sle", "sgt", "sge"})
    for (int sw = 0; sw < 2; ++sw) {
      bad += v8_ir_case(std::string("minmax_") + p, hdr + li + "  %c = icmp " + p + " i32 %a, %b\n  %s = select i1 %c, i32 " +
                        (sw ? "%b, i32 %a" : "%a, i32 %b") + "\n  store i32 %s, ptr %po, align 4\n  ret void\n}\n",
                        abi_ii, rng, ints, 500);
      ++n;
    }
  // IF-conditional v0.8 computes, true and false side, int and float
  for (int side = 0; side < 2; ++side) {
    const std::string sel = side ? "  %s = select i1 %c, i32 %k, i32 %m\n" : "  %s = select i1 %c, i32 %m, i32 %k\n";
    bad += v8_ir_case(std::string("ifc_and_") + (side ? "f" : "t"), hdr + li + "  %k = add i32 %a, 3\n  %c = icmp slt i32 %a, %b\n"
                      "  %m = and i32 %k, %b\n" + sel + "  store i32 %s, ptr %po, align 4\n  ret void\n}\n", abi_ii, rng, ints, 500);
    const std::string fsel = side ? "  %s = select i1 %c, float %y, float %m\n" : "  %s = select i1 %c, float %m, float %y\n";
    bad += v8_ir_case(std::string("ifc_max_") + (side ? "f" : "t"), hdr + "  %x = load float, ptr %pa, align 4\n  %y = load float, ptr %pb, align 4\n"
                      "  %c = fcmp ogt float %x, %y\n  %m = call float @llvm.maxnum.f32(float %x, float 0.5)\n" + fsel +
                      "  store float %s, ptr %po, align 4\n  ret void\n}\ndeclare float @llvm.maxnum.f32(float, float)\n", abi_ff, rng, floats, 300);
    n += 2;
  }
  // i64 logic and add/sub with constants (zero halves folded)
  bad += v8_ir_case("i64_const", hdr + li + "  %x = zext i32 %a to i64\n  %h = zext i32 %b to i64\n  %hs = shl i64 %h, 32\n"
                    "  %p = or i64 %hs, %x\n  %q = add i64 %p, 4294967297\n  %u = xor i64 %q, -4294967296\n"
                    "  %v = and i64 %u, 1095216660735\n  %w = sub i64 %v, 8589934591\n  %z = lshr i64 %w, 32\n"
                    "  %t = trunc i64 %z to i32\n  %l = trunc i64 %w to i32\n  %r = xor i32 %t, %l\n  store i32 %r, ptr %po, align 4\n  ret void\n}\n",
                    abi_ii, rng, ints, 500);
  // llvm.abs without poison at INT_MIN (abs(INT_MIN) = INT_MIN)
  bad += v8_ir_case("abs_intmin", hdr + li + "  %m = call i32 @llvm.abs.i32(i32 %a, i1 false)\n  %r = sub i32 %m, %b\n"
                    "  store i32 %r, ptr %po, align 4\n  ret void\n}\ndeclare i32 @llvm.abs.i32(i32, i1)\n", abi_ii, rng, ints, 500);
  // former negative cases: maxnum/minnum with constants, fneg
  bad += v8_ir_case("clamp_const", hdr + "  %x = load float, ptr %pa, align 4\n  %y = load float, ptr %pb, align 4\n"
                    "  %m = call float @llvm.maxnum.f32(float %y, float -1.0)\n  %n = call float @llvm.minnum.f32(float %m, float 1.0)\n"
                    "  %r = fmul float %x, %n\n  store float %r, ptr %po, align 4\n  ret void\n}\n"
                    "declare float @llvm.maxnum.f32(float, float)\ndeclare float @llvm.minnum.f32(float, float)\n", abi_ff, rng, floats, 500);
  bad += v8_ir_case("fneg_mul", hdr + "  %x = load float, ptr %pa, align 4\n  %y = load float, ptr %pb, align 4\n"
                    "  %n = fneg float %x\n  %r = fmul float %y, %n\n  store float %r, ptr %po, align 4\n  ret void\n}\n", abi_ff, rng, floats, 500);
  n += 4;
  std::printf("v0.8 IR       %d hand-written cases x 4 option sets checked%s\n", n, bad ? " (FAILURES)" : "");
  return bad;
}

// Contract v0.8 kernels: whole input vectors from v8_inputs.hpp (domain
// edges first). The IR interpreter runs first; a vector it marks out of the
// domain is skipped (counted). For an in-domain vector the native C build
// must not hit an excluded builtin input, and native == interpreter ==
// lane-local executor (I7 = 0/1) == every option variant, bit for bit.
int run_v8(const std::string& k, const sharc::CheckedKernel& ck, const sharc::MachineKernel& mk,
           const std::vector<sharc::MachineKernel>& variants, const sharc::Abi& abi, std::uint64_t seed, unsigned nvec) {
  bool stateful = false;
  for (auto& s : abi.slots) stateful |= s.kind == sharc::SlotKind::state;
  const unsigned samples = stateful ? 16 : 1;
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  v8in::Rng rng(seed * 1000003u + h);
  unsigned valid = 0, skipped = 0;
  int bad = 0;
  std::map<std::string, unsigned> why;  // first out-of-domain reason per skipped vector
  for (unsigned v = 0; v < nvec; ++v) {
    Words cur(abi.slots.size(), 0);
    bool ok = true;
    for (unsigned n = 0; n < samples && ok; ++n) {
      v8in::gen(k, cur, rng, v, n == 0);
      Words a = cur, b = cur, c0 = cur, c1 = cur;
      const sharc::ExecResult ri = sharc::interpret(ck, b);
      if (!ri.in_domain) { ++why[ri.why]; ok = false; break; }
      hostk::ssfr_excluded = false;
      hostk::native_v8(k, a);
      if (hostk::ssfr_excluded) { fail(k, v, n, "native builtin input excluded, but the IR interpreter is in domain"); ++bad; ok = false; break; }
      const sharc::ExecResult r0 = sharc::machine_execute(ck, mk, c0, 0);
      const sharc::ExecResult r1 = sharc::machine_execute(ck, mk, c1, 1);
      if (!r0.in_domain || !r1.in_domain) { fail(k, v, n, "executor left domain: " + r0.why + r1.why); ++bad; ok = false; break; }
      for (std::size_t o = 0; o < variants.size(); ++o) {
        Words cv = cur;
        const sharc::ExecResult rv = sharc::machine_execute(ck, variants[o], cv, static_cast<unsigned>(o & 1u));
        if (!rv.in_domain || cv != c0) { fail(k, v, n, "option variant " + std::to_string(o) + " differs: " + rv.why); ++bad; }
      }
      for (auto& s : abi.slots) {
        if (s.kind != sharc::SlotKind::sync_out && s.kind != sharc::SlotKind::state) continue;
        const std::uint32_t x = a[s.arg];
        if (b[s.arg] != x || c0[s.arg] != x || c1[s.arg] != x) {
          char m[200];
          std::snprintf(m, sizeof m, "slot %s native %08x interp %08x exec(I7=0) %08x exec(I7=1) %08x", s.name.c_str(), x,
                        b[s.arg], c0[s.arg], c1[s.arg]);
          fail(k, v, n, m);
          ++bad;
        }
      }
      cur = b;  // state carries to the next sample
    }
    if (ok) ++valid; else ++skipped;
  }
  std::printf("%-13s vectors %u in-domain %u skipped %u samples/vector %u (v0.8)\n", k.c_str(), nvec, valid, skipped, samples);
  for (auto& [w, n] : why) std::printf("              skipped %5u: %s\n", n, w.c_str());
  if (valid < nvec / 2) { std::fprintf(stderr, "FAIL %s: too few in-domain vectors\n", k.c_str()); ++bad; }
  return bad;
}

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <seed> <vectors>\n", argv[0]); return 1; }
  const std::uint64_t seed = std::strtoull(argv[1], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[2], nullptr, 10));
  const char* kernels[] = {"gain_f32", "attenuverter", "mixer2", "muladd", "onepole", "phase_acc", "phase_u32", "gain_q31",
                           "clip_knee", "biquad", "ms_width", "pow_n", "smooth8", "decay_nest", "shaper2", "comp_knee",
                           "q31_pan", "iclamp", "phase64", "rect_limit", "quant"};
  const std::string dir = LS_DIR;
  for (const char* kn : kernels) {
    const std::string k = kn;
    std::string abi_text, err;
    sharc::Abi abi;
    if (!sharc::read_text_file(dir + "/abi/" + k + ".abi", abi_text) || !sharc::parse_abi(abi_text, abi, err)) {
      std::fprintf(stderr, "abi %s: %s\n", k.c_str(), err.c_str());
      return 1;
    }
    llvm::LLVMContext ctx;
    auto mod = sharc::load_ir_file(dir + "/kernels/" + k + ".ll", ctx, err);
    std::vector<sharc::Diagnostic> d;
    auto ck = mod ? sharc::check_kernel(*mod, abi, d) : std::nullopt;
    auto mk = ck ? sharc::compile(*ck, d) : std::nullopt;
    if (!mk) {
      std::fprintf(stderr, "kernel %s does not compile: %s %s\n", k.c_str(), err.c_str(), d.empty() ? "" : d[0].message.c_str());
      return 1;
    }
    // Option variants (absolute Type 8 branches, no multifunction pairing, no
    // Type 9/11 folding) must compute the same words.
    std::vector<sharc::MachineKernel> variants;
    for (int o = 0; o < 3; ++o) {
      sharc::CompileOptions opt;
      if (o == 0) opt.pcrel = false;
      if (o == 1) opt.multifunction = false;
      if (o == 2) opt.short_branches = false;
      auto mv = sharc::compile(*ck, d, opt);
      if (!mv) { std::fprintf(stderr, "kernel %s variant %d does not compile\n", k.c_str(), o); return 1; }
      variants.push_back(*mv);
    }
    if (v8in::is_v8_kernel(k)) {
      const int bad = run_v8(k, *ck, *mk, variants, abi, seed, nvec);
      failures += bad;
      continue;
    }
    bool stateful = false;
    for (auto& s : abi.slots) stateful |= s.kind == sharc::SlotKind::state;
    const unsigned samples = stateful ? 16 : 1;
    std::uint64_t h = 1469598103934665603ull;  // FNV-1a of the kernel name
    for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
    Rng rng(seed * 1000003u + h);
    unsigned valid = 0, skipped = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words st(abi.slots.size(), 0);
      for (auto& s : abi.slots)
        if (s.kind == sharc::SlotKind::state) st[s.arg] = gen(k, s, rng);
      Words a = st, b = st, c0 = st, c1 = st;
      bool ok = true;
      for (unsigned n = 0; n < samples && ok; ++n) {
        for (auto& s : abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) {
            const std::uint32_t x = gen(k, s, rng);
            a[s.arg] = b[s.arg] = c0[s.arg] = c1[s.arg] = x;
          }
        if ((k == "clip_knee" || k == "comp_knee") && v % 4 < 2) {  // threshold edge: x == t, or t one ulp above x
          const std::uint32_t t = v % 4 == 0 ? a[0] : a[0] + 1u;
          a[1] = b[1] = c0[1] = c1[1] = t;
        }
        const Words pre = c0;  // inputs and state before this sample
        hostk::ssfr_excluded = false;
        native(k, a);
        sharc::ExecResult ri = sharc::interpret(*ck, b);
        if (!ri.in_domain || hostk::ssfr_excluded) { ok = false; break; }
        sharc::ExecResult r0 = sharc::machine_execute(*ck, *mk, c0, 0);
        sharc::ExecResult r1 = sharc::machine_execute(*ck, *mk, c1, 1);
        if (!r0.in_domain || !r1.in_domain) { fail(k, v, n, "executor left domain: " + r0.why + r1.why); ok = false; break; }
        for (std::size_t o = 0; o < variants.size() && v % 8 == 0; ++o) {
          Words cv = pre;
          sharc::ExecResult rv = sharc::machine_execute(*ck, variants[o], cv, static_cast<unsigned>(o & 1u));
          if (!rv.in_domain || cv != c0) fail(k, v, n, "option variant " + std::to_string(o) + " differs: " + rv.why);
        }
        for (auto& s : abi.slots) {
          if (s.kind != sharc::SlotKind::sync_out && s.kind != sharc::SlotKind::state) continue;
          const std::uint32_t x = a[s.arg];
          if (b[s.arg] != x || c0[s.arg] != x || c1[s.arg] != x) {
            char m[160];
            std::snprintf(m, sizeof m, "slot %s native %08x interp %08x exec(I7=0) %08x exec(I7=1) %08x", s.name.c_str(), x,
                          b[s.arg], c0[s.arg], c1[s.arg]);
            fail(k, v, n, m);
          }
        }
      }
      if (ok) ++valid; else ++skipped;
    }
    std::printf("%-13s vectors %u in-domain %u skipped %u samples/vector %u\n", k.c_str(), nvec, valid, skipped, samples);
    if (valid < nvec / 2) { std::fprintf(stderr, "FAIL %s: too few in-domain vectors\n", k.c_str()); ++failures; }
  }
  Rng prng(seed + 7);
  failures += predicate_tests(prng);
  failures += branch_predicate_tests(prng);
  failures += helper_cfg_test(prng);
  failures += v8_ir_tests(prng);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.golden: OK");
  return 0;
}
