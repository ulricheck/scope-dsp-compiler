// llvm_sharc.module.emulator: sharc-kc --module (include/lab/MODULE-PACKAGING.md
// section 2, D-031) on the real lab::v10 machine.
//
//   llvm_sharc_module_test <seed> <vectors>
//
// For every committed kernel (abi/*.abi, plus the --abs-branches variant
// clip_knee_abs):
//   - the --module text equals expected/module/<k>.s (delayv: refused, see
//     HANDOFF.md);
//   - lab-asm does not take symbolic DM operands yet, so the symbols are
//     replaced textually by concrete addresses (two placements: input<i> at
//     chosen sync-slot pairs, _out<j> at chosen pairs, _priv at a chosen base,
//     all away from the .abi addresses) and the text is assembled with the
//     real lab-asm (lab::assembler::assemble, the --format words path);
//   - every word without a relocated operand equals the absolute emission's
//     word, and every relocated word has the absolute word's instruction
//     (except a param read: Type 14 -> Type 15 with I7);
//   - the relocated image runs on the real lab::v10::run (I7 = 0/1, junk in
//     every R, I0-6, M, L0-6, B and flags), with DM regions limited to the
//     placed pads (read only), outputs and private words, bit-exact against the
//     IR interpreter, native C and the absolute image on the same machine;
//     params are supplied at their pad slot + I7, the other half holds a
//     marker; steps equal the absolute image's and the lane-local executor's;
//     no DM change outside the outputs (this half) and the state words; pads,
//     param arrays and the other buffer half unchanged; unnamed registers and
//     I7/L7/B7/M7 unchanged; named L registers 0; PM unchanged; empty stacks.
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <regex>
#include <set>
#include <sstream>
#include <string>

#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>

#include "lab/contract_v10.hpp"
#include "lab_assembler/assemble.hpp"
#include "sharc_kc.hpp"
#include "v10_inputs.hpp"
#include "v8_inputs.hpp"
#include "v9_inputs.hpp"

namespace hostk {
bool native_v7(const std::string&, std::vector<std::uint32_t>&);
bool native_v8(const std::string&, std::vector<std::uint32_t>&);
void gain_f32(const float*, const float*, float*);
void attenuverter(const float*, const float*, float*);
void mixer2(const float*, const float*, const float*, float*);
void muladd(const float*, const float*, const float*, float*);
void onepole(const float*, const float*, float*, float*);
void phase_acc(const float*, float*, float*);
void phase_u32(const std::uint32_t*, std::uint32_t*, std::uint32_t*);
void gain_q31(const std::int32_t*, const std::int32_t*, std::int32_t*);
extern bool ssfr_excluded;
}  // namespace hostk
namespace hostk9 {
bool native_v9(const sharc::Abi&, const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk9
namespace hostk10 {
bool native_v10(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk10

namespace {
namespace v10 = lab::v10;
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 40) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

// kernel, source kernel, absolute internal branches
struct Kernel { const char* name; const char* src; bool abs_branches; };
const Kernel kKernels[] = {
    {"gain_f32", "gain_f32", false}, {"attenuverter", "attenuverter", false}, {"mixer2", "mixer2", false},
    {"muladd", "muladd", false}, {"onepole", "onepole", false}, {"phase_acc", "phase_acc", false},
    {"phase_u32", "phase_u32", false}, {"gain_q31", "gain_q31", false}, {"clip_knee", "clip_knee", false},
    {"clip_knee_abs", "clip_knee", true}, {"biquad", "biquad", false}, {"ms_width", "ms_width", false},
    {"pow_n", "pow_n", false}, {"smooth8", "smooth8", false}, {"decay_nest", "decay_nest", false},
    {"shaper2", "shaper2", false}, {"comp_knee", "comp_knee", false}, {"q31_pan", "q31_pan", false},
    {"iclamp", "iclamp", false}, {"phase64", "phase64", false}, {"rect_limit", "rect_limit", false},
    {"quant", "quant", false}, {"fir8", "fir8", false}, {"comb", "comb", false}, {"blockgain", "blockgain", false},
    {"xorshift", "xorshift", false}, {"bitcrush", "bitcrush", false}, {"field12", "field12", false},
    {"flagrot", "flagrot", false}};
// Kernels whose --module emission is refused, with a substring of the reason.
const std::pair<const char*, const char*> kRefused[] = {{"delayv", "loads a DAG register (M0)"}};

enum class Family { v2, v7, v8, v9, v10 };
Family family(const std::string& k) {
  static const std::set<std::string> v2 = {"gain_f32", "attenuverter", "mixer2", "muladd",
                                           "onepole", "phase_acc", "phase_u32", "gain_q31"};
  if (v2.count(k)) return Family::v2;
  if (v8in::is_v8_kernel(k)) return Family::v8;
  if (k == "fir8" || k == "comb" || k == "blockgain" || k == "delayv") return Family::v9;
  if (k == "xorshift" || k == "bitcrush" || k == "field12" || k == "flagrot") return Family::v10;
  return Family::v7;
}

// ---- inputs: the generators of the per-contract tests (v0.2-v0.7: as
// tests/emulator7.cpp; v0.8: v8_inputs.hpp; v0.9: v9_inputs.hpp; v0.10:
// v10_inputs.hpp). fresh = false keeps state, arrays and circular buffers.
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

void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  switch (family(k)) {
    case Family::v2:
    case Family::v7:
      for (const sharc::Slot& s : abi.slots)
        if (s.kind != sharc::SlotKind::sync_out && (fresh || s.kind != sharc::SlotKind::state))
          w[s.arg] = gen_v7(k, s, r, v);
      if ((k == "clip_knee" || k == "comp_knee") && v % 4 == 1) w[1] = w[0] + 1u;  // threshold one ulp above x
      return;
    case Family::v8: v8in::gen(k, w, r, v, fresh); return;
    case Family::v9: v9in::gen(k, abi, w, r, v, fresh); return;
    case Family::v10: v10in::gen(k, abi, w, r, v, fresh); return;
  }
}

// Native C (GCC 13, strict FP) on the flat words; false: outside its domain.
bool native(const std::string& k, const sharc::Abi& abi, Words& w) {
  hostk::ssfr_excluded = false;
  switch (family(k)) {
    case Family::v2: {
      float f[4] = {};
      for (std::size_t i = 0; i < w.size() && i < 4; ++i) f[i] = std::bit_cast<float>(w[i]);
      if (k == "gain_f32") hostk::gain_f32(&f[0], &f[1], &f[2]);
      else if (k == "attenuverter") hostk::attenuverter(&f[0], &f[1], &f[2]);
      else if (k == "mixer2") hostk::mixer2(&f[0], &f[1], &f[2], &f[3]);
      else if (k == "muladd") hostk::muladd(&f[0], &f[1], &f[2], &f[3]);
      else if (k == "onepole") hostk::onepole(&f[0], &f[1], &f[2], &f[3]);
      else if (k == "phase_acc") hostk::phase_acc(&f[0], &f[1], &f[2]);
      else if (k == "phase_u32") { hostk::phase_u32(&w[0], &w[1], &w[2]); return true; }
      else if (k == "gain_q31") {
        std::int32_t a = static_cast<std::int32_t>(w[0]), b = static_cast<std::int32_t>(w[1]), o = 0;
        hostk::gain_q31(&a, &b, &o);
        w[2] = static_cast<std::uint32_t>(o);
        return !hostk::ssfr_excluded;
      }
      for (std::size_t i = 0; i < w.size() && i < 4; ++i) w[i] = std::bit_cast<std::uint32_t>(f[i]);
      return true;
    }
    case Family::v7:
      if (!hostk::native_v7(k, w)) fail("no native kernel " + k);
      return !hostk::ssfr_excluded;
    case Family::v8:
      if (!hostk::native_v8(k, w)) fail("no native kernel " + k);
      return !hostk::ssfr_excluded;
    case Family::v9:
      if (!hostk9::native_v9(abi, k, w)) fail("no native kernel " + k);
      return true;
    case Family::v10:
      if (!hostk10::native_v10(k, w)) fail("no native kernel " + k);
      return true;
  }
  return false;
}

unsigned samples_of(const std::string& k, const sharc::Abi& abi) {
  if (k == "xorshift") return 8;
  unsigned n = 1;
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::circ) n = std::max(n, 2 * s.len + 3);
    else if (s.kind == sharc::SlotKind::state || s.kind == sharc::SlotKind::state_array) n = std::max(n, 4u);
  return n;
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

// ---- placements: the DM address of every slot word on the machine.
struct Place {
  std::string name;
  std::vector<std::uint32_t> addr, ptr;  // per argument: first word; circ: pointer word
  std::vector<v10::Region> regions;
  std::map<std::string, std::uint32_t> sym;  // module symbol -> address (empty: absolute image)
  bool param_pad = true;                     // a param is a sync pad pair (module) or one word (absolute)
};

Place absolute_place(const sharc::Abi& abi) {
  Place p;
  p.name = "absolute";
  p.param_pad = false;
  for (const sharc::Slot& s : abi.slots) {
    p.addr.push_back(s.addr);
    p.ptr.push_back(s.ptr);
  }
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  return p;
}

// Placement n: pads, outputs and the private region at chosen addresses
// (P0: ascending with gaps; P1: pads in reverse order, odd private base).
Place module_place(const sharc::Abi& abi, const sharc::ModuleLayout& lay, unsigned n) {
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
  if (lay.priv_size) p.regions.push_back({priv, priv + lay.priv_size - 1, true, true});
  return p;
}

// The module text with every symbol replaced by its placed address (lab-asm
// has no symbolic DM operands yet; MODULE-PACKAGING.md section 3 adds them).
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
    auto it = std::sregex_iterator(code.begin(), code.end(), sym);
    std::size_t last = 0;
    for (; it != std::sregex_iterator(); ++it) {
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

// Machine for one sample: program, junk registers and flags, DM holding exactly
// the placed slot words (sync pairs: the other half a marker).
v10::Machine machine_for(const v10::Machine& prog, const sharc::Abi& abi, const Place& p, const Words& w, unsigned i7) {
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
  m.regions = p.regions;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    switch (s.kind) {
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
        m.dm[p.ptr[s.arg]] = a + (w[o + s.len] - s.addr);  // the pointer relocates with the buffer
        break;
    }
  }
  return m;
}

// The DM words a sample may change.
std::set<std::uint32_t> changeable(const sharc::Abi& abi, const Place& p, unsigned i7) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    const std::uint32_t a = p.addr[s.arg];
    if (s.kind == sharc::SlotKind::sync_out) out.insert(a + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(a);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) out.insert(a + e);
    if (s.kind == sharc::SlotKind::circ) out.insert(p.ptr[s.arg]);
  }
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

bool build_image(const std::string& k, const std::string& text, const sharc::Abi& abi, Image& img,
                 lab::assembler::Program& prog) {
  lab::assembler::Options opt;
  opt.frame.base = abi.code_base;
  opt.frame.externs = {{"ret_sync", abi.ret_sync}};
  prog = lab::assembler::assemble(text, opt);
  if (!prog.ok()) {
    fail(k + " " + img.place.name + ": lab-asm rejects the text: line " + std::to_string(prog.errors[0].line) + " `" +
         prog.errors[0].text + "`: " + prog.errors[0].message);
    return false;
  }
  static const std::regex reg(R"(\b([RFIMLB])(\d+)\b)");
  for (const auto& it : prog.items) {
    img.prog.pm[it.addr] = it.word;
    for (std::sregex_iterator r(it.text.begin(), it.text.end(), reg), e; r != e; ++r) {
      std::string nm = (*r)[1].str();
      if (nm == "F") nm = "R";
      img.named.insert(nm + (*r)[2].str());
    }
  }
  img.prog.pm[abi.ret_sync] = 0;  // the a8_ret_sync stub: one NOP
  return true;
}

struct Outcome { v10::Error error = v10::Error::ok; std::uint64_t steps = 0; Words words; };

// Runs one sample on one image and checks the machine-level invariants.
Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7) {
  Outcome o;
  v10::Machine m = machine_for(img.prog, abi, img.place, w, i7);
  const v10::Machine before = m;
  const v10::RunResult rr = v10::run(m, abi.ret_sync, 1u << 22);
  o.error = rr.error;
  o.steps = rr.steps;
  if (rr.error != v10::Error::ok) return o;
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
  for (unsigned r = 0; r < 8; ++r) {
    const std::string s = std::to_string(r);
    if (!img.named.count("I" + s) && m.i[r] != before.i[r]) fail(where + ": unnamed I" + s + " changed");
    if (!img.named.count("M" + s) && m.m[r] != before.m[r]) fail(where + ": unnamed M" + s + " changed");
    if (!img.named.count("B" + s) && m.b[r] != before.b[r]) fail(where + ": unnamed B" + s + " changed");
    if (!img.named.count("L" + s) && m.l[r] != before.l[r]) fail(where + ": unnamed L" + s + " changed");
    if (img.named.count("L" + s) && m.l[r] != 0) fail(where + ": L" + s + " is not 0 at exit");
  }
  if (m.i[7] != i7 || m.l[7] != 0 || m.b[7] != before.b[7] || m.m[7] != before.m[7]) fail(where + ": I7/L7/B7/M7 changed");
  if (m.pm != before.pm) fail(where + ": PM changed");
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  return o;
}

// Relocated words against the absolute words: identical unless the statement
// has a relocated operand; then the same instruction except imm (and a param
// read: dm_load_abs -> dm_load with I7).
void compare_words(const std::string& k, const std::string& pname, const lab::assembler::Program& absp,
                   const lab::assembler::Program& modp, const std::string& modtext, unsigned& relocated) {
  if (absp.items.size() != modp.items.size()) {
    fail(k + " " + pname + ": " + std::to_string(modp.items.size()) + " words, absolute " + std::to_string(absp.items.size()));
    return;
  }
  // The module statements in order (lab-asm items carry the substituted text).
  std::vector<bool> sym_stmt;
  {
    std::istringstream in(modtext);
    bool body = false;
    static const std::regex sym(R"(\b(input\d+|_out\d+|_priv)\b)");
    for (std::string line; std::getline(in, line);) {
      if (line.size() > 5 && line.compare(line.size() - 6, 6, "_sync:") == 0) { body = true; continue; }
      if (!body || line.rfind(".ENDSEG", 0) == 0) continue;
      const std::string code = line.substr(0, line.find("/*"));
      if (code.find(';') == std::string::npos) continue;
      sym_stmt.push_back(std::regex_search(code, sym));
    }
  }
  if (sym_stmt.size() != modp.items.size()) { fail(k + ": statement count mismatch"); return; }
  for (std::size_t i = 0; i < absp.items.size(); ++i) {
    const auto& a = absp.items[i];
    const auto& b = modp.items[i];
    if (a.addr != b.addr) fail(k + " " + pname + ": PM address differs at " + std::to_string(i));
    if (!sym_stmt[i]) {
      if (a.word != b.word) fail(k + " " + pname + ": `" + b.text + "` differs from the absolute word `" + a.text + "`");
      continue;
    }
    ++relocated;
    v10::Instruction x = a.ins10, y = b.ins10;
    x.imm = y.imm = 0;
    if (x.op == v10::Op::dm_load_abs && y.op == v10::Op::dm_load && y.ireg == 7) {  // param pad read (HYP-P1)
      x.op = v10::Op::dm_load;
      x.ireg = 7;
    }
    if (!(x == y)) fail(k + " " + pname + ": `" + b.text + "` is not the instruction of `" + a.text + "`");
  }
}

void check_kernel(const Kernel& kn, std::uint64_t seed, unsigned nvec) {
  const std::string k = kn.name, src = kn.src, dir = LS_DIR;
  std::string abi_text, err, text;
  sharc::Abi abi;
  if (!sharc::read_text_file(dir + "/abi/" + src + ".abi", abi_text) || !sharc::parse_abi(abi_text, abi, err)) {
    fail(k + ": abi " + err);
    return;
  }
  llvm::LLVMContext ctx;
  auto mod = sharc::load_ir_file(dir + "/kernels/" + src + ".ll", ctx, err);
  if (!mod) { fail(k + ": " + err); return; }
  std::vector<sharc::Diagnostic> diags;
  auto ck = sharc::check_kernel(*mod, abi, diags);
  sharc::CompileOptions copt;
  copt.pcrel = !kn.abs_branches;
  auto mk = ck ? sharc::compile(*ck, diags, copt) : std::nullopt;
  if (!mk) { fail(k + ": does not compile"); return; }
  std::string why;
  auto mtext = sharc::emit_module_asm(*ck, *mk, why);
  if (!mtext) { fail(k + ": --module refused: " + why); return; }
  if (!sharc::read_text_file(dir + "/expected/module/" + k + ".s", text) || text != *mtext)
    fail(k + ": expected/module/" + k + ".s is missing or stale");
  const std::string abs_text = sharc::emit_asm(*ck, *mk);
  const sharc::ModuleLayout lay = sharc::module_layout(abi);

  std::vector<Image> imgs(3);
  imgs[0].place = absolute_place(abi);
  imgs[1].place = module_place(abi, lay, 0);
  imgs[2].place = module_place(abi, lay, 1);
  lab::assembler::Program absp;
  if (!build_image(k, abs_text, abi, imgs[0], absp)) return;
  unsigned relocated = 0;
  for (std::size_t n = 1; n < imgs.size(); ++n) {
    std::string serr;
    const std::string t = substitute(*mtext, imgs[n].place, serr);
    if (!serr.empty()) { fail(k + ": " + serr); return; }
    lab::assembler::Program modp;
    if (!build_image(k, t, abi, imgs[n], modp)) return;
    compare_words(k, imgs[n].place.name, absp, modp, *mtext, relocated);
  }

  Rng rng(seed * 1000003u + fnv(k));
  const unsigned S = samples_of(src, abi);
  unsigned ran = 0, golden_out = 0, narrower = 0;
  std::uint64_t max_steps = 0;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(abi.flat_size(), 0);
    gen(src, abi, w, rng, v, true);
    for (unsigned n = 0; n < S; ++n) {
      if (n > 0) {  // new inputs, state carried
        Words in = w;
        gen(src, abi, in, rng, v + n, false);
        for (const sharc::Slot& s : abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) w[abi.flat(s.arg)] = in[abi.flat(s.arg)];
      }
      Words gold = w, nat = w;
      if (!sharc::interpret(*ck, gold).in_domain) { ++golden_out; break; }
      if (!native(src, abi, nat)) { ++golden_out; break; }
      bool all_ok = true;
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        Words lw = w;
        const sharc::ExecResult le = sharc::machine_execute(*ck, *mk, lw, i7);
        std::vector<Outcome> res;
        for (const Image& img : imgs) res.push_back(run_one(k, abi, img, w, i7));
        for (std::size_t n2 = 1; n2 < res.size(); ++n2)
          if (res[n2].error != res[0].error || res[n2].steps != res[0].steps)
            fail(k + " " + imgs[n2].place.name + " v" + std::to_string(v) + " I7=" + std::to_string(i7) + ": error " +
                 std::to_string(static_cast<int>(res[n2].error)) + " steps " + std::to_string(res[n2].steps) +
                 ", absolute image error " + std::to_string(static_cast<int>(res[0].error)) + " steps " +
                 std::to_string(res[0].steps));
        if (res[0].error == v10::Error::unsupported_number) { ++narrower; all_ok = false; continue; }
        if (res[0].error != v10::Error::ok) {
          fail(k + " v" + std::to_string(v) + ": run error " + std::to_string(static_cast<int>(res[0].error)));
          all_ok = false;
          continue;
        }
        if (!le.in_domain || le.steps != res[0].steps)
          fail(k + ": lane-local executor steps " + std::to_string(le.steps) + " vs emulator " + std::to_string(res[0].steps));
        ++ran;
        max_steps = std::max(max_steps, res[0].steps);
        for (std::size_t n2 = 0; n2 < res.size(); ++n2)
          if (res[n2].words != gold || nat != gold)
            for (std::size_t x = 0; x < gold.size(); ++x)
              if (res[n2].words[x] != gold[x] || nat[x] != gold[x]) {
                char b[240];
                std::snprintf(b, sizeof b, "%s %s v%u s%u I7=%u flat word %zu machine %08x IR interpreter %08x native %08x",
                              k.c_str(), imgs[n2].place.name.c_str(), v, n, i7, x, res[n2].words[x], gold[x], nat[x]);
                fail(b);
                break;
              }
      }
      if (!all_ok) break;
      w = gold;
    }
  }
  // bitcrush: an out-of-domain count read from its pad stops every image.
  unsigned bad = 0;
  if (k == "bitcrush")
    for (std::int32_t y : {32, 33, 128, -1, -31, INT32_MIN, INT32_MAX})
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        Words w(abi.flat_size(), 0);
        gen(src, abi, w, rng, 5, true);
        w[1] = static_cast<std::uint32_t>(y);
        for (const Image& img : imgs)
          if (run_one(k, abi, img, w, i7).error != v10::Error::unsupported_number)
            fail(k + " " + img.place.name + ": drop = " + std::to_string(y) + " does not give unsupported_number");
          else
            ++bad;
      }
  std::printf("%-14s %2zu words (%u relocated over 2 placements); pads %zu, outputs %zu, private %u words; runs %u "
              "x 3 images (vectors %u, samples <= %u, golden out-of-domain %u, machine-narrower %u, max steps %llu)%s\n",
              k.c_str(), absp.items.size(), relocated, lay.pads.size(), lay.outs.size(), lay.priv_size, ran, nvec, S,
              golden_out, narrower, static_cast<unsigned long long>(max_steps),
              bad ? (", out-of-domain counts " + std::to_string(bad)).c_str() : "");
  if (ran < nvec) fail(k + ": too few emulator runs (" + std::to_string(ran) + ")");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <seed> <vectors>\n", argv[0]); return 1; }
  const std::uint64_t seed = std::strtoull(argv[1], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[2], nullptr, 10));
  for (const Kernel& kn : kKernels) check_kernel(kn, seed, nvec);
  // Refused kernels: the reason names the instruction that has no module form.
  for (const auto& [k, want] : kRefused) {
    const std::string dir = LS_DIR;
    std::string abi_text, err;
    sharc::Abi abi;
    llvm::LLVMContext ctx;
    std::vector<sharc::Diagnostic> diags;
    if (!sharc::read_text_file(dir + "/abi/" + k + ".abi", abi_text) || !sharc::parse_abi(abi_text, abi, err)) { fail(k); continue; }
    auto mod = sharc::load_ir_file(dir + "/kernels/" + k + ".ll", ctx, err);
    auto ck = mod ? sharc::check_kernel(*mod, abi, diags) : std::nullopt;
    auto mk = ck ? sharc::compile(*ck, diags) : std::nullopt;
    std::string why;
    if (!mk) { fail(std::string(k) + ": does not compile"); continue; }
    if (sharc::emit_module_asm(*ck, *mk, why) || why.find(want) == std::string::npos)
      fail(std::string(k) + ": --module must be refused (" + want + "), got: " + why);
    else
      std::printf("%-14s refused: %s\n", k, why.c_str());
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.module.emulator: OK");
  return 0;
}
