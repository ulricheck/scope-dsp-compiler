// llvm_sharc.v8.emulator: every contract v0.8 kernel, assembled by asm21k
// (self-generated fixture expected/asm21k_words_v8.tsv, tools/asm21k_words.sh),
//   (1) decoded word by word with the real lab::v8::decode (decoder lane) and
//       compared field by field with sharc-kc's own v0.8 listing, plus an
//       independent opcode check against TR Tables B-1/B-2 (bits 19:12 of
//       the compute field, standalone or as the compute of Type 9/11);
//   (2) run on the real lab::v8::run (machine lane) from PM 0x9000 to
//       ret_sync with I7 = 0 and 1, and its slot words compared with the LLVM
//       IR interpreter and the native C build (GCC 13, strict FP), bit for bit.
// Inputs: tests/v8_inputs.hpp (domain edges first). The IR interpreter runs
// first; out-of-domain vectors are counted and skipped. Stateful kernels run
// one sample per vector. Also checks empty PC/loop stacks, steps equal to the
// lane-local executor's, untouched unnamed registers, buffer halves, I/L, PM.
// Usage: llvm_sharc_v8_emulator_test <seed> <vectors>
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

#include "lab/contract_v8.hpp"
#include "sharc_kc.hpp"
#include "v8_inputs.hpp"

namespace hostk {
bool native_v8(const std::string&, std::vector<std::uint32_t>&);
extern bool ssfr_excluded;
}  // namespace hostk

namespace {
using Words = std::vector<std::uint32_t>;
namespace v8 = lab::v8;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 30) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

// TR Table B-1 (fixed-point ALU) and B-2 (floating-point ALU) opcodes of the
// v0.8 ops, independent of the decoder lane (DOMAIN_V8 §1 and the TR pages).
const std::map<std::string, unsigned>& tr_opcodes() {
  static const std::map<std::string, unsigned> m = {
      {"sub_i32", 0x02}, {"add_ci_i32", 0x05}, {"sub_ci_i32", 0x06}, {"comp_i32", 0x0a}, {"pass_i32", 0x21},
      {"and_i32", 0x40}, {"or_i32", 0x41}, {"xor_i32", 0x42}, {"not_i32", 0x43}, {"min_i32", 0x61},
      {"max_i32", 0x62}, {"clip_i32", 0x63}, {"neg_f32", 0xa2}, {"abs_f32", 0xb0}, {"min_f32", 0xe1},
      {"max_f32", 0xe2}, {"fix_f32", 0xc9}, {"fix_by_f32", 0xd9}, {"trunc_f32", 0xcd}, {"trunc_by_f32", 0xdd},
      {"float_i32", 0xca}, {"float_by_i32", 0xda}};
  return m;
}

const std::map<std::string, v8::Op>& op_names() {
  static const std::map<std::string, v8::Op> m = {
      {"mul_f32", v8::Op::mul_f32}, {"mul_ssfr", v8::Op::mul_ssfr}, {"add_f32", v8::Op::add_f32},
      {"sub_f32", v8::Op::sub_f32}, {"pass_f32", v8::Op::pass_f32}, {"comp_f32", v8::Op::comp_f32},
      {"add_i32", v8::Op::add_i32}, {"dm_load", v8::Op::dm_load}, {"dm_store", v8::Op::dm_store},
      {"dm_load_abs", v8::Op::dm_load_abs}, {"dm_store_abs", v8::Op::dm_store_abs}, {"load_imm", v8::Op::load_imm},
      {"jump", v8::Op::jump}, {"nop", v8::Op::nop}, {"mf_mul_add", v8::Op::mf_mul_add},
      {"mf_mul_sub", v8::Op::mf_mul_sub}, {"addsub_f32", v8::Op::addsub_f32}, {"mf_mul_addsub", v8::Op::mf_mul_addsub},
      {"jump_pc", v8::Op::jump_pc}, {"call", v8::Op::call}, {"call_pc", v8::Op::call_pc}, {"rts", v8::Op::rts},
      {"jump_pc6", v8::Op::jump_pc6}, {"call_pc6", v8::Op::call_pc6}, {"do_lce", v8::Op::do_lce},
      {"do_lce_r", v8::Op::do_lce_r},
      {"sub_i32", v8::Op::sub_i32}, {"add_ci_i32", v8::Op::add_ci_i32}, {"sub_ci_i32", v8::Op::sub_ci_i32},
      {"pass_i32", v8::Op::pass_i32}, {"comp_i32", v8::Op::comp_i32}, {"and_i32", v8::Op::and_i32},
      {"or_i32", v8::Op::or_i32}, {"xor_i32", v8::Op::xor_i32}, {"not_i32", v8::Op::not_i32},
      {"min_i32", v8::Op::min_i32}, {"max_i32", v8::Op::max_i32}, {"clip_i32", v8::Op::clip_i32},
      {"abs_f32", v8::Op::abs_f32}, {"neg_f32", v8::Op::neg_f32}, {"min_f32", v8::Op::min_f32},
      {"max_f32", v8::Op::max_f32}, {"fix_f32", v8::Op::fix_f32}, {"trunc_f32", v8::Op::trunc_f32},
      {"fix_by_f32", v8::Op::fix_by_f32}, {"trunc_by_f32", v8::Op::trunc_by_f32}, {"float_i32", v8::Op::float_i32},
      {"float_by_i32", v8::Op::float_by_i32}};
  return m;
}
const std::map<std::string, v8::Cond>& cond_names() {
  static const std::map<std::string, v8::Cond> m = {{"always", v8::Cond::always}, {"eq", v8::Cond::eq},
                                                    {"ne", v8::Cond::ne},         {"lt", v8::Cond::lt},
                                                    {"ge", v8::Cond::ge},         {"le", v8::Cond::le},
                                                    {"gt", v8::Cond::gt}};
  return m;
}

bool to_v8(const sharc::LogicalInst7& l, v8::Instruction& o, std::string& why) {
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

std::string show(const v8::Instruction& i) {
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
    std::ifstream in(dir + "/expected/asm21k_words_v8.tsv");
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
  const K ks[] = {{"q31_pan", "q31_pan", {}}, {"iclamp", "iclamp", {}}, {"phase64", "phase64", {}},
                  {"rect_limit", "rect_limit", {}}, {"quant", "quant", {}}};
  if (fixture.size() != std::size(ks)) fail("fixture kernel count " + std::to_string(fixture.size()));
  std::set<v8::Op> ops_seen;
  bool cop_v8 = false;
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
    const auto lst = sharc::logical_listing7(*ck, *mk);  // v0.8 names (DOMAIN_V8 §6)
    const auto& rows = fixture[k];
    // (1) decode
    if (rows.size() != lst.size()) { fail(k + ": fixture has " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); continue; }
    std::set<unsigned> named;  // registers the listing names anywhere
    v8::Machine base;
    bool decoded_ok = true;
    for (std::size_t i = 0; i < lst.size(); ++i) {
      const auto& l = lst[i];
      const Row& r = rows[i];
      if (r.pm != l.pm || r.text != l.source) {
        fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
        decoded_ok = false;
        continue;
      }
      v8::Instruction want;
      std::string why;
      if (!to_v8(l, want, why)) { fail(k + ": " + why); decoded_ok = false; continue; }
      const v8::Decoded got = v8::decode(r.word);
      if (got.error != v8::Error::ok || !got.instruction) {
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
      if (want.cop != v8::Op::nop) ops_seen.insert(want.cop);
      if (want.cop != v8::Op::nop && tr_opcodes().count(l.cop)) cop_v8 = true;
      // Independent opcode check (TR B-1/B-2): compute field bits 19:12, CU 21:20 = ALU, bit 22 = 0.
      for (const std::string& nm : {l.op, l.cop}) {
        auto t = tr_opcodes().find(nm);
        if (t == tr_opcodes().end()) continue;
        if (((r.word >> 12) & 0xffu) != t->second || ((r.word >> 20) & 7u) != 0u)
          fail(k + ": `" + r.text + "` compute opcode is not TR " + nm);
      }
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
    bool stateful = false;
    for (auto& s : abi.slots) stateful |= s.kind == sharc::SlotKind::state;
    unsigned ran = 0, golden_out = 0, narrower = 0;
    std::uint64_t max_steps = 0;
    v8in::Rng rng(seed * 1000003u + h);
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(abi.slots.size(), 0);
      v8in::gen(src, w, rng, v, true);
      Words gold = w, nat = w, lane = w;
      const sharc::ExecResult gi = sharc::interpret(*ck, gold);
      if (!gi.in_domain) { ++golden_out; continue; }
      hostk::ssfr_excluded = false;
      hostk::native_v8(src, nat);
      if (hostk::ssfr_excluded) { fail(k + ": native builtin excluded an in-domain vector"); continue; }
      const sharc::ExecResult ge = sharc::machine_execute(*ck, *mk, lane, 0);
      if (!ge.in_domain) { fail(k + ": lane-local executor left the domain: " + ge.why); continue; }
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        v8::Machine m = base;
        for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
        for (unsigned r = 0; r < 8; ++r) { m.i[r] = r == 7 ? i7 : 0x100u + r; m.l[r] = 0; }
        m.pc = abi.code_base;
        for (auto& s : abi.slots) {
          const bool pair = s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out;
          const std::uint32_t a = s.addr + (pair ? i7 : 0u);
          m.dm[a] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[s.arg];
          if (pair) m.dm[s.addr + (1 - i7)] = 0x5EED0000u + s.arg;
        }
        const v8::Machine before = m;
        const v8::RunResult rr = v8::run(m, abi.ret_sync, 1u << 22);
        if (rr.error == v8::Error::unsupported_number) {
          // The IR interpreter's domain is at least as narrow as the contract's
          // for every emitted form, so this should not happen.
          ++narrower;
          fail(k + ": emulator unsupported_number on an in-domain vector " + std::to_string(v));
          continue;
        }
        if (rr.error != v8::Error::ok || m.pc != abi.ret_sync) {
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
  // Every v0.8 op must be covered by a decoded word, and at least one v0.8
  // op must appear as the compute of a Type 9/11 branch.
  for (auto& [nm, opc] : tr_opcodes())
    if (!ops_seen.count(op_names().at(nm))) fail("no kernel exercises op " + nm);
  if (!cop_v8) fail("no v0.8 op folded into a branch");
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v8.emulator: OK");
  return 0;
}
