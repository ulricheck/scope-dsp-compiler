// decoder.v4.valid / decoder.v4.invalid / decoder.v4.sweep / decoder.v4.v3_equiv (contract v0.4)
//
// Usage: decoder_v4_test <valid|invalid|sweep|v3_equiv> <path/to/cases_v4.tsv>
//
// Table tests use decoder/cases_v4.tsv (hand-derived, decoder/FIELDS_V4.md).
// Sweeps compare lab::v4::decode with an independent mask/value oracle in this
// file, and v3_equiv checks that every word lab::v3::decode accepts decodes to
// the same instruction under lab::v4::decode. No assert(): checks also fail in
// Release/NDEBUG builds.
#include "lab/contract_v3.hpp"
#include "lab/contract_v4.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v4::Cond;
using lab::v4::Decoded;
using lab::v4::Error;
using lab::v4::Instruction;
using lab::v4::Op;

constexpr int kOps = 18;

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
                                    "mf_mul_sub", "addsub_f32",   "mf_mul_addsub"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};

bool is_compute3(Op o) { return static_cast<int>(o) <= static_cast<int>(Op::add_i32); }
bool is_new_compute(Op o) { return static_cast<int>(o) >= static_cast<int>(Op::mf_mul_add); }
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
// (FIELDS_V3.md, FIELDS_V4.md), whether bits 37-33 carry a COND, and which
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
    const bool coincide = ((p.take & kMF) && i.rn == i.ra) || ((p.take & kFS) && (i.rs == i.rn || i.rs == i.ra)) ||
                          ((p.take & kDAS) && i.ra == i.rs);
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
  const Decoded got = lab::v4::decode(w);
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

// v0.3 decode -> v0.4 shape (op/cond/error enumerators coincide by contract).
Decoded lift(const lab::v3::Decoded& d) {
  if (!d.instruction) return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  return {static_cast<Error>(static_cast<int>(d.error)), b};
}

// v0.3 regression rule: where v3 accepts, v4 must agree exactly; where v3
// rejects and v4 accepts, the v4 result must be a new op or a new jump variant.
void check_v3(std::uint64_t w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v3::decode(w));
  const Decoded b = lab::v4::decode(w);
  if (a.error == Error::ok) {
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v4 differs from v3 on a v0.3 word");
    return;
  }
  if (b.error == Error::ok) {
    const Instruction& i = *b.instruction;
    const bool new_jump = i.op == Op::jump && !(i.cond == Cond::always && i.delayed);
    if (!is_new_compute(i.op) && !new_jump) fail(ctx + " " + hex(w) + ": v4 accepts a v3-rejected word as " + ins_str(i));
  } else if (a.error != b.error) {
    fail(ctx + " " + hex(w) + ": error class differs from v3");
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
  const bool conditional = c3 || is_new_compute(o) || o == Op::jump;
  if (!conditional && r.ins.cond != Cond::always) return false;
  const bool dm_i = o == Op::dm_load || o == Op::dm_store;
  const bool mf = is_mf(o);
  const bool rn_used = (c3 && o != Op::comp_f32) || dm_i || o == Op::dm_load_abs || o == Op::dm_store_abs ||
                       o == Op::load_imm || mf;
  const bool rx_used = c3 || mf;
  const bool ry_used = (c3 && o != Op::pass_f32) || mf;
  const bool imm_used = dm_i || o == Op::dm_load_abs || o == Op::dm_store_abs || o == Op::load_imm || o == Op::jump;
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
    if (o == Op::jump && imm >= (1ULL << 24)) return false;
  } else if (f[8] != "-") {
    return false;
  }
  r.ins.imm = static_cast<std::uint32_t>(imm);
  if (o == Op::jump) {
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
    const std::string where = "cases_v4.tsv:" + std::to_string(n);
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
  int jump_cd[7][2] = {};
  int bank_seen[4][4][4] = {};  // [mf op 0..2 / addsub ignored][field][index]
  int new_conds[7] = {};
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (o == Op::jump) ++jump_cd[static_cast<int>(r.ins.cond)][r.ins.delayed ? 1 : 0];
    if (is_new_compute(o)) ++new_conds[static_cast<int>(r.ins.cond)];
    if (is_mf(o)) {
      const int m = o == Op::mf_mul_add ? 0 : o == Op::mf_mul_sub ? 1 : 2;
      ++bank_seen[m][0][r.ins.rx];
      ++bank_seen[m][1][r.ins.ry - 4];
      ++bank_seen[m][2][r.ins.rxa - 8];
      ++bank_seen[m][3][r.ins.rya - 12];
    }
    const std::string ctx = "cases_v4.tsv:" + std::to_string(r.line);
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v3(r.word, ctx);
  }
  for (int k = 0; k < kOps; ++k) {
    const Op o = static_cast<Op>(k);
    const int need = o == Op::nop ? 1 : is_new_compute(o) ? 5 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int c = 0; c < 7; ++c) {
    if (new_conds[c] < 1) fail(std::string("no new compute row for condition ") + kCondNames[c]);
    for (int d = 0; d < 2; ++d)
      if (jump_cd[c][d] < 1) fail(std::string("no jump row for ") + kCondNames[c] + (d ? " delayed" : " nondelayed"));
  }
  for (int m = 0; m < 3; ++m)
    for (int fld = 0; fld < 4; ++fld)
      for (int idx = 0; idx < 4; ++idx)
        if (bank_seen[m][fld][idx] == 0) fail("bank index " + std::to_string(idx) + " missing in field " + std::to_string(fld));
  std::printf("decoder.v4.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf("\n");
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    const std::string ctx = "cases_v4.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v3(r.word, ctx);
  }
  if (unsup < 100) fail("need at least 100 unsupported rows");
  if (bad < 1) fail("need at least one bad_word row");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  std::printf("decoder.v4.invalid: %d unsupported rows, %d bad_word rows\n", unsup, bad);
}

std::uint64_t set_field(std::uint64_t w, unsigned hi, unsigned lo, std::uint64_t v) {
  const std::uint64_t m = ((std::uint64_t{1} << (hi - lo + 1)) - 1) << lo;
  return (w & ~m) | ((v << lo) & m);
}

bool cond_in(std::uint64_t c) { return kCondOfCode[c] >= 0; }

void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  if (pos.size() < 80) { fail("too few positive rows"); return; }

  // 1) Single-bit flips of every positive word against the oracle; explicit
  //    expectations for the fixed bits of the new forms.
  for (const auto& r : pos) {
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases_v4.tsv:" + std::to_string(r.line);
      expect_oracle(w, ctx);
      const Op o = r.ins.op;
      // Bits 47-38 and 32-23 are fixed for every Type 2 form except bit 44
      // (Type 2 -> Type 14 store, left to the oracle); bit 22 and 21-16 can
      // move between forms, so they are left to the oracle too.
      bool fixed = false;
      if (is_new_compute(o)) fixed = bit >= 23 && bit != 44 && !(bit >= 33 && bit <= 37);
      if (o == Op::jump) fixed = (bit >= 24 && bit != 26 && !(bit >= 33 && bit <= 37));
      if (fixed) expect(w, err(Error::unsupported), ctx);
    }
  }

  std::uint64_t base[kOps] = {};
  for (const auto& r : pos)
    if (base[static_cast<int>(r.ins.op)] == 0 && r.ins.cond == Cond::always) base[static_cast<int>(r.ins.op)] = r.word;
  for (int k = 0; k < kOps; ++k)
    if (base[k] == 0 && static_cast<Op>(k) != Op::nop) fail(std::string("no TRUE base row for ") + kOpNames[k]);

  // 2) Every 23-bit compute field under Type 2 IF TRUE and IF GT (2^24 words).
  long mf_ok = 0;
  for (std::uint64_t cond : {31u, 18u})
    for (std::uint64_t f = 0; f < (1u << 23); ++f) {
      const std::uint64_t w = 0x010000000000ULL | (cond << 33) | f;
      const Decoded want = oracle(w);
      ++g_checks;
      if (want.error == Error::ok && is_new_compute(want.instruction->op)) ++mf_ok;
      if (!same(lab::v4::decode(w), want)) expect(w, want, "compute field sweep");
    }
  // Expected accepted counts per COND: mf_mul_add, mf_mul_sub: 16*15*256 each;
  // addsub_f32: 16*15*256; mf_mul_addsub: 16*15*14*256.
  const long want_mf = 2 * (3L * 16 * 15 * 256 + 16L * 15 * 14 * 256);
  if (mf_ok != want_mf) fail("compute sweep: accepted " + std::to_string(mf_ok) + " new-form words, expected " + std::to_string(want_mf));

  // 3) COND sweep for every conditional form.
  for (int k = 0; k < kOps; ++k) {
    const Op o = static_cast<Op>(k);
    if (!(is_compute3(o) || is_new_compute(o) || o == Op::jump)) continue;
    for (std::uint64_t c = 0; c < 32; ++c) {
      const std::uint64_t w = set_field(base[k], 37, 33, c);
      if (!cond_in(c)) expect(w, err(Error::unsupported), "cond sweep");
      else expect_oracle(w, "cond sweep");
    }
  }

  // 4) Type 8: B, A, J, CI, COND, bit 25 and bits 32-27 (2^16 combinations).
  for (std::uint64_t v = 0; v < (1u << 16); ++v) {
    std::uint64_t w = base[static_cast<int>(Op::jump)];
    w = set_field(w, 39, 39, v & 1);
    w = set_field(w, 38, 38, (v >> 1) & 1);
    w = set_field(w, 26, 26, (v >> 2) & 1);
    w = set_field(w, 24, 24, (v >> 3) & 1);
    w = set_field(w, 37, 33, (v >> 4) & 31);
    w = set_field(w, 25, 25, (v >> 9) & 1);
    w = set_field(w, 32, 27, (v >> 10) & 63);
    const bool in = (v & 0xb) == 0 && cond_in((v >> 4) & 31) && (v >> 9) == 0;
    if (!in) {
      expect(w, err(Error::unsupported), "jump field sweep");
    } else {
      Instruction i{};
      i.op = Op::jump;
      i.cond = static_cast<Cond>(kCondOfCode[(v >> 4) & 31]);
      i.imm = static_cast<std::uint32_t>(w & 0xffffff);
      i.delayed = ((v >> 2) & 1) == 1;
      expect(w, Decoded{Error::ok, i}, "jump field sweep");
    }
  }
  // Type 8 PC-relative (00111) and Type 9 (00100, 00101): never accepted.
  for (std::uint64_t t : {0b00111u, 0b00100u, 0b00101u})
    for (std::uint64_t v = 0; v < 1024; ++v) {
      std::uint64_t w = set_field(base[static_cast<int>(Op::jump)], 44, 40, t);
      w = set_field(w, 37, 33, v & 31);
      w = set_field(w, 26, 24, (v >> 5) & 7);
      w = set_field(w, 39, 38, (v >> 8) & 3);
      expect(w, err(Error::unsupported), "type8 pc-rel / type9");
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
    if (!same(lab::v4::decode(w), want)) expect(w, want, "random seed 0x21065 iter " + std::to_string(it));
  }
  std::printf("decoder.v4.sweep: compute sweep %ld new-form words accepted; random seed 0x21065, %ld of %d accepted\n",
              mf_ok, accepted, kNIter);
  if (accepted < kNIter / 10) fail("random sweep accepted too few words to be meaningful");
}

// v0.3 regression: every TSV word, every v0.3 single-function compute field,
// and random words (seed 0x30004) biased toward the v0.3 patterns.
void run_v3_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v3(r.word, "cases_v4.tsv:" + std::to_string(r.line));
  for (std::uint64_t cond = 0; cond < 32; ++cond)
    for (std::uint64_t f = 0; f < (1u << 22); f += 7)  // bit 22 = 0, stride 7 covers all residues
      check_v3(0x010000000000ULL | (cond << 33) | f, "v3 compute field");
  std::mt19937_64 rng(0x30004);
  long v3_ok = 0;
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 2 == 0) {
      const Pattern& p = kPatterns[rng() % 14];  // the v0.3 forms
      w = (w & ~p.mask) | p.value;
      if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    }
    if (lab::v3::decode(w).error == lab::v3::Error::ok) ++v3_ok;
    check_v3(w, "random seed 0x30004 iter " + std::to_string(it));
  }
  std::printf("decoder.v4.v3_equiv: random seed 0x30004, %ld v0.3-accepted words compared\n", v3_ok);
  if (v3_ok < kNIter / 10) fail("v3_equiv: too few v0.3-accepted words");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v3_equiv> cases_v4.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v3_equiv") run_v3_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
