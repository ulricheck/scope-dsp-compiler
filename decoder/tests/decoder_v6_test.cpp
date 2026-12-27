// decoder.v6.valid / decoder.v6.invalid / decoder.v6.sweep / decoder.v6.v5_equiv (contract v0.6)
//
// Usage: decoder_v6_test <valid|invalid|sweep|v5_equiv> <path/to/cases_v6.tsv>
//
// Table tests use decoder/cases_v6.tsv (hand-derived, decoder/FIELDS_V6.md).
// Sweeps compare lab::v6::decode with an independent mask/value oracle in this
// file (the Type 9/11 compute field is checked against the oracle's own Type 2
// patterns, not against lab::v5::decode), and v5_equiv checks that every word
// lab::v5::decode accepts decodes to the same instruction under lab::v6::decode,
// and that every word only v6 accepts is one of the new ops (call, call_pc,
// jump_pc6, call_pc6, rts). No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v5.hpp"
#include "lab/contract_v6.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v6::Cond;
using lab::v6::Decoded;
using lab::v6::Error;
using lab::v6::Instruction;
using lab::v6::Op;

constexpr int kOps = 24;

int g_failures = 0;
long g_checks = 0;

void fail(const std::string& msg) {
  ++g_failures;
  if (g_failures <= 50) std::fprintf(stderr, "FAIL: %s\n", msg.c_str());
}

std::string hex(std::uint64_t w) {
  char buf[32];
  std::snprintf(buf, sizeof buf, "0x%012llx", static_cast<unsigned long long>(w));
  return buf;
}

const char* err_name(Error e) {
  switch (e) {
    case Error::ok: return "ok";
    case Error::bad_word: return "bad_word";
    case Error::unsupported: return "unsupported";
    case Error::bad_register: return "bad_register";
    case Error::unsupported_number: return "unsupported_number";
    case Error::bad_address: return "bad_address";
    case Error::unsupported_state: return "unsupported_state";
    case Error::step_limit: return "step_limit";
    case Error::bad_sequence: return "bad_sequence";
  }
  return "?";
}

const char* const kOpNames[kOps] = {
    "mul_f32",    "mul_ssfr",   "add_f32",    "sub_f32",       "pass_f32", "comp_f32", "add_i32",  "dm_load",
    "dm_store",   "dm_load_abs", "dm_store_abs", "load_imm",   "jump",     "nop",      "mf_mul_add", "mf_mul_sub",
    "addsub_f32", "mf_mul_addsub", "jump_pc", "call",          "call_pc",  "rts",      "jump_pc6", "call_pc6"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};

bool is_compute3(Op o) { return static_cast<int>(o) <= static_cast<int>(Op::add_i32); }
bool is_new_compute(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::addsub_f32 || o == Op::mf_mul_addsub; }
bool is_compute(Op o) { return is_compute3(o) || is_new_compute(o); }
bool is_mf(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::mf_mul_addsub; }
bool is_t8(Op o) { return o == Op::jump || o == Op::jump_pc || o == Op::call || o == Op::call_pc; }
bool is_bc(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }  // branch with compute
bool is_branch(Op o) { return is_t8(o) || is_bc(o); }
bool is_new_op(Op o) { return o == Op::call || o == Op::call_pc || is_bc(o); }

std::string ins_str(const Instruction& i) {
  char buf[320];
  std::snprintf(buf, sizeof buf,
                "%s cond=%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d ra=%u rs=%u rxa=%u rya=%u cop=%s else=%d",
                kOpNames[static_cast<int>(i.op)], kCondNames[static_cast<int>(i.cond)], i.rn, i.rx, i.ry, i.ireg,
                static_cast<unsigned>(i.imm), i.delayed ? 1 : 0, i.ra, i.rs, i.rxa, i.rya,
                kOpNames[static_cast<int>(i.cop)], i.else_compute ? 1 : 0);
  return buf;
}

// ---------------------------------------------------------------------------
// Independent oracle: one mask/value pair per v0.5 / Type 8 form over its fixed
// bits (FIELDS_V3..V6.md), whether bits 37-33 carry a COND, and which fields are
// taken. Types 9 PC-relative and 11 RTS are handled in oracle() below.
enum Take : unsigned {
  kN = 1, kX = 2, kY = 4, kI = 8, kImm32 = 16, kImm24 = 32, kNR = 64,
  kMF = 128,   // FM 15-12, FA 11-8, banks 7-0
  kFS = 256,   // FS 19-16
  kDAS = 512,  // FS 15-12, FA 11-8, FX 7-4, FY 3-0
  kJ = 1024    // delayed = bit 26
};
struct Pattern {
  Op op;
  std::uint64_t mask, value;
  bool cond;
  unsigned take;
};
constexpr std::uint64_t kT2 = 0xffc1fffff000ULL;    // bits 47-12 except COND 37-33
constexpr std::uint64_t kT2mf = 0xffc1ffff0000ULL;  // bits 47-16 except COND
constexpr std::uint64_t kT8 = 0xffc1fb000000ULL;    // 47-24 except COND and J
constexpr Pattern kPatterns[] = {
    {Op::mul_f32, kT2, 0x010000130000ULL, true, kN | kX | kY},
    {Op::mul_ssfr, kT2, 0x010000179000ULL, true, kN | kX | kY},
    {Op::add_f32, kT2, 0x010000081000ULL, true, kN | kX | kY},
    {Op::sub_f32, kT2, 0x010000082000ULL, true, kN | kX | kY},
    {Op::pass_f32, kT2 | 0xfULL, 0x0100000a1000ULL, true, kN | kX},
    {Op::comp_f32, kT2 | 0xf00ULL, 0x01000008a000ULL, true, kX | kY},
    {Op::add_i32, kT2, 0x010000001000ULL, true, kN | kX | kY},
    {Op::dm_load, 0xf1f000000000ULL, 0xa00000000000ULL, false, kNR | kI | kImm32},
    {Op::dm_store, 0xf1f000000000ULL, 0xa10000000000ULL, false, kNR | kI | kImm32},
    {Op::dm_load_abs, 0xfff000000000ULL, 0x100000000000ULL, false, kNR | kImm32},
    {Op::dm_store_abs, 0xfff000000000ULL, 0x110000000000ULL, false, kNR | kImm32},
    {Op::load_imm, 0xfff000000000ULL, 0x0f0000000000ULL, false, kNR | kImm32},
    {Op::jump, kT8, 0x060000000000ULL, true, kImm24 | kJ},
    {Op::nop, 0xffffffffffffULL, 0, false, 0},
    {Op::mf_mul_add, kT2mf, 0x010000580000ULL, true, kMF},
    {Op::mf_mul_sub, kT2mf, 0x010000590000ULL, true, kMF},
    {Op::addsub_f32, kT2mf, 0x0100000f0000ULL, true, kDAS},
    {Op::mf_mul_addsub, 0xffc1fff00000ULL, 0x010000700000ULL, true, kMF | kFS},
    {Op::jump_pc, kT8, 0x070000000000ULL, true, kImm24 | kJ},
    {Op::call, kT8, 0x068000000000ULL, true, kImm24 | kJ},
    {Op::call_pc, kT8, 0x078000000000ULL, true, kImm24 | kJ},
};
constexpr int kNPatterns = static_cast<int>(sizeof kPatterns / sizeof kPatterns[0]);
// COND code -> contract condition (UM Table 3-4); -1 = not in contract.
constexpr int kCondOfCode[32] = {1, 3, 5, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
                                 2, 4, 6, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0};
bool cond_in(std::uint64_t c) { return kCondOfCode[c] >= 0; }

Decoded err(Error e) { return {e, std::nullopt}; }

Decoded pattern_oracle(std::uint64_t w) {
  for (const auto& p : kPatterns) {
    if ((w & p.mask) != p.value) continue;
    Instruction i{};
    i.op = p.op;
    if (p.cond) {
      const int c = kCondOfCode[(w >> 33) & 31];
      if (c < 0) return err(Error::unsupported);
      i.cond = static_cast<Cond>(c);
    }
    auto f = [w](unsigned lo, unsigned width) { return static_cast<unsigned>((w >> lo) & ((1u << width) - 1)); };
    if (p.take & kN) i.rn = f(8, 4);
    if (p.take & kX) i.rx = f(4, 4);
    if (p.take & kY) i.ry = f(0, 4);
    if (p.take & kNR) i.rn = f(32, 4);
    if (p.take & kI) i.ireg = f(41, 3);
    if (p.take & kImm32) i.imm = static_cast<std::uint32_t>(w & 0xffffffffULL);
    if (p.take & kImm24) i.imm = static_cast<std::uint32_t>(w & 0xffffffULL);
    if (p.take & kJ) i.delayed = f(26, 1) == 1;
    if (p.take & kMF) {
      i.rn = f(12, 4);
      i.ra = f(8, 4);
      i.rx = f(6, 2);
      i.ry = f(4, 2) | 4u;
      i.rxa = f(2, 2) | 8u;
      i.rya = f(0, 2) | 12u;
    }
    if (p.take & kFS) i.rs = f(16, 4);
    if (p.take & kDAS) {
      i.rs = f(12, 4);
      i.ra = f(8, 4);
      i.rxa = f(4, 4);
      i.rya = f(0, 4);
    }
    if (((p.take & kFS) || (p.take & kDAS)) && i.ra == i.rs) return err(Error::unsupported);  // D-023
    return {Error::ok, i};
  }
  return err(Error::unsupported);
}

// Types 9 PC-relative (TR A-50) and 11 RTS (TR A-56), DOMAIN_V6 §2.
Decoded branch_oracle(std::uint64_t w, bool t9) {
  auto bit = [w](unsigned b) { return (w >> b) & 1; };
  if (t9) {
    if (bit(38) || bit(24) || bit(23)) return err(Error::unsupported);  // A, CI, blank 23
  } else {
    if (bit(39) || bit(38) || ((w >> 27) & 63) || bit(24) || bit(23)) return err(Error::unsupported);  // blanks, LR
  }
  const int c = kCondOfCode[(w >> 33) & 31];
  if (c < 0) return err(Error::unsupported);
  Instruction i{};
  const std::uint64_t field = w & 0x7fffffULL;
  if (field != 0) {
    const Decoded d = pattern_oracle(0x013e00000000ULL | field);  // Type 2, COND TRUE
    if (d.error != Error::ok || !is_compute(d.instruction->op)) return err(Error::unsupported);
    i = *d.instruction;
    i.cop = i.op;
  }
  i.op = t9 ? (bit(39) ? Op::call_pc6 : Op::jump_pc6) : Op::rts;
  i.cond = static_cast<Cond>(c);
  i.delayed = bit(26) == 1;
  i.else_compute = bit(25) == 1;
  if (t9) i.imm = static_cast<std::uint32_t>((w >> 27) & 63);
  const bool cond_true = i.cond == Cond::always, has = i.cop != Op::nop;
  if (i.else_compute ? (cond_true || !has) : (has && !cond_true)) return err(Error::unsupported);
  return {Error::ok, i};
}

Decoded oracle(std::uint64_t w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  const std::uint64_t top = w >> 40;
  if (top == 0x09) return branch_oracle(w, true);
  if (top == 0x0a) return branch_oracle(w, false);
  return pattern_oracle(w);
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(std::uint64_t w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v6::decode(w);
  if (got.error != want.error) {
    fail(ctx + " " + hex(w) + ": expected " + err_name(want.error) + ", got " + err_name(got.error));
    return;
  }
  if (want.error != Error::ok) {
    if (got.instruction) fail(ctx + " " + hex(w) + ": error result carries an instruction");
    return;
  }
  if (!got.instruction) { fail(ctx + " " + hex(w) + ": ok without instruction"); return; }
  if (!(*got.instruction == *want.instruction))
    fail(ctx + " " + hex(w) + ": got " + ins_str(*got.instruction) + ", expected " + ins_str(*want.instruction));
}

void expect_oracle(std::uint64_t w, const std::string& ctx) { expect(w, oracle(w), ctx); }

// v0.5 decode -> v0.6 shape (op/cond/error enumerators coincide by contract).
Decoded lift(const lab::v5::Decoded& d) {
  if (!d.instruction) return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  return {static_cast<Error>(static_cast<int>(d.error)), b};
}

// v0.5 regression rule: where v5 accepts, v6 must agree exactly; where v5
// rejects and v6 accepts, the v6 result must be a new op. Words both reject
// must have the same error class.
long g_v5_ok = 0, g_v6_only = 0;
void check_v5(std::uint64_t w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v5::decode(w));
  const Decoded b = lab::v6::decode(w);
  if (a.error == Error::ok) {
    ++g_v5_ok;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v6 differs from v5 on a v0.5 word");
    return;
  }
  if (b.error == Error::ok) {
    ++g_v6_only;
    if (!is_new_op(b.instruction->op)) fail(ctx + " " + hex(w) + ": v6 accepts a v5-rejected word as " + ins_str(*b.instruction));
  } else if (a.error != b.error) {
    fail(ctx + " " + hex(w) + ": error class differs from v5");
  }
}

// ---------------------------------------------------------------------------
// TSV: word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else comment
constexpr const char* kHeader =
    "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcomment";
constexpr std::size_t kCols = 17;

struct Row {
  int line;
  std::uint64_t word;
  std::string status;
  Instruction ins;
};

std::vector<std::string> split_tabs(const std::string& s) {
  std::vector<std::string> out;
  std::string cur;
  for (char c : s) {
    if (c == '\t') { out.push_back(cur); cur.clear(); } else { cur.push_back(c); }
  }
  out.push_back(cur);
  return out;
}

bool parse_hex(const std::string& s, std::size_t digits, std::uint64_t& v) {
  if (s.size() != digits) return false;
  v = 0;
  for (char c : s) {
    unsigned d;
    if (c >= '0' && c <= '9') d = static_cast<unsigned>(c - '0');
    else if (c >= 'a' && c <= 'f') d = static_cast<unsigned>(c - 'a' + 10);
    else return false;
    v = (v << 4) | d;
  }
  return true;
}

bool parse_field(const std::string& s, unsigned lo, unsigned hi, bool want_used, unsigned& v) {
  v = 0;
  if (!want_used) return s == "-";
  if (s.empty() || s.size() > 2 || (s.size() == 2 && s[0] == '0')) return false;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<unsigned>(c - '0');
  }
  return v >= lo && v <= hi;
}

int op_index(const std::string& s) {
  for (int k = 0; k < kOps; ++k) if (s == kOpNames[k]) return k;
  return -1;
}

bool parse_ok_row(const std::vector<std::string>& f, Row& r) {
  const int op = op_index(f[2]);
  int cond = -1;
  for (int k = 0; k < 7; ++k) if (f[3] == kCondNames[k]) cond = k;
  const int cop = op_index(f[14]);
  if (f[0].size() != 12 || op < 0 || cond < 0 || cop < 0) return false;
  r.ins.op = static_cast<Op>(op);
  r.ins.cond = static_cast<Cond>(cond);
  r.ins.cop = static_cast<Op>(cop);
  const Op o = r.ins.op;
  if (f[15] != "0" && f[15] != "1") return false;
  r.ins.else_compute = f[15] == "1";
  if (is_bc(o)) {
    if (r.ins.cop != Op::nop && !is_compute(r.ins.cop)) return false;
  } else if (r.ins.cop != Op::nop || r.ins.else_compute) {
    return false;
  }
  const bool conditional = is_compute(o) || is_branch(o);
  if (!conditional && r.ins.cond != Cond::always) return false;
  // Register fields follow the op, or the cop for a branch with compute.
  const Op fo = is_bc(o) ? r.ins.cop : o;
  const bool c3 = is_compute3(fo);
  const bool dm_i = fo == Op::dm_load || fo == Op::dm_store;
  const bool mf = is_mf(fo);
  const bool rn_used = (c3 && fo != Op::comp_f32) || dm_i || fo == Op::dm_load_abs || fo == Op::dm_store_abs ||
                       fo == Op::load_imm || mf;
  const bool rx_used = c3 || mf;
  const bool ry_used = (c3 && fo != Op::pass_f32) || mf;
  const bool ra_used = is_new_compute(fo);
  const bool rs_used = fo == Op::addsub_f32 || fo == Op::mf_mul_addsub;
  const unsigned rx_hi = mf ? 3 : 15, ry_lo = mf ? 4 : 0, ry_hi = mf ? 7 : 15;
  const unsigned rxa_lo = mf ? 8 : 0, rxa_hi = mf ? 11 : 15, rya_lo = mf ? 12 : 0;
  if (!parse_field(f[4], 0, 15, rn_used, r.ins.rn) || !parse_field(f[5], 0, rx_hi, rx_used, r.ins.rx) ||
      !parse_field(f[6], ry_lo, ry_hi, ry_used, r.ins.ry) || !parse_field(f[7], 0, 7, dm_i, r.ins.ireg) ||
      !parse_field(f[10], 0, 15, ra_used, r.ins.ra) || !parse_field(f[11], 0, 15, rs_used, r.ins.rs) ||
      !parse_field(f[12], rxa_lo, rxa_hi, ra_used, r.ins.rxa) || !parse_field(f[13], rya_lo, 15, ra_used, r.ins.rya))
    return false;
  const bool imm_used = dm_i || fo == Op::dm_load_abs || fo == Op::dm_store_abs || fo == Op::load_imm ||
                        is_t8(o) || o == Op::jump_pc6 || o == Op::call_pc6;
  std::uint64_t imm = 0;
  if (imm_used) {
    if (!parse_hex(f[8], 8, imm)) return false;
    if (is_t8(o) && imm >= (1ULL << 24)) return false;
    if ((o == Op::jump_pc6 || o == Op::call_pc6) && imm >= 64) return false;
  } else if (f[8] != "-") {
    return false;
  }
  r.ins.imm = static_cast<std::uint32_t>(imm);
  if (is_branch(o)) {
    if (f[9] != "0" && f[9] != "1") return false;
    r.ins.delayed = f[9] == "1";
  } else if (f[9] != "0") {
    return false;
  }
  return true;
}

bool load(const char* path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = "cases_v6.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 17 fields"); continue; }
    if (f[kCols - 1].size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{n, 0, f[1], Instruction{}};
    if (r.status == "ok") {
      if (!parse_hex(f[0], 12, r.word) || !parse_ok_row(f, r)) { fail(where + ": bad ok row"); continue; }
    } else if (r.status == "unsupported" || r.status == "bad_word") {
      if (!parse_hex(f[0], r.status == "bad_word" ? 16 : 12, r.word)) { fail(where + ": bad word"); continue; }
      if (r.status == "bad_word" && (r.word >> 48) == 0) { fail(where + ": bad_word row without bit >= 48"); continue; }
      bool dashes = true;
      for (std::size_t k = 2; k < kCols - 1; ++k) dashes = dashes && f[k] == "---";
      if (!dashes) { fail(where + ": error row needs --- in every field"); continue; }
    } else {
      fail(where + ": bad status " + r.status);
      continue;
    }
    for (const auto& o : rows)
      if (o.word == r.word) fail(where + ": duplicate word " + hex(r.word));
    rows.push_back(r);
  }
  return true;
}

// ---------------------------------------------------------------------------
constexpr Op kBc[3] = {Op::jump_pc6, Op::call_pc6, Op::rts};
int bc_index(Op o) { return o == Op::jump_pc6 ? 0 : o == Op::call_pc6 ? 1 : 2; }

void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  int br_cd[kOps][7][2] = {};   // [op][cond][delayed], branch ops
  int cop_seen[3][kOps][2] = {};  // [bc op][cop][else]
  int else_cond[7] = {};
  bool rel6_seen[2][4] = {};    // [jump_pc6/call_pc6][0x00, 0x1f, 0x20, 0x3f]
  constexpr std::uint32_t kRel6[4] = {0x00, 0x1f, 0x20, 0x3f};
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (is_branch(o)) ++br_cd[static_cast<int>(o)][static_cast<int>(r.ins.cond)][r.ins.delayed ? 1 : 0];
    if (is_bc(o)) {
      ++cop_seen[bc_index(o)][static_cast<int>(r.ins.cop)][r.ins.else_compute ? 1 : 0];
      if (r.ins.else_compute) ++else_cond[static_cast<int>(r.ins.cond)];
      if (o != Op::rts)
        for (int k = 0; k < 4; ++k) rel6_seen[o == Op::call_pc6][k] = rel6_seen[o == Op::call_pc6][k] || r.ins.imm == kRel6[k];
    }
    const std::string ctx = "cases_v6.tsv:" + std::to_string(r.line);
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v5(r.word, ctx);
  }
  for (int k = 0; k < kOps; ++k) {
    const Op o = static_cast<Op>(k);
    const int need = o == Op::nop ? 1 : is_new_op(o) ? 14 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (Op o : {Op::jump, Op::jump_pc, Op::call, Op::call_pc, Op::rts, Op::jump_pc6, Op::call_pc6})
    for (int c = 0; c < 7; ++c)
      for (int d = 0; d < 2; ++d)
        if (br_cd[static_cast<int>(o)][c][d] < 1)
          fail(std::string("no ") + kOpNames[static_cast<int>(o)] + " row for " + kCondNames[c] + (d ? " delayed" : " nondelayed"));
  for (int b = 0; b < 3; ++b)
    for (int k = 0; k < kOps; ++k) {
      const Op c = static_cast<Op>(k);
      if (!is_compute(c)) continue;
      for (int e = 0; e < 2; ++e)
        if (cop_seen[b][k][e] < 1)
          fail(std::string("no ") + kOpNames[static_cast<int>(kBc[b])] + " row with cop " + kOpNames[k] + (e ? " ELSE" : " parallel"));
    }
  for (int c = 1; c < 7; ++c)
    if (else_cond[c] < 1) fail(std::string("no ELSE row for condition ") + kCondNames[c]);
  for (int t = 0; t < 2; ++t)
    for (int k = 0; k < 4; ++k)
      if (!rel6_seen[t][k]) fail(std::string(t ? "call_pc6" : "jump_pc6") + ": RELADDR extreme missing: " + std::to_string(kRel6[k]));
  std::printf("decoder.v6.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf("\n");
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    const std::string ctx = "cases_v6.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v5(r.word, ctx);
  }
  if (unsup < 240) fail("need at least 240 unsupported rows");
  if (bad < 7) fail("need at least 7 bad_word rows");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  // ELSE rules (DOMAIN_V6 §2) for every valid compute field under every branch op.
  // E=1 with TRUE, and E=0 with each non-TRUE condition, are unsupported for
  // every cop != nop; E=1 with no compute is unsupported under every condition.
  long rules = 0;
  for (std::uint64_t f = 1; f < (1u << 23); ++f) {
    if (pattern_oracle(0x013e00000000ULL | f).error != Error::ok) continue;
    for (std::uint64_t top : {0x09u, 0x0au})
      for (std::uint64_t bbit : {0u, 1u}) {
        if (top == 0x0a && bbit) continue;
        const std::uint64_t base = (top << 40) | (bbit << 39) | (top == 0x09 ? (std::uint64_t{(f >> 3) & 63} << 27) : 0) | f;
        expect(base | (31ULL << 33) | (1ULL << 25), err(Error::unsupported), "ELSE with TRUE");
        const std::uint64_t c = std::uint64_t{f % 6 == 0 ? 0u : f % 6 == 1 ? 16u : f % 6 == 2 ? 1u : f % 6 == 3 ? 17u : f % 6 == 4 ? 2u : 18u};
        expect(base | (c << 33), err(Error::unsupported), "cond + parallel compute");
        rules += 2;
      }
  }
  for (std::uint64_t c : {31u, 0u, 16u, 1u, 17u, 2u, 18u})
    for (std::uint64_t rel = 0; rel < 64; ++rel)
      for (std::uint64_t jb = 0; jb < 4; ++jb) {
        expect((0x09ULL << 40) | ((jb & 1) << 39) | (c << 33) | (rel << 27) | ((jb >> 1) << 26) | (1ULL << 25),
               err(Error::unsupported), "type9 ELSE with no compute");
        expect((0x0aULL << 40) | (c << 33) | ((jb >> 1) << 26) | (1ULL << 25), err(Error::unsupported),
               "type11 ELSE with no compute");
      }
  std::printf("decoder.v6.invalid: %d unsupported rows, %d bad_word rows, %ld ELSE-rule words\n", unsup, bad, rules);
}

std::uint64_t set_field(std::uint64_t w, unsigned hi, unsigned lo, std::uint64_t v) {
  const std::uint64_t m = ((std::uint64_t{1} << (hi - lo + 1)) - 1) << lo;
  return (w & ~m) | ((v << lo) & m);
}

void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  if (pos.size() < 250) { fail("too few positive rows"); return; }

  // 1) Single-bit flips of every positive word against the oracle, with explicit
  //    expectations for the fixed bits of the new forms.
  for (const auto& r : pos) {
    const Op o = r.ins.op;
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases_v6.tsv:" + std::to_string(r.line);
      expect_oracle(w, ctx);
      // Type 9: A 38, CI 24, blank 23. Type 11: 39-38, 32-27, LR 24, blank 23.
      // Type 8 calls: A 38, 32-27, 25, CI 24.
      bool fixed = false;
      if (o == Op::jump_pc6 || o == Op::call_pc6) fixed = bit == 38 || bit == 24 || bit == 23;
      if (o == Op::rts) fixed = bit == 39 || bit == 38 || (bit >= 27 && bit <= 32) || bit == 24 || bit == 23;
      if (o == Op::call || o == Op::call_pc) fixed = bit == 38 || (bit >= 27 && bit <= 32) || bit == 25 || bit == 24;
      if (fixed) expect(w, err(Error::unsupported), ctx);
      // B (bit 39) swaps jump and call with identical fields (Types 8 and 9).
      if (bit == 39 && (is_t8(o) || o == Op::jump_pc6 || o == Op::call_pc6)) {
        Instruction i = r.ins;
        i.op = o == Op::jump ? Op::call : o == Op::call ? Op::jump : o == Op::jump_pc ? Op::call_pc
             : o == Op::call_pc ? Op::jump_pc : o == Op::jump_pc6 ? Op::call_pc6 : Op::jump_pc6;
        expect(w, Decoded{Error::ok, i}, ctx + " (jump <-> call)");
      }
      // J (bit 26) toggles delayed only.
      if (bit == 26 && is_branch(o)) {
        Instruction i = r.ins;
        i.delayed = !i.delayed;
        expect(w, Decoded{Error::ok, i}, ctx + " (J)");
      }
    }
  }

  // 2) Every 23-bit compute field under Type 9 and Type 11 with several
  //    COND / E / B / J / RELADDR settings (2^23 words each).
  //    Expected accepted per setting with a compute op: single-function
  //    5*4096 + 2*256 = 20,992; multifunction 2*65,536 + 16*15*256 +
  //    16*16*15*256 = 1,175,552; total 1,196,544, plus the all-zero field when
  //    nop is allowed (E = 0).
  struct Setting { std::uint64_t base; long want; const char* name; };
  constexpr long kCops = 1196544;
  const Setting settings[] = {
      {(0x09ULL << 40) | (31ULL << 33) | (0x3fULL << 27), kCops + 1, "T9 jump TRUE E=0 rel 3f"},
      {(0x09ULL << 40) | (1ULL << 39) | (18ULL << 33) | (0x20ULL << 27) | (1ULL << 26) | (1ULL << 25), kCops, "T9 call GT E=1 DB rel 20"},
      {(0x09ULL << 40) | (0ULL << 33) | (0x1fULL << 27), 1, "T9 jump EQ E=0 rel 1f"},
      {(0x0aULL << 40) | (31ULL << 33) | (1ULL << 26), kCops + 1, "T11 TRUE E=0 DB"},
      {(0x0aULL << 40) | (2ULL << 33) | (1ULL << 25), kCops, "T11 LE E=1"},
      {(0x0aULL << 40) | (16ULL << 33), 1, "T11 NE E=0"},
  };
  long field_checks = 0;
  for (const auto& s : settings) {
    long accepted = 0;
    for (std::uint64_t f = 0; f < (1u << 23); ++f) {
      const std::uint64_t w = s.base | f;
      const Decoded want = oracle(w);
      if (want.error == Error::ok) ++accepted;
      ++g_checks;
      ++field_checks;
      if (!same(lab::v6::decode(w), want)) expect(w, want, std::string("compute field sweep ") + s.name);
    }
    if (accepted != s.want)
      fail(std::string("compute field sweep ") + s.name + ": accepted " + std::to_string(accepted) + ", expected " +
           std::to_string(s.want));
  }

  // 3) Every combination of bits 39-23 (2^17) for Types 9 PC-relative and 11,
  //    under a set of compute fields (none, each op class, and rejected ones).
  const std::uint64_t fields[] = {0x000000, 0x130123, 0x179456, 0x081789, 0x082abc, 0x0a1de0, 0x08a0f1,
                                  0x001234, 0x58e41b, 0x59a5e4, 0x0f3c5a, 0x72a6b1, 0x0c1123, 0x200321,
                                  0x0a1451, 0x0f6612, 0x791b1b, 0x501234};
  for (std::uint64_t top : {0x09u, 0x0au})
    for (std::uint64_t v = 0; v < (1u << 17); ++v)
      for (std::uint64_t f : fields) expect_oracle((top << 40) | (v << 23) | f, "type9/11 control sweep");

  // 4) Type 8, both selectors: B, A, J, CI, COND, bit 25 and bits 32-27 (2^16 each).
  for (std::uint64_t top : {0x06u, 0x07u})
    for (std::uint64_t v = 0; v < (1u << 16); ++v) {
      std::uint64_t w = (top << 40) | 0x00a5c3;
      w = set_field(w, 39, 39, v & 1);
      w = set_field(w, 38, 38, (v >> 1) & 1);
      w = set_field(w, 26, 26, (v >> 2) & 1);
      w = set_field(w, 24, 24, (v >> 3) & 1);
      w = set_field(w, 37, 33, (v >> 4) & 31);
      w = set_field(w, 25, 25, (v >> 9) & 1);
      w = set_field(w, 32, 27, (v >> 10) & 63);
      const bool in = (v & 0xa) == 0 && cond_in((v >> 4) & 31) && (v >> 9) == 0;
      if (!in) {
        expect(w, err(Error::unsupported), "type8 field sweep");
      } else {
        Instruction i{};
        const bool call = (v & 1) == 1;
        i.op = top == 0x06 ? (call ? Op::call : Op::jump) : (call ? Op::call_pc : Op::jump_pc);
        i.cond = static_cast<Cond>(kCondOfCode[(v >> 4) & 31]);
        i.imm = 0x00a5c3;
        i.delayed = ((v >> 2) & 1) == 1;
        expect(w, Decoded{Error::ok, i}, "type8 field sweep");
      }
    }
  // Every 24-bit address for call and call_pc (TRUE delayed / GE nondelayed): imm is the raw field.
  for (std::uint64_t base : {(0x06ULL << 40) | (1ULL << 39) | (31ULL << 33) | (1ULL << 26), (0x07ULL << 40) | (1ULL << 39) | (17ULL << 33)})
    for (std::uint64_t a = 0; a < (1u << 24); ++a) {
      const std::uint64_t w = base | a;
      const Decoded d = lab::v6::decode(w);
      ++g_checks;
      if (d.error != Error::ok || !d.instruction || d.instruction->imm != static_cast<std::uint32_t>(a) ||
          !is_t8(d.instruction->op) || d.instruction->op == Op::jump || d.instruction->op == Op::jump_pc)
        expect(w, oracle(w), "call address sweep");
    }
  // Every 6-bit RELADDR x B x J x COND for Type 9 without compute: explicit expectation.
  for (std::uint64_t c = 0; c < 32; ++c)
    for (std::uint64_t rel = 0; rel < 64; ++rel)
      for (std::uint64_t bj = 0; bj < 4; ++bj) {
        const std::uint64_t w = (0x09ULL << 40) | ((bj & 1) << 39) | (c << 33) | (rel << 27) | ((bj >> 1) << 26);
        if (!cond_in(c)) { expect(w, err(Error::unsupported), "reladdr6 sweep"); continue; }
        Instruction i{};
        i.op = (bj & 1) ? Op::call_pc6 : Op::jump_pc6;
        i.cond = static_cast<Cond>(kCondOfCode[c]);
        i.imm = static_cast<std::uint32_t>(rel);
        i.delayed = (bj >> 1) == 1;
        expect(w, Decoded{Error::ok, i}, "reladdr6 sweep");
      }
  // Type 9 indirect (08), RTI (0b) and Type 10 (47-45 = 110 / 111): never accepted.
  std::mt19937_64 rng10(0x10010);
  for (int it = 0; it < 300000; ++it) {
    const std::uint64_t low = rng10() & 0xffffffffffULL;
    const int k = it % 4;
    const std::uint64_t w = k == 0 ? (0x08ULL << 40) | low : k == 1 ? (0x0bULL << 40) | low
                          : (rng10() & 0x1fffffffffffULL) | (std::uint64_t{k == 2 ? 6u : 7u} << 45);
    expect(w, err(Error::unsupported), "type9 indirect / RTI / type10 seed 0x10010");
  }

  // 5) Bits 47-40 under each positive word.
  for (const auto& r : pos)
    for (std::uint64_t t = 0; t < 256; ++t) expect_oracle(set_field(r.word, 47, 40, t), "type sweep");

  // 6) Random 48-bit words, seed 0x21066, biased toward a pattern or toward
  //    Types 9 / 11; a quarter get one extra flip.
  std::mt19937_64 rng(0x21066);
  long accepted = 0;
  constexpr int kNIter = 3000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 3 == 0) {
      const Pattern& p = kPatterns[rng() % kNPatterns];
      w = (w & ~p.mask) | p.value;
    } else if (it % 3 == 1) {
      // Type 9 / 11 with A, CI/LR and blank bits cleared, a valid COND, and a
      // compute field biased toward a compute pattern.
      const std::uint64_t top = (it & 4) ? 0x0a : 0x09;
      const std::uint64_t f = (rng() & 1) ? (w & 0x7fffff) : [&] {
        constexpr int kComp[11] = {0, 1, 2, 3, 4, 5, 6, 14, 15, 16, 17};  // the compute patterns
        const Pattern& p = kPatterns[kComp[rng() % 11]];
        return ((w & ~p.mask) | p.value) & 0x7fffffULL;
      }();
      constexpr std::uint64_t kc[7] = {31, 0, 16, 1, 17, 2, 18};
      w = (top << 40) | (kc[rng() % 7] << 33) | (w & (std::uint64_t{0x6} << 24)) | f;
      if (top == 0x09) w |= (rng() & 1) << 39 | ((rng() & 63) << 27);
    }
    if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++accepted;
    ++g_checks;
    if (!same(lab::v6::decode(w), want)) expect(w, want, "random seed 0x21066 iter " + std::to_string(it));
  }
  std::printf("decoder.v6.sweep: %ld compute-field words in %d settings; random seed 0x21066, %ld of %d accepted\n",
              field_checks, static_cast<int>(sizeof settings / sizeof settings[0]), accepted, kNIter);
  if (accepted < kNIter / 10) fail("random sweep accepted too few words to be meaningful");
}

// v0.5 regression: every TSV word, every compute field under four COND codes
// (Type 2), every Type 8 control-bit combination for both selectors, every
// Type 9 / Type 11 control combination under a set of compute fields, and
// random words (seed 0x50006) biased toward the v0.5 and v0.6 patterns.
void run_v5_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v5(r.word, "cases_v6.tsv:" + std::to_string(r.line));
  for (std::uint64_t cond : {31u, 0u, 18u, 3u})
    for (std::uint64_t f = 0; f < (1u << 23); ++f) check_v5(0x010000000000ULL | (cond << 33) | f, "type2 compute field");
  for (std::uint64_t top : {0x06u, 0x07u})
    for (std::uint64_t v = 0; v < (1u << 16); ++v)
      for (std::uint64_t rel : {0x000000u, 0x7fffffu, 0x800000u, 0x0012a4u})
        check_v5((top << 40) | (v << 24) | rel, "type8 control bits");
  for (std::uint64_t top : {0x08u, 0x09u, 0x0au, 0x0bu})
    for (std::uint64_t v = 0; v < (1u << 17); ++v)
      for (std::uint64_t f : {0x000000u, 0x130123u, 0x58e41bu, 0x0f6612u, 0x72a6b1u})
        check_v5((top << 40) | (v << 23) | f, "type9/11 control bits");
  const long v5_ok_det = g_v5_ok, v6_only_det = g_v6_only;
  std::mt19937_64 rng(0x50006);
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 2 == 0) {
      const Pattern& p = kPatterns[rng() % kNPatterns];
      w = (w & ~p.mask) | p.value;
      if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    }
    check_v5(w, "random seed 0x50006 iter " + std::to_string(it));
  }
  std::printf("decoder.v6.v5_equiv: deterministic part %ld v0.5-accepted, %ld v0.6-only; "
              "random seed 0x50006 %ld v0.5-accepted, %ld v0.6-only\n",
              v5_ok_det, v6_only_det, g_v5_ok - v5_ok_det, g_v6_only - v6_only_det);
  if (g_v5_ok - v5_ok_det < kNIter / 10) fail("v5_equiv: too few v0.5-accepted words");
  if (v6_only_det == 0) fail("v5_equiv: no v0.6-only words in the deterministic part");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v5_equiv> cases_v6.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v5_equiv") run_v5_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
