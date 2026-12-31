// IR-SUBSET-V17.md tests of sharc-kc (async_in, phase 1). The kernels are in
// async/ (C source, clang-18 .ll, .abi); they are compiled with --contract 17.
//
//   llvm_sharc_v17_test golden <seed> <vectors>
//     llvm_sharc.v17.golden: the IR interpreter, the native C build (GCC 13)
//     and the lane-local executor (four option sets, I7 = 0/1; it refuses an
//     I7 read or a second load of an async_in word in one sample) agree bit
//     for bit on seeded multi-sample sequences: MIDI words with bit-31 toggles
//     (clock 0xF8, start 0xFA, other messages, a changed word without a
//     toggle), division values including 0, negative and the i32 extremes, and
//     async float controls that change between samples. Every async_in slot
//     has exactly one Type 14 load in the absolute and the module text (no I7,
//     not in a loop, not conditional), although asyncgain's IR loads its
//     control twice. The goldens expected/v17/<k>.s17 and module/<k>.s17 match.
//
//   llvm_sharc_v17_test negative 0 0
//     llvm_sharc.v17.negative: a store to an async_in, an async_in passed to a
//     helper, selected as a pointer, indexed, loaded volatile or with two types,
//     or used as a circular-buffer offset is refused; `async_out` (phase 2),
//     `midi` on another kind and a bad async_in line are refused; mutated
//     compiled code (a second load, an I7 load, a load in a loop) breaks the
//     async_in rule and the lane-local executor refuses it.
//
//   llvm_sharc_v17_test emulator <seed> <vectors>
//     llvm_sharc.v17.emulator: the lab-asm --contract 17 words decode with the
//     real lab::v17::decode to sharc-kc's listing and run on lab::v17::run
//     under MODE1 0x14FC bit-exactly against the IR interpreter and native C,
//     with steps equal to the lane-local executor, MODE1 restored, stacks
//     empty, only the outputs, state and private words changed. Tearing test:
//     for every instruction boundary j of a sample, the async word is
//     overwritten after j steps (as a host DMA write or another module would);
//     the result is the IR interpreter's for the new word while j is at most
//     the load's step and for the old word after it, never a mix. The asm21k
//     words (expected/v17/asm21k_words.tsv) equal the lab-asm words.
//
//   llvm_sharc_v17_test module <seed> <vectors>
//     llvm_sharc.v17.module: the --module texts with pads placed as one-word
//     async cells followed by a junk "export word" (module/ASYNC-PADS.md §3.1)
//     run on lab::v17 at I7 = 0 and 1 with the IR interpreter's results. The
//     same kernel with the async pad declared `param` (a sync pad read with I7)
//     reads the junk word on odd samples (HYP-A1): its results differ.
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
#ifdef LS_V17_EMULATOR
#include "lab/contract_v17.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk17 { bool native_v17(const std::string&, std::vector<std::uint32_t>&); }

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

const char* const kKernels[] = {"midiclk", "asyncgain"};
constexpr std::uint32_t kPulsar2 = 0x000014FCu;
constexpr unsigned kSamples = 40;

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
  if (c.mk.size() != static_cast<std::size_t>(variants)) { c.why = diags.empty() ? "does not compile" : diags[0].message; return false; }
  return true;
}
std::string abi_text(const std::string& k) { return read(std::string(LS_DIR) + "/async/" + k + ".abi"); }
bool compile_kernel(Compiled& c, const std::string& k, int variants = 4) {
  return compile_text(c, abi_text(k), std::string(LS_DIR) + "/async/" + k + ".ll", true, variants);
}

// ------------------------------------------------------------------ inputs
// midiclk: 0 midi, 1 div, 2 last, 3 count, 4 pulse, 5 ticks.
// asyncgain: 0 a, 1 b, 2 g, 3 bias, 4 oa, 5 ob.
std::uint32_t midi_message(Rng& r, std::uint32_t prev) {
  static const std::uint32_t status[] = {0xF8, 0xF8, 0xF8, 0xF8, 0xF8, 0xFA, 0xFC, 0x90, 0x80, 0xB0};
  const std::uint32_t c = r.u32() % 16u;
  std::uint32_t st = c < 10 ? status[c] : r.u32() & 0xFFu;
  const std::uint32_t body = (st << 16) | (r.u32() & 0x7F7Fu);
  return ((prev ^ 0x80000000u) & 0x80000000u) | body;  // bit 31 toggled
}
void fresh(const std::string& k, Words& w, Rng& r, unsigned v) {
  if (k == "midiclk") {
    static const std::int32_t divs[] = {24, 1, 2, 3, 0, -1, 6, 12, INT32_MIN, INT32_MAX, 4, 96};
    w[0] = r.u32();
    w[1] = static_cast<std::uint32_t>(v < 12 ? divs[v] : static_cast<std::int32_t>(r.u32() % 9u) - 1);
    w[2] = v % 3 == 0 ? w[0] : r.u32();
    w[3] = static_cast<std::uint32_t>(static_cast<std::int32_t>(r.u32() % 40u) - 5);
  } else {
    for (unsigned i = 0; i < 4; ++i) w[i] = W(r.normal_f32());
  }
}
// The next sample's input words on top of the carried state.
void step_inputs(const std::string& k, Words& w, Rng& r) {
  if (k == "midiclk") {
    const std::uint32_t c = r.u32() % 8u;
    if (c < 4) w[0] = midi_message(r, w[0]);            // a new message
    else if (c == 4) w[0] ^= 0x00000101u;                // the word changes, bit 31 does not: no message
    if (r.u32() % 16u == 0) w[1] = static_cast<std::uint32_t>(static_cast<std::int32_t>(r.u32() % 6u));
  } else {
    w[0] = W(r.normal_f32());
    w[1] = W(r.normal_f32());
    if (r.u32() % 3u == 0) w[2] = W(r.normal_f32());  // the async control changes now and then
    if (r.u32() % 8u == 0) w[3] = W(r.normal_f32());
  }
}

// The async_in loads of the code: (instruction text index, is Type 14 without I7).
unsigned async_loads(const sharc::MachineKernel& mk, const sharc::Abi& abi, const sharc::Slot& s) {
  (void)abi;
  unsigned n = 0;
  for (const sharc::MInst& m : mk.code)
    if ((m.op == sharc::MOp::load_abs || m.op == sharc::MOp::load_sync) && m.imm == s.addr) ++n;
  return n;
}

// ------------------------------------------------------------------ golden
int golden(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  for (const char* kp : kKernels) {
    const std::string k = kp;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    // one Type 14 load per async_in slot, in every option set and in the texts
    unsigned ir_loads = 0;
    {
      const std::string ll = read(dir + "/async/" + k + ".ll");
      for (const sharc::Slot& s : c.abi.slots)
        if (s.kind == sharc::SlotKind::async_in) {
          const std::regex re("load [a-z0-9]+, ptr %" + std::to_string(s.arg) + "\\b");
          ir_loads += static_cast<unsigned>(std::distance(std::sregex_iterator(ll.begin(), ll.end(), re), std::sregex_iterator()));
        }
    }
    unsigned nasync = 0;
    for (const sharc::Slot& s : c.abi.slots) {
      if (s.kind != sharc::SlotKind::async_in) continue;
      ++nasync;
      for (std::size_t o = 0; o < c.mk.size(); ++o)
        if (async_loads(c.mk[o], c.abi, s) != 1) fail(k + ": async_in '" + s.name + "' is not loaded exactly once");
      if (auto v = sharc::async_rule_violation(c.mk[0].code, c.abi)) fail(k + ": " + *v);
    }
    const std::string text = sharc::emit_asm(*c.ck, c.mk[0]);
    std::string why;
    const auto mtext = sharc::emit_module_asm(*c.ck, c.mk[0], why);
    if (!mtext) { fail(k + ": no module text: " + why); continue; }
    const sharc::ModuleLayout lay = sharc::module_layout(c.abi);
    for (const sharc::Slot& s : c.abi.slots) {
      if (s.kind != sharc::SlotKind::async_in) continue;
      const std::string pad = "input" + std::to_string(lay.pad_of[s.arg]);
      if (mtext->find("DM(" + pad + ");") == std::string::npos || mtext->find("DM(" + pad + ", I7)") != std::string::npos)
        fail(k + ": the module text does not read " + pad + " as Type 14 DM(" + pad + ")");
      if (text.find("DM(" + hex(s.addr) + ");") == std::string::npos) fail(k + ": no Type 14 load of " + s.name);
    }
    if (!sharc::golden_text_equal(read(dir + "/expected/v17/" + k + ".s17"), text))
      fail(k + ": expected/v17/" + k + ".s17 is missing or stale");
    if (!sharc::golden_text_equal(read(dir + "/expected/v17/module/" + k + ".s17"), *mtext))
      fail(k + ": expected/v17/module/" + k + ".s17 is missing or stale");
    Rng rng(seed * 1000003u + std::hash<std::string>{}(k));
    unsigned ok_vec = 0, out = 0, pulses = 0, samples = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      fresh(k, w, rng, v);
      std::vector<Words> e(8, w);
      bool ok = true;
      for (unsigned n = 0; n < kSamples && ok; ++n) {
        if (n > 0) {
          step_inputs(k, w, rng);
          for (Words& ew : e)
            for (unsigned i = 0; i < 4; ++i)
              if (c.abi.slots[i].kind != sharc::SlotKind::state) ew[i] = w[i];
        }
        Words gold = w, nat = w;
        const sharc::ExecResult ri = sharc::interpret(*c.ck, gold);
        if (!ri.in_domain) { ++out; ok = false; break; }
        if (!hostk17::native_v17(k, nat) || nat != gold) { fail(k + ": native C != IR interpreter, vector " + std::to_string(v)); ok = false; break; }
        for (std::size_t o = 0; o < e.size(); ++o) {
          const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o / 2], e[o], static_cast<unsigned>(o % 2));
          if (!r.in_domain || e[o] != gold) {
            fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 " + std::to_string(o % 2) +
                 ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why);
            ok = false;
            break;
          }
        }
        if (k == "midiclk" && gold[4] == W(1.0f)) ++pulses;
        ++samples;
        w = gold;
      }
      if (ok) ++ok_vec;
    }
    std::printf("%-10s async_in slots %u: IR loads %u -> 1 Type 14 load each; %u/%u vectors x %u samples agree "
                "(IR interpreter, native C, executor x8)%s, %u out of domain\n",
                k.c_str(), nasync, ir_loads, ok_vec, nvec, kSamples,
                k == "midiclk" ? (", " + std::to_string(pulses) + " clock pulses in " + std::to_string(samples) + " samples").c_str() : "",
                out);
    if (ok_vec < nvec / 2) fail(k + ": fewer than half of the vectors in the domain");
    if (k == "midiclk" && pulses < nvec) fail("midiclk: too few clock pulses in the test vectors");
    if (k == "asyncgain" && ir_loads != 2) fail("asyncgain: the IR should load g twice (the hoisting case)");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v17.golden: OK");
  return 0;
}

// ---------------------------------------------------------------- negative
int negative() {
  const std::string abi1 = "kernel t\nslot 0 a async_in f32 0xC300\nslot 1 o sync_out f32 0xC104\n";
  const std::string abi2 = "kernel t\nslot 0 a async_in i32 0xC300\nslot 1 b async_in i32 0xC301\nslot 2 o sync_out i32 0xC104\n";
  struct Case { const char* name; std::string abi, ir, want; };
  const std::vector<Case> cases = {
      {"store", abi1,
       "define void @t(ptr %0, ptr %1) {\n  %3 = load float, ptr %0\n  store float %3, ptr %1\n  store float 1.0, ptr %0\n  ret void\n}\n",
       "async_in slot 'a' is stored"},
      {"helper", abi1,
       "define internal float @h(ptr %0) {\n  %2 = load float, ptr %0\n  ret float %2\n}\n"
       "define void @t(ptr %0, ptr %1) {\n  %3 = call float @h(ptr %0)\n  store float %3, ptr %1\n  ret void\n}\n",
       "is used other than as the address of a load (`call`)"},
      {"select", abi2,
       "define void @t(ptr %0, ptr %1, ptr %2) {\n  %4 = load i32, ptr %1\n  %5 = icmp slt i32 %4, 0\n"
       "  %6 = select i1 %5, ptr %0, ptr %1\n  %7 = load i32, ptr %6\n  store i32 %7, ptr %2\n  ret void\n}\n",
       "is used other than as the address of a load (`select`)"},
      {"gep", abi1,
       "define void @t(ptr %0, ptr %1) {\n  %3 = getelementptr float, ptr %0, i64 1\n  %4 = load float, ptr %3\n"
       "  store float %4, ptr %1\n  ret void\n}\n",
       "is used other than as the address of a load (`getelementptr`)"},
      {"volatile", abi1,
       "define void @t(ptr %0, ptr %1) {\n  %3 = load volatile float, ptr %0\n  store float %3, ptr %1\n  ret void\n}\n",
       "has a volatile or atomic load"},
      {"two_types", abi1,
       "define void @t(ptr %0, ptr %1) {\n  %3 = load float, ptr %0\n  %4 = load i32, ptr %0\n  %5 = bitcast i32 %4 to float\n"
       "  %6 = fmul float %3, %5\n  store float %6, ptr %1\n  ret void\n}\n",
       "is loaded with two types"},
      {"wrong_type", abi1,
       "define void @t(ptr %0, ptr %1) {\n  %3 = load i32, ptr %0\n  %4 = bitcast i32 %3 to float\n  store float %4, ptr %1\n  ret void\n}\n",
       "slot 'a' is declared f32"},
      {"circ_offset",
       "kernel t\nslot 0 k async_in i32 0xC300\nslot 1 buf circ f32 0xC000 8 0xC010\nslot 2 o sync_out f32 0xC104\n",
       "declare float @__sharc_circ_read(ptr, i32)\n"
       "define void @t(ptr %0, ptr %1, ptr %2) {\n  %4 = load i32, ptr %0\n  %5 = call float @__sharc_circ_read(ptr %1, i32 %4)\n"
       "  store float %5, ptr %2\n  ret void\n}\n",
       "must be a constant or a load of an i32 param slot"},
  };
  for (const Case& t : cases) {
    Compiled c;
    if (compile_text(c, t.abi, t.ir, false, 1)) { fail(std::string(t.name) + ": accepted"); continue; }
    if (c.why.find(t.want) == std::string::npos) fail(std::string(t.name) + ": unexpected diagnostic: " + c.why);
    std::printf("ir %-12s refused: %s\n", t.name, c.why.substr(0, 190).c_str());
  }
  const std::pair<std::string, std::string> abis[] = {
      {"slot 0 a async_out f32 0xC300\n", "slot kind 'async_out' is not supported yet (phase 2"},
      {"slot 0 a param midi 0xC300\n", "type 'midi' is only an async_in type"},
      {"slot 0 a async_in f64 0xC300\n", "unknown scalar type 'f64' (f32, i32, midi)"},
      {"slot 0 a async_in f32 0xC300 4\n", "expected: slot <arg> <name> <kind> <type> <addr>"},
      {"slot 0 a async_in f32 0xC104\n", "overlap"},
  };
  for (auto& [line, want] : abis) {
    sharc::Abi a;
    std::string err;
    if (sharc::parse_abi("kernel t\n" + line + "slot 1 o sync_out f32 0xC104\n", a, err)) { fail("abi accepted: " + line); continue; }
    if (err.find(want) == std::string::npos) fail("abi: unexpected error: " + err);
    std::printf("abi %-34s refused: %s\n", std::regex_replace(line, std::regex("\n"), "").c_str(), err.c_str());
  }
  // mutations of compiled code
  for (const char* kp : kKernels) {
    const std::string k = kp;
    Compiled c;
    if (!compile_kernel(c, k, 1)) { fail(k + ": " + c.why); continue; }
    const sharc::MachineKernel good = c.mk[0];
    std::size_t at = 0;
    for (std::size_t i = 0; i < good.code.size(); ++i)
      if (good.code[i].op == sharc::MOp::load_abs && good.code[i].imm == c.abi.slots[k == "midiclk" ? 0 : 2].addr) at = i;
    auto check = [&](const std::string& what, sharc::MachineKernel m, const std::string& exec_want) {
      const auto v = sharc::async_rule_violation(m.code, c.abi);
      if (!v) fail(k + ": mutation '" + what + "' passes the async_in rule check");
      m.pm.assign(m.code.size(), 0);
      std::uint32_t pc = c.abi.code_base;
      for (std::size_t i = 0; i < m.code.size(); ++i) {
        m.pm[i] = pc;
        const sharc::MOp op = m.code[i].op;
        if (!(op == sharc::MOp::label || op == sharc::MOp::loop_end || op == sharc::MOp::fentry || op == sharc::MOp::exit ||
              op == sharc::MOp::copy))
          ++pc;
      }
      std::string ex = "-";
      if (!exec_want.empty()) {
        Rng rng(5);
        Words w(c.abi.flat_size(), 0);
        fresh(k, w, rng, 0);
        const sharc::ExecResult r = sharc::machine_execute(*c.ck, m, w, 1);
        if (r.in_domain || r.why.find(exec_want) == std::string::npos)
          fail(k + ": mutation '" + what + "': lane-local executor: " + (r.in_domain ? "runs" : r.why));
        ex = r.why;
      }
      std::printf("mutation %-22s %-9s: rule: %s | executor: %s\n", what.c_str(), k.c_str(), v ? v->c_str() : "-", ex.c_str());
    };
    {
      sharc::MachineKernel m = good;
      m.code.insert(m.code.begin() + static_cast<long>(at) + 1, good.code[at]);
      m.pm.insert(m.pm.begin() + static_cast<long>(at) + 1, 0);
      check("second load", m, "loaded twice in one sample");
    }
    {
      sharc::MachineKernel m = good;
      m.code[at].op = sharc::MOp::load_sync;
      check("I7 load", m, "read with I7");
    }
  }
  {  // a load inside a DO loop: the rule check alone (the loop body is synthetic)
    Compiled c;
    if (!compile_kernel(c, "asyncgain", 1)) fail("asyncgain: " + c.why);
    else {
      std::vector<sharc::MInst> code = c.mk[0].code;
      std::size_t at = 0;
      for (std::size_t i = 0; i < code.size(); ++i)
        if (code[i].op == sharc::MOp::load_abs && code[i].imm == c.abi.slots[2].addr) at = i;
      sharc::MInst d;
      d.op = sharc::MOp::do_loop;
      d.label = 99;
      sharc::MInst e;
      e.op = sharc::MOp::loop_end;
      e.label = 99;
      code.insert(code.begin() + static_cast<long>(at) + 1, e);
      code.insert(code.begin() + static_cast<long>(at), d);
      const auto v = sharc::async_rule_violation(code, c.abi);
      if (!v || v->find("inside a DO loop") == std::string::npos) fail("load in a loop passes the async_in rule check");
      std::printf("mutation %-22s %-9s: rule: %s\n", "load in a DO loop", "asyncgain", v ? v->c_str() : "-");
    }
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v17.negative: OK");
  return 0;
}

#ifdef LS_V17_EMULATOR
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

// Slot word addresses of a placement and the words a run may change.
struct Place {
  std::string name;
  std::vector<std::uint32_t> addr;
  std::vector<v17::Region> regions;
  std::map<std::string, std::uint32_t> sym;
  bool module = false;
  bool wired_async = false;  // param pads fed by an async source: value at the pad word, export word after it
  std::set<std::uint32_t> scratch;
};

Place absolute_place(const sharc::Abi& abi) {
  Place p;
  p.name = "absolute";
  for (const sharc::Slot& s : abi.slots) p.addr.push_back(s.addr);
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  if (abi.has_mode1save) p.scratch.insert(abi.mode1save);
  return p;
}

// Pads as one-word cells (async) or pairs (sync), each followed by a junk
// word: for an async cell that is the "export word" of a same-DSP async
// output (module/ASYNC-PADS.md §3.1), what an I7 read sees on odd samples.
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
  std::uint32_t async_load_pm[8] = {};  // PM address of the async load of slot i (absolute images)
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

constexpr std::uint32_t kExportJunk = 0x00300C30u;  // (3 << 20) | list: an export word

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
      case sharc::SlotKind::async_in:
        m.dm[a] = w[o];
        if (p.module) m.dm[a + 1] = kExportJunk;
        break;
      case sharc::SlotKind::param:
        if (!p.module) { m.dm[a] = w[o]; break; }
        if (p.wired_async) { m.dm[a] = w[o]; m.dm[a + 1] = kExportJunk; break; }
        [[fallthrough]];
      case sharc::SlotKind::sync_in:
      case sharc::SlotKind::sync_out:
        m.dm[a + i7] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[o];
        m.dm[a + 1 - i7] = s.kind == sharc::SlotKind::param && p.module ? kExportJunk : 0x5EED0000u + s.arg;
        break;
      case sharc::SlotKind::state: m.dm[a] = w[o]; break;
      default: break;  // no arrays in the async kernels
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
  }
}

struct Outcome { v17::Error error = v17::Error::ok; std::uint64_t steps = 0; Words words; };

// Runs one sample. If `poke` is set, after `after` steps the word at poke_addr
// is overwritten with poke_word (a host or async write landing mid-sample).
Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7, bool strict,
                long after = -1, std::uint32_t poke_addr = 0, std::uint32_t poke_word = 0) {
  Outcome o;
  v17::Machine m = machine_for(img, abi, w, i7);
  const v17::Machine before = m;
  std::uint64_t pre = 0;
  if (after >= 0) {
    for (; pre < static_cast<std::uint64_t>(after) && m.pc != abi.ret_sync; ++pre) {
      const v17::Error e = v17::step(m);
      if (e != v17::Error::ok) { o.error = e; return o; }
    }
    m.dm[poke_addr] = poke_word;
  }
  const v17::RunResult rr = v17::run(m, abi.ret_sync, 1u << 20);
  o.error = rr.error;
  o.steps = rr.steps + pre;
  if (rr.error != v17::Error::ok) return o;
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  if (!strict) return o;
  const std::string where = k + " " + img.place.name + " I7=" + std::to_string(i7);
  if (m.mode1 != kPulsar2 || m.mode1_settling) fail(where + ": MODE1 not restored to 0x14FC");
  if (!m.pc_stack.empty() || !m.loop_stack.empty() || m.pending_slots != 0) fail(where + ": stacks or delay slots pending");
  std::set<std::uint32_t> ch = img.place.scratch;
  for (const sharc::Slot& s : abi.slots) {
    const std::uint32_t a = img.place.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) ch.insert(a + i7);
    if (s.kind == sharc::SlotKind::state) ch.insert(a);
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
      for (const sharc::Slot& s : c.abi.slots)
        if (s.kind == sharc::SlotKind::async_in && lst[i].op == "dm_load_abs" && lst[i].imm == s.addr && s.arg < 8)
          img.async_load_pm[s.arg] = lst[i].pm;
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
    std::ifstream in(dir + "/expected/v17/asm21k_words.tsv");
    std::string line;
    std::getline(in, line);
    if (line != "kernel\tpm_addr\tword\ttext") fail("bad or missing expected/v17/asm21k_words.tsv");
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
    {  // asm21k words of the golden == lab-asm --contract 17 words
      const std::string src = read(dir + "/expected/v17/" + k + ".s17");
      const lab::assembler::Program prog = lab::assembler::assemble(src, asmopt(c.abi));
      const auto& rows = fixture[k];
      if (!prog.ok() || prog.items.size() != rows.size()) fail(k + ": asm21k fixture size differs from lab-asm --contract 17");
      for (std::size_t i = 0; prog.ok() && i < prog.items.size() && i < rows.size(); ++i)
        if (prog.items[i].word != rows[i].second || prog.items[i].addr != rows[i].first)
          fail(k + ": `" + prog.items[i].text + "` asm21k and lab-asm words differ");
    }
    std::vector<Image> imgs(4);
    bool built = true;
    for (std::size_t o = 0; o < 4 && built; ++o) {
      imgs[o].place = absolute_place(c.abi);
      built = build_image(k, c, o, sharc::emit_asm(*c.ck, c.mk[o]), imgs[o], true);
    }
    if (!built) continue;
    Rng rng(seed * 1000003u + std::hash<std::string>{}(k) + 17u);
    unsigned runs = 0, tears = 0, tear_new = 0, tear_old = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      fresh(k, w, rng, v);
      bool ok = true;
      for (unsigned n = 0; n < kSamples && ok; ++n) {
        if (n > 0) step_inputs(k, w, rng);
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain) break;
        hostk17::native_v17(k, nat);
        for (unsigned i7 = 0; i7 < 2 && ok; ++i7)
          for (std::size_t o = 0; o < 4 && ok; ++o) {
            const Outcome r = run_one(k, c.abi, imgs[o], w, i7, true);
            ++runs;
            Words lw = w;
            const sharc::ExecResult le = sharc::machine_execute(*c.ck, c.mk[o], lw, i7);
            if (r.error != v17::Error::ok || r.words != gold || nat != gold || !le.in_domain || le.steps != r.steps) {
              fail(k + " v" + std::to_string(v) + " s" + std::to_string(n) + " option " + std::to_string(o) +
                   ": lab::v17 differs from the IR interpreter / native C / executor steps");
              ok = false;
            }
          }
        // Tearing: overwrite each async word after j steps, for every j.
        if (ok && n % 4 == 0) {
          for (const sharc::Slot& s : c.abi.slots) {
            if (s.kind != sharc::SlotKind::async_in) continue;
            Words nw = w;
            nw[c.abi.flat(s.arg)] = k == "midiclk" && s.arg == 0 ? midi_message(rng, w[0])
                                    : s.type == sharc::Scalar::f32 ? W(rng.normal_f32())
                                                                   : static_cast<std::uint32_t>(rng.u32() % 5u);
            Words gnew = nw;
            if (!sharc::interpret(*c.ck, gnew).in_domain) continue;
            const Outcome full = run_one(k, c.abi, imgs[0], w, 1, false);
            // the step at which the async load executes
            long load_step = -1;
            {
              v17::Machine m = machine_for(imgs[0], c.abi, w, 1);
              for (long j = 0; m.pc != c.abi.ret_sync && j < 100000; ++j) {
                if (m.pc == imgs[0].async_load_pm[s.arg]) { load_step = j; break; }
                if (v17::step(m) != v17::Error::ok) break;
              }
            }
            if (load_step < 0) { fail(k + ": the async load of " + s.name + " is not executed"); continue; }
            for (long j = 0; j <= static_cast<long>(full.steps); ++j) {
              const Outcome r = run_one(k, c.abi, imgs[0], w, 1, false, j, imgs[0].place.addr[s.arg], nw[c.abi.flat(s.arg)]);
              ++tears;
              Words want = j <= load_step ? gnew : gold;
              for (const sharc::Slot& t : c.abi.slots)  // the poked input word is not an output
                if (t.kind != sharc::SlotKind::state && t.kind != sharc::SlotKind::sync_out) want[t.arg] = w[t.arg];
              if (r.error != v17::Error::ok || r.words != want) {
                fail(k + ": async word " + s.name + " overwritten after " + std::to_string(j) + " steps (load at step " +
                     std::to_string(load_step) + "): the result is not the IR interpreter's for one word");
                break;
              }
              if (j <= load_step) ++tear_new; else ++tear_old;
            }
          }
        }
        w = gold;
      }
    }
    std::printf("%-10s %3u words (lab-asm --contract 17 == asm21k, decoded by lab::v17), %u runs under MODE1 0x14FC agree; "
                "tearing: %u mid-sample writes (%u before the load give the new word, %u after it the old one)\n",
                k.c_str(), c.mk[0].size, runs, tears, tear_new, tear_old);
    if (runs < nvec * 8) fail(k + ": too few runs");
    if (tear_old == 0 || tear_new == 0) fail(k + ": the tearing test did not cover both sides of the load");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v17.emulator: OK");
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

// Module texts on lab::v17; and the same kernel with its async pads declared
// `param` (sync pads, read with I7), which reads the export word at I7 = 1.
int module_mode(std::uint64_t seed, unsigned nvec) {
  for (const char* kp : kKernels) {
    const std::string k = kp;
    unsigned ran = 0, param_diff = 0, param_runs = 0;
    for (int variant = 0; variant < 2; ++variant) {
      Compiled c;
      std::string text = abi_text(k);
      if (variant == 1) text = std::regex_replace(std::regex_replace(text, std::regex(" async_in "), " param    "), std::regex(" midi "), " i32  ");
      if (!compile_text(c, text, std::string(LS_DIR) + "/async/" + k + ".ll", true, 1)) { fail(k + ": " + c.why); continue; }
      std::string why;
      const auto mtext = sharc::emit_module_asm(*c.ck, c.mk[0], why);
      if (!mtext) { fail(k + ": no module text: " + why); continue; }
      Image img;
      img.place = module_place(c.abi, sharc::module_layout(c.abi));
      img.place.wired_async = variant == 1;
      std::string serr;
      const std::string t = substitute(*mtext, img.place, serr);
      if (!serr.empty()) { fail(k + ": " + serr); continue; }
      if (!build_image(k, c, 0, t, img, false)) continue;
      Rng rng(seed * 1000003u + std::hash<std::string>{}(k) + 99u);
      for (unsigned v = 0; v < nvec; ++v) {
        Words w(c.abi.flat_size(), 0);
        fresh(k, w, rng, v);
        bool differs = false;
        for (unsigned n = 0; n < kSamples; ++n) {
          if (n > 0) step_inputs(k, w, rng);
          Words gold = w;
          if (!sharc::interpret(*c.ck, gold).in_domain) break;
          const unsigned i7 = n % 2;  // the word clock alternates
          const Outcome r = run_one(k, c.abi, img, w, i7, variant == 0);
          if (variant == 0) {
            ++ran;
            if (r.error != v17::Error::ok || r.words != gold) { fail(k + " module v" + std::to_string(v) + ": differs"); break; }
          } else if (r.error != v17::Error::ok || r.words != gold) {
            differs = true;
          }
          w = gold;
        }
        if (variant == 1) { ++param_runs; param_diff += differs; }
      }
    }
    std::printf("%-10s module: %u samples on lab::v17 (I7 alternating) agree with the IR interpreter; declared `param` "
                "(sync pad, I7 read, HYP-A1): %u/%u vectors differ\n",
                k.c_str(), ran, param_diff, param_runs);
    if (ran < nvec * 10) fail(k + ": too few module runs");
    if (param_diff == 0) fail(k + ": the param build does not show the odd-sample export word");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v17.module: OK");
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
#ifdef LS_V17_EMULATOR
  if (mode == "emulator") return emulator(seed, n);
  if (mode == "module") return module_mode(seed, n);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
