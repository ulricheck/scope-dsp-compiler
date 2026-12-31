// IR-SUBSET-V18.md tests of sharc-kc (`table[i]` with a run-time index that
// is proven to lie in the table). The kernels are in tables/ (C source,
// clang-18 .ll, .abi) and are compiled with --contract 17.
//
//   llvm_sharc_v18_test golden <seed> <vectors>
//     llvm_sharc.v18.golden: the IR interpreter, native C (GCC 13) and the
//     lane-local executor (four option sets, I7 = 0/1) agree bit for bit on
//     seeded multi-sample inputs, with index sources over the whole i32 range
//     (the extremes, -1, N - 1, N, every residue); every data-dependent access
//     is a Type 3 premodify DM(Mm, Ia); the goldens expected/v18/<k>.s17 and
//     module/<k>.s17 match. IR cases: every accepted proof form (mask, lshr,
//     umin, smin/smax clamp, mul of a clamp, zext of a narrow field, a
//     dominating unsigned compare, two dominating signed compares, a state
//     table store) compiles and agrees with the IR interpreter for every index
//     source value of a seeded list including the bounds.
//
//   llvm_sharc_v18_test negative 0 0
//     llvm_sharc.v18.negative: every unproven index is refused with a message
//     naming the missing bound: an off-by-one mask, a mask too wide for N, a
//     signed compare without a lower bound, a lower bound only, a compare on
//     the wrong edge, a compare of another value, a clamp without its upper
//     bound, lshr by too little, a mul that may wrap, urem (no divider), an
//     add that leaves the range, no local area for the transfer word, a store
//     into a param_array.
//
//   llvm_sharc_v18_test emulator <seed> <vectors>
//     llvm_sharc.v18.emulator: lab-asm --contract 17 words decode with the real
//     lab::v17::decode to the listing and run on lab::v17::run under MODE1
//     0x14FC, bit-exact against the IR interpreter and native C, steps equal
//     to the lane-local executor, MODE1 restored, only outputs, state, state
//     arrays and private words changed. The asm21k words
//     (expected/v18/asm21k_words.tsv) equal the lab-asm words.
//
//   llvm_sharc_v18_test module <seed> <vectors>
//     llvm_sharc.v18.module: the --module texts with their private words
//     (the tables) placed at an odd _priv base run on lab::v17 with the IR
//     interpreter's results.
#include <array>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <fstream>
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
#include "v8_inputs.hpp"
#ifdef LS_V18_EMULATOR
#include "lab/contract_v17.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk18 { bool native_v18(const std::string&, std::vector<std::uint32_t>&); }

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

const char* const kKernels[] = {"ptable", "seq3", "chordstep"};
constexpr std::uint32_t kPulsar2 = 0x000014FCu;
constexpr unsigned kSamples = 24;

struct Compiled {
  sharc::Abi abi;
  std::unique_ptr<llvm::LLVMContext> ctx;
  std::unique_ptr<llvm::Module> mod;
  std::optional<sharc::CheckedKernel> ck;
  std::vector<sharc::MachineKernel> mk;  // [0] default, then --abs-branches, --no-multifunction, --no-short-branches
  std::string why;
};

bool compile_text(Compiled& c, const std::string& abi_text, const std::string& ir, bool from_file, int variants = 4) {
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
    opt.contract = 17;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto m = sharc::compile(*c.ck, diags, opt)) c.mk.push_back(*m);
  }
  if (c.mk.size() != static_cast<std::size_t>(variants)) {
    c.why.clear();
    for (const auto& d : diags) c.why += (c.why.empty() ? "" : " | ") + d.message;
    if (c.why.empty()) c.why = "does not compile";
    return false;
  }
  return true;
}
std::string abi_text(const std::string& k) { return read(std::string(LS_DIR) + "/tables/" + k + ".abi"); }
bool compile_kernel(Compiled& c, const std::string& k, int variants = 4) {
  return compile_text(c, abi_text(k), std::string(LS_DIR) + "/tables/" + k + ".ll", true, variants);
}

// ------------------------------------------------------------------ inputs
std::uint32_t edge_i32(Rng& r, unsigned v, std::int64_t n) {
  const std::int64_t e[] = {0, 1, n - 1, n, n + 1, -1, -2, INT32_MIN, INT32_MAX, 0x7FFFFFF0, -n, 2 * n, 0x10000, 255, 256};
  if (v < std::size(e)) return static_cast<std::uint32_t>(static_cast<std::int32_t>(e[v]));
  switch (r.u32() % 4u) {
    case 0: return r.u32();
    case 1: return static_cast<std::uint32_t>(static_cast<std::int32_t>(r.u32() % static_cast<std::uint32_t>(3 * n)) - static_cast<std::int32_t>(n));
    default: return r.u32() % static_cast<std::uint32_t>(n);
  }
}
void fresh(const sharc::Abi& abi, const std::string& k, Words& w, Rng& r, unsigned v) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t n = s.kind == sharc::SlotKind::param_array || s.kind == sharc::SlotKind::state_array ? s.len : 1u;
    for (std::uint32_t e = 0; e < n; ++e) {
      if (s.type == sharc::Scalar::f32) w[o + e] = W(r.normal_f32());
      else w[o + e] = s.kind == sharc::SlotKind::param_array ? r.u32() % 128u : r.u32();
    }
  }
  if (k == "ptable") w[16] = edge_i32(r, v, 16);
  if (k == "seq3") {
    w[2] = r.u32() % 3u == 0 ? 1u : 0u;
    w[19] = v < 4 ? std::array<std::uint32_t, 4>{0u, 7u, 0x7FFFFFFFu, 0x7FFFFFF9u}[v] : r.u32() & 0x7FFFFFFFu;
    w[20] = W(r.u32() % 2u ? 1.0f : 0.0f);
  }
  if (k == "chordstep") {
    w[12] = edge_i32(r, v, 4);
    w[13] = edge_i32(r, v + 3, 12);
    w[14] = r.u32() % 48u;
  }
}
void step_inputs(const std::string& k, Words& w, Rng& r, unsigned v, unsigned n) {
  if (k == "ptable") {
    w[16] = edge_i32(r, v * 7 + n, 16);
    w[17] = W(r.normal_f32());
  } else if (k == "seq3") {
    w[0] = W(r.u32() % 2u ? 1.0f : 0.0f);
    w[1] = W(r.normal_f32());
    if (r.u32() % 4u == 0) w[2] = r.u32() % 2u;
  } else {
    w[12] = edge_i32(r, v * 5 + n, 4);
    w[13] = edge_i32(r, v * 3 + n, 12);
  }
}
bool is_input(const sharc::Slot& s) {
  return s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param || s.kind == sharc::SlotKind::param_array;
}
void copy_inputs(const sharc::Abi& abi, const Words& from, Words& to) {
  for (const sharc::Slot& s : abi.slots)
    if (is_input(s))
      for (std::uint32_t e = 0; e < (s.kind == sharc::SlotKind::param_array ? s.len : 1u); ++e)
        to[abi.flat(s.arg) + e] = from[abi.flat(s.arg) + e];
}

unsigned premodify(const sharc::MachineKernel& mk) {
  unsigned n = 0;
  for (const sharc::MInst& m : mk.code) n += m.op == sharc::MOp::load_mpre || m.op == sharc::MOp::store_mpre;
  return n;
}

// IR cases: a one-function kernel over a 16-word (or 12-word) param_array.
struct IrCase { const char* name; unsigned n; const char* body; const char* want; };
std::string ir_abi(unsigned n, bool local = true) {
  return "kernel t\nslot 0 tab param_array i32 0xC000 " + std::to_string(n) +
         "\nslot 1 x param i32 0xC300\nslot 2 o sync_out i32 0xC104\n" + (local ? "local 0xC3E0 1\n" : "");
}
std::string ir_fn(const char* body) {
  return std::string("declare i32 @llvm.smax.i32(i32, i32)\ndeclare i32 @llvm.smin.i32(i32, i32)\n"
                     "declare i32 @llvm.umin.i32(i32, i32)\n"
                     "define void @t(ptr %tab, ptr %xp, ptr %o) {\nentry:\n  %x = load i32, ptr %xp\n") +
         body + "}\n";
}
const IrCase kAccepted[] = {
    {"mask", 16, "  %i = and i32 %x, 15\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                 "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n", ""},
    {"mask_small", 12, "  %i = and i32 %x, 7\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                       "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n", ""},
    {"lshr", 16, "  %i = lshr i32 %x, 28\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                 "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n", ""},
    {"umin", 12, "  %i = call i32 @llvm.umin.i32(i32 %x, i32 11)\n  %z = zext i32 %i to i64\n"
                 "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n", ""},
    {"clamp", 12, "  %a = call i32 @llvm.smax.i32(i32 %x, i32 0)\n  %i = call i32 @llvm.smin.i32(i32 %a, i32 11)\n"
                  "  %z = sext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n"
                  "  store i32 %v, ptr %o\n  ret void\n", ""},
    {"field", 16, "  %t = trunc i32 %x to i4\n  %i = zext i4 %t to i32\n  %z = zext i32 %i to i64\n"
                  "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n", ""},
    {"branch_ult", 12, "  %c = icmp ult i32 %x, 12\n  br i1 %c, label %in, label %out\nin:\n  %z = zext i32 %x to i64\n"
                       "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  br label %out\nout:\n"
                       "  %r = phi i32 [ %v, %in ], [ -1, %entry ]\n  store i32 %r, ptr %o\n  ret void\n", ""},
    {"branch_signed", 12, "  %c = icmp slt i32 %x, 0\n  br i1 %c, label %out, label %b\nb:\n  %d = icmp sgt i32 %x, 11\n"
                          "  br i1 %d, label %out, label %in\nin:\n  %z = sext i32 %x to i64\n"
                          "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  br label %out\nout:\n"
                          "  %r = phi i32 [ %v, %in ], [ -1, %entry ], [ -2, %b ]\n  store i32 %r, ptr %o\n  ret void\n", ""},
    {"offsets", 12, "  %a = call i32 @llvm.smax.i32(i32 %x, i32 0)\n  %c = call i32 @llvm.smin.i32(i32 %a, i32 3)\n"
                    "  %i = mul i32 %c, 3\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                    "  %v = load i32, ptr %p\n  %q = getelementptr inbounds i32, ptr %p, i64 2\n  %u = load i32, ptr %q\n"
                    "  %s = add i32 %v, %u\n  store i32 %s, ptr %o\n  ret void\n", ""},
};
const IrCase kRefused[] = {
    {"mask_off_by_one", 16, "  %i = and i32 %x, 16\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                            "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n",
     "the upper bound 16 is >= N = 16"},
    {"mask_not_pow2", 12, "  %i = and i32 %x, 15\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                          "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n",
     "the upper bound 15 is >= N = 12"},
    {"no_bound", 16, "  %z = sext i32 %x to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n"
                     "  store i32 %v, ptr %o\n  ret void\n",
     "missing upper bound"},
    {"signed_no_lower", 12, "  %c = icmp slt i32 %x, 12\n  br i1 %c, label %in, label %out\nin:\n  %z = sext i32 %x to i64\n"
                            "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  br label %out\nout:\n"
                            "  %r = phi i32 [ %v, %in ], [ -1, %entry ]\n  store i32 %r, ptr %o\n  ret void\n",
     "missing lower bound: a signed index needs i >= 0"},
    {"lower_only", 12, "  %c = icmp sge i32 %x, 0\n  br i1 %c, label %in, label %out\nin:\n  %z = sext i32 %x to i64\n"
                       "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  br label %out\nout:\n"
                       "  %r = phi i32 [ %v, %in ], [ -1, %entry ]\n  store i32 %r, ptr %o\n  ret void\n",
     "missing upper bound"},
    {"wrong_edge", 12, "  %c = icmp ult i32 %x, 12\n  br i1 %c, label %out, label %in\nin:\n  %z = zext i32 %x to i64\n"
                       "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  br label %out\nout:\n"
                       "  %r = phi i32 [ %v, %in ], [ -1, %entry ]\n  store i32 %r, ptr %o\n  ret void\n",
     "missing upper bound"},
    {"other_value", 12, "  %y = add i32 %x, 1\n  %c = icmp ult i32 %y, 12\n  br i1 %c, label %in, label %out\nin:\n"
                        "  %z = zext i32 %x to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n"
                        "  br label %out\nout:\n  %r = phi i32 [ %v, %in ], [ -1, %entry ]\n  store i32 %r, ptr %o\n  ret void\n",
     "missing upper bound"},
    {"clamp_low_only", 12, "  %i = call i32 @llvm.smax.i32(i32 %x, i32 0)\n  %z = zext i32 %i to i64\n"
                           "  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n",
     "missing upper bound"},
    {"lshr_short", 16, "  %i = lshr i32 %x, 27\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                       "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n",
     "the upper bound 31 is >= N = 16"},
    {"mul_wrap", 12, "  %i = mul i32 %x, 3\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                     "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n",
     "missing upper bound"},
    {"offset_out", 12, "  %i = and i32 %x, 7\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                       "  %q = getelementptr inbounds i32, ptr %p, i64 5\n  %v = load i32, ptr %q\n  store i32 %v, ptr %o\n  ret void\n",
     "the upper bound 12 is >= N = 12"},
    {"urem", 12, "  %i = urem i32 %x, 12\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                 "  %v = load i32, ptr %p\n  store i32 %v, ptr %o\n  ret void\n",
     "opcode 'urem' is outside the supported IR subset"},
};

// ------------------------------------------------------------------ golden
int golden(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  for (const char* kp : kKernels) {
    const std::string k = kp;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const std::string text = sharc::emit_asm(*c.ck, c.mk[0]);
    std::string why;
    const auto mtext = sharc::emit_module_asm(*c.ck, c.mk[0], why);
    if (!mtext) { fail(k + ": no module text: " + why); continue; }
    if (!sharc::golden_text_equal(read(dir + "/expected/v18/" + k + ".s17"), text))
      fail(k + ": expected/v18/" + k + ".s17 is missing or stale");
    if (!sharc::golden_text_equal(read(dir + "/expected/v18/module/" + k + ".s17"), *mtext))
      fail(k + ": expected/v18/module/" + k + ".s17 is missing or stale");
    Rng rng(seed * 1000003u + std::hash<std::string>{}(k));
    unsigned ok_vec = 0, out = 0, samples = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      fresh(c.abi, k, w, rng, v);
      std::vector<Words> e(8, w);
      bool ok = true;
      for (unsigned n = 0; n < kSamples && ok; ++n) {
        if (n > 0) {
          step_inputs(k, w, rng, v, n);
          for (Words& ew : e) copy_inputs(c.abi, w, ew);
        }
        Words gold = w, nat = w;
        const sharc::ExecResult ri = sharc::interpret(*c.ck, gold);
        if (!ri.in_domain) {
          if (ri.why.find("bounds") != std::string::npos) fail(k + ": the IR interpreter sees an out-of-bounds access: " + ri.why);
          ++out;
          ok = false;
          break;
        }
        if (!hostk18::native_v18(k, nat) || nat != gold) { fail(k + ": native C != IR interpreter, vector " + std::to_string(v)); ok = false; break; }
        for (std::size_t o = 0; o < e.size(); ++o) {
          const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o / 2], e[o], static_cast<unsigned>(o % 2));
          if (!r.in_domain || e[o] != gold) {
            fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 " + std::to_string(o % 2) +
                 ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why);
            ok = false;
            break;
          }
        }
        ++samples;
        w = gold;
      }
      if (ok) ++ok_vec;
    }
    std::printf("%-10s %3u instructions, %u premodify table accesses; %u/%u vectors x %u samples agree (IR interpreter, "
                "native C, executor x8), %u out of domain\n",
                k.c_str(), c.mk[0].size, premodify(c.mk[0]), ok_vec, nvec, kSamples, out);
    if (premodify(c.mk[0]) == 0) fail(k + ": no premodify table access");
    if (ok_vec < nvec * 3 / 4) fail(k + ": fewer than three quarters of the vectors in the domain");
  }
  // IR cases: every accepted proof form, all index source values of the list
  for (const IrCase& t : kAccepted) {
    Compiled c;
    if (!compile_text(c, ir_abi(t.n), ir_fn(t.body), false)) { fail(std::string(t.name) + ": refused: " + c.why); continue; }
    Rng rng(seed + std::hash<std::string>{}(t.name));
    unsigned runs = 0;
    for (unsigned v = 0; v < 160; ++v) {
      Words w(c.abi.flat_size(), 0);
      for (unsigned e = 0; e < t.n; ++e) w[e] = 1000u + e * 7u;
      w[t.n] = edge_i32(rng, v, t.n);
      Words gold = w;
      const sharc::ExecResult ri = sharc::interpret(*c.ck, gold);
      if (!ri.in_domain) { fail(std::string(t.name) + ": IR interpreter: " + ri.why); break; }
      for (std::size_t o = 0; o < 8; ++o) {
        Words x = w;
        const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o / 2], x, static_cast<unsigned>(o % 2));
        ++runs;
        if (!r.in_domain || x != gold) { fail(std::string(t.name) + ": executor differs for x = " + hex(w[t.n]) + ": " + r.why); break; }
      }
    }
    std::printf("ir %-14s accepted (N = %2u): %u runs agree with the IR interpreter, %u premodify accesses\n", t.name, t.n,
                runs, premodify(c.mk[0]));
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v18.golden: OK");
  return 0;
}

// ---------------------------------------------------------------- negative
int negative() {
  for (const IrCase& t : kRefused) {
    Compiled c;
    if (compile_text(c, ir_abi(t.n), ir_fn(t.body), false, 1)) { fail(std::string(t.name) + ": accepted"); continue; }
    if (c.why.find(t.want) == std::string::npos) fail(std::string(t.name) + ": unexpected diagnostic: " + c.why);
    const std::size_t at = c.why.find("nor a proven");
    std::printf("ir %-16s refused: %s\n", t.name, (at == std::string::npos ? c.why : c.why.substr(at)).substr(0, 230).c_str());
  }
  {  // no local area: the transfer word has nowhere to go
    Compiled c;
    if (compile_text(c, ir_abi(16, false), ir_fn(kAccepted[0].body), false, 1)) fail("no local area: accepted");
    else if (c.why.find("add `local <DM address> 1`") == std::string::npos) fail("no local area: unexpected: " + c.why);
    std::printf("ir %-16s refused: %s\n", "no_local_area", c.why.substr(0, 200).c_str());
  }
  {  // a store into a param_array at a proven index is still a store into a read-only slot
    Compiled c;
    const char* body = "  %i = and i32 %x, 15\n  %z = zext i32 %i to i64\n  %p = getelementptr inbounds i32, ptr %tab, i64 %z\n"
                       "  store i32 1, ptr %p\n  store i32 0, ptr %o\n  ret void\n";
    if (compile_text(c, ir_abi(16), ir_fn(body), false, 1)) fail("param_array store: accepted");
    else if (c.why.find("is param_array (read-only)") == std::string::npos) fail("param_array store: unexpected: " + c.why);
    std::printf("ir %-16s refused: %s\n", "param_store", c.why.substr(0, 200).c_str());
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v18.negative: OK");
  return 0;
}

#ifdef LS_V18_EMULATOR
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

struct Place {
  std::string name;
  std::vector<std::uint32_t> addr;
  std::vector<v17::Region> regions;
  std::map<std::string, std::uint32_t> sym;
  bool module = false;
  std::set<std::uint32_t> scratch;  // words a run may change besides outputs and state
};

Place absolute_place(const sharc::Abi& abi) {
  Place p;
  p.name = "absolute";
  for (const sharc::Slot& s : abi.slots) p.addr.push_back(s.addr);
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  if (abi.has_mode1save) p.scratch.insert(abi.mode1save);
  for (std::uint32_t e = 0; e < abi.local_len; ++e) p.scratch.insert(abi.local_addr + e);
  return p;
}

Place module_place(const sharc::Abi& abi, const sharc::ModuleLayout& lay) {
  Place p;
  p.name = "module";
  p.module = true;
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
    m.l[r] = r == 7 ? 0u : 0x30u + r;  // junk L: premodify ignores L (DOMAIN_V9 A9-1)
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  m.mode1 = kPulsar2;
  m.status.sv = true;
  m.status.sz = false;
  m.unknown.sz = true;
  m.status.az = m.status.an = true;
  m.pc = abi.code_base;
  m.regions = p.regions;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    switch (s.kind) {
      case sharc::SlotKind::param:
        if (!p.module) { m.dm[a] = w[o]; break; }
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
      default: break;
    }
  }
  for (std::uint32_t x : p.scratch) m.dm[x] = 0x5C7A0000u + (x & 0xFFFFu);
  return m;
}

void read_back(const v17::Machine& m, const sharc::Abi& abi, const Place& p, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(a + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(a);
    if (s.kind == sharc::SlotKind::state_array)
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = m.dm.at(a + e);
  }
}

struct Outcome { v17::Error error = v17::Error::ok; std::uint64_t steps = 0; Words words; };

Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7) {
  Outcome o;
  v17::Machine m = machine_for(img, abi, w, i7);
  const v17::Machine before = m;
  const v17::RunResult rr = v17::run(m, abi.ret_sync, 1u << 20);
  o.error = rr.error;
  o.steps = rr.steps;
  if (rr.error != v17::Error::ok) return o;
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  const std::string where = k + " " + img.place.name + " I7=" + std::to_string(i7);
  if (m.mode1 != kPulsar2 || m.mode1_settling) fail(where + ": MODE1 not restored to 0x14FC");
  if (!m.pc_stack.empty() || !m.loop_stack.empty() || m.pending_slots != 0) fail(where + ": stacks or delay slots pending");
  std::set<std::uint32_t> ch = img.place.scratch;
  for (const sharc::Slot& s : abi.slots) {
    const std::uint32_t a = img.place.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) ch.insert(a + i7);
    if (s.kind == sharc::SlotKind::state) ch.insert(a);
    if (s.kind == sharc::SlotKind::state_array)
      for (std::uint32_t e = 0; e < s.len; ++e) ch.insert(a + e);
  }
  if (m.dm.size() != before.dm.size()) fail(where + ": DM words created outside the slots");
  for (const auto& [a, x] : before.dm)
    if (!ch.count(a) && m.dm.at(a) != x) fail(where + ": DM word " + hex(a) + " changed");
  for (unsigned r = 0; r < 16; ++r)
    if (!img.named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(where + ": unnamed R" + std::to_string(r) + " changed");
  if (m.pm != before.pm) fail(where + ": PM changed");
  return o;
}

lab::assembler::Options asmopt(const sharc::Abi& abi) {
  lab::assembler::Options opt;
  opt.frame.base = abi.code_base;
  opt.frame.externs = {{"ret_sync", abi.ret_sync}};
  opt.contract = 17;
  return opt;
}

bool build_image(const std::string& k, const Compiled& c, std::size_t variant, const std::string& text, Image& img,
                 bool check_listing) {
  const lab::assembler::Program prog = lab::assembler::assemble(text, asmopt(c.abi));
  if (!prog.ok()) { fail(k + ": lab-asm --contract 17 rejects the text: " + prog.errors[0].message); return false; }
  if (check_listing) {
    const auto lst = sharc::logical_listing7(*c.ck, c.mk[variant]);
    if (lst.size() != prog.items.size()) { fail(k + ": listing size differs from the lab-asm words"); return false; }
    for (std::size_t i = 0; i < lst.size(); ++i) {
      v17::Instruction want;
      std::string why;
      if (!to_v17(lst[i], want, why)) { fail(k + ": " + why); return false; }
      const v17::Decoded got = v17::decode(prog.items[i].word);
      if (got.error != v17::Error::ok || !got.instruction || prog.items[i].addr != lst[i].pm || !(*got.instruction == want)) {
        fail(k + ": `" + prog.items[i].text + "` does not decode to the listing");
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
    std::ifstream in(dir + "/expected/v18/asm21k_words.tsv");
    std::string line;
    std::getline(in, line);
    if (line != "kernel\tpm_addr\tword\ttext") fail("bad or missing expected/v18/asm21k_words.tsv");
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::string k, pm, w;
      std::getline(ls, k, '\t'); std::getline(ls, pm, '\t'); std::getline(ls, w, '\t');
      fixture[k].push_back({static_cast<std::uint32_t>(std::stoul(pm, nullptr, 16)), std::stoull(w, nullptr, 16)});
    }
  }
  for (const char* kp : kKernels) {
    const std::string k = kp;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    unsigned t3 = 0;
    {
      const std::string src = read(dir + "/expected/v18/" + k + ".s17");
      const lab::assembler::Program prog = lab::assembler::assemble(src, asmopt(c.abi));
      const auto& rows = fixture[k];
      if (!prog.ok() || prog.items.size() != rows.size()) fail(k + ": asm21k fixture size differs from lab-asm --contract 17");
      for (std::size_t i = 0; prog.ok() && i < prog.items.size() && i < rows.size(); ++i) {
        if (prog.items[i].word != rows[i].second || prog.items[i].addr != rows[i].first)
          fail(k + ": `" + prog.items[i].text + "` asm21k and lab-asm words differ");
        if (prog.items[i].text.find("DM(M") != std::string::npos) ++t3;
      }
    }
    std::vector<Image> imgs(4);
    bool built = true;
    for (std::size_t o = 0; o < 4 && built; ++o) {
      imgs[o].place = absolute_place(c.abi);
      built = build_image(k, c, o, sharc::emit_asm(*c.ck, c.mk[o]), imgs[o], true);
    }
    if (!built) continue;
    Rng rng(seed * 1000003u + std::hash<std::string>{}(k) + 18u);
    unsigned runs = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      fresh(c.abi, k, w, rng, v);
      bool ok = true;
      for (unsigned n = 0; n < kSamples && ok; ++n) {
        if (n > 0) step_inputs(k, w, rng, v, n);
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain) break;
        hostk18::native_v18(k, nat);
        for (unsigned i7 = 0; i7 < 2 && ok; ++i7)
          for (std::size_t o = 0; o < 4 && ok; ++o) {
            const Outcome r = run_one(k, c.abi, imgs[o], w, i7);
            ++runs;
            Words lw = w;
            const sharc::ExecResult le = sharc::machine_execute(*c.ck, c.mk[o], lw, i7);
            if (r.error != v17::Error::ok || r.words != gold || nat != gold || !le.in_domain || le.steps != r.steps) {
              fail(k + " v" + std::to_string(v) + " s" + std::to_string(n) + " option " + std::to_string(o) +
                   ": lab::v17 differs from the IR interpreter / native C / executor steps (error " +
                   std::to_string(static_cast<int>(r.error)) + ")");
              ok = false;
            }
          }
        w = gold;
      }
    }
    std::printf("%-10s %3u words (lab-asm --contract 17 == asm21k, %u Type 3 premodify), %u runs on lab::v17 under MODE1 "
                "0x14FC agree with the IR interpreter and native C\n",
                k.c_str(), c.mk[0].size, t3, runs);
    if (runs < nvec * 8) fail(k + ": too few runs");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v18.emulator: OK");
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
  for (const char* kp : kKernels) {
    const std::string k = kp;
    Compiled c;
    if (!compile_kernel(c, k, 1)) { fail(k + ": " + c.why); continue; }
    std::string why;
    const auto mtext = sharc::emit_module_asm(*c.ck, c.mk[0], why);
    if (!mtext) { fail(k + ": no module text: " + why); continue; }
    Image img;
    img.place = module_place(c.abi, sharc::module_layout(c.abi));
    std::string serr;
    const std::string t = substitute(*mtext, img.place, serr);
    if (!serr.empty()) { fail(k + ": " + serr); continue; }
    if (!build_image(k, c, 0, t, img, false)) continue;
    Rng rng(seed * 1000003u + std::hash<std::string>{}(k) + 99u);
    unsigned ran = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      fresh(c.abi, k, w, rng, v);
      for (unsigned n = 0; n < kSamples; ++n) {
        if (n > 0) step_inputs(k, w, rng, v, n);
        Words gold = w;
        if (!sharc::interpret(*c.ck, gold).in_domain) break;
        const unsigned i7 = n % 2;
        const Outcome r = run_one(k, c.abi, img, w, i7);
        ++ran;
        if (r.error != v17::Error::ok || r.words != gold) { fail(k + " module v" + std::to_string(v) + ": differs"); break; }
        w = gold;
      }
    }
    std::printf("%-10s module: %u samples on lab::v17 (tables as private words at _priv = 0xD601, I7 alternating) agree "
                "with the IR interpreter\n",
                k.c_str(), ran);
    if (ran < nvec * 10) fail(k + ": too few module runs");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v18.module: OK");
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
#ifdef LS_V18_EMULATOR
  if (mode == "emulator") return emulator(seed, n);
  if (mode == "module") return module_mode(seed, n);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
