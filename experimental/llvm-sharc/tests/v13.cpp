// IR-SUBSET-V13.md tests of sharc-kc (register spilling). One program, five
// modes:
//
//   llvm_sharc_v13_test golden <seed> <vectors>
//     llvm_sharc.v13.golden: for the V13 kernels (shift16, arp8, chord4,
//     stress13) the LLVM IR interpreter, the native C build (GCC 13,
//     tests/host_kernels13.cpp) and the lane-local executor (I7 = 0/1 and the
//     four option variants) agree bit for bit on seeded vectors, states carried
//     over 24 samples; every kernel must spill (it does not fit R0-R15), every
//     spill and reload is a Type 14 move inside the .abi spill area, every
//     rematerialised constant a Type 17 immediate, and no spill code sits
//     between a flag setter and its reader. Also hand-written IR cases with a
//     small max_regs: values live across a helper call, an i64 add with carry
//     (setter/reader pair), a register-count DO loop, a diamond of phis, float
//     and i1 values; and the diagnostics of a missing or too small spill area.
//
//   llvm_sharc_v13_test squeeze <seed> <vectors>
//     llvm_sharc.v13.squeeze: every committed kernel of the earlier subsets
//     (abi/*.abi) compiled with max_regs 12, 8, 6, 5, 4 and 3 and a spill area,
//     so that most of them spill (branches, phis, DO loops with constant and
//     register counts, helper calls, DAG streams and circular buffers, i64
//     pairs, multifunction pairs); each variant that compiles uses at most
//     max_regs registers and agrees with the IR interpreter on the lane-local
//     executor (four options, I7 = 0/1, states carried). A variant may only be
//     refused with the documented diagnostic.
//
//   llvm_sharc_v13_test random <seed> <programs>
//     llvm_sharc.v13.random: the allocator property test. <programs> seeded
//     random IR kernels with high register pressure (18 inputs and state
//     words, operands drawn from every f32, i32 and i1 value in scope,
//     straight-line code, diamonds with phis, counted loops with carried
//     values, selects) are compiled with max_regs 16, 8 or 5; the executor
//     must agree with the interpreter on 24 vectors x 4 samples each. A
//     failure prints the seed, the program index and the IR
//     (`dump <seed> <index>` prints one program).
//
//   llvm_sharc_v13_test emulator <seed> <vectors>
//     llvm_sharc.v13.emulator: the asm21k words of the V13 kernels
//     (expected/asm21k_words_v13.tsv, route-2 build) equal the lab-asm words of
//     expected/<k>.s, decode with the real lab::v10::decode to sharc-kc's
//     listing and run on the real lab::v10::run (I7 = 0/1, junk in every
//     register, flag and spill word) bit-exactly against the IR interpreter and
//     native C, with steps equal to the lane-local executor's, empty stacks,
//     unchanged unnamed registers and no DM change outside the outputs, the
//     state words and the spill area. Every conditional instruction directly
//     follows its flag setter. The IR cases, 40 squeeze variants and 40 random
//     programs run there too (lab-asm words).
//
//   llvm_sharc_v13_test module <seed> <vectors>
//     llvm_sharc.v13.module: sharc-kc --module of the V13 kernels equals
//     expected/module_v13/<k>.s; the spill words are _priv + off right after
//     the slot layout, one `spill <off> <n>` header line, each word stored and
//     loaded only by Type 14; two placements of pads, outputs and _priv are
//     substituted, assembled with lab-asm and run on lab::v10 with junk in the
//     spill words, bit-exactly against the IR interpreter, with the same steps
//     as the absolute image and steps <= the syncCycles of
//     expected/module_v13/cycles.tsv.
#include <bit>
#include <cmath>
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
#include "v10_inputs.hpp"
#include "v11_inputs.hpp"
#include "v12_inputs.hpp"
#include "v13_inputs.hpp"
#include "v8_inputs.hpp"
#include "v9_inputs.hpp"
#ifdef LS_V13_EMULATOR
#include "lab/contract_v10.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk13 {
bool native_v13(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk13

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 40) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"shift16", "arp8", "chord4", "stress13"};
constexpr unsigned kSamples = 24;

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

std::string read(const std::string& path) {
  std::string t;
  sharc::read_text_file(path, t);
  return t;
}

bool compile_kernel(Compiled& c, const std::string& k) {
  const std::string dir = LS_DIR;
  const std::string text = read(dir + "/abi/" + k + ".abi");
  if (text.empty()) { c.why = "no abi"; return false; }
  return compile_text(c, text, dir + "/kernels/" + k + ".ll", true);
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

// ---------------------------------------------------- spill code rules
// IR-SUBSET-V13.md §3: spill stores and reloads are Type 14 moves of a word
// inside the spill area, a rematerialised constant is a Type 17 immediate;
// no spill instruction sits between a flag setter and its reader (it would
// break the setter rule); registers stay below max_regs.
bool flag_reader(const sharc::MInst& m) {
  if (m.op == sharc::MOp::label || m.op == sharc::MOp::loop_end || m.op == sharc::MOp::fentry ||
      m.op == sharc::MOp::exit || m.op == sharc::MOp::copy || m.op == sharc::MOp::do_loop)
    return false;
  if (m.op == sharc::MOp::iadd_ci || m.op == sharc::MOp::isub_ci) return true;
  return m.cond != sharc::Cond::always;
}
void spill_rules(const std::string& k, const sharc::Abi& abi, const sharc::MachineKernel& mk) {
  unsigned st = 0, ld = 0, rm = 0;
  std::map<int, std::pair<unsigned, unsigned>> per_word;
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    const sharc::MInst& m = mk.code[i];
    if (m.spill == 0) continue;
    const bool in_area = m.imm >= abi.spill_addr && m.imm < abi.spill_addr + abi.spill_len &&
                         m.imm - abi.spill_addr == static_cast<std::uint32_t>(m.spill_word);
    if (m.spill == 1) {
      ++st;
      ++per_word[m.spill_word].first;
      if (m.op != sharc::MOp::store_abs || !in_area || m.cond != sharc::Cond::always) fail(k + ": a spill store that is not DM(spill word) = Rn");
    } else if (m.spill == 2) {
      ++ld;
      ++per_word[m.spill_word].second;
      if (m.op != sharc::MOp::load_abs || !in_area || m.cond != sharc::Cond::always) fail(k + ": a reload that is not Rn = DM(spill word)");
    } else {
      ++rm;
      if (m.op != sharc::MOp::load_imm || m.cond != sharc::Cond::always) fail(k + ": a rematerialised constant that is not Rn = <data32>");
    }
    // The next real instruction must not read the flags of the one before this one.
    std::size_t j = i + 1;
    while (j < mk.code.size() && (mk.code[j].op == sharc::MOp::label || mk.code[j].op == sharc::MOp::loop_end)) ++j;
    if (j < mk.code.size() && mk.code[j].op != sharc::MOp::label && flag_reader(mk.code[j]) && j == i + 1 &&
        mk.code[j].op != sharc::MOp::jump_db)
      fail(k + ": spill code `" + sharc::inst_text(m, mk) + "` directly before the flag reader `" +
           sharc::inst_text(mk.code[j], mk) + "`");
  }
  if (st != mk.spills || ld != mk.reloads || rm != mk.remats) fail(k + ": spill counts differ from the code");
  if (per_word.size() != mk.spill_words) fail(k + ": " + std::to_string(per_word.size()) + " spill words used, stats say " + std::to_string(mk.spill_words));
  for (auto& [w, n] : per_word)
    if (!n.first || !n.second || w < 0 || static_cast<unsigned>(w) >= mk.spill_words)
      fail(k + ": spill word " + std::to_string(w) + " is not both stored and loaded");
  if (mk.regs_used > abi.max_regs) fail(k + ": uses " + std::to_string(mk.regs_used) + " registers, max_regs " + std::to_string(abi.max_regs));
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
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param || s.kind == sharc::SlotKind::param_array) {
            const std::size_t o = c.abi.flat(s.arg);
            const std::size_t len = s.kind == sharc::SlotKind::param_array ? s.len : 1;
            for (std::size_t x = 0; x < len; ++x) {
              a[o + x] = b[o + x] = in[o + x];
              for (Words& ew : e) ew[o + x] = in[o + x];
            }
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
// Hand-written IR with a small max_regs and a spill area: the constructs of
// IR-SUBSET-V13.md §3 where spill code must respect a rule.
struct IrCase { const char* name; const char* abi; const char* ir; };
#define SPILL "spill 0xC380 32\n"
const IrCase kIrCases[] = {
    // Values live across a helper call (the callee clobbers its registers;
    // without spilling the caller's values could not stay in registers).
    {"call",
     "kernel t\nmax_regs 4\n" SPILL "slot 0 a sync_in f32 0xC100\nslot 1 b sync_in f32 0xC102\nslot 2 c sync_in f32 0xC104\n"
     "slot 3 d sync_in i32 0xC106\nslot 4 o0 sync_out f32 0xC108\nslot 5 o1 sync_out f32 0xC10A\nslot 6 o2 sync_out i32 0xC10C\n",
     "define internal float @h(float %x, float %y) {\n  %m = fmul float %x, %y\n  %s = fadd float %m, %x\n  ret float %s\n}\n"
     "define void @t(ptr %pa, ptr %pb, ptr %pc, ptr %pd, ptr %o0, ptr %o1, ptr %o2) {\n"
     "  %a = load float, ptr %pa, align 4\n  %b = load float, ptr %pb, align 4\n  %c = load float, ptr %pc, align 4\n"
     "  %d = load i32, ptr %pd, align 4\n  %e = xor i32 %d, 1431655765\n"
     "  %r = call float @h(float %a, float %b)\n  %r2 = call float @h(float %r, float %c)\n"
     "  %u = fsub float %r2, %a\n  %v = fadd float %u, %b\n  %w = fmul float %v, %c\n"
     "  store float %w, ptr %o0, align 4\n  store float %r, ptr %o1, align 4\n  %f = add i32 %e, %d\n"
     "  store i32 %f, ptr %o2, align 4\n  ret void\n}\n"},
    // An i64 add (iadd then iadd with carry: a setter/reader pair) and i1
    // values, with every half live until the end.
    {"i64",
     "kernel t\nmax_regs 6\n" SPILL "slot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\nslot 2 c sync_in i32 0xC104\n"
     "slot 3 o0 sync_out i32 0xC108\nslot 4 o1 sync_out i32 0xC10A\nslot 5 o2 sync_out i32 0xC10C\nslot 6 o3 sync_out i32 0xC10E\n",
     "define void @t(ptr %pa, ptr %pb, ptr %pc, ptr %o0, ptr %o1, ptr %o2, ptr %o3) {\n"
     "  %a = load i32, ptr %pa, align 4\n  %b = load i32, ptr %pb, align 4\n  %c = load i32, ptr %pc, align 4\n"
     "  %x = zext i32 %a to i64\n  %y = zext i32 %b to i64\n  %ys = shl i64 %y, 32\n  %z = or i64 %ys, %x\n"
     "  %cc = zext i32 %c to i64\n  %s = add i64 %z, %cc\n  %lo = trunc i64 %s to i32\n  %hs = lshr i64 %s, 32\n"
     "  %hi = trunc i64 %hs to i32\n  %k1 = icmp slt i32 %a, %b\n  %k2 = icmp ult i32 %c, %a\n  %k = xor i1 %k1, %k2\n"
     "  %kz = zext i1 %k to i32\n  %m = select i1 %k1, i32 %lo, i32 %hi\n  store i32 %lo, ptr %o0, align 4\n"
     "  store i32 %hi, ptr %o1, align 4\n  store i32 %kz, ptr %o2, align 4\n  store i32 %m, ptr %o3, align 4\n  ret void\n}\n"},
    // A DO loop whose count is a guarded register, carrying a float and two
    // ints, with a value live across the whole loop.
    {"loopreg",
     "kernel t\nmax_regs 5\n" SPILL "slot 0 n sync_in i32 0xC100\nslot 1 a sync_in f32 0xC102\nslot 2 b sync_in i32 0xC104\n"
     "slot 3 g sync_in f32 0xC106\nslot 4 o0 sync_out f32 0xC108\nslot 5 o1 sync_out i32 0xC10A\nslot 6 o2 sync_out f32 0xC10C\n",
     "define void @t(ptr %pn, ptr %pa, ptr %pb, ptr %pg, ptr %o0, ptr %o1, ptr %o2) {\nentry:\n"
     "  %n = load i32, ptr %pn, align 4\n  %a = load float, ptr %pa, align 4\n  %b = load i32, ptr %pb, align 4\n"
     "  %g = load float, ptr %pg, align 4\n  %r = add i32 %n, -1\n  %ok = icmp ult i32 %r, 12\n"
     "  br i1 %ok, label %pre, label %done\npre:\n  br label %h\n"
     "h:\n  %i = phi i32 [ 0, %pre ], [ %i1, %h ]\n  %x = phi float [ %a, %pre ], [ %x1, %h ]\n"
     "  %y = phi i32 [ %b, %pre ], [ %y1, %h ]\n  %z = phi i32 [ 7, %pre ], [ %z1, %h ]\n"
     "  %xm = fmul float %x, 0x3FE8000000000000\n  %x1 = fadd float %xm, %g\n  %y1 = add i32 %y, %z\n  %z1 = xor i32 %z, %y\n"
     "  %i1 = add nuw nsw i32 %i, 1\n  %e = icmp eq i32 %i1, %n\n  br i1 %e, label %ex, label %h\n"
     "ex:\n  %xe = phi float [ %x1, %h ]\n  %ye = phi i32 [ %y1, %h ]\n  %ze = phi i32 [ %z1, %h ]\n  %yz = add i32 %ye, %ze\n"
     "  br label %done\n"
     "done:\n  %fx = phi float [ %a, %entry ], [ %xe, %ex ]\n  %fy = phi i32 [ %b, %entry ], [ %yz, %ex ]\n"
     "  store float %fx, ptr %o0, align 4\n  store i32 %fy, ptr %o1, align 4\n  %gg = fadd float %g, %a\n"
     "  store float %gg, ptr %o2, align 4\n  ret void\n}\n"},
    // A diamond whose join has six phis (float, i32, i1), all needed after it.
    {"phis",
     "kernel t\nmax_regs 4\n" SPILL "slot 0 a sync_in f32 0xC100\nslot 1 b sync_in f32 0xC102\nslot 2 i sync_in i32 0xC104\n"
     "slot 3 j sync_in i32 0xC106\nslot 4 o0 sync_out f32 0xC108\nslot 5 o1 sync_out f32 0xC10A\nslot 6 o2 sync_out i32 0xC10C\n"
     "slot 7 o3 sync_out i32 0xC10E\nslot 8 o4 sync_out i32 0xC110\n",
     "define void @t(ptr %pa, ptr %pb, ptr %pi, ptr %pj, ptr %o0, ptr %o1, ptr %o2, ptr %o3, ptr %o4) {\nentry:\n"
     "  %a = load float, ptr %pa, align 4\n  %b = load float, ptr %pb, align 4\n  %i = load i32, ptr %pi, align 4\n"
     "  %j = load i32, ptr %pj, align 4\n  %c = icmp slt i32 %i, %j\n  br i1 %c, label %l, label %r\n"
     "l:\n  %la = fadd float %a, %b\n  %li = sub i32 %i, %j\n  %lk = icmp eq i32 %li, 5\n  br label %m\n"
     "r:\n  %ra = fmul float %a, %b\n  %ri = xor i32 %i, %j\n  %rk = icmp ult i32 %ri, 1000\n  br label %m\n"
     "m:\n  %pa1 = phi float [ %la, %l ], [ %ra, %r ]\n  %pb1 = phi float [ %b, %l ], [ %a, %r ]\n"
     "  %pi1 = phi i32 [ %li, %l ], [ %ri, %r ]\n  %pj1 = phi i32 [ %j, %l ], [ %i, %r ]\n"
     "  %pk = phi i1 [ %lk, %l ], [ %rk, %r ]\n  %pc = phi i32 [ 1, %l ], [ 2, %r ]\n"
     "  %s1 = fsub float %pa1, %pb1\n  %s2 = fadd float %pb1, %a\n  %t1 = add i32 %pi1, %pj1\n  %t2 = sub i32 %pc, %pj1\n"
     "  %sel = select i1 %pk, i32 %t1, i32 %t2\n  store float %s1, ptr %o0, align 4\n  store float %s2, ptr %o1, align 4\n"
     "  store i32 %t1, ptr %o2, align 4\n  store i32 %t2, ptr %o3, align 4\n  store i32 %sel, ptr %o4, align 4\n  ret void\n}\n"},
};
#undef SPILL

void gen_case(const std::string& name, const sharc::Abi& abi, Words& w, Rng& r, unsigned v) {
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) continue;
    w[abi.flat(s.arg)] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : v11in::edge_word(r, (v + 3 * s.arg) % (2 * v11in::kEdges));
  }
  if (name == "loopreg") w[0] = v % 4 == 3 ? v11in::edge_word(r, v % 30) : 1u + r.u32() % 14u;
  if (name == "phis" && v % 3 == 0) w[3] = w[2] + (v % 2 ? 5u : 1u);
}

bool compile_case(Compiled& c, const IrCase& ic) { return compile_text(c, ic.abi, ic.ir, false); }

int golden(std::uint64_t seed, unsigned nvec) {
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    for (std::size_t o = 0; o < c.mk.size(); ++o) spill_rules(k + " option " + std::to_string(o), c.abi, c.mk[o]);
    if (!c.mk[0].spills || !c.mk[0].reloads) fail(k + ": the kernel does not spill");
    const GoldStats gs = golden_runs(k, c, seed, nvec, kSamples, [&](Words& w) { return hostk13::native_v13(k, w); },
                                     [&](Words& w, Rng& r, unsigned v, bool fresh) { v13in::gen(k, c.abi, w, r, v, fresh); });
    const sharc::MachineKernel& m = c.mk[0];
    std::printf("%-10s %3u instr, regs %u, spills %u, reloads %u, remats %u, spill words %u; vectors %u in-domain %u skipped %u "
                "(x %u samples)\n",
                k.c_str(), m.size, m.regs_used, m.spills, m.reloads, m.remats, m.spill_words, nvec, gs.valid, gs.skipped, kSamples);
    for (auto& [r, n] : gs.why) std::printf("           skipped: %u x %s\n", n, r.c_str());
    // i32 kernels: every word is in the domain; stress13: a float result may leave N0 (rare).
    if (k != "stress13" && gs.skipped) fail(k + ": in-domain vectors were rejected by the interpreter");
    if (gs.valid < nvec * 9 / 10) fail(k + ": too few in-domain vectors");
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_case(c, ic)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    for (std::size_t o = 0; o < c.mk.size(); ++o) spill_rules(std::string("IR ") + ic.name, c.abi, c.mk[o]);
    if (!c.mk[0].spills && !c.mk[0].remats) fail(std::string("IR case ") + ic.name + ": no spill code");
    const std::string nm = ic.name;
    const GoldStats gs = golden_runs("IR " + nm, c, seed, nvec, 1, nullptr,
                                     [&](Words& w, Rng& r, unsigned v, bool) { gen_case(nm, c.abi, w, r, v); });
    std::printf("IR %-7s %3u instr, regs %u (max_regs %u), spills %u, reloads %u, remats %u; vectors %u in-domain %u\n", ic.name,
                c.mk[0].size, c.mk[0].regs_used, c.abi.max_regs, c.mk[0].spills, c.mk[0].reloads, c.mk[0].remats, nvec, gs.valid);
    if (gs.valid < nvec / 2) fail(std::string("IR case ") + ic.name + ": too few in-domain vectors");
  }
  // Diagnostics: no spill area, a too small one (IR-SUBSET-V13.md §2).
  {
    const std::string dir = LS_DIR;
    std::string abi = read(dir + "/abi/shift16.abi");
    const std::string no_area = std::regex_replace(abi, std::regex("spill [^\n]*\n"), "");
    const std::string small = std::regex_replace(abi, std::regex("spill [^\n]*\n"), "spill 0xC380 3\n");
    Compiled a, b;
    if (compile_text(a, no_area, dir + "/kernels/shift16.ll", true) ||
        a.why.find("the .abi declares no spill area") == std::string::npos || a.why.find("register pressure exceeds max_regs=16") == std::string::npos)
      fail("shift16 without a spill area: " + a.why);
    if (compile_text(b, small, dir + "/kernels/shift16.ll", true) || b.why.find("spill words, but the .abi spill area has 3") == std::string::npos)
      fail("shift16 with 3 spill words: " + b.why);
    std::printf("diagnostics: no spill area: \"%s\"\n             3 words:       \"%s\"\n", a.why.c_str(), b.why.c_str());
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v13.golden: OK");
  return 0;
}

// ------------------------------------------------------------ squeeze
// The earlier kernels and their input generators (as tests/module.cpp).
const char* const kOld[] = {"gain_f32", "attenuverter", "mixer2", "muladd", "onepole", "phase_acc", "phase_u32", "gain_q31",
                            "clip_knee", "biquad", "ms_width", "pow_n", "smooth8", "decay_nest", "shaper2", "comp_knee",
                            "q31_pan", "iclamp", "phase64", "rect_limit", "quant", "fir8", "comb", "blockgain", "xorshift",
                            "bitcrush", "field12", "flagrot", "delayv", "gate_hyst", "gate_hyst_f", "gate_edge", "clock_div",
                            "chooser", "step_seq", "mul_const"};
enum class Family { v2, v7, v8, v9, v10, v11, v12 };
Family family(const std::string& k) {
  static const std::set<std::string> v2 = {"gain_f32", "attenuverter", "mixer2", "muladd",
                                           "onepole", "phase_acc", "phase_u32", "gain_q31"};
  if (v2.count(k)) return Family::v2;
  if (v8in::is_v8_kernel(k)) return Family::v8;
  if (k == "fir8" || k == "comb" || k == "blockgain" || k == "delayv") return Family::v9;
  if (k == "xorshift" || k == "bitcrush" || k == "field12" || k == "flagrot") return Family::v10;
  if (k == "gate_hyst" || k == "gate_hyst_f" || k == "gate_edge" || k == "clock_div") return Family::v11;
  if (k == "chooser" || k == "step_seq" || k == "mul_const") return Family::v12;
  return Family::v7;
}
std::uint32_t gen_v7(const std::string& k, const sharc::Slot& s, Rng& r, unsigned v) {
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
void gen_old(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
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
  }
}
unsigned samples_old(const std::string& k, const sharc::Abi& abi) {
  if (k == "xorshift") return 8;
  unsigned n = 1;
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::circ) n = std::max(n, 2 * s.len + 3);
    else if (s.kind == sharc::SlotKind::state || s.kind == sharc::SlotKind::state_array) n = std::max(n, 4u);
  return n;
}

// A 64-word spill area inside DM 0xC000-0xC3FF that overlaps no slot word.
std::uint32_t free_area(const sharc::Abi& abi, std::uint32_t n) {
  for (std::uint32_t base = 0xC3C0u; base >= 0xC000u; base -= 0x40u) {
    bool clash = false;
    for (const sharc::Slot& s : abi.slots) {
      const std::uint32_t len = (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out) ? 2 : s.len;
      if (s.addr < base + n && base < s.addr + len) clash = true;
      if (s.kind == sharc::SlotKind::circ && s.ptr >= base && s.ptr < base + n) clash = true;
    }
    if (!clash) return base;
  }
  return 0;
}

const unsigned kSqueeze[] = {12, 8, 6, 5, 4, 3};

struct Variant { std::string name, kernel, abi; unsigned regs; };
// Every squeeze variant (kernel x max_regs); text of the changed .abi.
std::vector<Variant> squeeze_variants() {
  std::vector<Variant> out;
  const std::string dir = LS_DIR;
  for (const char* kn : kOld) {
    std::string text = read(dir + "/abi/" + kn + ".abi"), err;
    sharc::Abi abi;
    if (!sharc::parse_abi(text, abi, err)) { fail(std::string(kn) + ": " + err); continue; }
    const std::uint32_t area = free_area(abi, 64);
    if (!area) { fail(std::string(kn) + ": no free spill area"); continue; }
    for (unsigned R : kSqueeze)
      out.push_back({std::string(kn) + "@" + std::to_string(R), kn, text + "max_regs " + std::to_string(R) + "\nspill " + hex(area) + " 64\n", R});
  }
  return out;
}

int squeeze(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  unsigned compiled = 0, spilled = 0, refused = 0, runs = 0;
  std::map<std::string, unsigned> reasons;
  for (const Variant& va : squeeze_variants()) {
    Compiled c;
    if (!compile_text(c, va.abi, dir + "/kernels/" + va.kernel + ".ll", true)) {
      ++refused;
      // The only accepted refusals: pressure that spilling cannot relieve (spill
      // temporaries, fixed call registers) at a tiny max_regs.
      const bool ok = c.why.find("even with spilling") != std::string::npos ||
                      c.why.find("fixed register") != std::string::npos;
      if (!ok) fail(va.name + ": refused with an unexpected diagnostic: " + c.why);
      ++reasons[c.why.substr(0, c.why.find(" at machine instruction"))];
      continue;
    }
    ++compiled;
    for (std::size_t o = 0; o < c.mk.size(); ++o) spill_rules(va.name, c.abi, c.mk[o]);
    if (c.mk[0].spills || c.mk[0].reloads || c.mk[0].remats) ++spilled;
    const std::string k = va.kernel;
    const GoldStats gs = golden_runs(va.name, c, seed, nvec, samples_old(k, c.abi), nullptr,
                                     [&](Words& w, Rng& r, unsigned v, bool fresh) { gen_old(k, c.abi, w, r, v, fresh); });
    runs += gs.valid;
    if (gs.valid < nvec / 4) {
      std::string why;
      for (auto& [r, n] : gs.why) why += "; " + std::to_string(n) + " x " + r;
      fail(va.name + ": too few in-domain vectors (" + std::to_string(gs.valid) + ")" + why);
    }
    std::printf("%-16s %3u instr, regs %2u, spills %3u, reloads %3u, remats %3u, words %2u; in-domain %u/%u\n", va.name.c_str(),
                c.mk[0].size, c.mk[0].regs_used, c.mk[0].spills, c.mk[0].reloads, c.mk[0].remats, c.mk[0].spill_words, gs.valid,
                nvec);
  }
  std::printf("squeeze: %u variants compiled (%u with spill code), %u refused, %u in-domain vectors agree\n", compiled, spilled,
              refused, runs);
  for (auto& [r, n] : reasons) std::printf("  refused %u x %s\n", n, r.c_str());
  if (spilled < 50) fail("too few squeeze variants spill: " + std::to_string(spilled));
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v13.squeeze: OK");
  return 0;
}

// ------------------------------------------------------------- random
// A seeded random IR kernel with high register pressure: 8 f32 and 8 i32
// inputs, an f32 and an i32 state word, 6 + 6 outputs; segments of straight
// code, diamonds (if/else with f32, i32 and i1 phis), counted single-block
// loops with carried values (and LCSSA exit phis), selects on icmp/fcmp and
// i1 values. Operands are drawn from every value still in scope, so many stay
// live for long. f32 operations are fadd, fsub and fmul by a constant (values
// stay far inside the numeric domain); i32: add, sub, and, or, xor, shifts by
// a constant, mul by a constant, zext of i1.
struct RandProg { std::string abi, ir; unsigned regs; };
struct RVal { std::string name; char t; };  // t: 'f' f32, 'i' i32, 'b' i1

RandProg random_program(std::uint64_t seed, unsigned idx) {
  Rng r(seed * 7919u + idx * 104729u + 17u);
  static const unsigned kRegs[] = {16, 8, 5};
  RandProg P;
  P.regs = kRegs[idx % 3];
  std::ostringstream abi, ir;
  abi << "kernel t\nmax_regs " << P.regs << "\nspill 0xC380 128\n";
  std::vector<std::string> params;
  unsigned slot = 0;
  for (unsigned n = 0; n < 8; ++n, ++slot) abi << "slot " << slot << " f" << n << " sync_in f32 " << hex(0xC100u + 2 * slot) << "\n";
  for (unsigned n = 0; n < 8; ++n, ++slot) abi << "slot " << slot << " i" << n << " sync_in i32 " << hex(0xC100u + 2 * slot) << "\n";
  abi << "slot " << slot << " sf state f32 0xC200\n";
  ++slot;
  abi << "slot " << slot << " si state i32 0xC201\n";
  ++slot;
  for (unsigned n = 0; n < 6; ++n, ++slot) abi << "slot " << slot << " of" << n << " sync_out f32 " << hex(0xC140u + 2 * n) << "\n";
  for (unsigned n = 0; n < 6; ++n, ++slot) abi << "slot " << slot << " oi" << n << " sync_out i32 " << hex(0xC150u + 2 * n) << "\n";
  P.abi = abi.str();

  unsigned id = 0;
  auto nm = [&] { return "%v" + std::to_string(id++); };
  std::vector<RVal> pool;
  std::string block = "entry";
  std::ostringstream body;
  auto pick = [&](char t) -> std::string {
    std::vector<std::size_t> c;
    for (std::size_t x = 0; x < pool.size(); ++x)
      if (pool[x].t == t) c.push_back(x);
    // Mostly any value in scope (long live ranges), sometimes a recent one.
    if (r.u32() % 3 == 0 && c.size() > 4) return pool[c[c.size() - 1 - r.u32() % 4]].name;
    return pool[c[r.u32() % c.size()]].name;
  };
  auto has = [&](char t) {
    for (const RVal& v : pool) if (v.t == t) return true;
    return false;
  };
  // fmul constants 1/2, 3/4, 5/4, 3/2, -3/8, -7/4: no product of them is -1,
  // 13/16 or 19/16 times another, so x +- k*y below is never an exact zero by
  // construction (only by a numeric coincidence).
  static const char* const kFC[] = {"0x3FE0000000000000", "0x3FE8000000000000", "0x3FF4000000000000", "0xBFD8000000000000",
                                    "0x3FF8000000000000", "0xBFFC000000000000"};
  static const char* const kHelper[] = {"0x3FEA000000000000", "0x3FF3000000000000"};  // 13/16, 19/16
  static const char* const kIC[] = {"0", "1", "-1", "7", "255", "-2147483648", "2147483647", "65536", "-300", "12345"};
  auto icst = [&] { return r.u32() % 3 == 0 ? std::string(kIC[r.u32() % 10]) : std::to_string(static_cast<std::int32_t>(r.u32() % 2000u) - 1000); };
  auto ival = [&] { return r.u32() % 6 == 0 ? icst() : pick('i'); };
  auto op = [&] {
    const unsigned k = r.u32() % 20;
    const std::string d = nm();
    if (k < 6) {
      static const char* const fo[] = {"fadd", "fsub", "fadd", "fsub"};
      if (k < 4) {
        // distinct operands (x - x is an exact zero, outside the domain)
        const std::string a = pick('f');
        std::string b = pick('f');
        for (int t = 0; t < 8 && b == a; ++t) b = pick('f');
        if (b == a) b = pool[0].name == a ? pool[1].name : pool[0].name;
        body << "  " << d << "k = fmul float " << b << ", " << kHelper[r.u32() % 2] << "\n";
        body << "  " << d << " = " << fo[k] << " float " << a << ", " << d << "k\n";
      }
      else body << "  " << d << " = fmul float " << pick('f') << ", " << kFC[r.u32() % 6] << "\n";
      pool.push_back({d, 'f'});
    } else if (k < 13) {
      static const char* const io[] = {"add", "sub", "and", "or", "xor", "add", "xor"};
      const unsigned q = r.u32() % 10;
      if (q < 7) body << "  " << d << " = " << io[q] << " i32 " << pick('i') << ", " << ival() << "\n";
      else if (q < 9) {
        static const char* const so[] = {"shl", "lshr", "ashr"};
        body << "  " << d << " = " << so[r.u32() % 3] << " i32 " << pick('i') << ", " << 1 + r.u32() % 31 << "\n";
      } else {
        static const int mc[] = {3, 5, -7, 10, 100, 255, -1};
        body << "  " << d << " = mul i32 " << pick('i') << ", " << mc[r.u32() % 7] << "\n";
      }
      pool.push_back({d, 'i'});
    } else if (k < 16) {
      static const char* const cc[] = {"slt", "sgt", "eq", "ne", "ult", "uge", "sle"};
      if (r.u32() % 4 == 0) {
        static const char* const fc[] = {"olt", "ogt", "oge", "ole"};
        body << "  " << d << " = fcmp " << fc[r.u32() % 4] << " float " << pick('f') << ", " << pick('f') << "\n";
      } else {
        body << "  " << d << " = icmp " << cc[r.u32() % 7] << " i32 " << pick('i') << ", " << ival() << "\n";
      }
      pool.push_back({d, 'b'});
    } else if (k < 19 && has('b')) {
      const unsigned q = r.u32() % 5;
      const std::string c = pick('b');
      if (q < 2) {
        const std::string a = pick('f');
        std::string b = pick('f');
        for (int t = 0; t < 8 && b == a; ++t) b = pick('f');
        body << "  " << d << " = select i1 " << c << ", float " << a << ", float " << (b == a ? "0x3FF0000000000000" : b) << "\n";
        pool.push_back({d, 'f'});
      }
      else if (q < 4) { body << "  " << d << " = select i1 " << c << ", i32 " << pick('i') << ", i32 " << ival() << "\n"; pool.push_back({d, 'i'}); }
      else {
        static const char* const bo[] = {"and", "or", "xor"};
        body << "  " << d << " = " << bo[r.u32() % 3] << " i1 " << c << ", " << pick('b') << "\n";
        pool.push_back({d, 'b'});
      }
    } else if (has('b')) {
      body << "  " << d << " = zext i1 " << pick('b') << " to i32\n";
      pool.push_back({d, 'i'});
    } else {
      body << "  " << d << " = xor i32 " << pick('i') << ", " << icst() << "\n";
      pool.push_back({d, 'i'});
    }
  };
  ir << "define void @t(";
  for (unsigned n = 0; n < 30; ++n) ir << (n ? ", " : "") << "ptr %p" << n;
  ir << ") {\nentry:\n";
  for (unsigned n = 0; n < 8; ++n) { const std::string d = nm(); body << "  " << d << " = load float, ptr %p" << n << ", align 4\n"; pool.push_back({d, 'f'}); }
  for (unsigned n = 0; n < 8; ++n) { const std::string d = nm(); body << "  " << d << " = load i32, ptr %p" << 8 + n << ", align 4\n"; pool.push_back({d, 'i'}); }
  { const std::string d = nm(); body << "  " << d << " = load float, ptr %p16, align 4\n"; pool.push_back({d, 'f'}); }
  { const std::string d = nm(); body << "  " << d << " = load i32, ptr %p17, align 4\n"; pool.push_back({d, 'i'}); }
  unsigned blk = 0;
  const unsigned segs = 3 + r.u32() % 4;
  for (unsigned sg = 0; sg < segs; ++sg) {
    const unsigned kind = r.u32() % 3;
    const unsigned ops = 4 + r.u32() % 10;
    if (kind == 0 || !has('b')) {
      for (unsigned n = 0; n < ops; ++n) op();
    } else if (kind == 1) {  // diamond
      const std::string L = "l" + std::to_string(blk), R = "r" + std::to_string(blk), M = "m" + std::to_string(blk);
      ++blk;
      body << "  br i1 " << pick('b') << ", label %" << L << ", label %" << R << "\n";
      const std::size_t keep = pool.size();
      const unsigned nphi = 2 + r.u32() % 6;
      std::vector<char> pt(nphi);
      for (char& t : pt) t = "ffiiib"[r.u32() % 6];
      std::vector<std::string> lv(nphi), rv(nphi);
      for (int side = 0; side < 2; ++side) {
        body << (side ? R : L) << ":\n";
        const unsigned n = 1 + r.u32() % 6;
        for (unsigned x = 0; x < n; ++x) op();
        for (unsigned x = 0; x < nphi; ++x) {
          const char t = pt[x];
          std::string v;
          if (t == 'b' && !has('b')) v = "false";
          else if (t == 'i' && r.u32() % 5 == 0) v = icst();
          else v = pick(t);
          // f32: the two incoming values differ (x - phi(x, x) would be an
          // exact zero, outside the numeric domain)
          for (int u = 0; u < 8 && side && t == 'f' && v == lv[x]; ++u) v = pick(t);
          if (side && t == 'f' && v == lv[x]) v = "0x3FF0000000000000";
          (side ? rv : lv)[x] = v;
        }
        body << "  br label %" << M << "\n";
        pool.resize(keep);
      }
      body << M << ":\n";
      for (unsigned x = 0; x < nphi; ++x) {
        const std::string d = nm();
        const char* ty = pt[x] == 'f' ? "float" : pt[x] == 'i' ? "i32" : "i1";
        body << "  " << d << " = phi " << ty << " [ " << lv[x] << ", %" << L << " ], [ " << rv[x] << ", %" << R << " ]\n";
        pool.push_back({d, pt[x]});
      }
      block = M;
    } else {  // counted loop, one block
      const std::string H = "h" + std::to_string(blk), X = "x" + std::to_string(blk);
      ++blk;
      const unsigned trips = 2 + r.u32() % 5;
      body << "  br label %" << H << "\n" << H << ":\n";
      const std::string iv = nm(), in = nm();
      const unsigned nc = 1 + r.u32() % 4;
      std::vector<RVal> car;
      std::vector<std::string> init;
      for (unsigned x = 0; x < nc; ++x) {
        const char t = "ffii"[r.u32() % 4];
        car.push_back({nm(), t});
        init.push_back(pick(t));
      }
      std::ostringstream phis;
      phis << "  " << iv << " = phi i32 [ 0, %" << block << " ], [ " << in << ", %" << H << " ]\n";
      const std::size_t keep = pool.size();
      std::ostringstream save;
      save.swap(body);
      for (const RVal& c : car) pool.push_back(c);
      const unsigned n = 2 + r.u32() % 6;
      for (unsigned x = 0; x < n; ++x) op();
      std::vector<std::string> next;
      for (const RVal& c : car) {
        // the next value: a fresh op on the carried value (f32 stays bounded:
        // a convex-ish mix with a factor 0.5 or 0.75)
        const std::string d = nm();
        if (c.t == 'f') body << "  " << d << " = fmul float " << c.name << ", " << (r.u32() % 2 ? "0x3FE0000000000000" : "0x3FE8000000000000") << "\n"
                             << "  " << d << "s = fadd float " << d << ", " << pick('f') << "\n";
        else body << "  " << d << " = add i32 " << c.name << ", " << pick('i') << "\n" << "  " << d << "s = xor i32 " << d << ", " << ival() << "\n";
        next.push_back(d + "s");
      }
      body << "  " << in << " = add nuw nsw i32 " << iv << ", 1\n";
      const std::string e = nm();
      body << "  " << e << " = icmp eq i32 " << in << ", " << trips << "\n  br i1 " << e << ", label %" << X << ", label %" << H << "\n";
      for (std::size_t x = 0; x < car.size(); ++x)
        phis << "  " << car[x].name << " = phi " << (car[x].t == 'f' ? "float" : "i32") << " [ " << init[x] << ", %" << block << " ], [ "
             << next[x] << ", %" << H << " ]\n";
      const std::string loop = body.str();
      body.swap(save);
      body << phis.str() << loop << X << ":\n";
      pool.resize(keep);
      for (std::size_t x = 0; x < car.size(); ++x) {
        const std::string d = nm();
        body << "  " << d << " = phi " << (car[x].t == 'f' ? "float" : "i32") << " [ " << next[x] << ", %" << H << " ]\n";
        pool.push_back({d, car[x].t});
      }
      block = X;
    }
  }
  // Outputs and state: the most recent values (and a few early ones).
  std::vector<std::string> fs, is;
  for (auto it = pool.rbegin(); it != pool.rend(); ++it) {
    if (it->t == 'f' && fs.size() < 7) fs.push_back(it->name);
    if (it->t == 'i' && is.size() < 7) is.push_back(it->name);
  }
  while (fs.size() < 7) fs.push_back(pick('f'));
  while (is.size() < 7) is.push_back(pick('i'));
  if (r.u32() % 2) { fs[5] = pick('f'); is[5] = pick('i'); }
  const std::string sf = nm();
  body << "  " << sf << " = fmul float " << fs[6] << ", 0x3FE0000000000000\n";
  body << "  store float " << sf << ", ptr %p16, align 4\n  store i32 " << is[6] << ", ptr %p17, align 4\n";
  for (unsigned n = 0; n < 6; ++n) body << "  store float " << fs[n] << ", ptr %p" << 18 + n << ", align 4\n";
  for (unsigned n = 0; n < 6; ++n) body << "  store i32 " << is[n] << ", ptr %p" << 24 + n << ", align 4\n";
  body << "  ret void\n}\n";
  ir << body.str();
  P.ir = ir.str();
  return P;
}

void gen_random(const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out || (!fresh && s.kind == sharc::SlotKind::state)) continue;
    std::uint32_t x;
    if (s.type == sharc::Scalar::f32) {
      const float m = 1.0f + r.unit();
      const int e = static_cast<int>(r.u32() % 9u) - 5;
      x = W(std::ldexp(r.u32() % 2 ? -m : m, e));
      if ((v + s.arg) % 11 == 0) x = W(s.arg % 2 ? 1.0f : -2.5f);
    } else {
      x = (v + s.arg) % 3 == 0 ? v11in::edge_word(r, r.u32() % (2 * v11in::kEdges)) : r.u32() % 4 == 0 ? r.u32() % 16u : r.u32();
    }
    w[abi.flat(s.arg)] = x;
  }
}

int random_mode(std::uint64_t seed, unsigned progs) {
  unsigned compiled = 0, refused = 0, spilled = 0, vecs = 0, st = 0, ld = 0;
  for (unsigned p = 0; p < progs; ++p) {
    const RandProg P = random_program(seed, p);
    Compiled c;
    const int before = failures;
    if (!compile_text(c, P.abi, P.ir, false)) {
      const bool ok = c.why.find("even with spilling") != std::string::npos && P.regs <= 5;
      if (!ok) fail("random program " + std::to_string(p) + " (seed " + std::to_string(seed) + ", max_regs " + std::to_string(P.regs) + "): " + c.why);
      ++refused;
    } else {
      ++compiled;
      for (std::size_t o = 0; o < c.mk.size(); ++o) spill_rules("random " + std::to_string(p), c.abi, c.mk[o]);
      if (c.mk[0].spills) ++spilled;
      st += c.mk[0].spills;
      ld += c.mk[0].reloads;
      const GoldStats gs = golden_runs("random " + std::to_string(p), c, seed + p, 24, 4, nullptr,
                                       [&](Words& w, Rng& r, unsigned v, bool fresh) { gen_random(c.abi, w, r, v, fresh); });
      vecs += gs.valid;
      if (gs.valid < 12) {
        std::string why;
        for (auto& [r, n] : gs.why) why += "; " + std::to_string(n) + " x " + r;
        fail("random program " + std::to_string(p) + ": too few in-domain vectors (" + std::to_string(gs.valid) + ")" + why);
      }
    }
    if (failures != before && failures < 6)
      std::fprintf(stderr, "--- random program %u (seed %llu)\n%s%s", p, static_cast<unsigned long long>(seed), P.abi.c_str(), P.ir.c_str());
  }
  std::printf("random: %u programs, %u compiled (%u spill; %u spill stores, %u reloads in all), %u refused at max_regs 5, %u "
              "in-domain vectors x 4 samples agree\n",
              progs, compiled, spilled, st, ld, refused, vecs);
  if (spilled < progs / 2) fail("too few random programs spill");
  if (refused > progs / 10) fail("too many random programs refused");
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v13.random: OK");
  return 0;
}

#ifdef LS_V13_EMULATOR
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

// ---- placements: the DM address of every slot word (module.cpp's scheme).
struct Place {
  std::string name;
  std::vector<std::uint32_t> addr, ptr;      // per argument: first word; circ: pointer word
  std::vector<v10::Region> regions;
  std::map<std::string, std::uint32_t> sym;  // module symbol -> address (empty: absolute image)
  bool param_pad = true;                     // a param is a sync pad pair (module) or one word (absolute)
  std::uint32_t spill = 0;                   // the first spill word
};

Place absolute_place(const sharc::Abi& abi) {
  Place p;
  p.name = "absolute";
  p.param_pad = false;
  for (const sharc::Slot& s : abi.slots) {
    p.addr.push_back(s.addr);
    p.ptr.push_back(s.ptr);
  }
  p.spill = abi.spill_addr;
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  return p;
}

// Placement n of a module image (P0: ascending with gaps; P1: pads in reverse
// order, odd private base). The spill words follow the private layout.
Place module_place(const sharc::Abi& abi, const sharc::ModuleLayout& lay, unsigned n, unsigned nspill) {
  Place p;
  p.name = "P" + std::to_string(n);
  p.addr.assign(abi.slots.size(), 0);
  p.ptr.assign(abi.slots.size(), 0);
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
    if (lay.priv_off[s.arg] >= 0) {
      p.addr[s.arg] = priv + static_cast<std::uint32_t>(lay.priv_off[s.arg]);
      p.ptr[s.arg] = p.addr[s.arg] + s.len;
    }
  p.sym["_priv"] = priv;
  p.spill = priv + lay.priv_size;
  if (lay.priv_size + nspill) p.regions.push_back({priv, priv + lay.priv_size + nspill - 1, true, true});
  return p;
}

// Junk in every register, flag and spill word; DM holds exactly the placed
// slot words (a sync pair's other half is a marker) and the spill area.
v10::Machine machine_for(const v10::Machine& prog, const sharc::Abi& abi, const Place& p, const Words& w, unsigned i7,
                         std::uint32_t nspill) {
  v10::Machine m = prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  m.status.sv = m.status.sz = true;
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
      case sharc::SlotKind::state_array:
      case sharc::SlotKind::param_array:
        for (std::uint32_t e = 0; e < s.len; ++e) m.dm[a + e] = w[o + e];
        break;
      case sharc::SlotKind::circ:
        for (std::uint32_t e = 0; e < s.len; ++e) m.dm[a + e] = w[o + e];
        m.dm[p.ptr[s.arg]] = a + (w[o + s.len] - s.addr);
        break;
    }
  }
  // Spill words: junk (a reload before its store would be visible). In the
  // absolute image the whole .abi area is present, so a word beyond the
  // kernel's spill words that changed is caught too.
  const std::uint32_t n = p.param_pad ? nspill : abi.spill_len;
  for (std::uint32_t j = 0; j < n; ++j) m.dm[p.spill + j] = 0x5B110000u ^ (j * 0x01000193u) ^ i7;
  return m;
}

std::set<std::uint32_t> changeable(const sharc::Abi& abi, const Place& p, unsigned i7, std::uint32_t nspill) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    const std::uint32_t a = p.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) out.insert(a + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(a);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) out.insert(a + e);
    if (s.kind == sharc::SlotKind::circ) out.insert(p.ptr[s.arg]);
  }
  for (std::uint32_t j = 0; j < nspill; ++j) out.insert(p.spill + j);
  return out;
}

void read_back(const v10::Machine& m, const sharc::Abi& abi, const Place& p, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(a + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(a);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = m.dm.at(a + e);
    if (s.kind == sharc::SlotKind::circ) w[o + s.len] = s.addr + (m.dm.at(p.ptr[s.arg]) - a);
  }
}

struct Image {
  Place place;
  v10::Machine prog;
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

struct Outcome { v10::Error error = v10::Error::ok; std::uint64_t steps = 0; std::uint32_t pc = 0; Words words; };

// One sample on one image, with the machine-level invariants.
Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7, std::uint32_t nspill,
                bool dag) {
  Outcome o;
  v10::Machine m = machine_for(img.prog, abi, img.place, w, i7, nspill);
  const v10::Machine before = m;
  const v10::RunResult rr = v10::run(m, abi.ret_sync, 1u << 22);
  o.error = rr.error;
  o.steps = rr.steps;
  o.pc = rr.pc;
  if (rr.error != v10::Error::ok) return o;
  const std::string where = k + " " + img.place.name + " I7=" + std::to_string(i7);
  if (m.pc != abi.ret_sync) fail(where + ": did not stop at ret_sync");
  if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(where + ": PC or loop stack not empty at ret_sync");
  if (m.pending_slots != 0) fail(where + ": delay slots pending at ret_sync");
  const auto ch = changeable(abi, img.place, i7, nspill);
  if (m.dm.size() != before.dm.size()) fail(where + ": DM words created outside the slots and the spill area");
  for (const auto& [a, x] : before.dm)
    if (!ch.count(a) && m.dm.at(a) != x) fail(where + ": DM word " + hex(a) + " outside the outputs, state and spill words changed");
  for (unsigned r = 0; r < 16; ++r)
    if (!img.named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(where + ": unnamed R" + std::to_string(r) + " changed");
  for (unsigned r = 0; r < 8 && !dag; ++r)
    if (m.i[r] != before.i[r] || m.m[r] != before.m[r] || m.b[r] != before.b[r] || m.l[r] != before.l[r])
      fail(where + ": a DAG register changed");
  if (m.i[7] != i7 || m.l[7] != 0) fail(where + ": I7/L7 changed");
  if (m.pm != before.pm) fail(where + ": PM changed");
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  return o;
}

// IR-SUBSET-V10.md §5 / V11 §1: every conditional instruction directly
// follows the ALU op that sets its flags; only the exit JUMP (DB) may sit
// between them (in its delay slot). Spill code never does.
void listing_rules(const std::string& k, const std::vector<sharc::LogicalInst7>& lst) {
  static const std::set<std::string> setters = {"comp_i32", "comp_f32", "pass_i32", "add_i32", "sub_i32", "and_i32",
                                                "or_i32",   "xor_i32",  "min_i32",  "max_i32", "not_i32", "add_ci_i32",
                                                "sub_ci_i32"};
  for (std::size_t i = 0; i < lst.size(); ++i) {
    const bool ci = lst[i].op == "add_ci_i32" || lst[i].op == "sub_ci_i32";
    if (lst[i].cond == "always" && !ci) continue;
    std::size_t j = i;
    if (j > 0 && lst[j - 1].op == "jump" && lst[j - 1].delayed) --j;
    if (j == 0 || !(setters.count(lst[j - 1].op) || (lst[j - 1].op != "nop" && setters.count(lst[j - 1].cop) &&
                                                     lst[j - 1].cond != "always")))
      fail(k + ": the flag reader `" + lst[i].source + "` does not directly follow its flag setter (`" +
           (j > 0 ? lst[j - 1].source : std::string("entry")) + "`)");
  }
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

// rows (asm21k or lab-asm words) == sharc-kc's listing, decoded by the real
// lab::v10 decoder; then the absolute image runs S samples per vector, states
// carried, against the IR interpreter (and native C), I7 = 0/1.
void machine_check(const std::string& k, Compiled& c, const std::vector<Row>& rows, std::uint64_t seed, unsigned nvec, unsigned S,
                   const Native& native, const Gen& g, bool same_text) {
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
    v10::Instruction want;
    std::string why;
    if (!to_v10(l, want, why)) { fail(k + ": " + why); return; }
    const v10::Decoded got = v10::decode(r.word);
    if (got.error != v10::Error::ok || !got.instruction) { fail(k + ": decode error on `" + r.text + "`"); return; }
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
      if (!sharc::interpret(*c.ck, gold).in_domain) { ++out; break; }
      if (native && !native(nat)) { ++out; break; }
      if (!native) nat = gold;
      bool ok = true;
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        const Outcome o = run_one(k, c.abi, img, w, i7, mk.spill_words, c.ck->uses_dag);
        if (o.error != v10::Error::ok) {
          fail(k + " v" + std::to_string(v) + " s" + std::to_string(n) + " I7=" + std::to_string(i7) + ": run error " +
               std::to_string(static_cast<int>(o.error)) + " at " + hex(o.pc));
          ok = false;
          continue;
        }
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
      if (!ok) break;
      w = gold;
    }
  }
  std::printf("%-16s %3zu words (%s, decoded); spill words %u; emulator runs %u (vectors %u x <= %u samples, out of domain %u, "
              "steps %llu..%llu)\n",
              k.c_str(), lst.size(), same_text ? "asm21k == lab-asm" : "lab-asm", mk.spill_words, ran, nvec, S, out,
              static_cast<unsigned long long>(ran ? min_steps : 0), static_cast<unsigned long long>(max_steps));
  if (ran < nvec) fail(k + ": too few emulator runs");
}

bool lab_rows(const std::string& k, Compiled& c, std::vector<Row>& rows) {
  const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]));
  if (!prog.ok()) { fail(k + ": lab-asm rejects the output: " + prog.errors[0].message); return false; }
  for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
  return true;
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v13.tsv");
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
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const auto& rows = fixture[k];
    std::string src;
    if (!sharc::read_text_file(dir + "/expected/" + k + ".s", src)) { fail(k + ": no expected .s"); continue; }
    if (!sharc::golden_text_equal(src, sharc::emit_asm(*c.ck, c.mk[0]))) fail(k + ": expected/" + k + ".s is stale");
    const lab::assembler::Program prog = lab::assembler::assemble(src);
    if (!prog.ok()) { fail(k + ": lab-asm rejects expected/" + k + ".s"); continue; }
    if (prog.items.size() != rows.size()) fail(k + ": lab-asm gives " + std::to_string(prog.items.size()) + " words");
    for (std::size_t i = 0; i < prog.items.size() && i < rows.size(); ++i)
      if (prog.items[i].word != rows[i].word || prog.items[i].addr != rows[i].pm) {
        char b[200];
        std::snprintf(b, sizeof b, "%s: `%s` asm21k %012llx lab-asm %012llx", k.c_str(), rows[i].text.c_str(),
                      static_cast<unsigned long long>(rows[i].word), static_cast<unsigned long long>(prog.items[i].word));
        fail(b);
      }
    machine_check(k, c, rows, seed, nvec, kSamples, [&](Words& w) { return hostk13::native_v13(k, w); },
                  [&](Words& w, Rng& r, unsigned v, bool fresh) { v13in::gen(k, c.abi, w, r, v, fresh); }, true);
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    std::vector<Row> rows;
    if (!compile_case(c, ic)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    if (!lab_rows(ic.name, c, rows)) continue;
    const std::string nm = ic.name;
    machine_check("IR " + nm, c, rows, seed, nvec / 2, 1, nullptr, [&](Words& w, Rng& r, unsigned v, bool) { gen_case(nm, c.abi, w, r, v); },
                  false);
  }
  // 40 squeeze variants (every 5th) and 40 random programs on the real machine.
  {
    const std::string d = LS_DIR;
    const auto vars = squeeze_variants();
    unsigned n = 0;
    for (std::size_t i = 0; i < vars.size() && n < 40; i += 5) {
      const Variant& va = vars[i];
      Compiled c;
      std::vector<Row> rows;
      if (!compile_text(c, va.abi, d + "/kernels/" + va.kernel + ".ll", true)) continue;
      if (!lab_rows(va.name, c, rows)) continue;
      ++n;
      const std::string k = va.kernel;
      machine_check(va.name, c, rows, seed, 24, samples_old(k, c.abi), nullptr,
                    [&](Words& w, Rng& r, unsigned v, bool fresh) { gen_old(k, c.abi, w, r, v, fresh); }, false);
    }
    if (n < 30) fail("too few squeeze variants on the machine");
    for (unsigned p = 0; p < 40; ++p) {
      const RandProg P = random_program(seed + 100, p);
      Compiled c;
      std::vector<Row> rows;
      if (!compile_text(c, P.abi, P.ir, false)) continue;
      if (!lab_rows("random " + std::to_string(p), c, rows)) continue;
      machine_check("random " + std::to_string(p), c, rows, seed + p, 12, 4, nullptr,
                    [&](Words& w, Rng& r, unsigned v, bool fresh) { gen_random(c.abi, w, r, v, fresh); }, false);
    }
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v13.emulator: OK");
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
    std::ifstream in(dir + "/expected/module_v13/cycles.tsv");
    std::string line;
    std::getline(in, line);
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::vector<std::string> f;
      for (std::string x; std::getline(ls, x, '\t');) f.push_back(x);
      if (f.size() == 8) cycles[f[0]] = std::stoull(f[7]);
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
    if (!sharc::read_text_file(dir + "/expected/module_v13/" + k + ".s", text) || !sharc::golden_text_equal(text, *mtext))
      fail(k + ": expected/module_v13/" + k + ".s is missing or stale");
    const sharc::ModuleLayout lay = sharc::module_layout(c.abi);
    // §4: one `spill <off> <n>` line, off right after the layout (no scratch
    // words in these kernels), n the kernel's spill words; each word only in
    // Type 14 moves, stored and loaded.
    {
      static const std::regex re(R"(^ \*   spill (\d+) (\d+)$)");
      std::istringstream in(*mtext);
      unsigned lines = 0;
      for (std::string line; std::getline(in, line);) {
        std::smatch m;
        if (std::regex_match(line, m, re)) {
          ++lines;
          if (std::stoul(m[1].str()) != lay.priv_size || std::stoul(m[2].str()) != mk.spill_words)
            fail(k + ": spill line `" + line + "` is not `spill " + std::to_string(lay.priv_size) + " " + std::to_string(mk.spill_words) + "`");
        }
      }
      if (lines != 1) fail(k + ": " + std::to_string(lines) + " spill header lines");
      std::map<std::uint32_t, std::pair<unsigned, unsigned>> use;
      static const std::regex st(R"(^\s+DM\(_priv \+ (\d+)\) = R\d+;\s+/\* T14 )"), ld(R"(^\s+R\d+ = DM\(_priv \+ (\d+)\);\s+/\* T14 )"),
          any(R"(_priv \+ (\d+))");
      std::istringstream in2(*mtext);
      for (std::string line; std::getline(in2, line);) {
        if (line.rfind(" *", 0) == 0 || line.rfind("/*", 0) == 0) continue;
        std::smatch m;
        const std::string code = line.substr(0, line.find("/*"));
        if (!std::regex_search(code, m, any)) continue;
        const std::uint32_t off = static_cast<std::uint32_t>(std::stoul(m[1].str()));
        if (off < lay.priv_size) continue;
        if (std::regex_search(line, m, st)) ++use[off].first;
        else if (std::regex_search(line, m, ld)) ++use[off].second;
        else fail(k + ": spill word used outside a Type 14 move: " + line);
      }
      for (std::uint32_t j = 0; j < mk.spill_words; ++j) {
        const auto& u = use[lay.priv_size + j];
        if (!u.first || !u.second) fail(k + ": spill word " + std::to_string(j) + " is not both stored and loaded");
      }
      if (use.size() != mk.spill_words) fail(k + ": words beyond the spill words are used");
    }
    std::vector<Image> imgs(3);
    imgs[0].place = absolute_place(c.abi);
    imgs[1].place = module_place(c.abi, lay, 0, mk.spill_words);
    imgs[2].place = module_place(c.abi, lay, 1, mk.spill_words);
    bool built = true;
    for (std::size_t n = 0; n < imgs.size() && built; ++n) {
      std::string serr;
      const std::string t = n == 0 ? sharc::emit_asm(*c.ck, mk) : substitute(*mtext, imgs[n].place, serr);
      if (!serr.empty()) { fail(k + ": " + serr); built = false; break; }
      lab::assembler::Options opt;
      opt.frame.base = c.abi.code_base;
      opt.frame.externs = {{"ret_sync", c.abi.ret_sync}};
      const lab::assembler::Program prog = lab::assembler::assemble(t, opt);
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
      v13in::gen(k, c.abi, w, rng, v, true);
      for (unsigned n = 0; n < kSamples; ++n) {
        if (n > 0) {
          Words in = w;
          v13in::gen(k, c.abi, in, rng, v + n, false);
          for (const sharc::Slot& s : c.abi.slots)
            if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) w[c.abi.flat(s.arg)] = in[c.abi.flat(s.arg)];
        }
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain || !hostk13::native_v13(k, nat)) { fail(k + ": out of domain"); break; }
        for (unsigned i7 = 0; i7 < 2; ++i7) {
          std::vector<Outcome> res;
          for (const Image& img : imgs) res.push_back(run_one(k, c.abi, img, w, i7, mk.spill_words, false));
          for (std::size_t m = 0; m < res.size(); ++m) {
            if (res[m].error != v10::Error::ok) { fail(k + " " + imgs[m].place.name + ": run error"); continue; }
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
    if (cy == cycles.end()) fail(k + ": not in expected/module_v13/cycles.tsv");
    else if (max_steps > cy->second) fail(k + ": " + std::to_string(max_steps) + " steps exceed syncCycles " + std::to_string(cy->second));
    std::printf("%-10s module: %3u instr, private words %u (slot layout %u, spill words %u at _priv + %u); runs %u x 3 images "
                "(vectors %u x %u samples), max steps %llu <= syncCycles %llu\n",
                k.c_str(), mk.size, lay.priv_size + mk.spill_words, lay.priv_size, mk.spill_words, lay.priv_size, ran, nvec,
                kSamples, static_cast<unsigned long long>(max_steps),
                static_cast<unsigned long long>(cy == cycles.end() ? 0 : cy->second));
    if (ran < nvec * kSamples * 6) fail(k + ": too few runs");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v13.module: OK");
  return 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: %s golden|squeeze|random|emulator|module <seed> <n>\n", argv[0]); return 1; }
  const std::string mode = argv[1];
  const std::uint64_t seed = std::strtoull(argv[2], nullptr, 10);
  const unsigned n = static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10));
  if (mode == "golden") return golden(seed, n);
  if (mode == "squeeze") return squeeze(seed, n);
  if (mode == "random") return random_mode(seed, n);
#ifdef LS_V13_EMULATOR
  if (mode == "emulator") return emulator(seed, n);
  if (mode == "module") return module_mode(seed, n);
#endif
  if (mode == "dump") {  // dump <seed> <index>: the abi and IR of one random program
    const RandProg P = random_program(seed, n);
    std::printf("%s---\n%s", P.abi.c_str(), P.ir.c_str());
    return 0;
  }
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
