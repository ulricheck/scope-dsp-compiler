// llvm_sharc.v7.emulator: every kernel, assembled by asm21k (self-generated
// fixture expected/asm21k_words.tsv, see tools/asm21k_words.sh), is
//   (1) decoded word by word with the real lab::v7::decode (decoder lane) and
//       compared field by field with sharc-kc's own contract v0.7 listing;
//   (2) run on the real lab::v7::run (machine lane) from PM 0x9000 to
//       ret_sync with I7 = 0 and 1, and its slot words compared with the LLVM
//       IR interpreter and the native C build (GCC 13, strict FP), bit for bit.
// It also checks that the run ends with empty PC and loop stacks, that the
// step count equals the lane-local executor's, that registers the listing
// never names keep their values, and that the other half of every sync
// buffer and all I/L registers are untouched.
// Usage: llvm_sharc_v7_emulator_test <seed> <vectors>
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

#include "lab/contract_v7.hpp"
#include "sharc_kc.hpp"

namespace hostk {
bool native_v7(const std::string&, std::vector<std::uint32_t>&);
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

namespace {
using Words = std::vector<std::uint32_t>;
namespace v7 = lab::v7;

struct Rng {  // xorshift64*, deterministic
  std::uint64_t s;
  explicit Rng(std::uint64_t seed) : s(seed ? seed : 1) {}
  std::uint64_t next() { s ^= s >> 12; s ^= s << 25; s ^= s >> 27; return s * 2685821657736338717ull; }
  std::uint32_t u32() { return static_cast<std::uint32_t>(next() >> 32); }
  float unit() { return static_cast<float>(u32() >> 8) * (1.0f / 16777216.0f); }
  float normal_f32() {
    const std::uint32_t sign = u32() & 1u, exp = 127u - 6u + (u32() % 13u);
    return std::bit_cast<float>((sign << 31) | (exp << 23) | (u32() & 0x7fffffu));
  }
};
std::uint32_t W(float f) { return std::bit_cast<std::uint32_t>(f); }
float F(std::uint32_t w) { return std::bit_cast<float>(w); }

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 30) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

void native(const std::string& k, Words& w) {
  if (hostk::native_v7(k, w)) return;
  float f[4] = {};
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

// Inputs per kernel and slot, with domain edges (documented in HANDOFF.md).
std::uint32_t gen(const std::string& k, const sharc::Slot& s, Rng& r, unsigned v) {
  if (k == "pow_n" && s.name == "n") {
    static const std::uint32_t edge[] = {0u, 1u, 2u, 65535u, 65536u, 0xffffffffu, 0x80000000u, 0x7fffffffu, 0xffff0001u,
                                         0xfffeu, 0x10000u, 0x7fff0000u};
    if (v < 12) return edge[v];  // every guard edge once per seed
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

const std::map<std::string, v7::Op>& op_names() {
  static const std::map<std::string, v7::Op> m = {
      {"mul_f32", v7::Op::mul_f32}, {"mul_ssfr", v7::Op::mul_ssfr}, {"add_f32", v7::Op::add_f32},
      {"sub_f32", v7::Op::sub_f32}, {"pass_f32", v7::Op::pass_f32}, {"comp_f32", v7::Op::comp_f32},
      {"add_i32", v7::Op::add_i32}, {"dm_load", v7::Op::dm_load}, {"dm_store", v7::Op::dm_store},
      {"dm_load_abs", v7::Op::dm_load_abs}, {"dm_store_abs", v7::Op::dm_store_abs}, {"load_imm", v7::Op::load_imm},
      {"jump", v7::Op::jump}, {"nop", v7::Op::nop}, {"mf_mul_add", v7::Op::mf_mul_add},
      {"mf_mul_sub", v7::Op::mf_mul_sub}, {"addsub_f32", v7::Op::addsub_f32}, {"mf_mul_addsub", v7::Op::mf_mul_addsub},
      {"jump_pc", v7::Op::jump_pc}, {"call", v7::Op::call}, {"call_pc", v7::Op::call_pc}, {"rts", v7::Op::rts},
      {"jump_pc6", v7::Op::jump_pc6}, {"call_pc6", v7::Op::call_pc6}, {"do_lce", v7::Op::do_lce},
      {"do_lce_r", v7::Op::do_lce_r}};
  return m;
}
const std::map<std::string, v7::Cond>& cond_names() {
  static const std::map<std::string, v7::Cond> m = {{"always", v7::Cond::always}, {"eq", v7::Cond::eq},
                                                    {"ne", v7::Cond::ne},         {"lt", v7::Cond::lt},
                                                    {"ge", v7::Cond::ge},         {"le", v7::Cond::le},
                                                    {"gt", v7::Cond::gt}};
  return m;
}

bool to_v7(const sharc::LogicalInst7& l, v7::Instruction& o, std::string& why) {
  auto op = op_names().find(l.op), cop = op_names().find(l.cop);
  auto c = cond_names().find(l.cond);
  if (op == op_names().end() || cop == op_names().end() || c == cond_names().end()) {
    why = "unknown op/cond name in listing: " + l.op + "/" + l.cop + "/" + l.cond;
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
  return true;
}

std::string show(const v7::Instruction& i) {
  char b[200];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %06x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count);
  return b;
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <seed> <vectors>\n", argv[0]); return 1; }
  const std::uint64_t seed = std::strtoull(argv[1], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[2], nullptr, 10));
  const std::string dir = LS_DIR;

  // The self-generated asm21k fixture.
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words.tsv");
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

  struct K { const char* name; const char* src; sharc::CompileOptions opt; };
  sharc::CompileOptions abs_opt;
  abs_opt.pcrel = false;
  const K ks[] = {{"gain_f32", "gain_f32", {}},     {"attenuverter", "attenuverter", {}}, {"mixer2", "mixer2", {}},
                  {"muladd", "muladd", {}},         {"onepole", "onepole", {}},           {"phase_acc", "phase_acc", {}},
                  {"phase_u32", "phase_u32", {}},   {"gain_q31", "gain_q31", {}},         {"clip_knee", "clip_knee", {}},
                  {"clip_knee_abs", "clip_knee", abs_opt}, {"biquad", "biquad", {}},      {"ms_width", "ms_width", {}},
                  {"pow_n", "pow_n", {}},           {"smooth8", "smooth8", {}},           {"decay_nest", "decay_nest", {}},
                  {"shaper2", "shaper2", {}},       {"comp_knee", "comp_knee", {}}};
  if (fixture.size() != std::size(ks)) fail("fixture kernel count " + std::to_string(fixture.size()));
  std::set<v7::Op> ops_seen;
  for (const K& kk : ks) {
    const std::string k = kk.name, src = kk.src;
    std::string text, err;
    sharc::Abi abi;
    llvm::LLVMContext ctx;
    if (!sharc::read_text_file(dir + "/abi/" + src + ".abi", text) || !sharc::parse_abi(text, abi, err)) return 1;
    auto mod = sharc::load_ir_file(dir + "/kernels/" + src + ".ll", ctx, err);
    std::vector<sharc::Diagnostic> d;
    auto ck = mod ? sharc::check_kernel(*mod, abi, d) : std::nullopt;
    auto mk = ck ? sharc::compile(*ck, d, kk.opt) : std::nullopt;
    if (!mk) { fail(k + ": does not compile"); continue; }
    const auto lst = sharc::logical_listing7(*ck, *mk);
    const auto& rows = fixture[k];
    // (1) decode
    if (rows.size() != lst.size()) { fail(k + ": fixture has " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); continue; }
    std::set<unsigned> named;  // registers the listing names anywhere
    v7::Machine base;
    bool decoded_ok = true;
    for (std::size_t i = 0; i < lst.size(); ++i) {
      const auto& l = lst[i];
      const Row& r = rows[i];
      if (r.pm != l.pm || r.text != l.source) {
        fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
        decoded_ok = false;
        continue;
      }
      v7::Instruction want;
      std::string why;
      if (!to_v7(l, want, why)) { fail(k + ": " + why); decoded_ok = false; continue; }
      const v7::Decoded got = v7::decode(r.word);
      if (got.error != v7::Error::ok || !got.instruction) {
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
      ops_seen.insert(want.op);
      if (want.cop != v7::Op::nop) ops_seen.insert(want.cop);
      base.pm[r.pm] = r.word;
      static const std::regex reg(R"(\b[RF](\d+)\b)");
      for (std::sregex_iterator it(r.text.begin(), r.text.end(), reg), e; it != e; ++it)
        named.insert(static_cast<unsigned>(std::stoul((*it)[1])));
    }
    if (!decoded_ok) continue;
    base.pm[abi.ret_sync] = 0;  // the a8_ret_sync stub: one NOP
    base.regions.push_back({0xC000u, 0xC3FFu, true, true});
    // (2) run
    std::uint64_t h = 1469598103934665603ull;
    for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
    Rng rng(seed * 1000003u + h);
    bool stateful = false;
    for (auto& s : abi.slots) stateful |= s.kind == sharc::SlotKind::state;
    unsigned ran = 0, golden_out = 0, narrower = 0;
    std::uint64_t max_steps = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(abi.slots.size(), 0);
      for (auto& s : abi.slots)
        if (s.kind != sharc::SlotKind::sync_out) w[s.arg] = gen(src, s, rng, v);
      if ((src == "clip_knee" || src == "comp_knee") && v % 4 == 1) w[1] = w[0] + 1u;  // threshold one ulp above x
      Words gold = w, nat = w, lane = w;
      hostk::ssfr_excluded = false;
      const sharc::ExecResult gi = sharc::interpret(*ck, gold);
      if (!gi.in_domain) { ++golden_out; continue; }
      native(src, nat);
      if (hostk::ssfr_excluded) { ++golden_out; continue; }
      const sharc::ExecResult ge = sharc::machine_execute(*ck, *mk, lane, 0);
      if (!ge.in_domain) { fail(k + ": lane-local executor left the domain: " + ge.why); continue; }
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        v7::Machine m = base;
        for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
        for (unsigned r = 0; r < 8; ++r) { m.i[r] = r == 7 ? i7 : 0x100u + r; m.l[r] = 0; }
        m.pc = abi.code_base;
        for (auto& s : abi.slots) {
          const bool pair = s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out;
          const std::uint32_t a = s.addr + (pair ? i7 : 0u);
          m.dm[a] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[s.arg];
          if (pair) m.dm[s.addr + (1 - i7)] = 0x5EED0000u + s.arg;
        }
        const v7::Machine before = m;
        const v7::RunResult rr = v7::run(m, abi.ret_sync, 1u << 22);
        if (rr.error == v7::Error::unsupported_number) { ++narrower; continue; }
        if (rr.error != v7::Error::ok || m.pc != abi.ret_sync) {
          char b[200];
          std::snprintf(b, sizeof b, "%s v%u I7=%u: run error %d steps %llu pc %06x", k.c_str(), v, i7,
                        static_cast<int>(rr.error), static_cast<unsigned long long>(rr.steps), m.pc);
          fail(b);
          continue;
        }
        ++ran;
        if (rr.steps > max_steps) max_steps = rr.steps;
        if (rr.steps != ge.steps)
          fail(k + ": emulator steps " + std::to_string(rr.steps) + " != lane-local executor steps " + std::to_string(ge.steps));
        if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(k + ": PC or loop stack not empty at ret_sync");
        if (m.pending_slots != 0) fail(k + ": delay slots pending at ret_sync");
        for (auto& s : abi.slots) {
          const bool pair = s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out;
          const std::uint32_t a = s.addr + (pair ? i7 : 0u);
          const std::uint32_t got = m.dm[a];
          const bool out = s.kind == sharc::SlotKind::sync_out || s.kind == sharc::SlotKind::state;
          const std::uint32_t want = out ? gold[s.arg] : w[s.arg];
          if (got != want || (out && nat[s.arg] != want)) {
            char b[200];
            std::snprintf(b, sizeof b, "%s v%u I7=%u slot %s emulator %08x IR interpreter %08x native %08x", k.c_str(), v, i7,
                          s.name.c_str(), got, want, nat[s.arg]);
            fail(b);
          }
          if (pair && m.dm[s.addr + (1 - i7)] != before.dm.at(s.addr + (1 - i7))) fail(k + ": other buffer half modified");
        }
        if (m.dm.size() != before.dm.size()) fail(k + ": DM words created outside the slots");
        for (unsigned r = 0; r < 16; ++r)
          if (!named.count(r) && m.r[r] != before.r[r]) fail(k + ": unnamed register R" + std::to_string(r) + " changed");
        if (m.i != before.i || m.l != before.l) fail(k + ": I/L registers changed");
        if (m.pm != before.pm) fail(k + ": PM changed");
      }
    }
    std::printf("%-14s %2zu words decoded; emulator runs %u (vectors %u%s, golden out-of-domain %u, emulator-domain rejections %u, max steps %llu)\n",
                k.c_str(), lst.size(), ran, nvec, stateful ? ", one sample" : "", golden_out, narrower,
                static_cast<unsigned long long>(max_steps));
    if (ran < nvec / 2) fail(k + ": too few emulator runs");
  }
  // The new emission paths must all be covered by at least one decoded word.
  for (v7::Op op : {v7::Op::jump_pc, v7::Op::jump_pc6, v7::Op::call_pc6, v7::Op::rts, v7::Op::do_lce, v7::Op::do_lce_r,
                    v7::Op::mf_mul_add, v7::Op::addsub_f32, v7::Op::mf_mul_addsub, v7::Op::add_i32, v7::Op::comp_f32})
    if (!ops_seen.count(op)) fail("no kernel exercises op " + std::to_string(static_cast<int>(op)));
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v7.emulator: OK");
  return 0;
}
