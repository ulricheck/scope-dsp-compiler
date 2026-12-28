// decoder.v10.valid / decoder.v10.invalid / decoder.v10.sweep / decoder.v10.v9_equiv (contract v0.10)
//
// Usage: decoder_v10_test <valid|invalid|sweep|v9_equiv> <path/to/cases_v10.tsv>
//
// Table tests use decoder/cases_v10.tsv (hand-derived, decoder/FIELDS_V10.md).
// The independent oracle in this file works by re-encoding: for a word, the
// candidate v0.10 shifter instruction is read off the field positions, then
// this file's own encoder (TR B-2 compute field, Table B-6 opcodes, A-32
// Type 2, A-50 Type 9, A-56 Type 11, A-40 Type 6) builds the canonical word
// for it (blank bits 0, DATAEX = sext(DATA[7]) for data8 ops, BTST RN = 0).
// The word is a v0.10 shifter form iff the two are equal and the candidate is
// in scope (COND in the v0.3 set, ELSE rule). Every other word must decode
// exactly as lab::v9::decode does (lifted to v0.10 types); lab::v9::decode
// has its own oracle in decoder_v9_test.cpp.
// No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v10.hpp"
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

using lab::v10::Cond;
using lab::v10::Dag;
using lab::v10::Decoded;
using lab::v10::Error;
using lab::v10::Instruction;
using lab::v10::Op;

constexpr int kOps = 89;
constexpr int kFirstNew = static_cast<int>(Op::lshift_r);  // 59
constexpr int kFirstImm = static_cast<int>(Op::lshift_i);  // 74
constexpr int kShf = 15;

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
    "dag_load_imm", "dag_load_abs", "dag_store_abs",
    "lshift_r", "ashift_r", "rot_r", "or_lshift_r", "or_ashift_r", "bclr_r", "bset_r", "btgl_r",
    "btst_r", "fdep_r", "fdep_se_r", "or_fdep_r", "or_fdep_se_r", "fext_r", "fext_se_r",
    "lshift_i", "ashift_i", "rot_i", "or_lshift_i", "or_ashift_i", "bclr_i", "bset_i", "btgl_i",
    "btst_i", "fdep_i", "fdep_se_i", "or_fdep_i", "or_fdep_se_i", "fext_i", "fext_se_i"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};
const char* const kDagNames[5] = {"none", "i", "m", "l", "b"};

// Shifter OPCODEs, TR Table B-6 (B-63/B-64), in contract enum order
// (lshift, ashift, rot, or_lshift, or_ashift, bclr, bset, btgl, btst, fdep,
// fdep_se, or_fdep, or_fdep_se, fext, fext_se). Written out independently of
// decode_v10.cpp.
constexpr unsigned kOpcode[kShf] = {0x00, 0x04, 0x08, 0x20, 0x24, 0xC4, 0xC0, 0xC8,
                                    0xCC, 0x44, 0x4C, 0x64, 0x6C, 0x40, 0x48};
// data8 immediate (true) or <bit6>:<len6> (false).
constexpr bool kData8[kShf] = {true, true, true, true, true, true, true, true, true,
                               false, false, false, false, false, false};
constexpr int kBtst = 8;

bool is_new(Op o) { return static_cast<int>(o) >= kFirstNew; }
bool is_r(Op o) { return is_new(o) && static_cast<int>(o) < kFirstImm; }
bool is_i(Op o) { return static_cast<int>(o) >= kFirstImm; }
int shf_index(Op o) { return is_r(o) ? static_cast<int>(o) - kFirstNew : static_cast<int>(o) - kFirstImm; }
bool is_branch_cop(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }
int opc_index(unsigned opc) {
  for (int k = 0; k < kShf; ++k) if (kOpcode[k] == opc) return k;
  return -1;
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

// v0.9 decode -> v0.10 shape (op/cond/dag/error enumerators coincide by contract).
Decoded lift(const lab::v9::Decoded& d) {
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
  b.mreg = a.mreg;
  b.dag = static_cast<Dag>(static_cast<int>(a.dag));
  return {static_cast<Error>(static_cast<int>(d.error)), b};
}

// ---------------------------------------------------------------------------
// This file's encoder for the v0.10 forms (canonical words only).
using U = std::uint64_t;
constexpr U kCondCode[7] = {31, 0, 16, 1, 17, 2, 18};  // UM Table 3-4, in Cond order

U compute_field(Op shf, unsigned rn, unsigned rx, unsigned ry) {  // TR B-2, CU = 10
  return (U{2} << 20) | (U{kOpcode[shf_index(shf)]} << 12) | (U{rn} << 8) | (U{rx} << 4) | ry;
}

U encode(const Instruction& i) {
  const U c = kCondCode[static_cast<int>(i.cond)];
  if (is_r(i.op))  // Type 2: 00000001 blank COND blank COMPUTE
    return (U{0x01} << 40) | (c << 33) | compute_field(i.op, i.rn, i.rx, i.ry);
  if (is_i(i.op)) {  // Type 6: 00000010 _ COND _ DATAEX _ 0 SHIFTOP DATA RN RX
    const U shiftop = kOpcode[shf_index(i.op)] >> 2;
    return (U{0x02} << 40) | (c << 33) | (U{(i.imm >> 8) & 15} << 27) | (shiftop << 16) | (U{i.imm & 255} << 8) |
           (U{i.rn} << 4) | i.rx;
  }
  const U f = compute_field(i.cop, i.rn, i.rx, i.ry);
  const U j = i.delayed ? 1 : 0, e = i.else_compute ? 1 : 0;
  if (i.op == Op::rts) return (U{0x0a} << 40) | (c << 33) | (j << 26) | (e << 25) | f;
  const U bb = i.op == Op::call_pc6 ? 1 : 0;  // Type 9: 00001001 B A COND RELADDR J E CI _ COMPUTE
  return (U{0x09} << 40) | (bb << 39) | (c << 33) | (U{i.imm} << 27) | (j << 26) | (e << 25) | f;
}

bool cond_from(U code, Cond& c) {
  for (int k = 0; k < 7; ++k)
    if (kCondCode[k] == code) { c = static_cast<Cond>(k); return true; }
  return false;
}

// Candidate v0.10 instruction read off the field positions of w (or nothing).
std::optional<Instruction> candidate(U w) {
  Instruction i{};
  const U top = w >> 40;
  if (top != 0x01 && top != 0x02 && top != 0x09 && top != 0x0a) return std::nullopt;
  if (!cond_from((w >> 33) & 31, i.cond)) return std::nullopt;
  if (top == 0x02) {
    const int k = opc_index(static_cast<unsigned>(((w >> 16) & 63) << 2));
    if (k < 0) return std::nullopt;
    i.op = static_cast<Op>(kFirstImm + k);
    i.rn = k == kBtst ? 0 : static_cast<unsigned>((w >> 4) & 15);
    i.rx = static_cast<unsigned>(w & 15);
    const U data = (w >> 8) & 255;
    const U dataex = kData8[k] ? ((data & 0x80) ? 15 : 0) : ((w >> 27) & 15);
    i.imm = static_cast<std::uint32_t>((dataex << 8) | data);
    return i;
  }
  const int k = opc_index(static_cast<unsigned>((w >> 12) & 255));
  if (k < 0) return std::nullopt;
  const Op shf = static_cast<Op>(kFirstNew + k);
  i.rn = k == kBtst ? 0 : static_cast<unsigned>((w >> 8) & 15);
  i.rx = static_cast<unsigned>((w >> 4) & 15);
  i.ry = static_cast<unsigned>(w & 15);
  if (top == 0x01) { i.op = shf; return i; }
  i.cop = shf;
  i.delayed = ((w >> 26) & 1) != 0;
  i.else_compute = ((w >> 25) & 1) != 0;
  if (i.else_compute != (i.cond != Cond::always)) return std::nullopt;  // DOMAIN_V6 s2
  if (top == 0x0a) { i.op = Op::rts; return i; }
  i.op = ((w >> 39) & 1) ? Op::call_pc6 : Op::jump_pc6;
  i.imm = static_cast<std::uint32_t>((w >> 27) & 63);
  return i;
}

std::optional<Instruction> v10_form(U w) {
  auto c = candidate(w);
  if (c && encode(*c) == w) return c;
  return std::nullopt;
}

Decoded oracle(U w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  if (auto c = v10_form(w)) return {Error::ok, *c};
  return lift(lab::v9::decode(w));
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(U w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v10::decode(w);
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
  if (!same(lab::v10::decode(w), want)) expect(w, want, ctx);
}

// v0.9 regression rule: outside the v0.10 forms, v10 == v9 exactly; inside
// them v9 must reject and v10 must accept with the oracle's instruction.
long g_v9_same = 0, g_v10_only = 0;
void check_v9(U w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v9::decode(w));
  const Decoded b = lab::v10::decode(w);
  const auto f = (w >> 48) ? std::nullopt : v10_form(w);
  if (!f) {
    ++g_v9_same;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v10 differs from v9 outside the v0.10 forms");
    return;
  }
  ++g_v10_only;
  if (a.error != Error::unsupported) fail(ctx + " " + hex(w) + ": v9 accepts a v0.10-form word");
  if (!same(b, Decoded{Error::ok, *f})) fail(ctx + " " + hex(w) + ": v0.10-form word not decoded as expected");
}

// ---------------------------------------------------------------------------
// TSV: the cases_v9.tsv layout.
constexpr const char* kHeader =
    "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcount\tmreg\tdag\tcomment";
constexpr std::size_t kCols = 20;

struct Row {
  int line;
  U word;
  std::string status;
  Instruction ins;
  bool regression;
  bool flipped;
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

// v0.9 ok rows are parsed loosely (the v9 decoder test owns their field
// rules): every numeric field or '-'.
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
  if (f[9] != "0" && f[9] != "1") return false;
  r.ins.delayed = f[9] == "1";
  const Op o = r.ins.op;
  const bool shf_cop = is_r(r.ins.cop);
  if (is_new(o) || shf_cop) {
    // Strict: v0.10 field usage (contract_v10.hpp).
    if (is_new(o) && (r.ins.cop != Op::nop || r.ins.else_compute || r.ins.delayed)) return false;
    if (shf_cop && !is_branch_cop(o)) return false;
    if (r.ins.dag != Dag::none) return false;
    const Op unit = shf_cop ? r.ins.cop : o;
    const bool btst = shf_index(unit) == kBtst;
    if (!parse_field(f[4], 0, 15, !btst, r.ins.rn) || !parse_field(f[5], 0, 15, true, r.ins.rx) ||
        !parse_field(f[6], 0, 15, !is_i(unit), r.ins.ry))
      return false;
    for (int k : {7, 10, 11, 12, 13, 16, 17}) if (f[static_cast<std::size_t>(k)] != "-") return false;
    U imm = 0;
    if (is_i(o) || o == Op::jump_pc6 || o == Op::call_pc6) {
      if (!parse_hex(f[8], 8, imm)) return false;
      if (imm >= (is_i(o) ? 4096u : 64u)) return false;
    } else if (f[8] != "-") {
      return false;
    }
    r.ins.imm = static_cast<std::uint32_t>(imm);
    return true;
  }
  // v0.9 op: other fields as written.
  unsigned* regs[] = {&r.ins.rn, &r.ins.rx, &r.ins.ry, &r.ins.ireg, nullptr, nullptr, &r.ins.ra, &r.ins.rs, &r.ins.rxa,
                      &r.ins.rya};
  for (std::size_t k = 0; k < 10; ++k)
    if (regs[k] && !parse_any(f[4 + k], *regs[k])) return false;
  if (!parse_any(f[17], r.ins.mreg)) return false;
  U imm = 0, count = 0;
  if (f[8] != "-" && !parse_hex(f[8], 8, imm)) return false;
  if (f[16] != "-" && !parse_hex(f[16], 8, count)) return false;
  r.ins.imm = static_cast<std::uint32_t>(imm);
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
    const std::string where = "cases_v10.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 20 fields"); continue; }
    const std::string& cm = f[kCols - 1];
    if (cm.size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{n, 0, f[1], Instruction{}, cm.rfind("v0.9 regression", 0) == 0,
          cm.find("v0.9 unsupported, v0.10 ok") != std::string::npos};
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
    if (ws[k] == ws[k - 1]) fail("cases_v10.tsv: duplicate word " + hex(ws[k]));
  return true;
}

// Word builders for the explicit checks (field positions written out again).
U t2w(U cond, U blank, U field) { return (U{0x01} << 40) | (cond << 33) | blank | field; }
U cfield(U opc, U rn, U rx, U ry, U cu = 2, U b22 = 0) {
  return (b22 << 22) | (cu << 20) | (opc << 12) | (rn << 8) | (rx << 4) | ry;
}
U t9w(U bb, U a, U cond, U rel, U j, U e, U ci, U b23, U field) {
  return (U{0x09} << 40) | (bb << 39) | (a << 38) | (cond << 33) | (rel << 27) | (j << 26) | (e << 25) | (ci << 24) |
         (b23 << 23) | field;
}
U t11w(U cond, U j, U e, U blank, U field) {
  return (U{0x0a} << 40) | (cond << 33) | (j << 26) | (e << 25) | blank | field;
}
U t6w(U top, U cond, U dataex, U blank, U shiftop, U data, U rn, U rx) {
  return (top << 40) | (cond << 33) | (dataex << 27) | blank | (shiftop << 16) | (data << 8) | (rn << 4) | rx;
}
bool cond_ok(U c) { return c == 31 || c == 0 || c == 1 || c == 2 || c == 16 || c == 17 || c == 18; }

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  bool rn_seen[30][16] = {}, rx_seen[30][16] = {}, ry_seen[kShf][16] = {}, cond_seen[30][7] = {};
  bool cop_seen[kShf][3][2] = {};  // [op][rts, jump_pc6, call_pc6][else]
  bool imm_seen[kShf][6] = {};
  int regression_ok = 0, flipped = 0;
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (r.regression) ++regression_ok;
    if (r.flipped) ++flipped;
    const std::string ctx = "cases_v10.tsv:" + std::to_string(r.line);
    const bool shf_cop = is_r(r.ins.cop);
    if (is_new(o) || shf_cop) {
      if (r.regression && !r.flipped) fail(ctx + ": v0.9 regression row holds a v0.10 form");
      if (encode(r.ins) != r.word) fail(ctx + ": TSV fields do not re-encode to the word");
    }
    if (is_new(o)) {
      const int k = static_cast<int>(o) - kFirstNew;
      rn_seen[k][r.ins.rn] = rx_seen[k][r.ins.rx] = cond_seen[k][static_cast<int>(r.ins.cond)] = true;
      if (is_r(o)) ry_seen[k][r.ins.ry] = true;
      if (is_i(o)) {
        const int s = shf_index(o);
        const unsigned v = r.ins.imm;
        if (kData8[s]) {
          const unsigned d = v & 255;
          imm_seen[s][0] |= d == 0;
          imm_seen[s][1] |= d == 1;
          imm_seen[s][2] |= d == 0x7f;
          imm_seen[s][3] |= d == 0x80;
          imm_seen[s][4] |= d == 0xff;
          imm_seen[s][5] |= d == 0xfd;
        } else {
          const unsigned bit6 = v & 63, len6 = v >> 6;
          imm_seen[s][0] |= v == 0;
          imm_seen[s][1] |= v == 0xfff;
          imm_seen[s][2] |= bit6 == 0 && len6 == 32;
          imm_seen[s][3] |= bit6 == 31 && len6 == 1;
          imm_seen[s][4] |= (v >> 8) != 0 && (v >> 8) != 15;  // DATAEX not all-equal
          imm_seen[s][5] |= bit6 + len6 > 32;
        }
      }
    }
    if (shf_cop) {
      const int b = o == Op::rts ? 0 : o == Op::jump_pc6 ? 1 : 2;
      cop_seen[shf_index(r.ins.cop)][b][r.ins.else_compute ? 1 : 0] = true;
    }
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v9(r.word, ctx);
  }
  for (int k = 0; k < kFirstNew; ++k) {
    const int need = static_cast<Op>(k) == Op::nop ? 1 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int k = 0; k < 30; ++k) {
    const Op o = static_cast<Op>(kFirstNew + k);
    const int s = shf_index(o);
    const std::string nm = kOpNames[kFirstNew + k];
    if (counts[kFirstNew + k] < 16) fail("fewer than 16 rows for " + nm);
    for (int v = 0; v < 16; ++v) {
      if (s != kBtst && !rn_seen[k][v]) fail(nm + ": rn " + std::to_string(v) + " missing");
      if (!rx_seen[k][v]) fail(nm + ": rx " + std::to_string(v) + " missing");
      if (is_r(o) && !ry_seen[k][v]) fail(nm + ": ry " + std::to_string(v) + " missing");
    }
    for (int c = 0; c < 7; ++c) if (!cond_seen[k][c]) fail(nm + ": cond " + kCondNames[c] + " missing");
    if (is_i(o))
      for (int v = 0; v < 6; ++v) if (!imm_seen[s][v]) fail(nm + ": imm boundary " + std::to_string(v) + " missing");
    if (is_r(o))
      for (int b = 0; b < 3; ++b)
        for (int e = 0; e < 2; ++e)
          if (!cop_seen[s][b][e]) fail(nm + ": cop of branch " + std::to_string(b) + " else " + std::to_string(e) + " missing");
  }
  if (regression_ok < 900) fail("fewer than 900 v0.9 regression ok rows");
  if (flipped < 1) fail("no v0.9-unsupported row is now ok");
  std::printf("decoder.v10.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf(" (v0.9 regression ok rows %d, of which v0.9-unsupported now ok %d)\n", regression_ok, flipped);
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0, new_unsup = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    if (!r.regression && e == Error::unsupported) ++new_unsup;
    const std::string ctx = "cases_v10.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v9(r.word, ctx);
  }
  if (unsup < 2500) fail("need at least 2500 unsupported rows");
  if (new_unsup < 1000) fail("need at least 1000 new unsupported rows");
  if (bad < 40) fail("need at least 40 bad_word rows");
  std::vector<U> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (U{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  const Decoded unsupported = err(Error::unsupported);
  long n = 0;
  // Every CU = 10 OPCODE outside Table B-6's 15 in-scope ones; every CU = 11
  // opcode; bit 22 = 1 with every opcode: Type 2, and cop of Types 9 / 11.
  for (U opc = 0; opc < 256; ++opc) {
    const bool in = opc_index(static_cast<unsigned>(opc)) >= 0;
    for (U regs : {U{0x000}, U{0x123}, U{0xfff}}) {
      const U rn = regs >> 8, rx = (regs >> 4) & 15, ry = regs & 15;
      const U f10 = cfield(opc, rn, rx, ry), f11 = cfield(opc, rn, rx, ry, 3), f22 = cfield(opc, rn, rx, ry, 2, 1);
      for (U f : {f10, f11, f22}) {
        if (f == f10 && in) continue;
        // f11/f22 (and out-of-table CU = 10) are rejected by v0.10 and by the v9 chain.
        expect(t2w(31, 0, f), unsupported, "T2 opcode");
        expect(t2w(18, 0, f), unsupported, "T2 opcode IF GT");
        expect(t11w(31, 1, 0, 0, f), unsupported, "T11 cop opcode");
        expect(t9w(1, 0, 0, 9, 0, 1, 0, 0, f), unsupported, "T9 cop opcode");
        n += 4;
      }
    }
  }
  for (int s = 0; s < kShf; ++s) {
    const U opc = kOpcode[s], so = opc >> 2;
    const U rn = s == kBtst ? 0 : 6;
    // COND outside the v0.3 set, both forms.
    for (U c = 0; c < 32; ++c) {
      if (cond_ok(c)) continue;
      expect(t2w(c, 0, cfield(opc, rn, 3, 4)), unsupported, "T2 cond");
      expect(t6w(2, c, 0, 0, so, 5, rn, 3), unsupported, "T6 cond");
      expect(t11w(c, 0, 1, 0, cfield(opc, rn, 3, 4)), unsupported, "T11 cond");
      expect(t9w(0, 0, c, 1, 0, 1, 0, 0, cfield(opc, rn, 3, 4)), unsupported, "T9 cond");
      n += 4;
    }
    // Blank bits: Type 2 39-38, 32-23; Type 6 39-38, 32-31, 26-23 and bit 22;
    // Type 11 39-38, 32-27, 24 (LR), 23; Type 9 38 (A), 24 (CI), 23.
    for (unsigned bit : {38u, 39u, 23u, 24u, 25u, 26u, 27u, 28u, 29u, 30u, 31u, 32u}) {
      expect(t2w(31, U{1} << bit, cfield(opc, rn, 3, 4)), unsupported, "T2 blank");
      ++n;
    }
    for (unsigned bit : {38u, 39u, 31u, 32u, 23u, 24u, 25u, 26u, 22u}) {
      expect(t6w(2, 31, 0, U{1} << bit, so, 5, rn, 3), unsupported, "T6 blank");
      expect(t6w(2, 0, 0, U{1} << bit, so, 5, rn, 3), unsupported, "T6 blank EQ");
      n += 2;
    }
    for (unsigned bit : {38u, 39u, 27u, 28u, 29u, 30u, 31u, 32u, 24u, 23u}) {
      expect(t11w(31, 0, 0, U{1} << bit, cfield(opc, rn, 3, 4)), unsupported, "T11 blank");
      ++n;
    }
    for (U bb = 0; bb < 2; ++bb) {
      expect(t9w(bb, 1, 31, 4, 0, 0, 0, 0, cfield(opc, rn, 3, 4)), unsupported, "T9 A");
      expect(t9w(bb, 0, 31, 4, 0, 0, 1, 0, cfield(opc, rn, 3, 4)), unsupported, "T9 CI");
      expect(t9w(bb, 0, 31, 4, 0, 0, 0, 1, cfield(opc, rn, 3, 4)), unsupported, "T9 bit 23");
      n += 3;
    }
    // ELSE rule, every in-set COND.
    for (int ci = 0; ci < 7; ++ci) {
      const U c = kCondCode[ci], bad_e = c == 31 ? 1 : 0;
      for (U j = 0; j < 2; ++j) {
        expect(t11w(c, j, bad_e, 0, cfield(opc, rn, 3, 4)), unsupported, "T11 ELSE rule");
        expect(t9w(j, 0, c, 33, j, bad_e, 0, 0, cfield(opc, rn, 3, 4)), unsupported, "T9 ELSE rule");
        n += 2;
      }
    }
    // Type 6 with data access (47-45 = 100), any G / D / I / M.
    for (U top = 0x80; top < 0xa0; ++top) {
      expect(t6w(top, 31, 0, 0, so, 5, rn, 3), unsupported, "T6 with access");
      expect(t6w(top, 31, 0, U{0x5} << 38, so, 0xfd, rn, 3), unsupported, "T6 with access");
      n += 2;
    }
    // DATAEX rule: every DATA x every DATAEX != sext(DATA[7]) (data8 ops).
    if (kData8[s])
      for (U data = 0; data < 256; ++data)
        for (U dx = 0; dx < 16; ++dx) {
          if (dx == ((data & 0x80) ? 15u : 0u)) continue;
          expect(t6w(2, 31, dx, 0, so, data, rn, 9), unsupported, "T6 DATAEX");
          ++n;
        }
  }
  // Every SHIFTOP outside OPCODE[7:2] of the 15 ops.
  for (U so = 0; so < 64; ++so) {
    if (opc_index(static_cast<unsigned>(so << 2)) >= 0) continue;
    for (U dx : {U{0}, U{15}, U{3}}) {
      expect(t6w(2, 31, dx, 0, so, 0x81, 0, 1), unsupported, "T6 SHIFTOP");
      expect(t6w(2, 16, dx, 0, so, 0x01, 7, 1), unsupported, "T6 SHIFTOP");
      n += 2;
    }
  }
  // BTST with RN != 0, both forms and as cop.
  for (U rn = 1; rn < 16; ++rn) {
    expect(t2w(31, 0, cfield(0xCC, rn, 1, 2)), unsupported, "BTST_r RN");
    expect(t6w(2, 31, 0, 0, 0xCC >> 2, 4, rn, 1), unsupported, "BTST_i RN");
    expect(t11w(31, 0, 0, 0, cfield(0xCC, rn, 1, 2)), unsupported, "BTST cop RN");
    expect(t9w(1, 0, 17, 2, 1, 1, 0, 0, cfield(0xCC, rn, 1, 2)), unsupported, "BTST cop RN");
    n += 4;
  }
  std::printf("decoder.v10.invalid: %d unsupported rows (%d new), %d bad_word rows; %ld explicit exclusion words\n",
              unsup, new_unsup, bad, n);
}

void run_sweep(const std::vector<Row>& rows) {
  // 1) Single-bit flips of every positive word against the oracle.
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    for (unsigned bit = 0; bit < 48; ++bit)
      expect_oracle(r.word ^ (U{1} << bit), "flip bit " + std::to_string(bit) + " of cases_v10.tsv:" + std::to_string(r.line));
  }
  // 2) Type 6 A: every value of bits 39-16 (2^24) with DATA 0x80, RN 0, RX 5.
  long acc6a = 0;
  for (U v = 0; v < (U{1} << 24); ++v) {
    const U w = (U{0x02} << 40) | (v << 16) | 0x8005;
    if (v10_form(w)) ++acc6a;
    expect_oracle(w, "T6 sweep A");
  }
  if (acc6a != 7 * (9 + 6 * 16)) fail("T6 sweep A accepted " + std::to_string(acc6a));
  // 3) Type 6 B: COND TRUE, every SHIFTOP x DATAEX x DATA x RN (RX 9), with
  //    explicit expectations built from the field positions.
  long acc6b = 0;
  for (U so = 0; so < 64; ++so)
    for (U dx = 0; dx < 16; ++dx)
      for (U data = 0; data < 256; ++data)
        for (U rn = 0; rn < 16; ++rn) {
          const U w = t6w(2, 31, dx, 0, so, data, rn, 9);
          Decoded e = err(Error::unsupported);
          const int k = opc_index(static_cast<unsigned>(so << 2));
          if (k >= 0 && (!kData8[k] || dx == ((data & 0x80) ? 15u : 0u)) && (k != kBtst || rn == 0)) {
            Instruction i{};
            i.op = static_cast<Op>(kFirstImm + k);
            i.rn = static_cast<unsigned>(rn);
            i.rx = 9;
            i.imm = static_cast<std::uint32_t>((dx << 8) | data);
            e = {Error::ok, i};
            ++acc6b;
          }
          g_checks += 1;
          if (!same(lab::v10::decode(w), e)) expect(w, e, "T6 sweep B");
          if (!same(oracle(w), e)) fail("oracle disagrees with T6 sweep B at " + hex(w));
        }
  if (acc6b != 8 * 256 * 16 + 256 + 6 * 16 * 256 * 16) fail("T6 sweep B accepted " + std::to_string(acc6b));
  // 4) Type 2: every compute field (2^23) with COND TRUE and GT.
  long acc2 = 0;
  for (U c : {U{31}, U{18}})
    for (U f = 0; f < (U{1} << 23); ++f) {
      const U w = t2w(c, 0, f);
      if (v10_form(w)) ++acc2;
      expect_oracle(w, "T2 compute sweep");
    }
  if (acc2 != 2 * (14 * 4096 + 256)) fail("T2 compute sweep: v0.10 forms " + std::to_string(acc2));
  // 5) Types 2 / 9 / 11: every value of bits 39-23 (2^17) x 20 compute fields.
  std::vector<U> fields;
  for (int s = 0; s < kShf; ++s) fields.push_back(cfield(kOpcode[s], s == kBtst ? 0 : 13, 7, 2));
  for (U f : {cfield(0xCC, 1, 7, 2), cfield(0x80, 13, 7, 2), cfield(0x94, 13, 7, 2), cfield(0x01, 13, 7, 2),
              cfield(0x00, 13, 7, 2, 3)})
    fields.push_back(f);
  long accb = 0;
  for (U top : {U{0x01}, U{0x09}, U{0x0a}})
    for (U f : fields)
      for (U v = 0; v < (U{1} << 17); ++v) {
        const U w = (top << 40) | (v << 23) | f;
        if (v10_form(w)) ++accb;
        expect_oracle(w, "T2/9/11 sweep");
      }
  if (accb != 15 * (7 + 2 * 7 * 64 * 2 + 7 * 2)) fail("T2/9/11 sweep: v0.10 forms " + std::to_string(accb));
  // 6) Random words biased to the four types (seed 0x10010).
  std::mt19937_64 rng(0x10010);
  long racc = 0;
  constexpr int kNIter = 3000000;
  for (int it = 0; it < kNIter; ++it) {
    U w = rng() & 0xffffffffffffULL;
    const U r = rng();
    switch (it % 5) {
      case 0: w = (w & 0xffffffffffULL) | (U{0x01} << 40); break;
      case 1: w = (w & 0xffffffffffULL) | (U{0x09} << 40); break;
      case 2: w = (w & 0xffffffffffULL) | (U{0x0a} << 40); break;
      case 3: w = (w & 0xffffffffffULL) | (U{0x02} << 40); break;
      default: break;
    }
    if (it % 5 < 3) {  // shifter compute from the table, blanks often clear
      w = (w & ~U{0x7ff000}) | (U{2} << 20) | (U{kOpcode[r % kShf]} << 12);
      if (r & 0x100) w &= ~(U{0x3} << 38) & ~(U{0x1} << 23) & ~(U{0x1} << 24);
      if ((r & 0x200) && it % 5 != 1) w &= ~(U{0x3ff} << 23);
      if (r & 0x400) w = (w & ~(U{31} << 33)) | (kCondCode[(r >> 12) % 7] << 33);
      if (r % kShf == kBtst) w &= ~U{0xf00};
    } else if (it % 5 == 3) {
      w = (w & ~(U{63} << 16)) | (U{kOpcode[r % kShf] >> 2} << 16);
      if (r & 0x100) w &= ~(U{3} << 38) & ~(U{3} << 31) & ~(U{0x1f} << 22);
      if (r & 0x200) w = (w & ~(U{15} << 27)) | ((w & 0x8000) ? U{15} << 27 : 0);
      if (r & 0x400) w = (w & ~(U{31} << 33)) | (kCondCode[(r >> 12) % 7] << 33);
    }
    if (it % 7 == 0) w ^= U{1} << (rng() % 48);
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++racc;
    ++g_checks;
    if (!same(lab::v10::decode(w), want)) expect(w, want, "random seed 0x10010 iter " + std::to_string(it));
  }
  std::printf("decoder.v10.sweep: T6 A %ld, T6 B %ld, T2 compute %ld, T2/9/11 x 39-23 %ld v0.10 forms; random seed "
              "0x10010 %ld of %d accepted\n", acc6a, acc6b, acc2, accb, racc, kNIter);
  if (racc < kNIter / 20) fail("random sweep accepted too few words to be meaningful");
}

// v0.9 regression: every TSV word; every top byte x bits 39-24 (2^24) with
// four low fields; random words (seed 0x90010).
void run_v9_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v9(r.word, "cases_v10.tsv:" + std::to_string(r.line));
  // Low fields: none, all ones, a CU = 10 LSHIFT field, a Type 6 ASHIFT BY -3 tail.
  for (U top = 0; top < 256; ++top)
    for (U v = 0; v < (1u << 16); ++v)
      for (U lo : {U{0x000000}, U{0x7fffff}, U{0x200315}, U{0x01fd01}})
        check_v9((top << 40) | (v << 24) | lo, "top x 39-24");
  const long same_det = g_v9_same, only_det = g_v10_only;
  std::mt19937_64 rng(0x90010);
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) check_v9(rng() & 0xffffffffffffULL, "random seed 0x90010 iter " + std::to_string(it));
  std::printf("decoder.v10.v9_equiv: deterministic part %ld words as v9, %ld v0.10-form words; random seed 0x90010 "
              "%ld as v9, %ld v0.10-form words\n", same_det, only_det, g_v9_same - same_det, g_v10_only - only_det);
  if (only_det == 0) fail("v9_equiv: no v0.10-form words in the deterministic part");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v9_equiv> cases_v10.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v9_equiv") run_v9_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
