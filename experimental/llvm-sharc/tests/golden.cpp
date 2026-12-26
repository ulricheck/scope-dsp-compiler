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
#include <string>

#include <llvm/AsmParser/Parser.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/Support/SourceMgr.h>
#include <llvm/IR/Module.h>

#include "sharc_kc.hpp"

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
  } else { std::fprintf(stderr, "no native kernel %s\n", k.c_str()); std::exit(1); }
  for (std::size_t i = 0; i < w.size() && i < 4; ++i) w[i] = W(f[i]);
}

// Input generator per kernel and slot (documents the tested ranges).
std::uint32_t gen(const std::string& k, const sharc::Slot& s, Rng& r) {
  if (s.type == sharc::Scalar::i32) return r.u32();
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

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <seed> <vectors>\n", argv[0]); return 1; }
  const std::uint64_t seed = std::strtoull(argv[1], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[2], nullptr, 10));
  const char* kernels[] = {"gain_f32", "attenuverter", "mixer2", "muladd", "onepole", "phase_acc", "phase_u32", "gain_q31"};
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
        hostk::ssfr_excluded = false;
        native(k, a);
        sharc::ExecResult ri = sharc::interpret(*ck, b);
        if (!ri.in_domain || hostk::ssfr_excluded) { ok = false; break; }
        sharc::ExecResult r0 = sharc::machine_execute(*ck, *mk, c0, 0);
        sharc::ExecResult r1 = sharc::machine_execute(*ck, *mk, c1, 1);
        if (!r0.in_domain || !r1.in_domain) { fail(k, v, n, "executor left domain: " + r0.why + r1.why); ok = false; break; }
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
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.golden: OK");
  return 0;
}
