// IR-SUBSET-V14.md tests of sharc-kc (single-bit tests lowered to BTST + IF
// SZ / IF NOT SZ, contract v0.16). One program, four modes:
//
//   llvm_sharc_v14_test golden <seed> <vectors>
//     llvm_sharc.v14.golden: for the V14 kernels (bitgate, trigmask, bitrev,
//     clkdiv2n, and the V12 kernel step_seq), compiled with --contract 16, the
//     LLVM IR interpreter, the native C build (GCC 13, tests/host_kernels14.cpp)
//     and the lane-local executor (I7 = 0/1, four option variants) agree bit
//     for bit on seeded vectors, states carried over 24 samples. The executor
//     models sz as unknown at entry and after every shifter op other than
//     BTST (DOMAIN_V16 §3), so reading SZ anywhere else fails the run. Every
//     variant must use BTST, pass the SZ rule (sz_rule_violation), and the
//     default compile (contract 15) of each kernel must agree as well. Also
//     hand-written IR cases: bit 31 and bit 0 as `and` constants, a branch
//     on a bit, the lshr form with a constant and a variable position, an
//     unmasked variable position (poison for n >= 32: those vectors are out
//     of the domain), a bit test read as a value, by two selects and a
//     branch, a v0.8 compute folded under IF NOT SZ, and an `and` that is
//     also used as a value.
//
//   llvm_sharc_v14_test negative <seed> <n>
//     llvm_sharc.v14.negative: the SZ rule refuses an sz writer (LSHIFT,
//     FEXT) between a BTST and its reader, a reader after a label, a reader
//     after COMP, a reader with no BTST, a reader behind a conditional jump
//     and a DO that terminates on SZ, and accepts the emitted shapes. A loop
//     that exits on a bit test is not a DO loop (refused by the checker). With
//     the lanes' libraries: lab-asm --contract 16 refuses DO ... UNTIL SZ /
//     NOT SZ; lab::v16::decode refuses a Type 13 word with TERM 8 or 24 and
//     lab::v16::execute a do_until with cond sz / not_sz; the real lab::v16
//     machine stops with unsupported_state (state unchanged) on BTST, LSHIFT,
//     IF SZ and on IF SZ with sz unknown at entry, and runs the good shapes.
//
//   llvm_sharc_v14_test emulator <seed> <vectors>
//     llvm_sharc.v14.emulator: the asm21k words of the V14 kernels
//     (expected/asm21k_words_v14.tsv, route-2 build) equal the lab-asm
//     --contract 16 words of expected/v14/<k>.s, decode with the real
//     lab::v16::decode to sharc-kc's listing and run on the real lab::v16::run
//     (I7 = 0/1, junk in every register and flag, sz unknown at entry)
//     bit-exactly against the IR interpreter and native C, with steps equal to
//     the lane-local executor's, empty stacks, unchanged unnamed registers and
//     no DM change outside the outputs and the state words. The IR cases run
//     there too (lab-asm words).
//
//   llvm_sharc_v14_test module <seed> <vectors>
//     llvm_sharc.v14.module: sharc-kc --contract 16 --module of the V14
//     kernels equals expected/v14/module/<k>.s; the absolute image and two
//     placements of pads, outputs and _priv are assembled with lab-asm
//     --contract 16 and run on lab::v16 bit-exactly against the IR
//     interpreter, with the same steps and steps <= the syncCycles of
//     expected/v14/cycles.tsv.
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
#include "v14_inputs.hpp"
#ifdef LS_V14_EMULATOR
#include "lab/contract_v16.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk14 {
bool native_v14(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk14

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 40) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"bitgate", "trigmask", "bitrev", "clkdiv2n", "step_seq"};
constexpr unsigned kSamples = 24;

struct Compiled {
  sharc::Abi abi;
  std::unique_ptr<llvm::LLVMContext> ctx;
  std::unique_ptr<llvm::Module> mod;
  std::optional<sharc::CheckedKernel> ck;
  std::vector<sharc::MachineKernel> mk;  // [0] default, then --abs-branches, --no-multifunction, --no-short-branches
  std::string why;
};

bool compile_text(Compiled& c, const std::string& abi_text, const std::string& ir, bool from_file, unsigned contract = 16) {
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
    opt.contract = contract;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto m = sharc::compile(*c.ck, diags, opt)) c.mk.push_back(*m);
  }
  if (c.mk.size() != 4) { c.why = diags.empty() ? "does not compile" : diags[0].message; return false; }
  return true;
}

std::string read(const std::string& path) {
  std::string t;
  sharc::read_text_file(path, t);
  return t;
}

bool compile_kernel(Compiled& c, const std::string& k, unsigned contract = 16) {
  const std::string dir = LS_DIR;
  const std::string text = read(dir + "/abi/" + k + ".abi");
  if (text.empty()) { c.why = "no abi"; return false; }
  return compile_text(c, text, dir + "/kernels/" + k + ".ll", true, contract);
}

std::uint64_t fnv(const std::string& k) {
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  return h;
}
std::string hex(std::uint32_t v) {
  char b[16];
  std::snprintf(b, sizeof b, "0x%X", v);
  return b;
}

bool sz_cond(sharc::Cond c) { return c == sharc::Cond::sz || c == sharc::Cond::not_sz; }
// BTSTs and SZ readers in the code.
std::pair<unsigned, unsigned> sz_counts(const sharc::MachineKernel& mk) {
  unsigned b = 0, r = 0;
  for (const sharc::MInst& m : mk.code) {
    if (m.op == sharc::MOp::sh_btst) ++b;
    if (sz_cond(m.cond)) ++r;
    for (const sharc::MInst& c : m.cop)
      if (sz_cond(c.cond)) ++r;
  }
  return {b, r};
}

// ------------------------------------------------------------- golden runs
using Gen = std::function<void(Words&, Rng&, unsigned, bool)>;
using Native = std::function<bool(Words&)>;

struct GoldStats { unsigned valid = 0, skipped = 0; std::map<std::string, unsigned> why; };

// IR interpreter == native (if given) == lane-local executor (every variant,
// I7 = 0/1) over S samples with state carried.
GoldStats golden_runs(const std::string& k, Compiled& c, std::uint64_t seed, unsigned nvec, unsigned S, const Native& native,
                      const Gen& g) {
  Rng rng(seed * 1000003u + fnv(k));
  GoldStats gs;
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
      if (!ri.in_domain) { ++gs.why[ri.why]; ok = false; break; }
      if (native) {
        if (!native(b)) { ok = false; break; }
        if (a != b) {
          for (std::size_t x = 0; x < a.size(); ++x)
            if (a[x] != b[x]) {
              char m[200];
              std::snprintf(m, sizeof m, "%s: native != IR interpreter, vector %u sample %u word %zu: %08x vs %08x", k.c_str(), v, n,
                            x, b[x], a[x]);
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
          std::string d;
          for (std::size_t x = 0; x < a.size() && d.empty(); ++x)
            if (e[o][x] != a[x]) {
              char m[96];
              std::snprintf(m, sizeof m, " word %zu: %08x, interpreter %08x", x, e[o][x], a[x]);
              d = m;
            }
          fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 = " + std::to_string(o % 2) +
               ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why + d);
          ok = false;
          break;
        }
      }
    }
    if (ok) ++gs.valid; else ++gs.skipped;
  }
  return gs;
}

// ------------------------------------------------------------ IR cases
// Hand-written IR (contract 16): bit-test shapes that the kernels do not all
// reach. `poison` cases have an unmasked variable position: vectors with
// n >= 32 are outside the IR domain and skipped (at least one must run).
struct IrCase { const char* name; const char* abi; const char* ir; unsigned min_btst; bool poison; };
#define IO4 "slot 0 x sync_in i32 0xC100\nslot 1 y sync_in i32 0xC102\nslot 2 a sync_in i32 0xC104\nslot 3 b sync_in i32 0xC106\n"
const IrCase kIrCases[] = {
    // bit 31 and bit 0 as `and` constants (Clang writes bit 31 as icmp slt),
    // and a branch on bit 12 to a phi.
    {"bits",
     "kernel t\n" IO4 "slot 4 o1 sync_out i32 0xC108\nslot 5 o2 sync_out i32 0xC10A\nslot 6 o3 sync_out i32 0xC10C\n",
     "define void @t(ptr %px, ptr %py, ptr %pa, ptr %pb, ptr %o1, ptr %o2, ptr %o3) {\nentry:\n"
     "  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n  %a = load i32, ptr %pa, align 4\n"
     "  %b = load i32, ptr %pb, align 4\n  %m = and i32 %x, -2147483648\n  %c = icmp ne i32 %m, 0\n"
     "  %s = select i1 %c, i32 %a, i32 %b\n  store i32 %s, ptr %o1, align 4\n  %m0 = and i32 %x, 1\n  %c0 = icmp eq i32 %m0, 0\n"
     "  %s0 = select i1 %c0, i32 %b, i32 %y\n  store i32 %s0, ptr %o2, align 4\n  %m12 = and i32 %y, 4096\n"
     "  %c12 = icmp eq i32 %m12, 0\n  br i1 %c12, label %l, label %r\n"
     "l:\n  %u = sub i32 %a, %b\n  br label %j\nr:\n  %w = xor i32 %a, %x\n  br label %j\n"
     "j:\n  %p = phi i32 [ %u, %l ], [ %w, %r ]\n  store i32 %p, ptr %o3, align 4\n  ret void\n}\n",
     3, false},
    // (x >> 7) & 1 and (x >> (y & 31)) & 1 as conditions; the lshr is read only
    // by the bit test, so it is not emitted.
    {"lshr",
     "kernel t\n" IO4 "slot 4 o1 sync_out i32 0xC108\nslot 5 o2 sync_out i32 0xC10A\n",
     "define void @t(ptr %px, ptr %py, ptr %pa, ptr %pb, ptr %o1, ptr %o2) {\n"
     "  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n  %a = load i32, ptr %pa, align 4\n"
     "  %b = load i32, ptr %pb, align 4\n  %h = lshr i32 %x, 7\n  %h1 = and i32 %h, 1\n  %c = icmp eq i32 %h1, 0\n"
     "  %s = select i1 %c, i32 %a, i32 %b\n  store i32 %s, ptr %o1, align 4\n  %n = and i32 %y, 31\n  %v = lshr i32 %a, %n\n"
     "  %v1 = and i32 %v, 1\n  %d = icmp ne i32 %v1, 0\n  %t = select i1 %d, i32 %x, i32 %y\n  store i32 %t, ptr %o2, align 4\n"
     "  ret void\n}\n",
     2, false},
    // An unmasked variable position: shl 1, y is poison for y >= 32 (u).
    {"unmasked",
     "kernel t\n" IO4 "slot 4 o1 sync_out i32 0xC108\nslot 5 o2 sync_out i32 0xC10A\n",
     "define void @t(ptr %px, ptr %py, ptr %pa, ptr %pb, ptr %o1, ptr %o2) {\n"
     "  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n  %a = load i32, ptr %pa, align 4\n"
     "  %b = load i32, ptr %pb, align 4\n  %m = shl i32 1, %y\n  %t = and i32 %x, %m\n  %c = icmp ne i32 %t, 0\n"
     "  %z = zext i1 %c to i32\n  store i32 %z, ptr %o1, align 4\n  %u = lshr i32 %b, %y\n  %u1 = and i32 %u, 1\n"
     "  %d = icmp eq i32 %u1, 0\n  %s = select i1 %d, i32 %a, i32 %x\n  store i32 %s, ptr %o2, align 4\n  ret void\n}\n",
     2, true},
    // One bit test read as a value, by two selects and by a branch.
    {"shared",
     "kernel t\n" IO4 "slot 4 o1 sync_out i32 0xC108\nslot 5 o2 sync_out i32 0xC10A\nslot 6 o3 sync_out i32 0xC10C\n"
     "slot 7 o4 sync_out i32 0xC10E\n",
     "define void @t(ptr %px, ptr %py, ptr %pa, ptr %pb, ptr %o1, ptr %o2, ptr %o3, ptr %o4) {\nentry:\n"
     "  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n  %a = load i32, ptr %pa, align 4\n"
     "  %b = load i32, ptr %pb, align 4\n  %n = and i32 %y, 31\n  %m = shl nuw i32 1, %n\n  %t = and i32 %m, %x\n"
     "  %c = icmp eq i32 %t, 0\n  %z = zext i1 %c to i32\n  store i32 %z, ptr %o1, align 4\n"
     "  %s1 = select i1 %c, i32 %a, i32 %b\n  store i32 %s1, ptr %o2, align 4\n  %s2 = select i1 %c, i32 %y, i32 %x\n"
     "  store i32 %s2, ptr %o3, align 4\n  br i1 %c, label %l, label %r\n"
     "l:\n  %u = add i32 %a, %x\n  br label %j\nr:\n  %w = sub i32 %b, %y\n  br label %j\n"
     "j:\n  %p = phi i32 [ %u, %l ], [ %w, %r ]\n  store i32 %p, ptr %o4, align 4\n  ret void\n}\n",
     4, false},
    // A v0.8 compute used only by the select becomes IF NOT SZ Rd = Ra - Rb;
    // the and is also stored as a value (so it stays), and its tested word is
    // the select's false value (the tied result must not clobber it early).
    {"fold",
     "kernel t\n" IO4 "slot 4 o1 sync_out i32 0xC108\nslot 5 o2 sync_out i32 0xC10A\nslot 6 o3 sync_out i32 0xC10C\n",
     "define void @t(ptr %px, ptr %py, ptr %pa, ptr %pb, ptr %o1, ptr %o2, ptr %o3) {\n"
     "  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n  %a = load i32, ptr %pa, align 4\n"
     "  %b = load i32, ptr %pb, align 4\n  %m = and i32 %x, 1024\n  %c = icmp ne i32 %m, 0\n  %d = sub i32 %a, %b\n"
     "  %s = select i1 %c, i32 %d, i32 %y\n  store i32 %s, ptr %o1, align 4\n  store i32 %m, ptr %o2, align 4\n"
     "  %e = and i32 %y, 2\n  %f = icmp eq i32 %e, 0\n  %g = select i1 %f, i32 %a, i32 %y\n  store i32 %g, ptr %o3, align 4\n"
     "  ret void\n}\n",
     2, false},
};
#undef IO4

void gen_case(const std::string& name, const sharc::Abi& abi, Words& w, Rng& r, unsigned v) {
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) continue;
    w[abi.flat(s.arg)] = v % 3 ? v14in::bitword(r, v + s.arg) : v11in::edge_word(r, (v + 3 * s.arg) % (2 * v11in::kEdges));
  }
  if (name == "unmasked") w[1] = v % 5 == 4 ? v11in::edge_word(r, r.u32() % 30u) : v14in::position(r, v);
  else w[1] ^= v % 4 == 0 ? 31u : 0u;
}

bool compile_case(Compiled& c, const IrCase& ic) { return compile_text(c, ic.abi, ic.ir, false); }

int golden(std::uint64_t seed, unsigned nvec) {
  for (const char* kn : kKernels) {
    const std::string k = kn;
    for (unsigned contract : {16u, 15u}) {
      Compiled c;
      if (!compile_kernel(c, k, contract)) { fail(k + ": " + c.why); continue; }
      for (std::size_t o = 0; o < c.mk.size(); ++o) {
        const auto [b, r] = sz_counts(c.mk[o]);
        if (contract == 16 && (b == 0 || r == 0)) fail(k + ": variant " + std::to_string(o) + " has no BTST / SZ reader");
        if (contract == 15 && (b || r)) fail(k + ": BTST or SZ without --contract 16");
        if (auto v = sharc::sz_rule_violation(c.mk[o].code)) fail(k + ": SZ rule: " + *v);
      }
      const GoldStats gs = golden_runs(k, c, seed, nvec, kSamples, [&](Words& w) { return hostk14::native_v14(k, w); },
                                       [&](Words& w, Rng& r, unsigned v, bool fresh) { v14in::gen(k, c.abi, w, r, v, fresh); });
      const auto [b, r] = sz_counts(c.mk[0]);
      std::printf("%-10s contract %u: %3u instructions, BTST %u, SZ readers %u; %u vectors x %u samples agree, %u out of domain\n",
                  k.c_str(), contract, c.mk[0].size, b, r, gs.valid, kSamples, gs.skipped);
      for (auto& [why, n] : gs.why) std::printf("    out of domain %u: %s\n", n, why.c_str());
      if (gs.skipped) fail(k + ": every input word is in the domain, but " + std::to_string(gs.skipped) + " vectors were skipped");
    }
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_case(c, ic)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    for (std::size_t o = 0; o < c.mk.size(); ++o) {
      const auto [b, r] = sz_counts(c.mk[o]);
      if (b < ic.min_btst || r < ic.min_btst) fail(std::string("IR case ") + ic.name + ": only " + std::to_string(b) + " BTST");
      if (auto v = sharc::sz_rule_violation(c.mk[o].code)) fail(std::string("IR case ") + ic.name + ": SZ rule: " + *v);
    }
    const std::string nm = ic.name;
    const GoldStats gs = golden_runs("IR " + nm, c, seed, nvec, 1, nullptr,
                                     [&](Words& w, Rng& r, unsigned v, bool) { gen_case(nm, c.abi, w, r, v); });
    const auto [b, r] = sz_counts(c.mk[0]);
    std::printf("IR %-8s %3u instructions, BTST %u, SZ readers %u; %u vectors agree, %u out of domain\n", ic.name, c.mk[0].size, b, r,
                gs.valid, gs.skipped);
    for (auto& [why, n] : gs.why) std::printf("    out of domain %u: %s\n", n, why.c_str());
    if (gs.valid < nvec / 2) fail(std::string("IR case ") + ic.name + ": too few vectors in the domain");
    if (ic.poison != (gs.skipped > 0)) fail(std::string("IR case ") + ic.name + ": unexpected out-of-domain count");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v14.golden: OK");
  return 0;
}

// ------------------------------------------------------------ negative
sharc::MInst mi(sharc::MOp op, int d, int a, int b, sharc::Cond c = sharc::Cond::always, std::uint32_t imm = 0) {
  sharc::MInst m;
  m.op = op;
  m.d = d;
  m.a = a;
  m.b = b;
  m.cond = c;
  m.imm = imm;
  if (c != sharc::Cond::always) { m.tie_src = d; m.tied_to_a = true; }
  return m;
}

#ifdef LS_V14_EMULATOR
namespace v16 = lab::v16;
int machine_negative();
#endif

int negative() {
  using sharc::Cond;
  using sharc::MOp;
  const sharc::MInst btst = mi(MOp::sh_btst, -1, 0, -1, Cond::always, 3);
  const sharc::MInst rd = mi(MOp::ipass, 2, 1, -1, Cond::sz);
  const sharc::MInst rdn = mi(MOp::ipass, 3, 1, -1, Cond::not_sz);
  sharc::MInst lbl;
  lbl.op = MOp::label;
  lbl.label = 0;
  sharc::MInst jdb;
  jdb.op = MOp::jump_db;
  sharc::MInst cj = mi(MOp::jump, -1, -1, -1, Cond::sz);
  cj.tie_src = -1;
  cj.label = 0;
  sharc::MInst dol;
  dol.op = MOp::do_loop;
  dol.imm = 4;
  dol.label = 0;
  sharc::MInst dosz = dol;
  dosz.cond = Cond::sz;
  struct Case { const char* name; std::vector<sharc::MInst> code; const char* want; };
  const std::vector<Case> cases = {
      {"btst_reader", {btst, rd}, nullptr},
      {"btst_two_readers", {btst, rd, rdn}, nullptr},
      {"btst_delay_slot", {btst, jdb, rd}, nullptr},
      {"btst_jump", {btst, cj}, nullptr},
      {"lshift_between", {btst, mi(MOp::sh_lshift, 1, 1, -1, Cond::always, 2), rd}, "writes SZ after the BTST"},
      {"fext_between", {btst, mi(MOp::sh_fext, 1, 1, -1, Cond::always, 0 | 5u << 6), cj}, "writes SZ after the BTST"},
      {"bset_between_readers", {btst, rd, mi(MOp::sh_bset, 1, 1, -1, Cond::always, 4), rdn}, "writes SZ after the BTST"},
      {"comp_before", {mi(MOp::icomp, -1, 0, 1), rd}, "is not its BTST"},
      {"alu_between", {btst, mi(MOp::iadd, 4, 0, 1), rd}, "is not its BTST"},
      {"label_between", {btst, lbl, rd}, "after a label"},
      {"no_btst", {rd}, "no BTST before it"},
      {"after_cond_jump", {btst, cj, rd}, "is not its BTST"},
      {"do_until_sz", {dosz, btst, rd}, "DO loop terminates"},
      {"conditional_shifter", {btst, mi(MOp::sh_lshift, 1, 1, -1, Cond::sz, 2)}, "reads SZ and is a shifter op"},
  };
  for (const Case& c : cases) {
    const auto v = sharc::sz_rule_violation(c.code);
    if (!c.want && v) fail(std::string("SZ rule refuses the good shape ") + c.name + ": " + *v);
    if (c.want && !v) fail(std::string("SZ rule accepts ") + c.name);
    if (c.want && v && v->find(c.want) == std::string::npos) fail(std::string(c.name) + ": unexpected reason: " + *v);
    std::printf("%-22s %s%s\n", c.name, v ? "refused: " : "accepted", v ? v->c_str() : "");
  }
  // A loop that exits on a bit test is not a counted loop: the checker
  // refuses it, so no DO ... UNTIL is ever emitted for it.
  {
    Compiled c;
    const char* abi = "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 o sync_out i32 0xC102\n";
    const char* ir =
        "define void @t(ptr %px, ptr %po) {\nentry:\n  %x = load i32, ptr %px, align 4\n  br label %h\n"
        "h:\n  %i = phi i32 [ 0, %entry ], [ %i1, %h ]\n  %m = phi i32 [ 1, %entry ], [ %m1, %h ]\n"
        "  %i1 = add i32 %i, 1\n  %m1 = shl i32 %m, 1\n  %t = and i32 %m1, %x\n  %c = icmp eq i32 %t, 0\n"
        "  br i1 %c, label %h, label %e\ne:\n  store i32 %i1, ptr %po, align 4\n  ret void\n}\n";
    if (compile_text(c, abi, ir, false)) fail("a loop that exits on a bit test compiled");
    else std::printf("%-22s refused by the checker: %s\n", "bit_test_loop_exit", c.why.c_str());
  }
  // Without --contract 16 no BTST and no SZ condition is emitted (every kernel).
  for (const char* kn : kKernels) {
    Compiled c;
    if (!compile_kernel(c, kn, 15)) { fail(std::string(kn) + ": " + c.why); continue; }
    for (const auto& m : c.mk)
      if (sz_counts(m).first || sz_counts(m).second) fail(std::string(kn) + ": BTST or SZ at contract 15");
  }
#ifdef LS_V14_EMULATOR
  machine_negative();
#endif
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v14.negative: OK");
  return 0;
}

#ifdef LS_V14_EMULATOR
const std::map<std::string, v16::Op>& op_names() {
  static const std::map<std::string, v16::Op> m = [] {
    std::map<std::string, v16::Op> r = {
        {"mul_f32", v16::Op::mul_f32}, {"mul_ssfr", v16::Op::mul_ssfr}, {"add_f32", v16::Op::add_f32},
        {"sub_f32", v16::Op::sub_f32}, {"pass_f32", v16::Op::pass_f32}, {"comp_f32", v16::Op::comp_f32},
        {"add_i32", v16::Op::add_i32}, {"dm_load", v16::Op::dm_load}, {"dm_store", v16::Op::dm_store},
        {"dm_load_abs", v16::Op::dm_load_abs}, {"dm_store_abs", v16::Op::dm_store_abs}, {"load_imm", v16::Op::load_imm},
        {"jump", v16::Op::jump}, {"nop", v16::Op::nop}, {"mf_mul_add", v16::Op::mf_mul_add},
        {"mf_mul_sub", v16::Op::mf_mul_sub}, {"addsub_f32", v16::Op::addsub_f32}, {"mf_mul_addsub", v16::Op::mf_mul_addsub},
        {"jump_pc", v16::Op::jump_pc}, {"call", v16::Op::call}, {"call_pc", v16::Op::call_pc}, {"rts", v16::Op::rts},
        {"jump_pc6", v16::Op::jump_pc6}, {"call_pc6", v16::Op::call_pc6}, {"do_lce", v16::Op::do_lce},
        {"do_lce_r", v16::Op::do_lce_r}, {"sub_i32", v16::Op::sub_i32}, {"add_ci_i32", v16::Op::add_ci_i32},
        {"sub_ci_i32", v16::Op::sub_ci_i32}, {"pass_i32", v16::Op::pass_i32}, {"comp_i32", v16::Op::comp_i32},
        {"and_i32", v16::Op::and_i32}, {"or_i32", v16::Op::or_i32}, {"xor_i32", v16::Op::xor_i32},
        {"not_i32", v16::Op::not_i32}, {"min_i32", v16::Op::min_i32}, {"max_i32", v16::Op::max_i32},
        {"clip_i32", v16::Op::clip_i32}, {"abs_f32", v16::Op::abs_f32}, {"neg_f32", v16::Op::neg_f32},
        {"min_f32", v16::Op::min_f32}, {"max_f32", v16::Op::max_f32}, {"fix_f32", v16::Op::fix_f32},
        {"trunc_f32", v16::Op::trunc_f32}, {"fix_by_f32", v16::Op::fix_by_f32}, {"trunc_by_f32", v16::Op::trunc_by_f32},
        {"float_i32", v16::Op::float_i32}, {"float_by_i32", v16::Op::float_by_i32},
        {"dm_load_post", v16::Op::dm_load_post}, {"dm_store_post", v16::Op::dm_store_post},
        {"dm_load_pre", v16::Op::dm_load_pre}, {"dm_store_pre", v16::Op::dm_store_pre},
        {"dm_load_post6", v16::Op::dm_load_post6}, {"dm_store_post6", v16::Op::dm_store_post6},
        {"dm_load_pre6", v16::Op::dm_load_pre6}, {"dm_store_pre6", v16::Op::dm_store_pre6},
        {"dag_load_imm", v16::Op::dag_load_imm}, {"dag_load_abs", v16::Op::dag_load_abs},
        {"dag_store_abs", v16::Op::dag_store_abs}};
    const char* const sh[] = {"lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl",
                              "btst", "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"};
    for (int i = 0; i < 15; ++i) {  // contract_v13.hpp enum order (= v0.10)
      r[std::string(sh[i]) + "_r"] = static_cast<v16::Op>(static_cast<int>(v16::Op::lshift_r) + i);
      r[std::string(sh[i]) + "_i"] = static_cast<v16::Op>(static_cast<int>(v16::Op::lshift_i) + i);
    }
    return r;
  }();
  return m;
}

bool to_v16(const sharc::LogicalInst7& l, v16::Instruction& o, std::string& why) {
  static const std::map<std::string, v16::Cond> conds = {
      {"always", v16::Cond::always}, {"eq", v16::Cond::eq}, {"ne", v16::Cond::ne}, {"lt", v16::Cond::lt},  {"ge", v16::Cond::ge},
      {"le", v16::Cond::le},         {"gt", v16::Cond::gt}, {"sz", v16::Cond::sz}, {"not_sz", v16::Cond::not_sz}};
  static const std::map<std::string, v16::Dag> dags = {{"none", v16::Dag::none}, {"i", v16::Dag::i}, {"m", v16::Dag::m},
                                                       {"l", v16::Dag::l}, {"b", v16::Dag::b}};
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

std::string show(const v16::Instruction& i) {
  char b[240];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %08x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u mreg %u dag %d",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count, i.mreg, static_cast<int>(i.dag));
  return b;
}

// ---- placements: the DM address of every slot word (v13.cpp's scheme).
struct Place {
  std::string name;
  std::vector<std::uint32_t> addr;
  std::vector<v16::Region> regions;
  std::map<std::string, std::uint32_t> sym;  // module symbol -> address (empty: absolute image)
  bool param_pad = true;                     // a param is a sync pad pair (module) or one word (absolute)
};

Place absolute_place(const sharc::Abi& abi) {
  Place p;
  p.name = "absolute";
  p.param_pad = false;
  for (const sharc::Slot& s : abi.slots) p.addr.push_back(s.addr);
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  return p;
}

// Placement n of a module image (P0: ascending with gaps; P1: pads in reverse
// order, odd private base).
Place module_place(const sharc::Abi& abi, const sharc::ModuleLayout& lay, unsigned n) {
  Place p;
  p.name = "P" + std::to_string(n);
  p.addr.assign(abi.slots.size(), 0);
  const std::uint32_t priv = n == 0 ? 0xD400u : 0xD601u;
  for (std::size_t i = 0; i < lay.pads.size(); ++i) {
    const std::uint32_t a = n == 0 ? 0xD100u + 4u * static_cast<std::uint32_t>(i) : 0xD3F0u - 2u * static_cast<std::uint32_t>(i);
    p.addr[lay.pads[i]] = a;
    p.sym["input" + std::to_string(i)] = a;
    p.regions.push_back({a, a + 1, true, false});  // a source's sync slot: read only
  }
  for (std::size_t j = 0; j < lay.outs.size(); ++j) {
    const std::uint32_t a = n == 0 ? 0xD200u + 2u * static_cast<std::uint32_t>(j) : 0xD180u + 6u * static_cast<std::uint32_t>(j);
    p.addr[lay.outs[j]] = a;
    p.sym["_out" + std::to_string(j)] = a;
    p.regions.push_back({a, a + 1, true, true});
  }
  for (const sharc::Slot& s : abi.slots)
    if (lay.priv_off[s.arg] >= 0) p.addr[s.arg] = priv + static_cast<std::uint32_t>(lay.priv_off[s.arg]);
  p.sym["_priv"] = priv;
  if (lay.priv_size) p.regions.push_back({priv, priv + lay.priv_size - 1, true, true});
  return p;
}

// Junk in every register and flag, sz unknown (DOMAIN_V12 §1 canonical form:
// status.sz = false, unknown.sz = true); DM holds exactly the placed slot
// words (a sync pair's other half is a marker).
v16::Machine machine_for(const v16::Machine& prog, const sharc::Abi& abi, const Place& p, const Words& w, unsigned i7) {
  v16::Machine m = prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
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
      default: break;  // no arrays or circular buffers in the V14 kernels
    }
  }
  return m;
}

std::set<std::uint32_t> changeable(const sharc::Abi& abi, const Place& p, unsigned i7) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) out.insert(p.addr[s.arg] + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(p.addr[s.arg]);
  }
  return out;
}

void read_back(const v16::Machine& m, const sharc::Abi& abi, const Place& p, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(p.addr[s.arg] + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(p.addr[s.arg]);
  }
}

struct Image {
  Place place;
  v16::Machine prog;
  std::set<std::string> named;
};

void name_regs(Image& img, const std::string& text) {
  static const std::regex reg(R"(\b([RFIMLB])(\d+)\b)");
  for (std::sregex_iterator r(text.begin(), text.end(), reg), e; r != e; ++r) {
    std::string nm = (*r)[1].str();
    if (nm == "F") nm = "R";
    img.named.insert(nm + (*r)[2].str());
  }
}

struct Outcome { v16::Error error = v16::Error::ok; std::uint64_t steps = 0; std::uint32_t pc = 0; Words words; };

// One sample on one image, with the machine-level invariants.
Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7) {
  Outcome o;
  v16::Machine m = machine_for(img.prog, abi, img.place, w, i7);
  const v16::Machine before = m;
  const v16::RunResult rr = v16::run(m, abi.ret_sync, 1u << 22);
  o.error = rr.error;
  o.steps = rr.steps;
  o.pc = rr.pc;
  if (rr.error != v16::Error::ok) return o;
  const std::string where = k + " " + img.place.name + " I7=" + std::to_string(i7);
  if (m.pc != abi.ret_sync) fail(where + ": did not stop at ret_sync");
  if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(where + ": PC or loop stack not empty at ret_sync");
  if (m.pending_slots != 0) fail(where + ": delay slots pending at ret_sync");
  const auto ch = changeable(abi, img.place, i7);
  if (m.dm.size() != before.dm.size()) fail(where + ": DM words created outside the slots");
  for (const auto& [a, x] : before.dm)
    if (!ch.count(a) && m.dm.at(a) != x) fail(where + ": DM word " + hex(a) + " outside the outputs and state changed");
  for (unsigned r = 0; r < 16; ++r)
    if (!img.named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(where + ": unnamed R" + std::to_string(r) + " changed");
  for (unsigned r = 0; r < 8; ++r)
    if (m.i[r] != before.i[r] || m.m[r] != before.m[r] || m.b[r] != before.b[r] || m.l[r] != before.l[r])
      fail(where + ": a DAG register changed");
  if (m.pm != before.pm) fail(where + ": PM changed");
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  return o;
}

// Every SZ reader directly follows its BTST on the decoded listing (only the
// exit JUMP (DB) may sit between them, its delay slot).
void listing_rules(const std::string& k, const std::vector<sharc::LogicalInst7>& lst) {
  for (std::size_t i = 0; i < lst.size(); ++i) {
    if (lst[i].cond != "sz" && lst[i].cond != "not_sz") continue;
    std::size_t j = i;
    while (j > 0 && ((lst[j - 1].op == "jump" && lst[j - 1].delayed) ||
                     ((lst[j - 1].cond == "sz" || lst[j - 1].cond == "not_sz") && lst[j - 1].op.rfind("jump", 0) != 0 &&
                      lst[j - 1].op.find("btst") == std::string::npos)))
      --j;
    if (j == 0 || (lst[j - 1].op != "btst_i" && lst[j - 1].op != "btst_r"))
      fail(k + ": the SZ reader `" + lst[i].source + "` does not directly follow a BTST (`" + (j > 0 ? lst[j - 1].source : "entry") + "`)");
  }
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

lab::assembler::Options asm16(const sharc::Abi& abi) {
  lab::assembler::Options opt;
  opt.contract = 16;
  opt.frame.base = abi.code_base;
  opt.frame.externs = {{"ret_sync", abi.ret_sync}};
  return opt;
}

// rows (asm21k or lab-asm words) == sharc-kc's listing, decoded by the real
// lab::v16 decoder; then the absolute image runs S samples per vector, states
// carried, against the IR interpreter (and native C), I7 = 0/1.
void machine_check(const std::string& k, Compiled& c, const std::vector<Row>& rows, std::uint64_t seed, unsigned nvec, unsigned S,
                   const Native& native, const Gen& g, bool same_text, bool poison) {
  const sharc::MachineKernel& mk = c.mk[0];
  const auto lst = sharc::logical_listing7(*c.ck, mk);
  if (rows.size() != lst.size()) { fail(k + ": " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); return; }
  listing_rules(k, lst);
  Image img;
  img.place = absolute_place(c.abi);
  for (std::size_t i = 0; i < lst.size(); ++i) {
    const auto& l = lst[i];
    const Row& r = rows[i];
    if (r.pm != l.pm || (same_text && r.text != l.source)) {
      fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
      return;
    }
    v16::Instruction want;
    std::string why;
    if (!to_v16(l, want, why)) { fail(k + ": " + why); return; }
    const v16::Decoded got = v16::decode(r.word);
    if (got.error != v16::Error::ok || !got.instruction) { fail(k + ": decode error on `" + r.text + "`"); return; }
    if (!(*got.instruction == want)) {
      fail(k + ": `" + r.text + "` decoded " + show(*got.instruction) + "\n     listing " + show(want));
      return;
    }
    img.prog.pm[r.pm] = r.word;
    name_regs(img, r.text);
  }
  img.prog.pm[c.abi.ret_sync] = 0;  // the a8_ret_sync stub: one NOP
  Rng rng(seed * 1000003u + fnv(k));
  unsigned ran = 0, out = 0;
  std::uint64_t max_steps = 0, min_steps = ~0ull;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    for (unsigned n = 0; n < S; ++n) {
      if (n > 0) {
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) w[c.abi.flat(s.arg)] = in[c.abi.flat(s.arg)];
      }
      Words gold = w, nat = w;
      const bool in_domain = sharc::interpret(*c.ck, gold).in_domain;
      if (!in_domain && !poison) { fail(k + ": out of domain"); break; }
      if (native && !native(nat)) { ++out; break; }
      if (!native) nat = gold;
      bool ok = true;
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        const Outcome o = run_one(k, c.abi, img, w, i7);
        // Outside the IR domain (a poison bit position) the machine must
        // still run: BTST is total on v0.16 (R16-1); the outputs are not compared.
        if (o.error != v16::Error::ok) {
          fail(k + " v" + std::to_string(v) + " s" + std::to_string(n) + " I7=" + std::to_string(i7) + ": run error " +
               std::to_string(static_cast<int>(o.error)) + " at " + hex(o.pc));
          ok = false;
          continue;
        }
        if (!in_domain) continue;
        ++ran;
        max_steps = std::max(max_steps, o.steps);
        min_steps = std::min(min_steps, o.steps);
        Words lw = w;
        const sharc::ExecResult le = sharc::machine_execute(*c.ck, mk, lw, i7);
        if (!le.in_domain || le.steps != o.steps)
          fail(k + ": lane-local executor steps " + std::to_string(le.steps) + " vs emulator " + std::to_string(o.steps) + " " + le.why);
        if (o.words != gold || nat != gold) {
          for (std::size_t x = 0; x < gold.size(); ++x)
            if (o.words[x] != gold[x] || nat[x] != gold[x]) {
              char b[200];
              std::snprintf(b, sizeof b, "%s v%u s%u I7=%u flat word %zu emulator %08x IR interpreter %08x native %08x", k.c_str(), v,
                            n, i7, x, o.words[x], gold[x], nat[x]);
              fail(b);
              break;
            }
          ok = false;
        }
      }
      if (!in_domain) { ++out; break; }
      if (!ok) break;
      w = gold;
    }
  }
  std::printf("%-12s %3zu words (%s, decoded by lab::v16); emulator runs %u (vectors %u x <= %u samples, out of domain %u, "
              "steps %llu..%llu)\n",
              k.c_str(), lst.size(), same_text ? "asm21k == lab-asm --contract 16" : "lab-asm --contract 16", ran, nvec, S, out,
              static_cast<unsigned long long>(ran ? min_steps : 0), static_cast<unsigned long long>(max_steps));
  if (ran < nvec) fail(k + ": too few emulator runs");
}

bool lab_rows(const std::string& k, Compiled& c, std::vector<Row>& rows) {
  const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]), asm16(c.abi));
  if (!prog.ok()) { fail(k + ": lab-asm --contract 16 rejects the output: " + prog.errors[0].message); return false; }
  for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
  return true;
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v14.tsv");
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
  unsigned sz_words = 0;
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const auto& rows = fixture[k];
    std::string src;
    if (!sharc::read_text_file(dir + "/expected/v14/" + k + ".s", src)) { fail(k + ": no expected/v14 .s"); continue; }
    if (!sharc::golden_text_equal(src, sharc::emit_asm(*c.ck, c.mk[0]))) fail(k + ": expected/v14/" + k + ".s is stale");
    const lab::assembler::Program prog = lab::assembler::assemble(src, asm16(c.abi));
    if (!prog.ok()) { fail(k + ": lab-asm --contract 16 rejects expected/v14/" + k + ".s"); continue; }
    if (lab::assembler::assemble(src).ok()) fail(k + ": the default lab-asm (contract 15) accepts the SZ conditions");
    if (prog.items.size() != rows.size()) fail(k + ": lab-asm gives " + std::to_string(prog.items.size()) + " words");
    for (std::size_t i = 0; i < prog.items.size() && i < rows.size(); ++i) {
      if (prog.items[i].word != rows[i].word || prog.items[i].addr != rows[i].pm) {
        char b[200];
        std::snprintf(b, sizeof b, "%s: `%s` asm21k %012llx lab-asm %012llx", k.c_str(), rows[i].text.c_str(),
                      static_cast<unsigned long long>(rows[i].word), static_cast<unsigned long long>(prog.items[i].word));
        fail(b);
      }
      if (rows[i].text.find("SZ") != std::string::npos || rows[i].text.find("BTST") != std::string::npos) ++sz_words;
    }
    machine_check(k, c, rows, seed, nvec, kSamples, [&](Words& w) { return hostk14::native_v14(k, w); },
                  [&](Words& w, Rng& r, unsigned v, bool fresh) { v14in::gen(k, c.abi, w, r, v, fresh); }, true, false);
  }
  std::printf("BTST / SZ words compared with asm21k: %u\n", sz_words);
  if (sz_words < 40) fail("too few BTST / SZ words in the asm21k fixture");
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    std::vector<Row> rows;
    if (!compile_case(c, ic)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    if (!lab_rows(ic.name, c, rows)) continue;
    const std::string nm = ic.name;
    machine_check("IR " + nm, c, rows, seed, nvec, 1, nullptr, [&](Words& w, Rng& r, unsigned v, bool) { gen_case(nm, c.abi, w, r, v); },
                  false, ic.poison);
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v14.emulator: OK");
  return 0;
}

// The module text with every symbol replaced by its placed address.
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
  std::map<std::string, std::uint64_t> cycles;
  {
    std::ifstream in(dir + "/expected/v14/cycles.tsv");
    std::string line;
    std::getline(in, line);
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::vector<std::string> f;
      for (std::string x; std::getline(ls, x, '\t');) f.push_back(x);
      if (f.size() == 6 && f[5] != "-") cycles[f[0]] = std::stoull(f[5]);
    }
  }
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const sharc::MachineKernel& mk = c.mk[0];
    std::string why, text;
    auto mtext = sharc::emit_module_asm(*c.ck, mk, why);
    if (!mtext) { fail(k + ": --module refused: " + why); continue; }
    if (!sharc::read_text_file(dir + "/expected/v14/module/" + k + ".s", text) || !sharc::golden_text_equal(text, *mtext))
      fail(k + ": expected/v14/module/" + k + ".s is missing or stale");
    const sharc::ModuleLayout lay = sharc::module_layout(c.abi);
    std::vector<Image> imgs(3);
    imgs[0].place = absolute_place(c.abi);
    imgs[1].place = module_place(c.abi, lay, 0);
    imgs[2].place = module_place(c.abi, lay, 1);
    bool built = true;
    for (std::size_t n = 0; n < imgs.size() && built; ++n) {
      std::string serr;
      const std::string t = n == 0 ? sharc::emit_asm(*c.ck, mk) : substitute(*mtext, imgs[n].place, serr);
      if (!serr.empty()) { fail(k + ": " + serr); built = false; break; }
      const lab::assembler::Program prog = lab::assembler::assemble(t, asm16(c.abi));
      if (!prog.ok()) { fail(k + " " + imgs[n].place.name + ": lab-asm rejects the text: " + prog.errors[0].message); built = false; break; }
      for (const auto& it : prog.items) {
        imgs[n].prog.pm[it.addr] = it.word;
        name_regs(imgs[n], it.text);
      }
      imgs[n].prog.pm[c.abi.ret_sync] = 0;
    }
    if (!built) continue;
    Rng rng(seed * 1000003u + fnv(k));
    unsigned ran = 0;
    std::uint64_t max_steps = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      v14in::gen(k, c.abi, w, rng, v, true);
      for (unsigned n = 0; n < kSamples; ++n) {
        if (n > 0) {
          Words in = w;
          v14in::gen(k, c.abi, in, rng, v + n, false);
          for (const sharc::Slot& s : c.abi.slots)
            if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) w[c.abi.flat(s.arg)] = in[c.abi.flat(s.arg)];
        }
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain || !hostk14::native_v14(k, nat)) { fail(k + ": out of domain"); break; }
        for (unsigned i7 = 0; i7 < 2; ++i7) {
          std::vector<Outcome> res;
          for (const Image& img : imgs) res.push_back(run_one(k, c.abi, img, w, i7));
          for (std::size_t m = 0; m < res.size(); ++m) {
            if (res[m].error != v16::Error::ok) { fail(k + " " + imgs[m].place.name + ": run error"); continue; }
            if (res[m].steps != res[0].steps) fail(k + " " + imgs[m].place.name + ": steps differ from the absolute image");
            if (res[m].words != gold || nat != gold) fail(k + " " + imgs[m].place.name + " v" + std::to_string(v) + ": differs from the IR interpreter");
            max_steps = std::max(max_steps, res[m].steps);
            ++ran;
          }
        }
        w = gold;
      }
    }
    const auto cy = cycles.find(k);
    if (cy == cycles.end()) fail(k + ": not in expected/v14/cycles.tsv");
    else if (max_steps > cy->second) fail(k + ": " + std::to_string(max_steps) + " steps exceed syncCycles " + std::to_string(cy->second));
    std::printf("%-10s module: %3u instr, private words %u; runs %u over 3 images and I7 = 0/1 (vectors %u x %u samples), max steps %llu <= syncCycles %llu\n",
                k.c_str(), mk.size, lay.priv_size, ran, nvec, kSamples, static_cast<unsigned long long>(max_steps),
                static_cast<unsigned long long>(cy == cycles.end() ? 0 : cy->second));
    if (ran < nvec * kSamples * 6) fail(k + ": too few runs");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v14.module: OK");
  return 0;
}

// The real lab::v16 machine and assembler refuse what the SZ rule refuses
// (or, where the machine is more permissive, the rule is stricter).
int machine_negative() {
  sharc::Abi abi;
  abi.code_base = 0x9000;
  abi.ret_sync = 0x8192;
  struct Prog { const char* name; const char* text; v16::Error want; bool sz_unknown_at_entry; };
  const Prog progs[] = {
      {"btst_reader", "BTST R0 BY 3;\nIF SZ R2 = PASS R1;\nJUMP ret_sync (DB);\nNOP;\nNOP;\n", v16::Error::ok, true},
      {"btst_reg_reader", "BTST R0 BY R4;\nIF NOT SZ R2 = PASS R1;\nJUMP ret_sync (DB);\nNOP;\nNOP;\n", v16::Error::ok, true},
      {"btst_delay_slot", "BTST R0 BY 31;\nJUMP ret_sync (DB);\nIF SZ R2 = PASS R1;\nNOP;\n", v16::Error::ok, true},
      {"lshift_between", "BTST R0 BY 3;\nR1 = LSHIFT R1 BY 2;\nIF SZ R2 = PASS R1;\nJUMP ret_sync (DB);\nNOP;\nNOP;\n",
       v16::Error::unsupported_state, true},
      {"fext_between", "BTST R0 BY 3;\nR1 = FEXT R1 BY 0:5;\nIF NOT SZ JUMP (PC, 2);\nNOP;\nJUMP ret_sync (DB);\nNOP;\nNOP;\n",
       v16::Error::unsupported_state, true},
      {"no_btst", "IF SZ R2 = PASS R1;\nJUMP ret_sync (DB);\nNOP;\nNOP;\n", v16::Error::unsupported_state, true},
      // COMP writes no shifter flag: the machine runs it, the SZ rule refuses it (stricter).
      {"comp_between", "BTST R0 BY 3;\nCOMP(R1, R2);\nIF SZ R2 = PASS R1;\nJUMP ret_sync (DB);\nNOP;\nNOP;\n", v16::Error::ok, true},
  };
  for (const Prog& p : progs) {
    const std::string src = std::string(".SEGMENT /PM seg_sync;\n.EXTERN ret_sync;\nt_sync:\n") + p.text + ".ENDSEG;\n";
    const lab::assembler::Program prog = lab::assembler::assemble(src, asm16(abi));
    if (!prog.ok()) { fail(std::string("machine case ") + p.name + ": lab-asm --contract 16 rejects it: " + prog.errors[0].message); continue; }
    if (lab::assembler::assemble(src).ok() && std::string(p.text).find("SZ") != std::string::npos)
      fail(std::string("machine case ") + p.name + ": the default lab-asm accepts SZ");
    v16::Machine m;
    for (const auto& it : prog.items) m.pm[it.addr] = it.word;
    m.pm[abi.ret_sync] = 0;
    for (unsigned r = 0; r < 16; ++r) m.r[r] = 0x01010101u * r;
    m.r[0] = 0x00000008u;
    m.r[4] = 77u;  // BTST BY 77: sz = 1 (R16-1)
    m.pc = abi.code_base;
    m.unknown.sz = p.sz_unknown_at_entry;
    m.status.sz = false;
    v16::Machine before = m;
    v16::RunResult rr = v16::run(m, abi.ret_sync, 1000);
    // Atomicity: the failing step leaves the machine as it was before that step.
    if (rr.error != v16::Error::ok) {
      v16::Machine again = before;
      for (unsigned s = 0; s < 1000 && v16::step(again) == v16::Error::ok; ++s) {}
      if (!(again == m)) fail(std::string("machine case ") + p.name + ": the failing step changed the machine");
    }
    if (rr.error != p.want)
      fail(std::string("machine case ") + p.name + ": lab::v16::run gives error " + std::to_string(static_cast<int>(rr.error)) +
           ", expected " + std::to_string(static_cast<int>(p.want)));
    std::printf("machine %-18s lab::v16::run error %d after %llu steps at 0x%X\n", p.name, static_cast<int>(rr.error),
                static_cast<unsigned long long>(rr.steps), rr.pc);
  }
  // DO UNTIL SZ / NOT SZ: lab-asm refuses it at contract 16 (and 15), the
  // decoder refuses TERM 8 / 24, execute refuses a do_until with cond sz.
  for (const char* t : {"DO end1 UNTIL SZ;", "DO end1 UNTIL NOT SZ;", "LCNTR = 4, DO end1 UNTIL SZ;"}) {
    const std::string src = std::string(".SEGMENT /PM seg_sync;\nt_sync:\n") + t +
                            "\nNOP;\nNOP;\nNOP;\nend1:\nNOP;\n.ENDSEG;\n";
    const auto p16 = lab::assembler::assemble(src, asm16(abi));
    const auto p15 = lab::assembler::assemble(src);
    if (p16.ok() || p15.ok()) fail(std::string("lab-asm accepts `") + t + "`");
    else std::printf("lab-asm --contract 16 refuses `%s`: %s\n", t, p16.errors[0].message.c_str());
  }
  {
    const std::string base = ".SEGMENT /PM seg_sync;\nt_sync:\nDO end1 UNTIL ";
    const std::string tail = ";\nNOP;\nNOP;\nNOP;\nend1:\nNOP;\n.ENDSEG;\n";
    const auto peq = lab::assembler::assemble(base + "EQ" + tail, asm16(abi));
    const auto pne = lab::assembler::assemble(base + "NE" + tail, asm16(abi));
    if (!peq.ok() || !pne.ok()) {
      fail("lab-asm refuses DO UNTIL EQ / NE");
    } else {
      const std::uint64_t weq = peq.items[0].word, wne = pne.items[0].word;
      const v16::Decoded deq = v16::decode(weq);
      if (deq.error != v16::Error::ok || !deq.instruction || deq.instruction->op != v16::Op::do_until)
        fail("lab::v16::decode does not decode DO UNTIL EQ");
      // TERM is the 5-bit field where the EQ (0) and NE (16) words differ (UM Table 3-4).
      const std::uint64_t diff = weq ^ wne;
      if (std::popcount(diff) != 1) {
        fail("DO UNTIL EQ / NE words differ in more than one bit");
      } else {
        const int top = std::countr_zero(diff);  // NE = 16: bit 4 of TERM
        const int lo = top - 4;
        for (std::uint64_t term : {8ull, 24ull}) {
          const std::uint64_t w = (weq & ~(0x1Full << lo)) | (term << lo);
          const v16::Decoded d = v16::decode(w);
          if (d.error == v16::Error::ok) fail("lab::v16::decode accepts DO UNTIL with TERM " + std::to_string(term));
          else std::printf("lab::v16::decode refuses DO UNTIL TERM %llu (word %012llx): error %d\n", static_cast<unsigned long long>(term),
                           static_cast<unsigned long long>(w), static_cast<int>(d.error));
        }
        for (v16::Cond c : {v16::Cond::sz, v16::Cond::not_sz}) {
          v16::Instruction ins = *deq.instruction;
          ins.cond = c;
          v16::Machine m;
          m.pc = abi.code_base;
          const v16::Machine before = m;
          const v16::Error e = v16::execute(m, ins);
          if (e == v16::Error::ok || !(m == before)) fail("lab::v16::execute accepts a do_until with cond sz / not_sz");
          else std::printf("lab::v16::execute refuses do_until cond %s: error %d\n", c == v16::Cond::sz ? "sz" : "not_sz",
                           static_cast<int>(e));
        }
      }
    }
  }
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
#ifdef LS_V14_EMULATOR
  if (mode == "emulator") return emulator(seed, n);
  if (mode == "module") return module_mode(seed, n);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
