// decoder.v5.valid / decoder.v5.invalid / decoder.v5.sweep / decoder.v5.v4_equiv (contract v0.5)
//
// Usage: decoder_v5_test <valid|invalid|sweep|v4_equiv> <path/to/cases_v5.tsv>
//
// Table tests use decoder/cases_v5.tsv (hand-derived, decoder/FIELDS_V5.md).
// Sweeps compare lab::v5::decode with an independent mask/value oracle in this
// file, and v4_equiv checks that every word lab::v4::decode accepts decodes to
// the same instruction under lab::v5::decode, and that every word only v5
// accepts is a jump_pc or a multiplier/ALU same-destination multifunction. No assert(): checks also fail in
// Release/NDEBUG builds.
#include "lab/contract_v4.hpp"
#include "lab/contract_v5.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v5::Cond;
using lab::v5::Decoded;
using lab::v5::Error;
using lab::v5::Instruction;
using lab::v5::Op;

constexpr int kOps = 19;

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

const char* const kOpNames[kOps] = {"mul_f32",    "mul_ssfr",     "add_f32",      "sub_f32",    "pass_f32",
                                    "comp_f32",   "add_i32",      "dm_load",      "dm_store",   "dm_load_abs",
                                    "dm_store_abs", "load_imm",   "jump",         "nop",        "mf_mul_add",
                                    "mf_mul_sub", "addsub_f32",   "mf_mul_addsub", "jump_pc"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};

bool is_compute3(Op o) { return static_cast<int>(o) <= static_cast<int>(Op::add_i32); }
bool is_new_compute(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::addsub_f32 || o == Op::mf_mul_addsub; }
bool is_jump(Op o) { return o == Op::jump || o == Op::jump_pc; }
bool is_mf(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::mf_mul_addsub; }

std::string ins_str(const Instruction& i) {
  char buf[256];
  std::snprintf(buf, sizeof buf,
                "%s cond=%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d ra=%u rs=%u rxa=%u rya=%u",
                kOpNames[static_cast<int>(i.op)], kCondNames[static_cast<int>(i.cond)], i.rn, i.rx, i.ry, i.ireg,
                static_cast<unsigned>(i.imm), i.delayed ? 1 : 0, i.ra, i.rs, i.rxa, i.rya);
  return buf;
}

// ---------------------------------------------------------------------------
// Independent oracle: one mask/value pair per form over its fixed bits
// (FIELDS_V3.md, FIELDS_V4.md, FIELDS_V5.md), whether bits 37-33 carry a COND, and which
// fields are taken. Fields not taken are covered by the mask.
enum Take : unsigned {
  kN = 1, kX = 2, kY = 4, kI = 8, kImm32 = 16, kImm24 = 32, kNR = 64,  // as v3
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
    {Op::jump, 0xffc1fb000000ULL, 0x060000000000ULL, true, kImm24 | kJ},
    {Op::nop, 0xffffffffffffULL, 0, false, 0},
    {Op::mf_mul_add, kT2mf, 0x010000580000ULL, true, kMF},
    {Op::mf_mul_sub, kT2mf, 0x010000590000ULL, true, kMF},
    {Op::addsub_f32, kT2mf, 0x0100000f0000ULL, true, kDAS},
    {Op::mf_mul_addsub, 0xffc1fff00000ULL, 0x010000700000ULL, true, kMF | kFS},
    {Op::jump_pc, 0xffc1fb000000ULL, 0x070000000000ULL, true, kImm24 | kJ},
};
constexpr int kNPatterns = static_cast<int>(sizeof kPatterns / sizeof kPatterns[0]);
// COND code -> contract condition (UM Table 3-4); -1 = not in contract.
constexpr int kCondOfCode[32] = {1, 3, 5, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
                                 2, 4, 6, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0};

Decoded oracle(std::uint64_t w) {
  if ((w >> 48) != 0) return {Error::bad_word, std::nullopt};
  for (const auto& p : kPatterns) {
    if ((w & p.mask) != p.value) continue;
    Instruction i{};
    i.op = p.op;
    if (p.cond) {
      const int c = kCondOfCode[(w >> 33) & 31];
      if (c < 0) return {Error::unsupported, std::nullopt};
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
    // D-023: only two ALU results to one register (ra == rs) are excluded.
    const bool coincide = ((p.take & kFS) && i.rs == i.ra) || ((p.take & kDAS) && i.ra == i.rs);
    if (coincide) return {Error::unsupported, std::nullopt};
    return {Error::ok, i};
  }
  return {Error::unsupported, std::nullopt};
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(std::uint64_t w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v5::decode(w);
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
Decoded err(Error e) { return {e, std::nullopt}; }

// v0.4 decode -> v0.5 shape (op/cond/error enumerators coincide by contract).
Decoded lift(const lab::v4::Decoded& d) {
  if (!d.instruction) return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  return {static_cast<Error>(static_cast<int>(d.error)), b};
}

// v0.4 regression rule: where v4 accepts, v5 must agree exactly; where v4
// rejects and v5 accepts, the v5 result must be a jump_pc or a multifunction
// whose multiplier destination coincides with an ALU destination. Words both
// reject must have the same error class.
long g_v4_ok = 0, g_v5_only = 0;
void check_v4(std::uint64_t w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v4::decode(w));
  const Decoded b = lab::v5::decode(w);
  if (a.error == Error::ok) {
    ++g_v4_ok;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v5 differs from v4 on a v0.4 word");
    return;
  }
  if (b.error == Error::ok) {
    ++g_v5_only;
    const Instruction& i = *b.instruction;
    const bool overlap = is_mf(i.op) && (i.rn == i.ra || (i.op == Op::mf_mul_addsub && i.rn == i.rs));
    if (i.op != Op::jump_pc && !overlap) fail(ctx + " " + hex(w) + ": v5 accepts a v4-rejected word as " + ins_str(i));
  } else if (a.error != b.error) {
    fail(ctx + " " + hex(w) + ": error class differs from v4");
  }
}

// ---------------------------------------------------------------------------
// TSV: word status op cond rn rx ry ireg imm delayed ra rs rxa rya comment
constexpr const char* kHeader = "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcomment";
constexpr std::size_t kCols = 15;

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

// "-" -> unused (value 0); decimal lo..hi otherwise.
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

bool parse_ok_row(const std::vector<std::string>& f, Row& r) {
  int op = -1, cond = -1;
  for (int k = 0; k < kOps; ++k) if (f[2] == kOpNames[k]) op = k;
  for (int k = 0; k < 7; ++k) if (f[3] == kCondNames[k]) cond = k;
  if (f[0].size() != 12 || op < 0 || cond < 0) return false;
  r.ins.op = static_cast<Op>(op);
  r.ins.cond = static_cast<Cond>(cond);
  const Op o = r.ins.op;
  const bool c3 = is_compute3(o);
  const bool conditional = c3 || is_new_compute(o) || is_jump(o);
  if (!conditional && r.ins.cond != Cond::always) return false;
  const bool dm_i = o == Op::dm_load || o == Op::dm_store;
  const bool mf = is_mf(o);
  const bool rn_used = (c3 && o != Op::comp_f32) || dm_i || o == Op::dm_load_abs || o == Op::dm_store_abs ||
                       o == Op::load_imm || mf;
  const bool rx_used = c3 || mf;
  const bool ry_used = (c3 && o != Op::pass_f32) || mf;
  const bool imm_used = dm_i || o == Op::dm_load_abs || o == Op::dm_store_abs || o == Op::load_imm || is_jump(o);
  const bool ra_used = is_new_compute(o);
  const bool rs_used = o == Op::addsub_f32 || o == Op::mf_mul_addsub;
  // Register ranges: multifunction operands lie in their TR Table B-9 banks.
  const unsigned rx_lo = 0, rx_hi = mf ? 3 : 15, ry_lo = mf ? 4 : 0, ry_hi = mf ? 7 : 15;
  const unsigned rxa_lo = mf ? 8 : 0, rxa_hi = mf ? 11 : 15, rya_lo = mf ? 12 : 0;
  if (!parse_field(f[4], 0, 15, rn_used, r.ins.rn) || !parse_field(f[5], rx_lo, rx_hi, rx_used, r.ins.rx) ||
      !parse_field(f[6], ry_lo, ry_hi, ry_used, r.ins.ry) || !parse_field(f[7], 0, 7, dm_i, r.ins.ireg) ||
      !parse_field(f[10], 0, 15, ra_used, r.ins.ra) || !parse_field(f[11], 0, 15, rs_used, r.ins.rs) ||
      !parse_field(f[12], rxa_lo, rxa_hi, ra_used, r.ins.rxa) || !parse_field(f[13], rya_lo, 15, ra_used, r.ins.rya))
    return false;
  std::uint64_t imm = 0;
  if (imm_used) {
    if (!parse_hex(f[8], 8, imm)) return false;
    if (is_jump(o) && imm >= (1ULL << 24)) return false;
  } else if (f[8] != "-") {
    return false;
  }
  r.ins.imm = static_cast<std::uint32_t>(imm);
  if (is_jump(o)) {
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
    const std::string where = "cases_v5.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 15 fields"); continue; }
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
void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  int jump_cd[2][7][2] = {};    // [jump / jump_pc][cond][delayed]
  int bank_seen[3][4][4] = {};  // [mf op][field][index]
  int new_conds[7] = {};
  int overlap_ma[3] = {}, overlap_ms = 0;
  bool edge_seen[5] = {};
  constexpr std::uint32_t kEdge[5] = {0x000000, 0x000001, 0x7fffff, 0x800000, 0xffffff};
  int pc_fwd = 0, pc_back = 0;
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (is_jump(o)) ++jump_cd[o == Op::jump_pc][static_cast<int>(r.ins.cond)][r.ins.delayed ? 1 : 0];
    if (o == Op::jump_pc) {
      for (int k = 0; k < 5; ++k) edge_seen[k] = edge_seen[k] || r.ins.imm == kEdge[k];
      if (r.ins.imm != 0) ((r.ins.imm & 0x800000) ? pc_back : pc_fwd)++;
    }
    if (is_new_compute(o)) ++new_conds[static_cast<int>(r.ins.cond)];
    if (is_mf(o)) {
      const int m = o == Op::mf_mul_add ? 0 : o == Op::mf_mul_sub ? 1 : 2;
      ++bank_seen[m][0][r.ins.rx];
      ++bank_seen[m][1][r.ins.ry - 4];
      ++bank_seen[m][2][r.ins.rxa - 8];
      ++bank_seen[m][3][r.ins.rya - 12];
      if (r.ins.rn == r.ins.ra) ++overlap_ma[m];
      if (o == Op::mf_mul_addsub && r.ins.rn == r.ins.rs) ++overlap_ms;
    }
    const std::string ctx = "cases_v5.tsv:" + std::to_string(r.line);
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v4(r.word, ctx);
  }
  for (int k = 0; k < kOps; ++k) {
    const Op o = static_cast<Op>(k);
    const int need = o == Op::nop ? 1 : (is_new_compute(o) || o == Op::jump_pc) ? 5 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int c = 0; c < 7; ++c) {
    if (new_conds[c] < 1) fail(std::string("no new compute row for condition ") + kCondNames[c]);
    for (int t = 0; t < 2; ++t)
      for (int d = 0; d < 2; ++d)
        if (jump_cd[t][c][d] < 1)
          fail(std::string("no ") + (t ? "jump_pc" : "jump") + " row for " + kCondNames[c] + (d ? " delayed" : " nondelayed"));
  }
  for (int k = 0; k < 5; ++k)
    if (!edge_seen[k]) fail("jump_pc: RELADDR edge value missing: " + std::to_string(kEdge[k]));
  if (pc_fwd < 3 || pc_back < 3) fail("jump_pc: need at least 3 forward and 3 backward rows");
  for (int m = 0; m < 3; ++m) {
    if (overlap_ma[m] < 3) fail("too few rn == ra overlap rows for multifunction op " + std::to_string(m));
    for (int fld = 0; fld < 4; ++fld)
      for (int idx = 0; idx < 4; ++idx)
        if (bank_seen[m][fld][idx] == 0) fail("bank index " + std::to_string(idx) + " missing in field " + std::to_string(fld));
  }
  if (overlap_ms < 3) fail("too few rn == rs overlap rows for mf_mul_addsub");
  std::printf("decoder.v5.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf("; overlap m=a %d/%d/%d, m=s %d\n", overlap_ma[0], overlap_ma[1], overlap_ma[2], overlap_ms);
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    const std::string ctx = "cases_v5.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v4(r.word, ctx);
  }
  if (unsup < 140) fail("need at least 140 unsupported rows");
  if (bad < 1) fail("need at least one bad_word row");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  // ra == rs stays unsupported in every bank/register combination (all conds in the set).
  for (std::uint64_t c : {31u, 0u, 16u, 1u, 17u, 2u, 18u})
    for (std::uint64_t v = 0; v < (1u << 16); ++v) {
      const std::uint64_t r = v & 15, rest = v >> 4;  // rest: FM (4 bits) and the 8 bank bits
      const std::uint64_t mfw = 0x010000000000ULL | (c << 33) | (1ULL << 22) | (3ULL << 20) | (r << 16) |
                                ((rest >> 8) << 12) | (r << 8) | (rest & 0xff);
      expect(mfw, err(Error::unsupported), "mf_mul_addsub ra == rs");
      if (rest < 256) {
        const std::uint64_t das = 0x010000000000ULL | (c << 33) | (0xfULL << 16) | (r << 12) | (r << 8) | rest;
        expect(das, err(Error::unsupported), "addsub_f32 ra == rs");
      }
    }
  std::printf("decoder.v5.invalid: %d unsupported rows, %d bad_word rows\n", unsup, bad);
}

std::uint64_t set_field(std::uint64_t w, unsigned hi, unsigned lo, std::uint64_t v) {
  const std::uint64_t m = ((std::uint64_t{1} << (hi - lo + 1)) - 1) << lo;
  return (w & ~m) | ((v << lo) & m);
}

bool cond_in(std::uint64_t c) { return kCondOfCode[c] >= 0; }

void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  if (pos.size() < 120) { fail("too few positive rows"); return; }

  // 1) Single-bit flips of every positive word against the oracle; explicit
  //    expectations for the fixed bits of the new forms.
  for (const auto& r : pos) {
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases_v5.tsv:" + std::to_string(r.line);
      expect_oracle(w, ctx);
      const Op o = r.ins.op;
      // Type 2: bits 47-38 and 32-23 are fixed except bit 44 (Type 2 -> Type 14
      // store, left to the oracle). Type 8: bits 47-24 except COND, J, bit 40
      // (direct <-> PC-relative, checked separately below) and, for jump_pc,
      // bit 43 (00000111 -> 00001111 is Type 17 load_imm, left to the oracle).
      bool fixed = false;
      if (is_new_compute(o)) fixed = bit >= 23 && bit != 44 && !(bit >= 33 && bit <= 37);
      if (is_jump(o)) fixed = bit >= 24 && bit != 26 && bit != 40 && !(o == Op::jump_pc && bit == 43) && !(bit >= 33 && bit <= 37);
      if (fixed) expect(w, err(Error::unsupported), ctx);
      if (is_jump(o) && bit == 40) {
        Instruction i = r.ins;
        i.op = o == Op::jump ? Op::jump_pc : Op::jump;
        expect(w, Decoded{Error::ok, i}, ctx + " (direct <-> PC-relative)");
      }
    }
  }

  std::uint64_t base[kOps] = {};
  for (const auto& r : pos)
    if (base[static_cast<int>(r.ins.op)] == 0 && r.ins.cond == Cond::always) base[static_cast<int>(r.ins.op)] = r.word;
  for (int k = 0; k < kOps; ++k)
    if (base[k] == 0 && static_cast<Op>(k) != Op::nop) fail(std::string("no TRUE base row for ") + kOpNames[k]);

  // 2) Every 23-bit compute field under Type 2 IF TRUE and IF GT (2^24 words).
  long mf_ok = 0, overlap_ok = 0;
  for (std::uint64_t cond : {31u, 18u})
    for (std::uint64_t f = 0; f < (1u << 23); ++f) {
      const std::uint64_t w = 0x010000000000ULL | (cond << 33) | f;
      const Decoded want = oracle(w);
      ++g_checks;
      if (want.error == Error::ok && is_new_compute(want.instruction->op)) {
        ++mf_ok;
        const Instruction& i = *want.instruction;
        if (is_mf(i.op) && (i.rn == i.ra || (i.op == Op::mf_mul_addsub && i.rn == i.rs))) ++overlap_ok;
      }
      if (!same(lab::v5::decode(w), want)) expect(w, want, "compute field sweep");
    }
  // Expected accepted counts per COND: mf_mul_add, mf_mul_sub: 16*16*256 each
  // (rn == ra allowed); addsub_f32: 16*15*256 (ra != rs); mf_mul_addsub:
  // 16*16*15*256 (rs != ra; rn free). Overlap words per COND: 16*256 for each
  // of add and sub; for addsub: rn == ra (16*15*256) plus rn == rs (16*15*256).
  const long want_mf = 2 * (2L * 16 * 16 * 256 + 16L * 15 * 256 + 16L * 16 * 15 * 256);
  const long want_overlap = 2 * (2L * 16 * 256 + 2L * 16 * 15 * 256);
  if (mf_ok != want_mf) fail("compute sweep: accepted " + std::to_string(mf_ok) + " new-form words, expected " + std::to_string(want_mf));
  if (overlap_ok != want_overlap)
    fail("compute sweep: " + std::to_string(overlap_ok) + " overlap words, expected " + std::to_string(want_overlap));

  // 3) COND sweep for every conditional form.
  for (int k = 0; k < kOps; ++k) {
    const Op o = static_cast<Op>(k);
    if (!(is_compute3(o) || is_new_compute(o) || is_jump(o))) continue;
    for (std::uint64_t c = 0; c < 32; ++c) {
      const std::uint64_t w = set_field(base[k], 37, 33, c);
      if (!cond_in(c)) expect(w, err(Error::unsupported), "cond sweep");
      else expect_oracle(w, "cond sweep");
    }
  }

  // 4) Type 8, both selectors: B, A, J, CI, COND, bit 25 and bits 32-27 (2^16 combinations each).
  for (Op jo : {Op::jump, Op::jump_pc})
    for (std::uint64_t v = 0; v < (1u << 16); ++v) {
      std::uint64_t w = base[static_cast<int>(jo)];
      w = set_field(w, 39, 39, v & 1);
      w = set_field(w, 38, 38, (v >> 1) & 1);
      w = set_field(w, 26, 26, (v >> 2) & 1);
      w = set_field(w, 24, 24, (v >> 3) & 1);
      w = set_field(w, 37, 33, (v >> 4) & 31);
      w = set_field(w, 25, 25, (v >> 9) & 1);
      w = set_field(w, 32, 27, (v >> 10) & 63);
      const bool in = (v & 0xb) == 0 && cond_in((v >> 4) & 31) && (v >> 9) == 0;
      if (!in) {
        expect(w, err(Error::unsupported), "type8 field sweep");
      } else {
        Instruction i{};
        i.op = jo;
        i.cond = static_cast<Cond>(kCondOfCode[(v >> 4) & 31]);
        i.imm = static_cast<std::uint32_t>(w & 0xffffff);
        i.delayed = ((v >> 2) & 1) == 1;
        expect(w, Decoded{Error::ok, i}, "type8 field sweep");
      }
    }
  // Every RELADDR value (2^24), IF TRUE delayed and IF LT nondelayed: imm is the raw field.
  long rel_checks = 0;
  for (std::uint64_t cj : {(31ULL << 33) | (1ULL << 26), 1ULL << 33})
    for (std::uint64_t rel = 0; rel < (1u << 24); ++rel) {
      const std::uint64_t w = 0x070000000000ULL | cj | rel;
      const Decoded d = lab::v5::decode(w);
      ++g_checks;
      ++rel_checks;
      if (d.error != Error::ok || !d.instruction || d.instruction->op != Op::jump_pc ||
          d.instruction->imm != static_cast<std::uint32_t>(rel) || d.instruction->delayed != ((cj >> 26) & 1))
        expect(w, oracle(w), "RELADDR sweep");
    }
  // Types 9 (00001000 indirect, 00001001 PC-relative), the unassigned 00000100,
  // 00000101 and Type 10 (47-45 = 110 / 111): never accepted.
  for (std::uint64_t t : {0x08u, 0x09u, 0x04u, 0x05u})
    for (std::uint64_t v = 0; v < 4096; ++v) {
      std::uint64_t w = set_field(base[static_cast<int>(Op::jump_pc)], 47, 40, t);
      w = set_field(w, 37, 33, v & 31);
      w = set_field(w, 26, 24, (v >> 5) & 7);
      w = set_field(w, 39, 38, (v >> 8) & 3);
      w = set_field(w, 32, 27, (v >> 10) & 3);
      expect(w, err(Error::unsupported), "type9 / unassigned");
    }
  std::mt19937_64 rng10(0x10010);
  for (int it = 0; it < 100000; ++it) {
    const std::uint64_t w = (rng10() & 0x3fffffffffffULL) | (std::uint64_t{(it & 1) ? 7u : 6u} << 45);
    expect(w, err(Error::unsupported), "type10 seed 0x10010");
  }

  // 5) Bits 47-40 under each base, and the Type 2 blank bits on the new forms.
  for (std::uint64_t t = 0; t < 256; ++t)
    for (int k = 0; k < kOps; ++k) expect_oracle(set_field(base[k], 47, 40, t), "type sweep");
  for (std::uint64_t blank = 1; blank < 4096; ++blank)
    for (Op o : {Op::mf_mul_add, Op::mf_mul_sub, Op::addsub_f32, Op::mf_mul_addsub})
      expect(set_field(set_field(base[static_cast<int>(o)], 39, 38, blank & 3), 32, 23, blank >> 2),
             err(Error::unsupported), "type2 blank");

  // 6) Random 48-bit words, seed 0x21065. Half are biased toward a pattern, a
  //    quarter get one extra flip.
  std::mt19937_64 rng(0x21065);
  long accepted = 0;
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 2 == 0) {
      const Pattern& p = kPatterns[rng() % kNPatterns];
      w = (w & ~p.mask) | p.value;
      if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    }
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++accepted;
    ++g_checks;
    if (!same(lab::v5::decode(w), want)) expect(w, want, "random seed 0x21065 iter " + std::to_string(it));
  }
  std::printf("decoder.v5.sweep: compute sweep %ld new-form words accepted (%ld overlap); RELADDR sweep %ld words; "
              "random seed 0x21065, %ld of %d accepted\n", mf_ok, overlap_ok, rel_checks, accepted, kNIter);
  if (accepted < kNIter / 10) fail("random sweep accepted too few words to be meaningful");
}

// v0.4 regression: every TSV word, every compute field (22-0) under four
// COND codes, every Type 8 control-bit combination for both selectors, and
// random words (seed 0x40005) biased toward the v0.4 patterns.
void run_v4_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v4(r.word, "cases_v5.tsv:" + std::to_string(r.line));
  for (std::uint64_t cond : {31u, 0u, 18u, 3u})
    for (std::uint64_t f = 0; f < (1u << 23); ++f) check_v4(0x010000000000ULL | (cond << 33) | f, "compute field");
  for (std::uint64_t top : {0x06u, 0x07u})
    for (std::uint64_t v = 0; v < (1u << 16); ++v)
      for (std::uint64_t rel : {0x000000u, 0x7fffffu, 0x800000u, 0x0012a4u})
        check_v4((top << 40) | (v << 24) | rel, "type8 control bits");
  const long v4_ok_det = g_v4_ok, v5_only_det = g_v5_only;
  std::mt19937_64 rng(0x40005);
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 2 == 0) {
      const Pattern& p = kPatterns[rng() % 18];  // the v0.4 forms
      w = (w & ~p.mask) | p.value;
      if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    }
    check_v4(w, "random seed 0x40005 iter " + std::to_string(it));
  }
  std::printf("decoder.v5.v4_equiv: deterministic part %ld v0.4-accepted, %ld v0.5-only; "
              "random seed 0x40005 %ld v0.4-accepted, %ld v0.5-only\n",
              v4_ok_det, v5_only_det, g_v4_ok - v4_ok_det, g_v5_only - v5_only_det);
  if (g_v4_ok - v4_ok_det < kNIter / 10) fail("v4_equiv: too few v0.4-accepted words");
  if (v5_only_det == 0) fail("v4_equiv: no v0.5-only words in the deterministic part");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v4_equiv> cases_v5.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v4_equiv") run_v4_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
