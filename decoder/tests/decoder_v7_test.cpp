// decoder.v7.valid / decoder.v7.invalid / decoder.v7.sweep / decoder.v7.v6_equiv (contract v0.7)
//
// Usage: decoder_v7_test <valid|invalid|sweep|v6_equiv> <path/to/cases_v7.tsv>
//
// Table tests use decoder/cases_v7.tsv (hand-derived, decoder/FIELDS_V7.md).
// Type 12 words (47-40 = 00001100 / 00001101) are checked against an
// independent mask/value oracle in this file (TR A-58/A-59, Table A-9). Every
// other word must decode exactly as lab::v6::decode does (converted to v0.7
// types by this file's own lift, count = 0); lab::v6::decode has its own
// independent oracle in decoder_v6_test.cpp. No assert(): checks also fail in
// Release/NDEBUG.
#include "lab/contract_v6.hpp"
#include "lab/contract_v7.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v7::Cond;
using lab::v7::Decoded;
using lab::v7::Error;
using lab::v7::Instruction;
using lab::v7::Op;

constexpr int kOps = 26;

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
    "addsub_f32", "mf_mul_addsub", "jump_pc", "call",          "call_pc",  "rts",      "jump_pc6", "call_pc6",
    "do_lce",     "do_lce_r"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};

bool is_compute3(Op o) { return static_cast<int>(o) <= static_cast<int>(Op::add_i32); }
bool is_new_compute(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::addsub_f32 || o == Op::mf_mul_addsub; }
bool is_compute(Op o) { return is_compute3(o) || is_new_compute(o); }
bool is_mf(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::mf_mul_addsub; }
bool is_t8(Op o) { return o == Op::jump || o == Op::jump_pc || o == Op::call || o == Op::call_pc; }
bool is_bc(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }
bool is_branch(Op o) { return is_t8(o) || is_bc(o); }
bool is_do(Op o) { return o == Op::do_lce || o == Op::do_lce_r; }

std::string ins_str(const Instruction& i) {
  char buf[360];
  std::snprintf(buf, sizeof buf,
                "%s cond=%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d ra=%u rs=%u rxa=%u rya=%u cop=%s else=%d count=%08x",
                kOpNames[static_cast<int>(i.op)], kCondNames[static_cast<int>(i.cond)], i.rn, i.rx, i.ry, i.ireg,
                static_cast<unsigned>(i.imm), i.delayed ? 1 : 0, i.ra, i.rs, i.rxa, i.rya,
                kOpNames[static_cast<int>(i.cop)], i.else_compute ? 1 : 0, static_cast<unsigned>(i.count));
  return buf;
}

Decoded err(Error e) { return {e, std::nullopt}; }

// v0.6 decode -> v0.7 shape (op/cond/error enumerators coincide by contract), count = 0.
Decoded lift(const lab::v6::Decoded& d) {
  if (!d.instruction) return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  b.cop = static_cast<Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute;
  return {static_cast<Error>(static_cast<int>(d.error)), b};
}

// ---------------------------------------------------------------------------
// Independent Type 12 oracle (TR A-58/A-59; FIELDS_V7.md):
//   imm : mask 0xff0000000000 value 0x0c0000000000; count = 39-24, imm = 23-0
//   ureg: mask 0xfff0ff000000 value 0x0d0000000000; rx = 35-32, imm = 23-0
//         (bits 39-36 = 0000 select R0-R15 in Table A-9; 31-24 blank)
constexpr std::uint64_t kImmMask = 0xff0000000000ULL, kImmVal = 0x0c0000000000ULL;
constexpr std::uint64_t kUregMask = 0xfff0ff000000ULL, kUregVal = 0x0d0000000000ULL;

bool is_t12(std::uint64_t w) { return (w >> 40) == 0x0c || (w >> 40) == 0x0d; }

Decoded t12_oracle(std::uint64_t w) {
  Instruction i{};
  if ((w & kImmMask) == kImmVal) {
    i.op = Op::do_lce;
    i.count = static_cast<std::uint32_t>((w >> 24) & 0xffff);
    i.imm = static_cast<std::uint32_t>(w & 0xffffff);
    return {Error::ok, i};
  }
  if ((w & kUregMask) == kUregVal) {
    i.op = Op::do_lce_r;
    i.rx = static_cast<unsigned>((w >> 32) & 0xf);
    i.imm = static_cast<std::uint32_t>(w & 0xffffff);
    return {Error::ok, i};
  }
  return err(Error::unsupported);
}

Decoded oracle(std::uint64_t w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  if (is_t12(w)) return t12_oracle(w);
  return lift(lab::v6::decode(w));
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(std::uint64_t w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v7::decode(w);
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

// v0.6 regression rule: outside Type 12, v7 == lift(v6) exactly (errors
// included). Type 12 words are all rejected by v6 (`unsupported`); v7 gives a
// DO op or `unsupported`.
long g_v6_same = 0, g_v7_only = 0;
void check_v6(std::uint64_t w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v6::decode(w));
  const Decoded b = lab::v7::decode(w);
  if (!is_t12(w) || (w >> 48) != 0) {
    ++g_v6_same;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v7 differs from v6 outside Type 12");
    return;
  }
  if (a.error != Error::unsupported) fail(ctx + " " + hex(w) + ": v6 does not reject a Type 12 word");
  if (b.error == Error::ok) {
    ++g_v7_only;
    if (!is_do(b.instruction->op)) fail(ctx + " " + hex(w) + ": Type 12 word decodes to " + ins_str(*b.instruction));
  } else if (b.error != Error::unsupported) {
    fail(ctx + " " + hex(w) + ": Type 12 word gives " + err_name(b.error));
  }
}

// ---------------------------------------------------------------------------
// TSV: word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else count comment
constexpr const char* kHeader =
    "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcount\tcomment";
constexpr std::size_t kCols = 18;

struct Row {
  int line;
  std::uint64_t word;
  std::string status;
  Instruction ins;
  bool regression;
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
  const Op fo = is_bc(o) ? r.ins.cop : o;
  const bool c3 = is_compute3(fo);
  const bool dm_i = fo == Op::dm_load || fo == Op::dm_store;
  const bool mf = is_mf(fo);
  const bool rn_used = (c3 && fo != Op::comp_f32) || dm_i || fo == Op::dm_load_abs || fo == Op::dm_store_abs ||
                       fo == Op::load_imm || mf;
  const bool rx_used = c3 || mf || o == Op::do_lce_r;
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
                        is_t8(o) || o == Op::jump_pc6 || o == Op::call_pc6 || is_do(o);
  std::uint64_t imm = 0;
  if (imm_used) {
    if (!parse_hex(f[8], 8, imm)) return false;
    if ((is_t8(o) || is_do(o)) && imm >= (1ULL << 24)) return false;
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
  std::uint64_t count = 0;
  if (o == Op::do_lce) {
    if (!parse_hex(f[16], 8, count) || count >= (1ULL << 16)) return false;
  } else if (f[16] != "-") {
    return false;
  }
  r.ins.count = static_cast<std::uint32_t>(count);
  return true;
}

bool load(const char* path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = "cases_v7.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 18 fields"); continue; }
    if (f[kCols - 1].size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{n, 0, f[1], Instruction{}, f[kCols - 1].find("v0.6 regression") != std::string::npos};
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

std::uint64_t set_field(std::uint64_t w, unsigned hi, unsigned lo, std::uint64_t v) {
  const std::uint64_t m = ((std::uint64_t{1} << (hi - lo + 1)) - 1) << lo;
  return (w & ~m) | ((v << lo) & m);
}

constexpr std::uint32_t kRelEdges[5] = {0x000000, 0x000001, 0x7fffff, 0x800000, 0xffffff};

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  int regression_ok = 0;
  bool cnt_seen[3] = {};                  // do_lce count 0, 1, 0xffff
  bool rel_seen[2][5] = {};               // [do_lce, do_lce_r][edge]
  bool r_seen[16] = {};
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (r.regression) ++regression_ok;
    const std::string ctx = "cases_v7.tsv:" + std::to_string(r.line);
    if (is_do(o)) {
      const int t = o == Op::do_lce_r;
      for (int k = 0; k < 5; ++k) rel_seen[t][k] = rel_seen[t][k] || r.ins.imm == kRelEdges[k];
      if (o == Op::do_lce) {
        cnt_seen[0] = cnt_seen[0] || r.ins.count == 0;
        cnt_seen[1] = cnt_seen[1] || r.ins.count == 1;
        cnt_seen[2] = cnt_seen[2] || r.ins.count == 0xffff;
      } else {
        r_seen[r.ins.rx] = true;
      }
      if (!is_t12(r.word)) fail(ctx + ": DO op on a non-Type-12 word");
    }
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v6(r.word, ctx);
  }
  for (int k = 0; k < kOps; ++k) {
    const Op o = static_cast<Op>(k);
    const int need = o == Op::nop ? 1 : is_do(o) ? 20 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int k = 0; k < 3; ++k) if (!cnt_seen[k]) fail("do_lce count edge missing (0, 1, 0xffff)");
  for (int t = 0; t < 2; ++t)
    for (int k = 0; k < 5; ++k)
      if (!rel_seen[t][k]) fail(std::string(t ? "do_lce_r" : "do_lce") + ": RELADDR edge missing");
  for (int k = 0; k < 16; ++k) if (!r_seen[k]) fail("do_lce_r: no row for R" + std::to_string(k));
  if (regression_ok < 288) fail("fewer than 288 v0.6 regression ok rows");
  std::printf("decoder.v7.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf(" (v0.6 regression ok rows %d)\n", regression_ok);
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0, new_unsup = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    if (!r.regression && e == Error::unsupported) ++new_unsup;
    const std::string ctx = "cases_v7.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v6(r.word, ctx);
  }
  if (unsup < 300) fail("need at least 300 unsupported rows");
  if (new_unsup < 50) fail("need at least 50 new unsupported rows");
  if (bad < 15) fail("need at least 15 bad_word rows");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL, 0x0c0000000000ULL, 0x0d0000000000ULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  // Every UREG code other than R0-R15, and every non-zero blank 31-24, is unsupported.
  long n = 0;
  for (std::uint64_t u = 0; u < 256; ++u)
    for (std::uint64_t blank = 0; blank < 256; ++blank) {
      if (u < 16 && blank == 0) continue;
      for (std::uint32_t rel : kRelEdges) {
        expect((0x0dULL << 40) | (u << 32) | (blank << 24) | rel, err(Error::unsupported), "ureg/blank");
        ++n;
      }
    }
  // Type 13: never accepted.
  std::mt19937_64 rng(0x13013);
  for (int it = 0; it < 200000; ++it) expect((0x0eULL << 40) | (rng() & 0xffffffffffULL), err(Error::unsupported), "type13 seed 0x13013");
  std::printf("decoder.v7.invalid: %d unsupported rows (%d new), %d bad_word rows, %ld ureg/blank words\n", unsup,
              new_unsup, bad, n);
}

void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  // 1) Single-bit flips of every positive word against the oracle; explicit
  //    expectations for Type 12 fields.
  for (const auto& r : pos) {
    const Op o = r.ins.op;
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases_v7.tsv:" + std::to_string(r.line);
      expect_oracle(w, ctx);
      if (o == Op::do_lce && bit < 40) {
        Instruction i = r.ins;
        if (bit < 24) i.imm ^= 1u << bit; else i.count ^= 1u << (bit - 24);
        expect(w, Decoded{Error::ok, i}, ctx + " (do_lce field)");
      }
      if (o == Op::do_lce_r && bit < 40) {
        if (bit < 24) {
          Instruction i = r.ins;
          i.imm ^= 1u << bit;
          expect(w, Decoded{Error::ok, i}, ctx + " (do_lce_r RELADDR)");
        } else if (bit < 32 || bit >= 36) {
          expect(w, err(Error::unsupported), ctx + " (blank / non-R ureg)");
        } else {
          Instruction i = r.ins;
          i.rx ^= 1u << (bit - 32);
          expect(w, Decoded{Error::ok, i}, ctx + " (do_lce_r UREG)");
        }
      }
      // Bit 40 swaps the two Type 12 selectors.
      if (bit == 40 && is_do(o)) {
        if (o == Op::do_lce_r) {
          Instruction i{};
          i.op = Op::do_lce;
          i.imm = r.ins.imm;
          i.count = r.ins.rx << 8;
          expect(w, Decoded{Error::ok, i}, ctx + " (ureg -> imm)");
        }
      }
    }
  }
  // 2) Type 12 immediate: every DATA x RELADDR edges; every RELADDR x DATA set.
  for (std::uint64_t d = 0; d < (1u << 16); ++d)
    for (std::uint32_t rel : kRelEdges) {
      Instruction i{};
      i.op = Op::do_lce;
      i.count = static_cast<std::uint32_t>(d);
      i.imm = rel;
      expect((0x0cULL << 40) | (d << 24) | rel, Decoded{Error::ok, i}, "do_lce data sweep");
    }
  for (std::uint64_t d : {0x0000u, 0x0001u, 0xffffu, 0x8000u})
    for (std::uint64_t rel = 0; rel < (1u << 24); ++rel) {
      const std::uint64_t w = (0x0cULL << 40) | (d << 24) | rel;
      const Decoded got = lab::v7::decode(w);
      ++g_checks;
      if (got.error != Error::ok || !got.instruction || got.instruction->op != Op::do_lce ||
          got.instruction->imm != rel || got.instruction->count != d || got.instruction->rx != 0)
        expect(w, t12_oracle(w), "do_lce reladdr sweep");
    }
  // 3) Type 12 ureg: every bits 39-24 (2^16) x RELADDR edges; every RELADDR for R0/R15.
  long ureg_ok = 0;
  for (std::uint64_t v = 0; v < (1u << 16); ++v)
    for (std::uint32_t rel : kRelEdges) {
      const std::uint64_t w = (0x0dULL << 40) | (v << 24) | rel;
      const bool in = (v & 0xff) == 0 && (v >> 8) < 16;
      if (!in) { expect(w, err(Error::unsupported), "ureg field sweep"); continue; }
      ++ureg_ok;
      Instruction i{};
      i.op = Op::do_lce_r;
      i.rx = static_cast<unsigned>(v >> 8);
      i.imm = rel;
      expect(w, Decoded{Error::ok, i}, "ureg field sweep");
    }
  if (ureg_ok != 16 * 5) fail("ureg field sweep accepted " + std::to_string(ureg_ok) + ", expected 80");
  for (std::uint64_t k : {0u, 15u})
    for (std::uint64_t rel = 0; rel < (1u << 24); ++rel) {
      const std::uint64_t w = (0x0dULL << 40) | (k << 32) | rel;
      const Decoded got = lab::v7::decode(w);
      ++g_checks;
      if (got.error != Error::ok || !got.instruction || got.instruction->op != Op::do_lce_r ||
          got.instruction->imm != rel || got.instruction->rx != k || got.instruction->count != 0)
        expect(w, t12_oracle(w), "do_lce_r reladdr sweep");
    }
  // 4) Bits 47-40 under each positive word.
  for (const auto& r : pos)
    for (std::uint64_t t = 0; t < 256; ++t) expect_oracle(set_field(r.word, 47, 40, t), "type sweep");
  // 5) Random words, seed 0x7012, biased toward Type 12/13.
  std::mt19937_64 rng(0x7012);
  long accepted = 0;
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    const int k = it % 4;
    if (k == 0) w = (0x0cULL << 40) | (w & 0xffffffffffULL);
    else if (k == 1) w = (0x0dULL << 40) | ((rng() & 0xf) << 32) | (w & 0xffffff);
    else if (k == 2) w = (std::uint64_t{0x0c + (rng() % 3)} << 40) | (w & 0xffffffffffULL);
    if (it % 5 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++accepted;
    ++g_checks;
    if (!same(lab::v7::decode(w), want)) expect(w, want, "random seed 0x7012 iter " + std::to_string(it));
  }
  std::printf("decoder.v7.sweep: random seed 0x7012, %ld of %d accepted\n", accepted, kNIter);
  if (accepted < kNIter / 4) fail("random sweep accepted too few words to be meaningful");
}

// v0.6 regression: every TSV word; every top byte x bits 39-24 (2^24) with
// three low fields; every Type 2 compute field under COND TRUE and GE; Type 9 /
// 11 control bits; random words (seed 0x60007).
void run_v6_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v6(r.word, "cases_v7.tsv:" + std::to_string(r.line));
  for (std::uint64_t top = 0; top < 256; ++top)
    for (std::uint64_t v = 0; v < (1u << 16); ++v)
      for (std::uint64_t lo : {0x000000u, 0x7fffffu, 0x130123u})
        check_v6((top << 40) | (v << 24) | lo, "top x 39-24");
  for (std::uint64_t cond : {31u, 17u})
    for (std::uint64_t f = 0; f < (1u << 23); ++f) check_v6(0x010000000000ULL | (cond << 33) | f, "type2 compute field");
  for (std::uint64_t top : {0x09u, 0x0au})
    for (std::uint64_t v = 0; v < (1u << 17); ++v)
      for (std::uint64_t f : {0x000000u, 0x130123u, 0x58e41bu, 0x0f6612u})
        check_v6((top << 40) | (v << 23) | f, "type9/11 control bits");
  const long same_det = g_v6_same, only_det = g_v7_only;
  std::mt19937_64 rng(0x60007);
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) check_v6(rng() & 0xffffffffffffULL, "random seed 0x60007 iter " + std::to_string(it));
  std::printf("decoder.v7.v6_equiv: deterministic part %ld non-Type-12 words identical, %ld Type 12 words accepted; "
              "random seed 0x60007 %ld identical, %ld Type 12 accepted\n",
              same_det, only_det, g_v6_same - same_det, g_v7_only - only_det);
  if (only_det == 0) fail("v6_equiv: no Type 12 words accepted in the deterministic part");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v6_equiv> cases_v7.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v6_equiv") run_v6_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
