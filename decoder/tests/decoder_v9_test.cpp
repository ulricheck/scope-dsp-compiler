// decoder.v9.valid / decoder.v9.invalid / decoder.v9.sweep / decoder.v9.v8_equiv (contract v0.9)
//
// Usage: decoder_v9_test <valid|invalid|sweep|v8_equiv> <path/to/cases_v9.tsv>
//
// Table tests use decoder/cases_v9.tsv (hand-derived, decoder/FIELDS_V9.md).
// The independent oracle in this file works by re-encoding: for a word, the
// candidate v0.9 instruction is read off the field positions, then this file's
// own encoder (TR A-34 Type 3, A-36 Type 4, A-63 Type 14, A-69 Type 17, UREG
// Table A-9) builds the canonical word for it (G = 0, COND = TRUE,
// COMPUTE = 0, R / DAG1 ureg). The word is a v0.9 form iff the two are equal
// and the candidate is in scope. Every other word must decode exactly as
// lab::v8::decode does (lifted to v0.9 types); lab::v8::decode has its own
// oracle in decoder_v8_test.cpp.
// No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v8.hpp"
#include "lab/contract_v9.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <optional>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v9::Cond;
using lab::v9::Dag;
using lab::v9::Decoded;
using lab::v9::Error;
using lab::v9::Instruction;
using lab::v9::Op;

constexpr int kOps = 59;
constexpr int kFirstNew = static_cast<int>(Op::dm_load_post);  // 48
constexpr int kNewOps = kOps - kFirstNew;                      // 11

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
    "mul_f32",    "mul_ssfr",    "add_f32",      "sub_f32",    "pass_f32",   "comp_f32",     "add_i32",
    "dm_load",    "dm_store",    "dm_load_abs",  "dm_store_abs", "load_imm", "jump",         "nop",
    "mf_mul_add", "mf_mul_sub",  "addsub_f32",   "mf_mul_addsub", "jump_pc", "call",         "call_pc",
    "rts",        "jump_pc6",    "call_pc6",     "do_lce",     "do_lce_r",   "sub_i32",      "add_ci_i32",
    "sub_ci_i32", "pass_i32",    "comp_i32",     "and_i32",    "or_i32",     "xor_i32",      "not_i32",
    "min_i32",    "max_i32",     "clip_i32",     "abs_f32",    "neg_f32",    "min_f32",      "max_f32",
    "fix_f32",    "trunc_f32",   "fix_by_f32",   "trunc_by_f32", "float_i32", "float_by_i32",
    "dm_load_post", "dm_store_post", "dm_load_pre", "dm_store_pre",
    "dm_load_post6", "dm_store_post6", "dm_load_pre6", "dm_store_pre6",
    "dag_load_imm", "dag_load_abs", "dag_store_abs"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};
const char* const kDagNames[5] = {"none", "i", "m", "l", "b"};

bool is_new(Op o) { return static_cast<int>(o) >= kFirstNew; }
bool is_t3(Op o) { return o == Op::dm_load_post || o == Op::dm_store_post || o == Op::dm_load_pre || o == Op::dm_store_pre; }
bool is_t4(Op o) {
  return o == Op::dm_load_post6 || o == Op::dm_store_post6 || o == Op::dm_load_pre6 || o == Op::dm_store_pre6;
}
bool is_dagop(Op o) { return o == Op::dag_load_imm || o == Op::dag_load_abs || o == Op::dag_store_abs; }
bool is_store(Op o) {
  return o == Op::dm_store_post || o == Op::dm_store_pre || o == Op::dm_store_post6 || o == Op::dm_store_pre6 ||
         o == Op::dag_store_abs;
}
bool is_post(Op o) {
  return o == Op::dm_load_post || o == Op::dm_store_post || o == Op::dm_load_post6 || o == Op::dm_store_post6;
}

std::string ins_str(const Instruction& i) {
  char buf[480];
  std::snprintf(buf, sizeof buf,
                "%s cond=%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d ra=%u rs=%u rxa=%u rya=%u cop=%s else=%d "
                "count=%08x mreg=%u dag=%s",
                kOpNames[static_cast<int>(i.op)], kCondNames[static_cast<int>(i.cond)], i.rn, i.rx, i.ry, i.ireg,
                static_cast<unsigned>(i.imm), i.delayed ? 1 : 0, i.ra, i.rs, i.rxa, i.rya,
                kOpNames[static_cast<int>(i.cop)], i.else_compute ? 1 : 0, static_cast<unsigned>(i.count), i.mreg,
                kDagNames[static_cast<int>(i.dag)]);
  return buf;
}

Decoded err(Error e) { return {e, std::nullopt}; }

// v0.8 decode -> v0.9 shape (op/cond/error enumerators coincide by contract).
Decoded lift(const lab::v8::Decoded& d) {
  if (!d.instruction) return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  b.cop = static_cast<Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute;
  b.count = a.count;
  return {static_cast<Error>(static_cast<int>(d.error)), b};
}

// ---------------------------------------------------------------------------
// This file's encoder for the v0.9 forms (canonical words only).
constexpr std::uint64_t kTrue = 31;  // UM Table 3-4
using U = std::uint64_t;

// UREG code of a DAG1 register: Table A-9 groups 0001 I, 0010 M, 0011 L, 0100 B.
U dag_group(Dag d) {
  switch (d) {
    case Dag::i: return 0x10;
    case Dag::m: return 0x20;
    case Dag::l: return 0x30;
    case Dag::b: return 0x40;
    case Dag::none: break;
  }
  return 0xff;
}

U encode(const Instruction& i) {
  const U st = is_store(i.op) ? 1 : 0, post = is_post(i.op) ? 1 : 0;
  if (is_t3(i.op))  // 010 U I M COND G D UREG COMPUTE
    return (U{2} << 45) | (post << 44) | (U{i.ireg} << 41) | (U{i.mreg} << 38) | (kTrue << 33) | (st << 31) |
           (U{i.rn} << 23);
  if (is_t4(i.op))  // 011 0 I G D U COND DATA DREG COMPUTE
    return (U{3} << 45) | (U{i.ireg} << 41) | (st << 39) | (post << 38) | (kTrue << 33) | (U{i.imm} << 27) |
           (U{i.rn} << 23);
  const U ureg = dag_group(i.dag) | i.ireg;
  if (i.op == Op::dag_load_imm) return (U{0x0f} << 40) | (ureg << 32) | i.imm;  // 000 01111 UREG DATA
  return (U{0b000100} << 42) | (st << 40) | (ureg << 32) | i.imm;               // 000 100 G D UREG ADDR
}

// Candidate v0.9 instruction read off the field positions of w (or nothing).
std::optional<Instruction> candidate(U w) {
  Instruction i{};
  const U top3 = w >> 45;
  if (top3 == 2 || top3 == 3) {
    const bool t3 = top3 == 2;
    const bool st = ((w >> (t3 ? 31 : 39)) & 1) != 0, post = ((w >> (t3 ? 44 : 38)) & 1) != 0;
    if (t3) i.op = post ? (st ? Op::dm_store_post : Op::dm_load_post) : (st ? Op::dm_store_pre : Op::dm_load_pre);
    else i.op = post ? (st ? Op::dm_store_post6 : Op::dm_load_post6) : (st ? Op::dm_store_pre6 : Op::dm_load_pre6);
    i.ireg = static_cast<unsigned>((w >> 41) & 7);
    i.rn = static_cast<unsigned>((w >> 23) & 15);
    if (t3) i.mreg = static_cast<unsigned>((w >> 38) & 7);
    else i.imm = static_cast<std::uint32_t>((w >> 27) & 63);
    return i;
  }
  if (top3 != 0) return std::nullopt;
  const unsigned grp = static_cast<unsigned>((w >> 36) & 15);
  if (grp < 1 || grp > 4) return std::nullopt;
  i.dag = static_cast<Dag>(grp);
  i.ireg = static_cast<unsigned>((w >> 32) & 7);
  i.imm = static_cast<std::uint32_t>(w & 0xffffffffu);
  if ((w >> 40) == 0x0f) i.op = Op::dag_load_imm;
  else i.op = ((w >> 40) & 1) ? Op::dag_store_abs : Op::dag_load_abs;
  return i;
}

std::optional<Instruction> v9_form(U w) {
  auto c = candidate(w);
  if (c && encode(*c) == w) return c;
  return std::nullopt;
}

Decoded oracle(U w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  if (auto c = v9_form(w)) return {Error::ok, *c};
  return lift(lab::v8::decode(w));
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(U w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v9::decode(w);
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

void expect_oracle(U w, const std::string& ctx) {
  const Decoded want = oracle(w);
  ++g_checks;
  if (!same(lab::v9::decode(w), want)) expect(w, want, ctx);
}

// v0.8 regression rule: outside the v0.9 forms, v9 == v8 exactly; inside them
// v8 must reject and v9 must accept with the oracle's instruction.
long g_v8_same = 0, g_v9_only = 0;
void check_v8(U w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v8::decode(w));
  const Decoded b = lab::v9::decode(w);
  const auto f = (w >> 48) ? std::nullopt : v9_form(w);
  if (!f) {
    ++g_v8_same;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v9 differs from v8 outside the v0.9 forms");
    return;
  }
  ++g_v9_only;
  if (a.error != Error::unsupported) fail(ctx + " " + hex(w) + ": v8 accepts a v0.9-form word");
  if (!same(b, Decoded{Error::ok, *f})) fail(ctx + " " + hex(w) + ": v0.9-form word not decoded as expected");
}

// ---------------------------------------------------------------------------
// TSV: v8 columns + mreg dag, then comment.
constexpr const char* kHeader =
    "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcount\tmreg\tdag\tcomment";
constexpr std::size_t kCols = 20;

struct Row {
  int line;
  U word;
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

bool parse_hex(const std::string& s, std::size_t digits, U& v) {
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

// v0.8 ok rows: the first 18 columns are checked by building a v8-layout
// line and comparing with lab::v8 later (the v8 decoder test owns their
// field rules); here they are parsed loosely: every numeric field or '-'.
bool parse_any(const std::string& s, unsigned& v) {
  v = 0;
  if (s == "-") return true;
  if (s.empty() || s.size() > 2) return false;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<unsigned>(c - '0');
  }
  return v <= 15;
}

bool parse_ok_row(const std::vector<std::string>& f, Row& r) {
  const int op = op_index(f[2]);
  int cond = -1;
  for (int k = 0; k < 7; ++k) if (f[3] == kCondNames[k]) cond = k;
  const int cop = op_index(f[14]);
  int dag = -1;
  for (int k = 0; k < 5; ++k) if (f[18] == kDagNames[k]) dag = k;
  if (f[0].size() != 12 || op < 0 || cond < 0 || cop < 0 || dag < 0) return false;
  r.ins.op = static_cast<Op>(op);
  r.ins.cond = static_cast<Cond>(cond);
  r.ins.cop = static_cast<Op>(cop);
  r.ins.dag = static_cast<Dag>(dag);
  if (f[15] != "0" && f[15] != "1") return false;
  r.ins.else_compute = f[15] == "1";
  const Op o = r.ins.op;
  if (is_new(o)) {
    // Strict: v0.9 field usage (contract_v9.hpp).
    if (r.ins.cond != Cond::always || r.ins.cop != Op::nop || r.ins.else_compute) return false;
    if ((r.ins.dag != Dag::none) != is_dagop(o)) return false;
    if (!parse_field(f[4], 0, 15, !is_dagop(o), r.ins.rn) || !parse_field(f[7], 0, 7, true, r.ins.ireg) ||
        !parse_field(f[17], 0, 7, is_t3(o), r.ins.mreg))
      return false;
    for (int k : {5, 6, 10, 11, 12, 13, 16}) if (f[static_cast<std::size_t>(k)] != "-") return false;
    if (f[9] != "0") return false;
    U imm = 0;
    if (is_t3(o)) {
      if (f[8] != "-") return false;
    } else {
      if (!parse_hex(f[8], 8, imm)) return false;
      if (is_t4(o) && imm >= 64) return false;
    }
    r.ins.imm = static_cast<std::uint32_t>(imm);
    return true;
  }
  // v0.8 op: mreg '-' and dag none; other fields as written.
  if (f[17] != "-" || r.ins.dag != Dag::none) return false;
  unsigned* regs[] = {&r.ins.rn, &r.ins.rx, &r.ins.ry, &r.ins.ireg, nullptr, nullptr, &r.ins.ra, &r.ins.rs, &r.ins.rxa,
                      &r.ins.rya};
  for (std::size_t k = 0; k < 10; ++k)
    if (regs[k] && !parse_any(f[4 + k], *regs[k])) return false;
  U imm = 0, count = 0;
  if (f[8] != "-" && !parse_hex(f[8], 8, imm)) return false;
  if (f[16] != "-" && !parse_hex(f[16], 8, count)) return false;
  if (f[9] != "0" && f[9] != "1") return false;
  r.ins.imm = static_cast<std::uint32_t>(imm);
  r.ins.count = static_cast<std::uint32_t>(count);
  r.ins.delayed = f[9] == "1";
  return true;
}

bool load(const char* path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = "cases_v9.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 20 fields"); continue; }
    if (f[kCols - 1].size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{n, 0, f[1], Instruction{}, f[kCols - 1].rfind("v0.8 regression", 0) == 0};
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
    rows.push_back(r);
  }
  std::vector<U> ws;
  for (const auto& r : rows) ws.push_back(r.word);
  std::sort(ws.begin(), ws.end());
  for (std::size_t k = 1; k < ws.size(); ++k)
    if (ws[k] == ws[k - 1]) fail("cases_v9.tsv: duplicate word " + hex(ws[k]));
  return true;
}

// Word builders for the explicit sweeps (field positions written out again).
U t3w(U u, U i, U m, U cond, U g, U d, U ureg, U comp) {
  return (U{2} << 45) | (u << 44) | (i << 41) | (m << 38) | (cond << 33) | (g << 32) | (d << 31) | (ureg << 23) | comp;
}
U t4w(U b44, U i, U g, U d, U u, U cond, U data, U dreg, U comp) {
  return (U{3} << 45) | (b44 << 44) | (i << 41) | (g << 40) | (d << 39) | (u << 38) | (cond << 33) | (data << 27) |
         (dreg << 23) | comp;
}
U t14w(U g, U d, U ureg, U addr) { return (U{4} << 42) | (g << 41) | (d << 40) | (ureg << 32) | addr; }
U t17w(U ureg, U data) { return (U{0x0f} << 40) | (ureg << 32) | data; }

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  bool rn_seen[kNewOps][16] = {}, ireg_seen[kNewOps][8] = {}, mreg_seen[4][8] = {};
  bool dag_k_seen[3][5][8] = {};
  bool imm_seen[4][64] = {};
  int regression_ok = 0, flipped = 0, overlap15 = 0, overlap4 = 0;  // overlap15: store pairs, overlap4: load pairs
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (r.regression) ++regression_ok;
    const std::string ctx = "cases_v9.tsv:" + std::to_string(r.line);
    if (is_new(o)) {
      const int k = static_cast<int>(o) - kFirstNew;
      ireg_seen[k][r.ins.ireg] = true;
      if (!is_dagop(o)) rn_seen[k][r.ins.rn] = true;
      if (is_t3(o)) mreg_seen[k][r.ins.mreg] = true;
      if (is_t4(o)) imm_seen[k - 4][r.ins.imm] = true;
      if (is_dagop(o)) dag_k_seen[k - 8][static_cast<int>(r.ins.dag)][r.ins.ireg] = true;
      if (r.regression) ++flipped;
      if (encode(r.ins) != r.word) fail(ctx + ": TSV fields do not re-encode to the word");
    }
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v8(r.word, ctx);
  }
  // Type 4 / Type 15 overlap: a pre6 row and a Type 15 row with the same text
  // (same I, R, direction and sext6(DATA) == DATA32), decoding to different ops.
  for (const auto& a : rows) {
    if (a.status != "ok" || !is_t4(a.ins.op) || is_post(a.ins.op)) continue;
    const std::uint32_t s32 = a.ins.imm >= 32 ? a.ins.imm | 0xffffffc0u : a.ins.imm;
    for (const auto& b : rows) {
      if (b.status != "ok" || b.ins.op != (is_store(a.ins.op) ? Op::dm_store : Op::dm_load)) continue;
      if (b.ins.ireg == a.ins.ireg && b.ins.rn == a.ins.rn && b.ins.imm == s32) {
        (is_store(a.ins.op) ? overlap15 : overlap4)++;
        break;
      }
    }
  }
  for (int k = 0; k < kFirstNew; ++k) {
    const int need = static_cast<Op>(k) == Op::nop ? 1 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int k = 0; k < kNewOps; ++k) {
    const Op o = static_cast<Op>(kFirstNew + k);
    const std::string nm = kOpNames[kFirstNew + k];
    if (counts[kFirstNew + k] < 16) fail("fewer than 16 rows for " + nm);
    for (int v = 0; v < 8; ++v) if (!ireg_seen[k][v]) fail(nm + ": ireg " + std::to_string(v) + " missing");
    if (!is_dagop(o))
      for (int v = 0; v < 16; ++v) if (!rn_seen[k][v]) fail(nm + ": rn " + std::to_string(v) + " missing");
    if (is_t3(o))
      for (int v = 0; v < 8; ++v) if (!mreg_seen[k][v]) fail(nm + ": mreg " + std::to_string(v) + " missing");
    if (is_t4(o))
      for (unsigned v : {0u, 1u, 31u, 32u, 63u})
        if (!imm_seen[k - 4][v]) fail(nm + ": DATA boundary " + std::to_string(v) + " missing");
    if (is_dagop(o))
      for (int d = 1; d < 5; ++d)
        for (int v : {0, 7})
          if (!dag_k_seen[k - 8][d][v]) fail(nm + ": dag " + kDagNames[d] + std::to_string(v) + " missing");
  }
  if (regression_ok < 700) fail("fewer than 700 v0.8 regression ok rows");
  if (overlap15 < 2 || overlap4 < 2) fail("Type 4 / Type 15 overlap pairs missing (load and store, two each)");
  std::printf("decoder.v9.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf(" (v0.8 regression ok rows %d, of which v0.8-unsupported now ok %d)\n", regression_ok, flipped);
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0, new_unsup = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    if (!r.regression && e == Error::unsupported) ++new_unsup;
    const std::string ctx = "cases_v9.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v8(r.word, ctx);
  }
  if (unsup < 1300) fail("need at least 1300 unsupported rows");
  if (new_unsup < 450) fail("need at least 450 new unsupported rows");
  if (bad < 30) fail("need at least 30 bad_word rows");
  std::vector<U> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (U{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  // Explicit exclusions, each against a valid base of every new form.
  long n = 0;
  for (U u = 0; u < 2; ++u)
    for (U d = 0; d < 2; ++d) {
      for (U c = 0; c < 31; ++c) {  // every COND != TRUE
        expect(t3w(u, 1, 2, c, 0, d, 3, 0), err(Error::unsupported), "T3 cond");
        expect(t4w(0, 1, 0, d, u, c, 7, 3, 0), err(Error::unsupported), "T4 cond");
        n += 2;
      }
      for (U bit = 0; bit < 23; ++bit) {  // every COMPUTE bit, also with G = 1
        expect(t3w(u, 4, 5, 31, 0, d, 9, U{1} << bit), err(Error::unsupported), "T3 compute");
        expect(t4w(0, 4, 0, d, u, 31, 40, 9, U{1} << bit), err(Error::unsupported), "T4 compute");
        n += 2;
      }
      for (U ureg = 0x10; ureg < 0x100; ++ureg) {  // every non-R ureg in Type 3
        expect(t3w(u, 6, 1, 31, 0, d, ureg, 0), err(Error::unsupported), "T3 ureg");
        ++n;
      }
      for (U i = 0; i < 8; ++i) {  // G = 1 (DAG2 / PM)
        expect(t3w(u, i, 7 - i, 31, 1, d, i * 2, 0), err(Error::unsupported), "T3 G");
        expect(t4w(0, i, 1, d, u, 31, i * 9, 15 - i, 0), err(Error::unsupported), "T4 G");
        expect(t4w(1, i, 0, d, u, 31, i * 9, 15 - i, 0), err(Error::unsupported), "T4 bit 44");
        n += 3;
      }
    }
  for (U ureg = 0; ureg < 0x100; ++ureg) {
    const bool r = ureg < 0x10;
    const bool dag1 = (ureg & 8) == 0 && (ureg >> 4) >= 1 && (ureg >> 4) <= 4;
    if (r || dag1) continue;
    expect(t17w(ureg, 0xc220), err(Error::unsupported), "T17 ureg");
    for (U d = 0; d < 2; ++d) expect(t14w(0, d, ureg, 0xc210), err(Error::unsupported), "T14 ureg");
    n += 3;
  }
  for (U ureg = 0; ureg < 0x100; ++ureg)  // G = 1 (PM): every ureg
    for (U d = 0; d < 2; ++d) {
      expect(t14w(1, d, ureg, 0x9000), err(Error::unsupported), "T14 G");
      ++n;
    }
  std::printf("decoder.v9.invalid: %d unsupported rows (%d new), %d bad_word rows; %ld explicit exclusion words\n",
              unsup, new_unsup, bad, n);
}

void run_sweep(const std::vector<Row>& rows) {
  // 1) Single-bit flips of every positive word against the oracle.
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    for (unsigned bit = 0; bit < 48; ++bit)
      expect_oracle(r.word ^ (U{1} << bit), "flip bit " + std::to_string(bit) + " of cases_v9.tsv:" + std::to_string(r.line));
  }
  // 2) Type 3 and Type 4: every value of bits 44-23 (2^22) x 4 COMPUTE values,
  //    with explicit expectations built from the field positions.
  long acc3 = 0, acc4 = 0;
  for (U comp : {U{0}, U{1}, U{0x400000}, U{0x001000}})
    for (U v = 0; v < (U{1} << 22); ++v) {
      const U w3 = (U{2} << 45) | (v << 23) | comp;
      const U w4 = (U{3} << 45) | (v << 23) | comp;
      Decoded e3 = err(Error::unsupported), e4 = err(Error::unsupported);
      if (comp == 0 && ((w3 >> 33) & 31) == 31 && ((w3 >> 32) & 1) == 0 && ((w3 >> 27) & 15) == 0) {
        Instruction i{};
        const bool post = (w3 >> 44) & 1, st = (w3 >> 31) & 1;
        i.op = post ? (st ? Op::dm_store_post : Op::dm_load_post) : (st ? Op::dm_store_pre : Op::dm_load_pre);
        i.ireg = static_cast<unsigned>((w3 >> 41) & 7);
        i.mreg = static_cast<unsigned>((w3 >> 38) & 7);
        i.rn = static_cast<unsigned>((w3 >> 23) & 15);
        e3 = {Error::ok, i};
        ++acc3;
      }
      if (comp == 0 && ((w4 >> 44) & 1) == 0 && ((w4 >> 33) & 31) == 31 && ((w4 >> 40) & 1) == 0) {
        Instruction i{};
        const bool post = (w4 >> 38) & 1, st = (w4 >> 39) & 1;
        i.op = post ? (st ? Op::dm_store_post6 : Op::dm_load_post6) : (st ? Op::dm_store_pre6 : Op::dm_load_pre6);
        i.ireg = static_cast<unsigned>((w4 >> 41) & 7);
        i.imm = static_cast<std::uint32_t>((w4 >> 27) & 63);
        i.rn = static_cast<unsigned>((w4 >> 23) & 15);
        e4 = {Error::ok, i};
        ++acc4;
      }
      g_checks += 2;
      if (!same(lab::v9::decode(w3), e3)) expect(w3, e3, "T3 sweep");
      if (!same(lab::v9::decode(w4), e4)) expect(w4, e4, "T4 sweep");
      if (!same(oracle(w3), e3) || !same(oracle(w4), e4)) fail("oracle disagrees with T3/T4 sweep at " + hex(w3));
    }
  if (acc3 != 2 * 8 * 8 * 2 * 16) fail("T3 sweep accepted " + std::to_string(acc3));
  if (acc4 != 8 * 2 * 2 * 64 * 16) fail("T4 sweep accepted " + std::to_string(acc4));
  // 3) Group 000: every value of bits 44-32 (2^13) x 6 low words, oracle
  //    (lab::v8 for the v0.8 part), and explicit count of new acceptances.
  long acc0 = 0;
  for (U low : {U{0}, U{0xffffffff}, U{0xc210}, U{0x80000000}, U{0x00ff00ff}, U{1}})
    for (U v = 0; v < (U{1} << 13); ++v) {
      const U w = (v << 32) | low;
      if (v9_form(w)) ++acc0;
      expect_oracle(w, "group 000 sweep");
    }
  if (acc0 != 6 * (32 + 2 * 32)) fail("group 000 sweep: v0.9 forms " + std::to_string(acc0));
  // 4) Random words biased to the four types (seed 0x9009).
  std::mt19937_64 rng(0x9009);
  long racc = 0;
  constexpr int kNIter = 4000000;
  for (int it = 0; it < kNIter; ++it) {
    U w = rng() & 0xffffffffffffULL;
    switch (it % 5) {
      case 0: w = (w & ~(U{7} << 45)) | (U{2} << 45); break;
      case 1: w = (w & ~(U{0xf} << 44)) | (U{6} << 44); break;
      case 2: w = (w & 0xffffffffffULL & ~(U{0xf0} << 32)) | (U{0x0f} << 40) | (U{(rng() % 6)} << 36); break;
      case 3: w = (w & 0x3ffffffffffULL & ~(U{0xf0} << 32)) | (U{4} << 42) | (U{(rng() % 6)} << 36); break;
      default: break;
    }
    if (it % 2 == 0 && it % 5 < 2) w = (w & ~(U{0x3e} << 32) & ~U{0x7fffff}) | (U{31} << 33);  // TRUE, no compute
    if (it % 7 == 0) w ^= U{1} << (rng() % 48);
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++racc;
    ++g_checks;
    if (!same(lab::v9::decode(w), want)) expect(w, want, "random seed 0x9009 iter " + std::to_string(it));
  }
  std::printf("decoder.v9.sweep: T3 %ld accepted, T4 %ld accepted, group 000 v0.9 forms %ld; random seed 0x9009 %ld of "
              "%d accepted\n", acc3, acc4, acc0, racc, kNIter);
  if (racc < kNIter / 20) fail("random sweep accepted too few words to be meaningful");
}

// v0.8 regression: every TSV word; every top byte x bits 39-24 (2^24) with
// three low fields; random words (seed 0x80009).
void run_v8_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v8(r.word, "cases_v9.tsv:" + std::to_string(r.line));
  for (U top = 0; top < 256; ++top)
    for (U v = 0; v < (1u << 16); ++v)
      for (U lo : {U{0x000000}, U{0x7fffff}, U{0x0021a5}})
        check_v8((top << 40) | (v << 24) | lo, "top x 39-24");
  // Type 3 / 4 heads with bit 23 (lowest UREG/DREG bit) set and COMPUTE = 0.
  for (U top = 0x40; top < 0x80; ++top)
    for (U v = 0; v < (1u << 16); ++v) check_v8((top << 40) | (v << 24) | (U{1} << 23), "T3/T4 bit 23");
  const long same_det = g_v8_same, only_det = g_v9_only;
  std::mt19937_64 rng(0x80009);
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) check_v8(rng() & 0xffffffffffffULL, "random seed 0x80009 iter " + std::to_string(it));
  std::printf("decoder.v9.v8_equiv: deterministic part %ld words as v8, %ld v0.9-form words; random seed 0x80009 "
              "%ld as v8, %ld v0.9-form words\n", same_det, only_det, g_v8_same - same_det, g_v9_only - only_det);
  if (only_det == 0) fail("v8_equiv: no v0.9-form words in the deterministic part");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v8_equiv> cases_v9.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v8_equiv") run_v8_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
