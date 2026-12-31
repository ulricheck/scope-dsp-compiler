// IR-SUBSET-V16.md tests of sharc-kc (contract v0.17: per-module RND32). One
// program, five modes. Every kernel of abi/ is compiled with --contract 16 and
// with --contract 17, its .abi extended by a `mode1save` line at a free word.
//
//   llvm_sharc_v16_test golden <seed> <vectors>
//     llvm_sharc.v16.golden: a kernel without RND32-dependent ops gives the
//     same text at both contracts. For every float kernel (the MODE1
//     sequence present), the IR interpreter, the native C build (GCC 13,
//     where the kernel has one) and the lane-local executor (four option
//     sets, I7 = 0/1; it starts with MODE1 = 0x14FC and checks the settling
//     rule, RND32 in effect for every RND32-dependent op and MODE1 = 0x14FC
//     at the exit) agree bit for bit on seeded vectors.
//
//   llvm_sharc_v16_test negative 0 0
//     llvm_sharc.v16.negative: the four injected faults (no restore, no
//     settling instruction after the restore, a float op as the settling
//     instruction after BIT SET, the restore before the last float op) are
//     internal errors; mutations of compiled code (restore removed, a float
//     op moved after the restore, the exit jump right after the restore, BIT
//     SET in a delay slot or before the save) violate the MODE1 rule and the
//     lane-local executor refuses them; a missing `mode1save` line and every
//     bad `mode1save` line are refused; the default lab-asm (contract 16)
//     refuses the new forms.
//
//   llvm_sharc_v16_test emulator <seed> <vectors>
//     llvm_sharc.v16.emulator: for every float kernel the lab-asm
//     --contract 17 words decode with the real lab::v17::decode to sharc-kc's
//     listing and run on the real lab::v17::run under the Pulsar II MODE1
//     0x14FC (RND32 = 0) bit-exactly against the IR interpreter and native C,
//     with MODE1 = 0x14FC and no settling pending after every run, steps equal
//     to the lane-local executor, empty stacks, no unnamed register and no DM
//     word outside the outputs, state, local, spill and save words changed.
//     The goldens expected/v16/<k>.s17 equal the output and their asm21k words
//     (expected/v16/asm21k_words.tsv) equal the lab-asm words. The contract 16
//     texts (no MODE1 sequence) run under 0x14FC on lab::v17 too: the count
//     of vectors that differ from the IR interpreter is reported, and modesel
//     (the V15 1-ulp case) must differ.
//
//   llvm_sharc_v16_test module <seed> <vectors>
//     llvm_sharc.v16.module: the --contract 17 --module text of every float
//     kernel that has one (expected/v16/module/<k>.s17 for the golden set), with
//     pads, outputs and _priv placed, on lab::v17 under 0x14FC: same results as
//     the IR interpreter, MODE1 restored.
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <dirent.h>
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
#include "v10_inputs.hpp"
#include "v11_inputs.hpp"
#include "v12_inputs.hpp"
#include "v13_inputs.hpp"
#include "v14_inputs.hpp"
#include "v15_inputs.hpp"
#include "v8_inputs.hpp"
#include "v9_inputs.hpp"
#ifdef LS_V16_EMULATOR
#include "lab/contract_v17.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk {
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
extern bool ssfr_excluded;
}  // namespace hostk
namespace hostk9 { bool native_v9(const sharc::Abi&, const std::string&, std::vector<std::uint32_t>&); }
namespace hostk10 { bool native_v10(const std::string&, std::vector<std::uint32_t>&); }
namespace hostk11 { bool native_v11(const std::string&, std::vector<std::uint32_t>&); }
namespace hostk12 { bool native_v12(const std::string&, std::vector<std::uint32_t>&); }
namespace hostk13 { bool native_v13(const std::string&, std::vector<std::uint32_t>&); }
namespace hostk14 { bool native_v14(const std::string&, std::vector<std::uint32_t>&); }
namespace hostk15 { bool native_v15(const std::string&, std::vector<std::uint32_t>&); }

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 40) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}
std::string hex(std::uint32_t v) {
  char b[16];
  std::snprintf(b, sizeof b, "0x%X", v);
  return b;
}
std::string read(const std::string& path) {
  std::string t;
  sharc::read_text_file(path, t);
  return t;
}
std::uint64_t fnv(const std::string& k) {
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  return h;
}

// The kernels with a goldens set (expected/v16/, asm21k fixture): straight
// line, state, branches, calls, nested loops, DAG streams, spill code, switch
// trees, local arrays.
const char* const kGolden[] = {"gain_f32", "biquad", "clip_knee", "shaper2", "decay_nest", "fir8", "stress13",
                               "modesel", "drumsw", "q31_pan"};
constexpr std::uint32_t kPulsar2 = 0x000014FCu;

std::vector<std::string> all_kernels() {
  std::vector<std::string> out;
  const std::string dir = std::string(LS_DIR) + "/abi";
  if (DIR* d = opendir(dir.c_str())) {
    while (dirent* e = readdir(d)) {
      std::string n = e->d_name;
      if (n.size() > 4 && n.substr(n.size() - 4) == ".abi") {
        const std::string k = n.substr(0, n.size() - 4);
        std::ifstream ll(std::string(LS_DIR) + "/kernels/" + k + ".ll");
        if (ll) out.push_back(k);
      }
    }
    closedir(d);
  }
  std::sort(out.begin(), out.end());
  return out;
}

// A free DM word in 0xC000-0xC3FF for the save word: no slot, spill or local word.
std::uint32_t free_word(const sharc::Abi& abi) {
  for (std::uint32_t a = 0xC3FFu; a >= 0xC000u; --a) {
    bool clash = false;
    for (const sharc::Slot& s : abi.slots) {
      const std::uint32_t len = (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out) ? 2 : s.len;
      if (a >= s.addr && a < s.addr + std::max(len, 1u)) clash = true;
      if (s.kind == sharc::SlotKind::circ && a == s.ptr) clash = true;
    }
    if (abi.spill_len && a >= abi.spill_addr && a < abi.spill_addr + abi.spill_len) clash = true;
    if (abi.local_len && a >= abi.local_addr && a < abi.local_addr + abi.local_len) clash = true;
    if (!clash) return a;
  }
  return 0;
}

// The .abi of kernel k with a `mode1save` line (expected/v16/abi/<k>.abi for the golden set).
std::string abi16(const std::string& k) {
  const std::string text = read(std::string(LS_DIR) + "/abi/" + k + ".abi");
  sharc::Abi abi;
  std::string err;
  if (!sharc::parse_abi(text, abi, err)) return {};
  return text + "mode1save " + hex(free_word(abi)) + "\n";
}

struct Compiled {
  sharc::Abi abi;
  std::unique_ptr<llvm::LLVMContext> ctx;
  std::unique_ptr<llvm::Module> mod;
  std::optional<sharc::CheckedKernel> ck;
  std::vector<sharc::MachineKernel> mk;  // [0] default, then --abs-branches, --no-multifunction, --no-short-branches
  std::string why;
};

bool compile_text(Compiled& c, const std::string& abi_text, const std::string& ir, bool from_file, unsigned contract,
                  unsigned fault = 0, int variants = 4) {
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
  for (int o = 0; o < variants && c.ck; ++o) {
    sharc::CompileOptions opt;
    opt.contract = contract;
    opt.mode1_fault = fault;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto m = sharc::compile(*c.ck, diags, opt)) c.mk.push_back(*m);
  }
  if (c.mk.size() != static_cast<std::size_t>(variants)) { c.why = diags.empty() ? "does not compile" : diags[0].message; return false; }
  return true;
}
bool compile_kernel(Compiled& c, const std::string& k, unsigned contract, unsigned fault = 0, int variants = 4) {
  const std::string text = abi16(k);
  if (text.empty()) { c.why = "abi"; return false; }
  return compile_text(c, text, std::string(LS_DIR) + "/kernels/" + k + ".ll", true, contract, fault, variants);
}

// ---------------------------------------------------------- inputs, natives
enum class Family { v2, v7, v8, v9, v10, v11, v12, v13, v14, v15 };
Family family(const std::string& k) {
  static const std::set<std::string> v2 = {"gain_f32", "attenuverter", "mixer2", "muladd",
                                           "onepole", "phase_acc", "phase_u32", "gain_q31"};
  if (v2.count(k)) return Family::v2;
  if (v8in::is_v8_kernel(k)) return Family::v8;
  if (k == "fir8" || k == "comb" || k == "blockgain" || k == "delayv") return Family::v9;
  if (k == "xorshift" || k == "bitcrush" || k == "field12" || k == "flagrot") return Family::v10;
  if (k == "gate_hyst" || k == "gate_hyst_f" || k == "gate_edge" || k == "clock_div") return Family::v11;
  if (k == "chooser" || k == "step_seq" || k == "mul_const") return Family::v12;
  if (k == "shift16" || k == "arp8" || k == "chord4" || k == "stress13") return Family::v13;
  if (k == "bitgate" || k == "trigmask" || k == "bitrev" || k == "clkdiv2n") return Family::v14;
  if (k == "modesel" || k == "drumsw" || k == "chordtab" || k == "median5" || k == "wavelut") return Family::v15;
  return Family::v7;
}
std::uint32_t gen_v7(const std::string& k, const sharc::Slot& s, Rng& r, unsigned v) {  // as tests/v13.cpp
  if (k == "pow_n" && s.name == "n") {
    static const std::uint32_t edge[] = {0u, 1u, 2u, 65535u, 65536u, 0xffffffffu, 0x80000000u, 0x7fffffffu, 0xffff0001u,
                                         0xfffeu, 0x10000u, 0x7fff0000u};
    if (v < 12) return edge[v];
    const std::uint32_t c = r.u32() % 8u;
    return c < 6 ? 1u + r.u32() % 40u : r.u32();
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
void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  switch (family(k)) {
    case Family::v2:
    case Family::v7:
      for (const sharc::Slot& s : abi.slots)
        if (s.kind != sharc::SlotKind::sync_out && (fresh || s.kind != sharc::SlotKind::state)) w[s.arg] = gen_v7(k, s, r, v);
      if ((k == "clip_knee" || k == "comp_knee") && v % 4 == 1) w[1] = w[0] + 1u;
      return;
    case Family::v8: v8in::gen(k, w, r, v, fresh); return;
    case Family::v9: v9in::gen(k, abi, w, r, v, fresh); return;
    case Family::v10: v10in::gen(k, abi, w, r, v, fresh); return;
    case Family::v11: v11in::gen(k, abi, w, r, v, fresh); return;
    case Family::v12: v12in::gen(k, abi, w, r, v, fresh); return;
    case Family::v13: v13in::gen(k, abi, w, r, v, fresh); return;
    case Family::v14: v14in::gen(k, abi, w, r, v, fresh); return;
    case Family::v15: v15in::gen(k, abi, w, r, v, fresh); return;
  }
}
unsigned samples_of(const std::string& k, const sharc::Abi& abi) {
  if (k == "xorshift") return 8;
  unsigned n = 1;
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::circ) n = std::max(n, 2 * s.len + 3);
    else if (s.kind == sharc::SlotKind::state || s.kind == sharc::SlotKind::state_array) n = std::max(n, 6u);
  return n;
}
// Native C (GCC 13, strict FP). 0: no native build of k; 1: ran; 2: a builtin input outside its domain.
int native(const std::string& k, const sharc::Abi& abi, Words& w) {
  auto Fv = [](std::uint32_t x) { return std::bit_cast<float>(x); };
  if (family(k) == Family::v2) {
    float f[4] = {};
    for (std::size_t i = 0; i < w.size() && i < 4; ++i) f[i] = Fv(w[i]);
    if (k == "gain_f32") hostk::gain_f32(&f[0], &f[1], &f[2]);
    else if (k == "attenuverter") hostk::attenuverter(&f[0], &f[1], &f[2]);
    else if (k == "mixer2") hostk::mixer2(&f[0], &f[1], &f[2], &f[3]);
    else if (k == "muladd") hostk::muladd(&f[0], &f[1], &f[2], &f[3]);
    else if (k == "onepole") hostk::onepole(&f[0], &f[1], &f[2], &f[3]);
    else if (k == "phase_acc") hostk::phase_acc(&f[0], &f[1], &f[2]);
    else if (k == "phase_u32") { hostk::phase_u32(&w[0], &w[1], &w[2]); return 1; }
    else if (k == "gain_q31") {
      std::int32_t a = static_cast<std::int32_t>(w[0]), b = static_cast<std::int32_t>(w[1]), o = 0;
      hostk::gain_q31(&a, &b, &o);
      w[2] = static_cast<std::uint32_t>(o);
      return 1;
    }
    for (std::size_t i = 0; i < w.size() && i < 4; ++i) w[i] = W(f[i]);
    return 1;
  }
  hostk::ssfr_excluded = false;
  bool ran = false;
  switch (family(k)) {
    case Family::v7: ran = hostk::native_v7(k, w); break;
    case Family::v8: ran = hostk::native_v8(k, w); break;
    case Family::v9: ran = hostk9::native_v9(abi, k, w); break;
    case Family::v10: ran = hostk10::native_v10(k, w); break;
    case Family::v11: ran = hostk11::native_v11(k, w); break;
    case Family::v12: ran = hostk12::native_v12(k, w); break;
    case Family::v13: ran = hostk13::native_v13(k, w); break;
    case Family::v14: ran = hostk14::native_v14(k, w); break;
    case Family::v15: ran = hostk15::native_v15(k, w); break;
    default: break;
  }
  if (!ran) return 0;
  return hostk::ssfr_excluded ? 2 : 1;
}

// One sample's inputs on top of the carried words.
void next_inputs(const std::string& k, const sharc::Abi& abi, Words& w, Rng& rng, unsigned v, unsigned n) {
  Words in = w;
  gen(k, abi, in, rng, v + n, false);
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param || s.kind == sharc::SlotKind::param_array) {
      const std::size_t o = abi.flat(s.arg);
      for (std::uint32_t e = 0; e < std::max(1u, s.len); ++e) w[o + e] = in[o + e];
    }
}

bool has_mode1(const sharc::MachineKernel& mk) { return sharc::uses_v17(mk); }

// ------------------------------------------------------------- golden
int golden(std::uint64_t seed, unsigned nvec) {
  unsigned nfloat = 0, nplain = 0;
  for (const std::string& k : all_kernels()) {
    Compiled a, b;
    if (!compile_kernel(a, k, 16)) { fail(k + " (contract 16): " + a.why); continue; }
    if (!compile_kernel(b, k, 17)) { fail(k + " (contract 17): " + b.why); continue; }
    const bool rnd = sharc::needs_rnd32(a.mk[0].code);
    for (std::size_t o = 0; o < 4; ++o) {
      if (has_mode1(b.mk[o]) != rnd) fail(k + ": the MODE1 sequence does not match the RND32-dependent ops");
      if (has_mode1(a.mk[o])) fail(k + ": MODE1 forms at contract 16");
      if (!rnd && sharc::emit_asm(*a.ck, a.mk[o]) != sharc::emit_asm(*b.ck, b.mk[o]))
        fail(k + ": no RND32-dependent op, but the contract 17 text differs");
    }
    if (!rnd) { ++nplain; continue; }
    ++nfloat;
    Rng rng(seed * 1000003u + fnv(k));
    const unsigned S = samples_of(k, b.abi);
    unsigned valid = 0, skipped = 0, natives = 0;
    std::map<std::string, unsigned> why;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(b.abi.flat_size(), 0);
      gen(k, b.abi, w, rng, v, true);
      std::vector<Words> e(8, w);
      bool ok = true;
      for (unsigned n = 0; n < S && ok; ++n) {
        if (n > 0) {
          next_inputs(k, b.abi, w, rng, v, n);
          for (Words& ew : e)
            for (const sharc::Slot& s : b.abi.slots)
              if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param || s.kind == sharc::SlotKind::param_array) {
                const std::size_t o = b.abi.flat(s.arg);
                for (std::uint32_t q = 0; q < std::max(1u, s.len); ++q) ew[o + q] = w[o + q];
              }
        }
        Words gold = w, nat = w;
        const sharc::ExecResult ri = sharc::interpret(*b.ck, gold);
        if (!ri.in_domain) { ++why[ri.why]; ok = false; break; }
        const int nr = native(k, b.abi, nat);
        if (nr == 2) { ok = false; ++why["native builtin input excluded"]; break; }
        if (nr == 1) {
          ++natives;
          if (nat != gold) { fail(k + ": native != IR interpreter, vector " + std::to_string(v)); ok = false; break; }
        }
        for (std::size_t o = 0; o < e.size(); ++o) {
          const sharc::ExecResult r = sharc::machine_execute(*b.ck, b.mk[o / 2], e[o], static_cast<unsigned>(o % 2));
          if (!r.in_domain || e[o] != gold) {
            fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 = " + std::to_string(o % 2) +
                 ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why);
            ok = false;
            break;
          }
        }
        w = gold;
      }
      if (ok) ++valid; else ++skipped;
    }
    std::printf("%-12s float: instructions %3u -> %3u; %u vectors x %u samples agree (native C %s), %u out of domain\n",
                k.c_str(), a.mk[0].size, b.mk[0].size, valid, S, natives ? "compared" : "none", skipped);
    for (auto& [y, c] : why) std::printf("    out of domain %u: %s\n", c, y.c_str());
    if (valid < nvec / 4) fail(k + ": fewer than a quarter of the vectors in the domain");
  }
  std::printf("float kernels %u (MODE1 sequence), others %u (text unchanged)\n", nfloat, nplain);
  if (nfloat < 20) fail("fewer than 20 float kernels");
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v16.golden: OK");
  return 0;
}

// ------------------------------------------------------------ negative
std::optional<std::size_t> find_op(const std::vector<sharc::MInst>& code, sharc::MOp op) {
  for (std::size_t i = 0; i < code.size(); ++i)
    if (code[i].op == op) return i;
  return std::nullopt;
}

int negative() {
  // 1. injected faults: internal errors
  const char* const fk[] = {"gain_f32", "clip_knee", "decay_nest", "shaper2", "modesel"};
  const char* const fname[] = {"", "no restore", "no settling instruction after the restore",
                               "a float op settles BIT SET", "the restore before the last float op"};
  for (const char* k : fk)
    for (unsigned f = 1; f <= 4; ++f) {
      Compiled c;
      if (compile_kernel(c, k, 17, f, 1)) { fail(std::string(k) + ": fault " + std::to_string(f) + " compiled"); continue; }
      if (c.why.find("error: internal: the MODE1 rule is broken") == std::string::npos)
        fail(std::string(k) + ": fault " + std::to_string(f) + ": unexpected diagnostic: " + c.why);
      std::printf("fault %u (%s) %-10s: %s\n", f, fname[f], k, c.why.substr(0, 170).c_str());
    }
  // 2. mutations of compiled code
  for (const char* k : fk) {
    Compiled c;
    if (!compile_kernel(c, k, 17, 0, 1)) { fail(std::string(k) + ": " + c.why); continue; }
    const sharc::MachineKernel good = c.mk[0];
    if (auto v = sharc::mode1_rule_violation(good.code, good.funcs)) fail(std::string(k) + ": good code violates: " + *v);
    auto check = [&](const std::string& what, sharc::MachineKernel m, bool exec_must_fail) {
      const auto v = sharc::mode1_rule_violation(m.code, m.funcs);
      if (!v) fail(std::string(k) + ": mutation '" + what + "' passes the MODE1 rule check");
      // re-lay out the PM addresses for the executor
      std::uint32_t pc = c.abi.code_base;
      for (std::size_t i = 0; i < m.code.size(); ++i) {
        m.pm[i] = pc;
        const sharc::MOp op = m.code[i].op;
        if (!(op == sharc::MOp::label || op == sharc::MOp::loop_end || op == sharc::MOp::fentry || op == sharc::MOp::exit ||
              op == sharc::MOp::copy))
          ++pc;
      }
      std::string ex = "-";
      if (exec_must_fail) {
        Rng rng(7);
        Words w(c.abi.flat_size(), 0);
        gen(k, c.abi, w, rng, 3, true);
        const sharc::ExecResult r = sharc::machine_execute(*c.ck, m, w, 0);
        if (r.in_domain) fail(std::string(k) + ": mutation '" + what + "' runs on the lane-local executor");
        ex = r.why;
      }
      std::printf("mutation %-28s %-10s: rule: %s | executor: %s\n", what.c_str(), k, v ? v->substr(0, 110).c_str() : "-",
                  ex.c_str());
    };
    {  // restore removed (and its settling instruction kept)
      sharc::MachineKernel m = good;
      auto r = find_op(m.code, sharc::MOp::mode1_restore);
      m.code.erase(m.code.begin() + static_cast<long>(*r));
      m.pm.erase(m.pm.begin() + static_cast<long>(*r));
      check("restore removed", m, true);
    }
    {  // exit jump directly after the restore
      sharc::MachineKernel m = good;
      auto r = *find_op(m.code, sharc::MOp::mode1_restore);
      auto j = *find_op(m.code, sharc::MOp::jump_db);
      sharc::MInst jd = m.code[j];
      m.code.erase(m.code.begin() + static_cast<long>(j));
      m.code.insert(m.code.begin() + static_cast<long>(r) + 1, jd);
      check("exit jump right after restore", m, false);
    }
    {  // the last RND32-dependent op moved after the restore
      sharc::MachineKernel m = good;
      auto r = *find_op(m.code, sharc::MOp::mode1_restore);
      std::size_t f = r;
      while (f-- > 0)
        if (sharc::rnd32_dependent(m.code[f])) break;
      sharc::MInst x = m.code[f];
      m.code.erase(m.code.begin() + static_cast<long>(f));
      m.code.insert(m.code.begin() + static_cast<long>(r), x);  // now right after the restore (index r-1 is the restore)
      check("float op after restore", m, true);
    }
    {  // BIT SET before the save
      sharc::MachineKernel m = good;
      auto s = *find_op(m.code, sharc::MOp::mode1_save);
      std::swap(m.code[s], m.code[s + 1]);
      check("BIT SET before the save", m, false);
    }
    {  // BIT SET in a delay slot (moved after the exit jump)
      sharc::MachineKernel m = good;
      auto s = *find_op(m.code, sharc::MOp::bit_set_mode1);
      sharc::MInst b = m.code[s];
      m.code.erase(m.code.begin() + static_cast<long>(s));
      auto j = *find_op(m.code, sharc::MOp::jump_db);
      m.code.insert(m.code.begin() + static_cast<long>(j) + 1, b);
      check("BIT SET in a delay slot", m, false);
    }
  }
  // 3. the .abi
  {
    Compiled c;
    const std::string dir = LS_DIR;
    if (compile_text(c, read(dir + "/abi/gain_f32.abi"), dir + "/kernels/gain_f32.ll", true, 17, 0, 1))
      fail("gain_f32 without mode1save compiled at contract 17");
    else if (c.why.find("add `mode1save <DM address>` to the .abi") == std::string::npos)
      fail("no-mode1save: unexpected diagnostic: " + c.why);
    std::printf("no mode1save line: %s\n", c.why.c_str());
    Compiled d;  // a kernel without float ops needs no save word
    if (!compile_text(d, read(dir + "/abi/xorshift.abi"), dir + "/kernels/xorshift.ll", true, 17, 0, 1))
      fail("xorshift without mode1save: " + d.why);
  }
  const std::string base = "kernel t\nslot 0 x sync_in f32 0xC100\nslot 1 o sync_out f32 0xC102\n";
  const std::pair<const char*, const char*> abis[] = {
      {"mode1save 0xC3F0\nmode1save 0xC3F1\n", "duplicate mode1save line"},
      {"mode1save\n", "expected: mode1save <DM address>"},
      {"mode1save 0xC3F0 2\n", "expected: mode1save <DM address>"},
      {"mode1save 0xC101\n", "the mode1save word overlaps a slot word"},
      {"spill 0xC380 4\nmode1save 0xC382\n", "the mode1save word lies in the spill area"},
      {"local 0xC380 4\nmode1save 0xC383\n", "the mode1save word lies in the local area"},
      {"mode1save 0x10000\n", "short-word space"},
  };
  for (auto& [line, want] : abis) {
    sharc::Abi a;
    std::string err;
    if (sharc::parse_abi(base + line, a, err)) { fail(std::string("abi accepted: ") + line); continue; }
    if (err.find(want) == std::string::npos) fail(std::string("abi: unexpected error: ") + err);
    std::printf("abi %-36s refused: %s\n", std::regex_replace(std::string(line), std::regex("\n"), " ").c_str(), err.c_str());
  }
#ifdef LS_V16_EMULATOR
  // 4. lab-asm at contract 16 refuses the new forms; 17 takes them
  for (const char* t : {"BIT SET MODE1 0x00010000;", "MODE1 = DM(0xC3F0);"}) {
    lab::assembler::Options o16, o17;
    o16.contract = 16;
    o17.contract = 17;
    const auto p16 = lab::assembler::assemble(std::string(".SEGMENT /PM seg_sync;\n") + t + "\n.ENDSEG;\n", o16);
    const auto p17 = lab::assembler::assemble(std::string(".SEGMENT /PM seg_sync;\n") + t + "\n.ENDSEG;\n", o17);
    if (p16.ok()) fail(std::string("lab-asm --contract 16 accepts ") + t);
    if (!p17.ok()) fail(std::string("lab-asm --contract 17 refuses ") + t);
    std::printf("lab-asm --contract 16 refuses `%s`: %s\n", t, p16.errors.empty() ? "" : p16.errors[0].message.c_str());
  }
#endif
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v16.negative: OK");
  return 0;
}

#ifdef LS_V16_EMULATOR
namespace v17 = lab::v17;

const std::map<std::string, v17::Op>& op_names() {
  static const std::map<std::string, v17::Op> m = [] {
    std::map<std::string, v17::Op> r = {
        {"mul_f32", v17::Op::mul_f32}, {"mul_ssfr", v17::Op::mul_ssfr}, {"add_f32", v17::Op::add_f32},
        {"sub_f32", v17::Op::sub_f32}, {"pass_f32", v17::Op::pass_f32}, {"comp_f32", v17::Op::comp_f32},
        {"add_i32", v17::Op::add_i32}, {"dm_load", v17::Op::dm_load}, {"dm_store", v17::Op::dm_store},
        {"dm_load_abs", v17::Op::dm_load_abs}, {"dm_store_abs", v17::Op::dm_store_abs}, {"load_imm", v17::Op::load_imm},
        {"jump", v17::Op::jump}, {"nop", v17::Op::nop}, {"mf_mul_add", v17::Op::mf_mul_add},
        {"mf_mul_sub", v17::Op::mf_mul_sub}, {"addsub_f32", v17::Op::addsub_f32}, {"mf_mul_addsub", v17::Op::mf_mul_addsub},
        {"jump_pc", v17::Op::jump_pc}, {"call", v17::Op::call}, {"call_pc", v17::Op::call_pc}, {"rts", v17::Op::rts},
        {"jump_pc6", v17::Op::jump_pc6}, {"call_pc6", v17::Op::call_pc6}, {"do_lce", v17::Op::do_lce},
        {"do_lce_r", v17::Op::do_lce_r}, {"sub_i32", v17::Op::sub_i32}, {"add_ci_i32", v17::Op::add_ci_i32},
        {"sub_ci_i32", v17::Op::sub_ci_i32}, {"pass_i32", v17::Op::pass_i32}, {"comp_i32", v17::Op::comp_i32},
        {"and_i32", v17::Op::and_i32}, {"or_i32", v17::Op::or_i32}, {"xor_i32", v17::Op::xor_i32},
        {"not_i32", v17::Op::not_i32}, {"min_i32", v17::Op::min_i32}, {"max_i32", v17::Op::max_i32},
        {"clip_i32", v17::Op::clip_i32}, {"abs_f32", v17::Op::abs_f32}, {"neg_f32", v17::Op::neg_f32},
        {"min_f32", v17::Op::min_f32}, {"max_f32", v17::Op::max_f32}, {"fix_f32", v17::Op::fix_f32},
        {"trunc_f32", v17::Op::trunc_f32}, {"fix_by_f32", v17::Op::fix_by_f32}, {"trunc_by_f32", v17::Op::trunc_by_f32},
        {"float_i32", v17::Op::float_i32}, {"float_by_i32", v17::Op::float_by_i32},
        {"dm_load_post", v17::Op::dm_load_post}, {"dm_store_post", v17::Op::dm_store_post},
        {"dm_load_pre", v17::Op::dm_load_pre}, {"dm_store_pre", v17::Op::dm_store_pre},
        {"dm_load_post6", v17::Op::dm_load_post6}, {"dm_store_post6", v17::Op::dm_store_post6},
        {"dm_load_pre6", v17::Op::dm_load_pre6}, {"dm_store_pre6", v17::Op::dm_store_pre6},
        {"dag_load_imm", v17::Op::dag_load_imm}, {"dag_load_abs", v17::Op::dag_load_abs},
        {"dag_store_abs", v17::Op::dag_store_abs}, {"mode1_store_abs", v17::Op::mode1_store_abs},
        {"mode1_load_abs", v17::Op::mode1_load_abs}, {"bit_set_mode1", v17::Op::bit_set_mode1}};
    const char* const sh[] = {"lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl",
                              "btst", "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"};
    for (int i = 0; i < 15; ++i) {
      r[std::string(sh[i]) + "_r"] = static_cast<v17::Op>(static_cast<int>(v17::Op::lshift_r) + i);
      r[std::string(sh[i]) + "_i"] = static_cast<v17::Op>(static_cast<int>(v17::Op::lshift_i) + i);
    }
    return r;
  }();
  return m;
}

bool to_v17(const sharc::LogicalInst7& l, v17::Instruction& o, std::string& why) {
  static const std::map<std::string, v17::Cond> conds = {
      {"always", v17::Cond::always}, {"eq", v17::Cond::eq}, {"ne", v17::Cond::ne}, {"lt", v17::Cond::lt},
      {"ge", v17::Cond::ge},         {"le", v17::Cond::le}, {"gt", v17::Cond::gt}, {"sz", v17::Cond::sz},
      {"not_sz", v17::Cond::not_sz}};
  static const std::map<std::string, v17::Dag> dags = {{"none", v17::Dag::none}, {"i", v17::Dag::i}, {"m", v17::Dag::m},
                                                       {"l", v17::Dag::l}, {"b", v17::Dag::b}};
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

std::string show(const v17::Instruction& i) {
  char b[240];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %08x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u mreg %u dag %d",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count, i.mreg, static_cast<int>(i.dag));
  return b;
}

struct Place {
  std::string name;
  std::vector<std::uint32_t> addr;
  std::vector<v17::Region> regions;
  std::map<std::string, std::uint32_t> sym;
  bool param_pad = true;
  std::set<std::uint32_t> scratch;  // words that may change besides outputs and state (save, spill, local)
};

Place absolute_place(const sharc::Abi& abi) {
  Place p;
  p.name = "absolute";
  p.param_pad = false;
  for (const sharc::Slot& s : abi.slots) p.addr.push_back(s.addr);
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  if (abi.has_mode1save) p.scratch.insert(abi.mode1save);
  for (std::uint32_t e = 0; e < abi.spill_len; ++e) p.scratch.insert(abi.spill_addr + e);
  for (std::uint32_t e = 0; e < abi.local_len; ++e) p.scratch.insert(abi.local_addr + e);
  return p;
}

// Pads ascending with gaps, outputs, _priv at an odd base with a 256-word
// region (slot layout, G4-A4 scratch, spill, save and local words).
Place module_place(const sharc::Abi& abi, const sharc::ModuleLayout& lay) {
  Place p;
  p.name = "module";
  p.addr.assign(abi.slots.size(), 0);
  const std::uint32_t priv = 0xD601u;
  for (std::size_t i = 0; i < lay.pads.size(); ++i) {
    const std::uint32_t a = 0xD100u + 4u * static_cast<std::uint32_t>(i);
    p.addr[lay.pads[i]] = a;
    p.sym["input" + std::to_string(i)] = a;
    p.regions.push_back({a, a + 1, true, false});
  }
  for (std::size_t j = 0; j < lay.outs.size(); ++j) {
    const std::uint32_t a = 0xD300u + 2u * static_cast<std::uint32_t>(j);
    p.addr[lay.outs[j]] = a;
    p.sym["_out" + std::to_string(j)] = a;
    p.regions.push_back({a, a + 1, true, true});
  }
  for (const sharc::Slot& s : abi.slots)
    if (lay.priv_off[s.arg] >= 0) p.addr[s.arg] = priv + static_cast<std::uint32_t>(lay.priv_off[s.arg]);
  p.sym["_priv"] = priv;
  p.regions.push_back({priv, priv + 255u, true, true});
  for (std::uint32_t e = lay.priv_size; e < 256; ++e) p.scratch.insert(priv + e);
  return p;
}

struct Image {
  Place place;
  v17::Machine prog;
  std::set<std::string> named;
};

void name_regs(Image& img, const std::string& text) {
  static const std::regex reg(R"(\b([RFIMLB])(\d+)\b)");
  for (std::sregex_iterator r(text.begin(), text.end(), reg), e; r != e; ++r) {
    std::string nm = (*r)[1].str();
    if (nm == "F") nm = "R";
    img.named.insert(nm + (*r)[2].str());
    if (nm == "B") img.named.insert("I" + (*r)[2].str());
  }
}

v17::Machine machine_for(const Image& img, const sharc::Abi& abi, const Words& w, unsigned i7) {
  const Place& p = img.place;
  v17::Machine m = img.prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  m.mode1 = kPulsar2;  // the Pulsar II MODE1 (D-034, RND32 = 0)
  m.status.sv = true;
  m.status.sz = false;
  m.unknown.sz = true;
  m.status.az = m.status.an = true;
  m.pc = abi.code_base;
  if (!p.regions.empty()) m.regions = p.regions;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    switch (s.kind) {
      case sharc::SlotKind::async_in: m.dm[a] = w[o]; break;  // one word, no I7 (IR-SUBSET-V17.md)
      case sharc::SlotKind::param:
        if (!p.param_pad) { m.dm[a] = w[o]; break; }
        [[fallthrough]];
      case sharc::SlotKind::sync_in:
      case sharc::SlotKind::sync_out:
        m.dm[a + i7] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[o];
        m.dm[a + 1 - i7] = 0x5EED0000u + s.arg;
        break;
      case sharc::SlotKind::state: m.dm[a] = w[o]; break;
      case sharc::SlotKind::param_array:
      case sharc::SlotKind::state_array:
        for (std::uint32_t e = 0; e < s.len; ++e) m.dm[a + e] = w[o + e];
        break;
      case sharc::SlotKind::circ: {
        for (std::uint32_t e = 0; e < s.len; ++e) m.dm[a + e] = w[o + e];
        const std::uint32_t pa = p.param_pad ? a + s.len : s.ptr;  // module: the pointer word follows the buffer
        const std::uint32_t off = w[o + s.len] - s.addr;          // the pointer word holds an absolute address
        m.dm[pa] = a + off;
        break;
      }
    }
  }
  for (std::uint32_t x : p.scratch) m.dm[x] = 0x5C7A0000u + (x & 0xFFFFu);  // junk in every private extra word
  return m;
}

void read_back(const v17::Machine& m, const sharc::Abi& abi, const Place& p, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(a + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(a);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = m.dm.at(a + e);
    if (s.kind == sharc::SlotKind::circ) {
      const std::uint32_t pa = p.param_pad ? a + s.len : s.ptr;
      w[o + s.len] = m.dm.at(pa) - a + s.addr;
    }
  }
}

std::set<std::uint32_t> changeable(const sharc::Abi& abi, const Place& p, unsigned i7) {
  std::set<std::uint32_t> out = p.scratch;
  for (const sharc::Slot& s : abi.slots) {
    const std::uint32_t a = p.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) out.insert(a + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(a);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) out.insert(a + e);
    if (s.kind == sharc::SlotKind::circ) out.insert(p.param_pad ? a + s.len : s.ptr);
  }
  return out;
}

struct Outcome { v17::Error error = v17::Error::ok; std::uint64_t steps = 0; std::uint32_t pc = 0; Words words; };

Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7, bool strict) {
  Outcome o;
  v17::Machine m = machine_for(img, abi, w, i7);
  const v17::Machine before = m;
  const v17::RunResult rr = v17::run(m, abi.ret_sync, 1u << 22);
  o.error = rr.error;
  o.steps = rr.steps;
  o.pc = rr.pc;
  if (rr.error != v17::Error::ok) return o;
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  if (!strict) return o;
  const std::string where = k + " " + img.place.name + " I7=" + std::to_string(i7);
  if (m.mode1 != kPulsar2) fail(where + ": MODE1 is " + hex(m.mode1) + " after the run, not 0x14FC");
  if (m.mode1_settling) fail(where + ": a MODE1 write is still settling at ret_sync");
  if (m.pc != abi.ret_sync) fail(where + ": did not stop at ret_sync");
  if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(where + ": PC or loop stack not empty at ret_sync");
  if (m.pending_slots != 0) fail(where + ": delay slots pending at ret_sync");
  const auto ch = changeable(abi, img.place, i7);
  if (m.dm.size() != before.dm.size()) fail(where + ": DM words created outside the slots and the private words");
  for (const auto& [a, x] : before.dm)
    if (!ch.count(a) && m.dm.at(a) != x) fail(where + ": DM word " + hex(a) + " outside the outputs, state and private words changed");
  for (unsigned r = 0; r < 16; ++r)
    if (!img.named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(where + ": unnamed R" + std::to_string(r) + " changed");
  for (unsigned r = 0; r < 8; ++r) {
    const std::string n = std::to_string(r);
    if ((!img.named.count("I" + n) && m.i[r] != before.i[r]) || (!img.named.count("M" + n) && m.m[r] != before.m[r]) ||
        (!img.named.count("B" + n) && m.b[r] != before.b[r]) || (!img.named.count("L" + n) && m.l[r] != before.l[r]))
      fail(where + ": an unnamed DAG register changed");
  }
  if (m.pm != before.pm) fail(where + ": PM changed");
  return o;
}

lab::assembler::Options asmopt(const sharc::Abi& abi, int contract) {
  lab::assembler::Options opt;
  opt.frame.base = abi.code_base;
  opt.frame.externs = {{"ret_sync", abi.ret_sync}};
  opt.contract = contract;
  return opt;
}

bool build_image(const std::string& k, Compiled& c, std::size_t variant, const std::string& text, int contract, Image& img,
                 bool check_listing) {
  const lab::assembler::Program prog = lab::assembler::assemble(text, asmopt(c.abi, contract));
  if (!prog.ok()) { fail(k + ": lab-asm --contract " + std::to_string(contract) + " rejects the text: " + prog.errors[0].message); return false; }
  if (check_listing) {
    const auto lst = sharc::logical_listing7(*c.ck, c.mk[variant]);
    if (lst.size() != prog.items.size()) { fail(k + ": listing size differs from the lab-asm words"); return false; }
    for (std::size_t i = 0; i < lst.size(); ++i) {
      v17::Instruction want;
      std::string why;
      if (!to_v17(lst[i], want, why)) { fail(k + ": " + why); return false; }
      const v17::Decoded got = v17::decode(prog.items[i].word);
      if (got.error != v17::Error::ok || !got.instruction || prog.items[i].addr != lst[i].pm) {
        fail(k + ": decode error on `" + prog.items[i].text + "`");
        return false;
      }
      if (!(*got.instruction == want)) {
        fail(k + ": `" + prog.items[i].text + "` decoded " + show(*got.instruction) + "\n     listing " + show(want));
        return false;
      }
    }
  }
  for (const auto& it : prog.items) {
    img.prog.pm[it.addr] = it.word;
    name_regs(img, it.text);
  }
  img.prog.pm[c.abi.ret_sync] = 0;
  return true;
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<std::pair<std::uint32_t, std::uint64_t>>> fixture;
  {
    std::ifstream in(dir + "/expected/v16/asm21k_words.tsv");
    std::string line;
    std::getline(in, line);
    if (line != "kernel\tpm_addr\tword\ttext") fail("bad or missing expected/v16/asm21k_words.tsv");
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::string k, pm, w;
      std::getline(ls, k, '\t'); std::getline(ls, pm, '\t'); std::getline(ls, w, '\t');
      fixture[k].push_back({static_cast<std::uint32_t>(std::stoul(pm, nullptr, 16)), std::stoull(w, nullptr, 16)});
    }
  }
  unsigned mode1_words = 0, nk = 0, nplain = 0;
  std::map<std::string, unsigned> diff16;
  for (const std::string& k : all_kernels()) {
    Compiled c, c16;
    if (!compile_kernel(c, k, 17)) { fail(k + ": " + c.why); continue; }
    if (!has_mode1(c.mk[0])) {
      // No RND32-dependent result (IR-SUBSET-V16.md §1): the unchanged text gives the
      // IR interpreter's results under 0x14FC.
      Image img;
      img.place = absolute_place(c.abi);
      if (!build_image(k, c, 0, sharc::emit_asm(*c.ck, c.mk[0]), 17, img, true)) continue;
      Rng rng(seed * 1000003u + fnv(k));
      const unsigned S = samples_of(k, c.abi);
      unsigned ran = 0;
      for (unsigned v = 0; v < nvec; ++v) {
        Words w(c.abi.flat_size(), 0);
        gen(k, c.abi, w, rng, v, true);
        bool ok = true;
        for (unsigned n = 0; n < S && ok; ++n) {
          if (n > 0) next_inputs(k, c.abi, w, rng, v, n);
          Words gold = w;
          if (!sharc::interpret(*c.ck, gold).in_domain) break;
          for (unsigned i7 = 0; i7 < 2 && ok; ++i7) {
            const Outcome r = run_one(k, c.abi, img, w, i7, true);
            if (r.error != v17::Error::ok || r.words != gold) {
              fail(k + " (no MODE1 sequence) v" + std::to_string(v) + ": differs from the IR interpreter under 0x14FC");
              ok = false;
            }
            ++ran;
          }
          w = gold;
        }
      }
      ++nplain;
      std::printf("%-12s no RND32-dependent result: unchanged text, %u runs under MODE1 0x14FC agree with the IR interpreter\n",
                  k.c_str(), ran);
      continue;
    }
    if (!compile_kernel(c16, k, 16, 0, 1)) { fail(k + ": " + c16.why); continue; }
    ++nk;
    const bool in_set = std::find(std::begin(kGolden), std::end(kGolden), k) != std::end(kGolden);
    if (in_set) {
      std::string src;
      if (!sharc::read_text_file(dir + "/expected/v16/" + k + ".s17", src) || !sharc::golden_text_equal(src, sharc::emit_asm(*c.ck, c.mk[0])))
        fail(k + ": expected/v16/" + k + ".s is missing or stale");
      if (read(dir + "/expected/v16/abi/" + k + ".abi") != abi16(k)) fail(k + ": expected/v16/abi/" + k + ".abi is stale");
      const lab::assembler::Program prog = lab::assembler::assemble(src, asmopt(c.abi, 17));
      const auto& rows = fixture[k];
      if (!prog.ok() || prog.items.size() != rows.size()) fail(k + ": asm21k fixture size differs from lab-asm --contract 17");
      for (std::size_t i = 0; prog.ok() && i < prog.items.size() && i < rows.size(); ++i) {
        if (prog.items[i].word != rows[i].second || prog.items[i].addr != rows[i].first)
          fail(k + ": `" + prog.items[i].text + "` asm21k and lab-asm --contract 17 words differ");
        const std::uint64_t top = prog.items[i].word >> 32;
        if (top == 0x117b || top == 0x107b || top == 0x140b) ++mode1_words;
      }
    }
    // the four option variants, each with its listing on the real decoder
    std::vector<Image> imgs(4);
    bool built = true;
    for (std::size_t o = 0; o < 4 && built; ++o) {
      imgs[o].place = absolute_place(c.abi);
      built = build_image(k, c, o, sharc::emit_asm(*c.ck, c.mk[o]), 17, imgs[o], true);
    }
    Image old;
    old.place = absolute_place(c16.abi);
    if (!built || !build_image(k, c16, 0, sharc::emit_asm(*c16.ck, c16.mk[0]), 16, old, false)) continue;
    Rng rng(seed * 1000003u + fnv(k));
    const unsigned S = samples_of(k, c.abi);
    unsigned ran = 0, differ = 0, refused = 0;
    std::uint64_t smin = ~0ull, smax = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      gen(k, c.abi, w, rng, v, true);
      Words w16 = w;
      bool ok = true, d16 = false;
      for (unsigned n = 0; n < S && ok; ++n) {
        if (n > 0) { next_inputs(k, c.abi, w, rng, v, n); for (std::size_t q = 0; q < w.size(); ++q) w16[q] = w[q]; }
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain) { ok = false; break; }
        const int nr = native(k, c.abi, nat);
        if (nr == 2) { ok = false; break; }
        for (unsigned i7 = 0; i7 < 2; ++i7)
          for (std::size_t o = 0; o < 4; ++o) {
            const Outcome r = run_one(k, c.abi, imgs[o], w, i7, true);
            if (r.error != v17::Error::ok) {
              fail(k + " v" + std::to_string(v) + " s" + std::to_string(n) + ": lab::v17 run error " +
                   std::to_string(static_cast<int>(r.error)) + " at " + hex(r.pc));
              ok = false;
              continue;
            }
            ++ran;
            smin = std::min(smin, r.steps);
            smax = std::max(smax, r.steps);
            Words lw = w;
            const sharc::ExecResult le = sharc::machine_execute(*c.ck, c.mk[o], lw, i7);
            if (!le.in_domain || le.steps != r.steps)
              fail(k + ": lane-local executor steps " + std::to_string(le.steps) + " vs lab::v17 " + std::to_string(r.steps) + " " + le.why);
            if (r.words != gold || (nr == 1 && nat != gold)) {
              for (std::size_t x = 0; x < gold.size(); ++x)
                if (r.words[x] != gold[x] || (nr == 1 && nat[x] != gold[x])) {
                  char b[200];
                  std::snprintf(b, sizeof b, "%s v%u s%u I7=%u option %zu word %zu lab::v17 %08x IR interpreter %08x native %08x",
                                k.c_str(), v, n, i7, o, x, r.words[x], gold[x], nr == 1 ? nat[x] : 0u);
                  fail(b);
                  break;
                }
              ok = false;
            }
          }
        // the contract 16 text (no MODE1 sequence) under 0x14FC
        if (!d16) {
          const Outcome r16 = run_one(k, c16.abi, old, w16, 0, false);
          if (r16.error != v17::Error::ok) { ++refused; d16 = true; }
          else if (r16.words != gold) d16 = true;
          else w16 = r16.words;
        }
        w = gold;
      }
      if (d16) ++differ;
    }
    diff16[k] = differ;
    std::printf("%-12s %3u words (lab-asm --contract 17%s, decoded by lab::v17), runs %u under MODE1 0x14FC (steps %llu..%llu); "
                "contract 16 text: %u/%u vectors differ (%u refused)\n",
                k.c_str(), c.mk[0].size, in_set ? ", == asm21k" : "", ran, static_cast<unsigned long long>(ran ? smin : 0),
                static_cast<unsigned long long>(smax), differ, nvec, refused);
    if (ran < nvec) fail(k + ": too few runs");
  }
  std::printf("float kernels %u, others %u; asm21k MODE1 words compared %u\n", nk, nplain, mode1_words);
  if (mode1_words < 3 * std::size(kGolden)) fail("too few MODE1 words in the asm21k fixture");
  if (!diff16.count("modesel") || diff16["modesel"] == 0) fail("modesel without the MODE1 sequence does not differ under 0x14FC");
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v16.emulator: OK");
  return 0;
}

std::string substitute(const std::string& text, const Place& p, std::string& err) {
  std::string out;
  std::istringstream in(text);
  static const std::regex ext(R"(^\.EXTERN ret_sync(, (input\d+|_out\d+|_priv))*;$)");
  static const std::regex sym(R"(\b(input\d+|_out\d+|_priv)\b( \+ (\d+))?)");
  for (std::string line; std::getline(in, line);) {
    if (line.rfind(".EXTERN", 0) == 0) {
      if (!std::regex_match(line, ext)) err = "bad .EXTERN line: " + line;
      out += ".EXTERN ret_sync;\n";
      continue;
    }
    if (line.rfind("/*", 0) == 0 || line.rfind(" *", 0) == 0) { out += line + "\n"; continue; }
    std::string code = line.substr(0, line.find("/*"));
    const std::string rest = line.substr(code.size());
    std::string res;
    std::size_t last = 0;
    for (auto it = std::sregex_iterator(code.begin(), code.end(), sym); it != std::sregex_iterator(); ++it) {
      const auto& m = *it;
      res += code.substr(last, static_cast<std::size_t>(m.position()) - last);
      auto f = p.sym.find(m[1].str());
      if (f == p.sym.end()) { err = "unplaced symbol " + m[1].str(); return {}; }
      std::uint32_t a = f->second;
      if (m[3].matched) a += static_cast<std::uint32_t>(std::stoul(m[3].str()));
      res += hex(a);
      last = static_cast<std::size_t>(m.position() + m.length());
    }
    res += code.substr(last);
    out += res + rest + "\n";
  }
  return out;
}

int module_mode(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  unsigned nk = 0, refused = 0;
  for (const std::string& k : all_kernels()) {
    Compiled c;
    if (!compile_kernel(c, k, 17, 0, 1)) { fail(k + ": " + c.why); continue; }
    if (!has_mode1(c.mk[0])) continue;
    std::string why;
    auto mtext = sharc::emit_module_asm(*c.ck, c.mk[0], why);
    const bool in_set = std::find(std::begin(kGolden), std::end(kGolden), k) != std::end(kGolden);
    if (in_set) {
      std::string text;
      if (!mtext || !sharc::read_text_file(dir + "/expected/v16/module/" + k + ".s17", text) || !sharc::golden_text_equal(text, *mtext))
        fail(k + ": expected/v16/module/" + k + ".s17 is missing or stale");
    }
    if (!mtext) { ++refused; continue; }
    if (mtext->find("DM(_priv") == std::string::npos || mtext->find(") = MODE1;") == std::string::npos)
      fail(k + ": the module text has no _priv MODE1 save word");
    ++nk;
    Image img;
    img.place = module_place(c.abi, sharc::module_layout(c.abi));
    std::string serr;
    const std::string t = substitute(*mtext, img.place, serr);
    if (!serr.empty()) { fail(k + ": " + serr); continue; }
    if (!build_image(k, c, 0, t, 17, img, false)) continue;
    Rng rng(seed * 1000003u + fnv(k));
    const unsigned S = samples_of(k, c.abi);
    unsigned ran = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      gen(k, c.abi, w, rng, v, true);
      bool ok = true;
      for (unsigned n = 0; n < S && ok; ++n) {
        if (n > 0) next_inputs(k, c.abi, w, rng, v, n);
        Words gold = w;
        if (!sharc::interpret(*c.ck, gold).in_domain) break;
        for (unsigned i7 = 0; i7 < 2; ++i7) {
          const Outcome r = run_one(k, c.abi, img, w, i7, true);
          if (r.error != v17::Error::ok) { fail(k + " module: run error " + std::to_string(static_cast<int>(r.error))); ok = false; break; }
          ++ran;
          if (r.words != gold) { fail(k + " module v" + std::to_string(v) + ": differs from the IR interpreter"); ok = false; break; }
        }
        w = gold;
      }
    }
    std::printf("%-12s module: %u runs on lab::v17 under 0x14FC agree with the IR interpreter, MODE1 restored\n", k.c_str(), ran);
    if (ran < nvec) fail(k + ": too few module runs");
  }
  std::printf("float kernels with a module text: %u (no relocatable form: %u)\n", nk, refused);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v16.module: OK");
  return 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: %s golden|negative|emulator|module <seed> <n>\n", argv[0]); return 1; }
  const std::string mode = argv[1];
  const std::uint64_t seed = std::strtoull(argv[2], nullptr, 10);
  const unsigned n = static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10));
  if (mode == "golden") return golden(seed, n);
  if (mode == "negative") return negative();
#ifdef LS_V16_EMULATOR
  if (mode == "emulator") return emulator(seed, n);
  if (mode == "module") return module_mode(seed, n);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
