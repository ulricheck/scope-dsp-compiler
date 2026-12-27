// decoder.v8.valid / decoder.v8.invalid / decoder.v8.sweep / decoder.v8.v7_equiv (contract v0.8)
//
// Usage: decoder_v8_test <valid|invalid|sweep|v7_equiv> <path/to/cases_v8.tsv>
//
// Table tests use decoder/cases_v8.tsv (hand-derived, decoder/FIELDS_V8.md).
// The independent oracle in this file:
//   * a word whose top byte is Type 2 (00000001), Type 9 PC-relative
//     (00001001) or Type 11 RTS (00001010) and whose compute field 22-0 is a
//     v0.8 op (this file's own copy of TR Tables B-1/B-2, unused register
//     fields zero) is decoded by substitution: the field is replaced by
//     0x001000 (Rn = Rx + Ry with R0, R0, R0, a v0.3 form) and the word is
//     given to lab::v7::decode, which checks every non-compute bit; on success
//     the (c)op and its registers are replaced by the v0.8 op;
//   * every other word must decode exactly as lab::v7::decode does (lifted to
//     v0.8 types by this file); lab::v7::decode has its own oracle in
//     decoder_v7_test.cpp.
// No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v7.hpp"
#include "lab/contract_v8.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v8::Cond;
using lab::v8::Decoded;
using lab::v8::Error;
using lab::v8::Instruction;
using lab::v8::Op;

constexpr int kOps = 48;
constexpr int kFirstNew = static_cast<int>(Op::sub_i32);  // 26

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
    "fix_f32",    "trunc_f32",   "fix_by_f32",   "trunc_by_f32", "float_i32", "float_by_i32"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};
// COND codes (UM Table 3-4) of Cond::always..gt.
constexpr unsigned kCondCode[7] = {31, 0, 16, 1, 17, 2, 18};

// ---------------------------------------------------------------------------
// This file's copy of the v0.8 opcodes (TR Table B-1 pp. B-3/B-4, Table B-2
// pp. B-4/B-5). uses: bit 0 RN, bit 1 RX, bit 2 RY.
struct NewOp { Op op; unsigned opcode; unsigned uses; };
constexpr NewOp kNew[22] = {
    {Op::sub_i32, 0x02, 7},     {Op::add_ci_i32, 0x05, 7}, {Op::sub_ci_i32, 0x06, 7},  {Op::comp_i32, 0x0a, 6},
    {Op::pass_i32, 0x21, 3},    {Op::and_i32, 0x40, 7},    {Op::or_i32, 0x41, 7},      {Op::xor_i32, 0x42, 7},
    {Op::not_i32, 0x43, 3},     {Op::min_i32, 0x61, 7},    {Op::max_i32, 0x62, 7},     {Op::clip_i32, 0x63, 7},
    {Op::neg_f32, 0xa2, 3},     {Op::abs_f32, 0xb0, 3},    {Op::min_f32, 0xe1, 7},     {Op::max_f32, 0xe2, 7},
    {Op::fix_f32, 0xc9, 3},     {Op::fix_by_f32, 0xd9, 7}, {Op::trunc_f32, 0xcd, 3},   {Op::trunc_by_f32, 0xdd, 7},
    {Op::float_i32, 0xca, 3},   {Op::float_by_i32, 0xda, 7}};
// v0.3 single-function ALU opcodes (add_i32, add_f32, sub_f32, pass_f32, comp_f32).
constexpr unsigned kV3Alu[5] = {0x01, 0x81, 0x82, 0xa1, 0x8a};

const NewOp* new_by_opcode(unsigned opc) {
  for (const auto& n : kNew) if (n.opcode == opc) return &n;
  return nullptr;
}
const NewOp* new_by_op(Op o) {
  for (const auto& n : kNew) if (n.op == o) return &n;
  return nullptr;
}
bool is_v3_alu(unsigned opc) {
  for (unsigned v : kV3Alu) if (v == opc) return true;
  return false;
}

bool is_new(Op o) { return static_cast<int>(o) >= kFirstNew; }
bool is_compute3(Op o) { return static_cast<int>(o) <= static_cast<int>(Op::add_i32); }
bool is_v4_compute(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::addsub_f32 || o == Op::mf_mul_addsub; }
bool is_compute(Op o) { return is_compute3(o) || is_v4_compute(o) || is_new(o); }
bool is_mf(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::mf_mul_addsub; }
bool is_t8(Op o) { return o == Op::jump || o == Op::jump_pc || o == Op::call || o == Op::call_pc; }
bool is_bc(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }
bool is_branch(Op o) { return is_t8(o) || is_bc(o); }
bool is_do(Op o) { return o == Op::do_lce || o == Op::do_lce_r; }
bool bc_top(std::uint64_t w) { const auto t = w >> 40; return t == 0x01 || t == 0x09 || t == 0x0a; }

std::string ins_str(const Instruction& i) {
  char buf[400];
  std::snprintf(buf, sizeof buf,
                "%s cond=%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d ra=%u rs=%u rxa=%u rya=%u cop=%s else=%d count=%08x",
                kOpNames[static_cast<int>(i.op)], kCondNames[static_cast<int>(i.cond)], i.rn, i.rx, i.ry, i.ireg,
                static_cast<unsigned>(i.imm), i.delayed ? 1 : 0, i.ra, i.rs, i.rxa, i.rya,
                kOpNames[static_cast<int>(i.cop)], i.else_compute ? 1 : 0, static_cast<unsigned>(i.count));
  return buf;
}

Decoded err(Error e) { return {e, std::nullopt}; }

// v0.7 decode -> v0.8 shape (op/cond/error enumerators coincide by contract).
Decoded lift(const lab::v7::Decoded& d) {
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

// A compute field holding a v0.8 op (this file's table): op and registers.
bool new_field(std::uint64_t f, Instruction& c) {
  if ((f >> 20) != 0) return false;  // bit 22 = 0 and CU = 00
  const NewOp* n = new_by_opcode(static_cast<unsigned>((f >> 12) & 0xff));
  if (!n) return false;
  const auto rn = static_cast<unsigned>((f >> 8) & 15), rx = static_cast<unsigned>((f >> 4) & 15),
             ry = static_cast<unsigned>(f & 15);
  if ((!(n->uses & 1) && rn) || (!(n->uses & 2) && rx) || (!(n->uses & 4) && ry)) return false;
  c = Instruction{};
  c.op = n->op;
  c.rn = (n->uses & 1) ? rn : 0;
  c.rx = rx;
  c.ry = (n->uses & 4) ? ry : 0;
  return true;
}

constexpr std::uint64_t kAddR0 = 0x001000;  // Rn = Rx + Ry, R0 = R0 + R0 (CU 00, OPC 00000001)

Decoded oracle(std::uint64_t w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  Instruction c{};
  if (bc_top(w) && new_field(w & 0x7fffff, c)) {
    Decoded d = lift(lab::v7::decode((w & ~std::uint64_t{0x7fffff}) | kAddR0));
    if (d.error != Error::ok) return err(Error::unsupported);
    Instruction& i = *d.instruction;
    if ((w >> 40) == 0x01) {
      if (i.op != Op::add_i32) return err(Error::unsupported);
      i.op = c.op;
    } else {
      if (i.cop != Op::add_i32) return err(Error::unsupported);
      i.cop = c.op;
    }
    i.rn = c.rn; i.rx = c.rx; i.ry = c.ry;
    return d;
  }
  return lift(lab::v7::decode(w));
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(std::uint64_t w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v8::decode(w);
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

// Fast path: compare without building a message unless it differs.
void expect_oracle(std::uint64_t w, const std::string& ctx) {
  const Decoded want = oracle(w);
  ++g_checks;
  if (!same(lab::v8::decode(w), want)) expect(w, want, ctx);
}

// v0.7 regression rule: a word v7 accepts decodes identically; a word v7
// rejects is rejected with the same error, or accepted only as a Type 2 /
// Type 9 / Type 11 word whose (c)op is a v0.8 op.
long g_v7_same = 0, g_v8_only = 0;
void check_v7(std::uint64_t w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v7::decode(w));
  const Decoded b = lab::v8::decode(w);
  if (a.error == Error::ok || b.error != Error::ok) {
    ++g_v7_same;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v8 differs from v7");
    return;
  }
  ++g_v8_only;
  const Instruction& i = *b.instruction;
  const bool t2_new = (w >> 40) == 0x01 && is_new(i.op) && i.cop == Op::nop;
  const bool bc_new = ((w >> 40) == 0x09 || (w >> 40) == 0x0a) && is_bc(i.op) && is_new(i.cop);
  if (!t2_new && !bc_new) fail(ctx + " " + hex(w) + ": v7-rejected word decodes to " + ins_str(i));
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
  const NewOp* nw = new_by_op(fo);
  const bool c3 = is_compute3(fo);
  const bool dm_i = fo == Op::dm_load || fo == Op::dm_store;
  const bool mf = is_mf(fo);
  const bool rn_used = (c3 && fo != Op::comp_f32) || dm_i || fo == Op::dm_load_abs || fo == Op::dm_store_abs ||
                       fo == Op::load_imm || mf || (nw && (nw->uses & 1));
  const bool rx_used = c3 || mf || o == Op::do_lce_r || nw;
  const bool ry_used = (c3 && fo != Op::pass_f32) || mf || (nw && (nw->uses & 4));
  const bool ra_used = is_v4_compute(fo);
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
    const std::string where = "cases_v8.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 18 fields"); continue; }
    if (f[kCols - 1].size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{n, 0, f[1], Instruction{}, f[kCols - 1].find("v0.7 regression") != std::string::npos};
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
  // Duplicate words (sorted check).
  std::vector<std::uint64_t> ws;
  for (const auto& r : rows) ws.push_back(r.word);
  std::sort(ws.begin(), ws.end());
  for (std::size_t k = 1; k < ws.size(); ++k)
    if (ws[k] == ws[k - 1]) fail("cases_v8.tsv: duplicate word " + hex(ws[k]));
  return true;
}

std::uint64_t t2(unsigned code, std::uint64_t f) { return (std::uint64_t{0x01} << 40) | (std::uint64_t{code} << 33) | f; }
std::uint64_t field(unsigned opc, unsigned rn, unsigned rx, unsigned ry) {
  return (std::uint64_t{opc} << 12) | (rn << 8) | (rx << 4) | ry;
}

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  int standalone[22] = {}, as_cop[22] = {};
  bool cond_seen[22][7] = {}, kind_seen[22][3] = {}, else_seen[22][2] = {};
  bool reg_seen[3][16] = {};
  int regression_ok = 0;
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (r.regression) ++regression_ok;
    const std::string ctx = "cases_v8.tsv:" + std::to_string(r.line);
    const Op fo = is_bc(o) ? r.ins.cop : o;
    if (is_new(fo)) {
      const int k = static_cast<int>(fo) - kFirstNew;
      if (is_bc(o)) {
        ++as_cop[k];
        kind_seen[k][o == Op::rts ? 0 : o == Op::jump_pc6 ? 1 : 2] = true;
        else_seen[k][r.ins.else_compute ? 1 : 0] = true;
      } else {
        ++standalone[k];
        cond_seen[k][static_cast<int>(r.ins.cond)] = true;
      }
      const NewOp* n = new_by_op(fo);
      if (n->uses & 1) reg_seen[0][r.ins.rn] = true;
      reg_seen[1][r.ins.rx] = true;
      if (n->uses & 4) reg_seen[2][r.ins.ry] = true;
    }
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v7(r.word, ctx);
  }
  for (int k = 0; k < kFirstNew; ++k) {
    const Op o = static_cast<Op>(k);
    const int need = o == Op::nop ? 1 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int k = 0; k < 22; ++k) {
    const std::string nm = kOpNames[kFirstNew + k];
    if (standalone[k] < 11) fail("fewer than 11 standalone rows for " + nm);
    if (as_cop[k] < 6) fail("fewer than 6 cop rows for " + nm);
    for (int c = 0; c < 7; ++c) if (!cond_seen[k][c]) fail(nm + ": standalone condition missing: " + kCondNames[c]);
    for (int t = 0; t < 3; ++t) if (!kind_seen[k][t]) fail(nm + ": not seen as cop of every branch kind");
    for (int e = 0; e < 2; ++e) if (!else_seen[k][e]) fail(nm + ": cop without and with ELSE both needed");
  }
  for (int f = 0; f < 3; ++f)
    for (int v = 0; v < 16; ++v)
      if (!reg_seen[f][v]) fail("register value " + std::to_string(v) + " missing in field " + "nxy"[f]);
  if (regression_ok < 343) fail("fewer than 343 v0.7 regression ok rows");
  std::printf("decoder.v8.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf(" (v0.7 regression ok rows %d)\n", regression_ok);
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0, new_unsup = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    if (!r.regression && e == Error::unsupported) ++new_unsup;
    const std::string ctx = "cases_v8.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v7(r.word, ctx);
  }
  if (unsup < 800) fail("need at least 800 unsupported rows");
  if (new_unsup < 400) fail("need at least 400 new unsupported rows");
  if (bad < 20) fail("need at least 20 bad_word rows");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  // Every CU=00 opcode that is neither v0.3 nor v0.8, every register
  // combination, under TRUE and LE: unsupported (Type 2 and RTS cop).
  // 19-16 = 1111 (opcodes 0xf0-0xff) is the float dual add/subtract field
  // (v0.4 addsub_f32, TR B-98), covered by the oracle sweeps instead.
  long n_opc = 0;
  for (unsigned opc = 0; opc < 0xf0; ++opc) {
    if (new_by_opcode(opc) || is_v3_alu(opc)) continue;
    for (unsigned regs = 0; regs < 4096; ++regs) {
      const std::uint64_t f = (std::uint64_t{opc} << 12) | regs;
      expect(t2(31, f), err(Error::unsupported), "non-scope opcode");
      expect(t2(2, f), err(Error::unsupported), "non-scope opcode LE");
      if (f != 0) {  // an all-zero field is RTS without compute
        expect((std::uint64_t{0x0a} << 40) | (std::uint64_t{31} << 33) | f, err(Error::unsupported), "non-scope RTS cop");
        ++n_opc;
      }
      n_opc += 2;
    }
  }
  // Unused register fields: every non-zero value, every in-set condition.
  long n_unused = 0;
  for (const auto& nw : kNew) {
    for (unsigned c = 0; c < 7; ++c)
      for (unsigned v = 1; v < 16; ++v)
        for (unsigned a = 0; a < 16; a += 5) {
          std::uint64_t f = 0;
          if (nw.uses == 6) f = field(nw.opcode, v, a, 15 - a);      // COMP: RN != 0
          else if (nw.uses == 3) f = field(nw.opcode, a, 15 - a, v);  // one operand: RY != 0
          else continue;
          expect(t2(kCondCode[c], f), err(Error::unsupported), std::string("unused field ") + kOpNames[static_cast<int>(nw.op)]);
          ++n_unused;
        }
  }
  // Every out-of-set COND code with every new op.
  long n_cond = 0;
  for (const auto& nw : kNew)
    for (unsigned code = 0; code < 32; ++code) {
      bool in = false;
      for (unsigned c : kCondCode) in = in || c == code;
      if (in) continue;
      expect(t2(code, field(nw.opcode, (nw.uses & 1) ? 3 : 0, 4, (nw.uses & 4) ? 5 : 0)), err(Error::unsupported), "cond code");
      ++n_cond;
    }
  std::printf("decoder.v8.invalid: %d unsupported rows (%d new), %d bad_word rows; %ld non-scope opcode words, "
              "%ld unused-field words, %ld cond words\n", unsup, new_unsup, bad, n_opc, n_unused, n_cond);
}

void run_sweep(const std::vector<Row>& rows) {
  // 1) Single-bit flips of every positive word against the oracle.
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    for (unsigned bit = 0; bit < 48; ++bit)
      expect_oracle(r.word ^ (std::uint64_t{1} << bit),
                    "flip bit " + std::to_string(bit) + " of cases_v8.tsv:" + std::to_string(r.line));
  }
  // 2) Every new op x every COND code x every register combination (Type 2),
  //    with an explicit expectation built from this file's table.
  long ok2 = 0;
  for (const auto& nw : kNew)
    for (unsigned code = 0; code < 32; ++code) {
      int ci = -1;
      for (int c = 0; c < 7; ++c) if (kCondCode[c] == code) ci = c;
      for (unsigned regs = 0; regs < 4096; ++regs) {
        const unsigned rn = regs >> 8, rx = (regs >> 4) & 15, ry = regs & 15;
        const std::uint64_t w = t2(code, field(nw.opcode, rn, rx, ry));
        const bool unused_nz = (!(nw.uses & 1) && rn) || (!(nw.uses & 4) && ry);
        Decoded want = err(Error::unsupported);
        if (ci >= 0 && !unused_nz) {
          Instruction i{};
          i.op = nw.op;
          i.cond = static_cast<Cond>(ci);
          i.rn = (nw.uses & 1) ? rn : 0;
          i.rx = rx;
          i.ry = (nw.uses & 4) ? ry : 0;
          want = {Error::ok, i};
          ++ok2;
        }
        ++g_checks;
        if (!same(lab::v8::decode(w), want)) expect(w, want, "op x cond x regs");
      }
    }
  // 1 + 7 * (4096 for two-operand, 256 for one-operand and COMP): 14 two-op ops, 8 others.
  if (ok2 != 7 * (14 * 4096 + 8 * 256)) fail("op x cond x regs accepted " + std::to_string(ok2));
  // 3) Every compute field (2^23) against the oracle: Type 2 under TRUE, LT
  //    and an out-of-set code; Type 9 / Type 11 under several control bits.
  long accepted = 0;
  const std::uint64_t heads[] = {
      t2(31, 0), t2(1, 0), t2(3, 0),
      (0x09ULL << 40) | (31ULL << 33) | (5ULL << 27),                           // JUMP (PC,5)
      (0x09ULL << 40) | (1ULL << 39) | (18ULL << 33) | (63ULL << 27) | (1ULL << 26) | (1ULL << 25),  // IF GT CALL (DB), ELSE
      (0x09ULL << 40) | (0ULL << 33) | (1ULL << 27),                            // IF EQ JUMP, no ELSE (rejected with cop)
      (0x0aULL << 40) | (31ULL << 33) | (1ULL << 26),                           // RTS (DB)
      (0x0aULL << 40) | (16ULL << 33) | (1ULL << 25),                           // IF NE RTS, ELSE
  };
  for (std::uint64_t h : heads)
    for (std::uint64_t f = 0; f < (1u << 23); ++f) {
      const std::uint64_t w = h | f;
      const Decoded want = oracle(w);
      if (want.error == Error::ok) ++accepted;
      ++g_checks;
      if (!same(lab::v8::decode(w), want)) expect(w, want, "compute field sweep");
    }
  // 4) Random words biased to Types 2/9/11 with a new opcode (seed 0x8008).
  std::mt19937_64 rng(0x8008);
  long racc = 0;
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    const int k = it % 4;
    if (k != 3) {
      static const std::uint64_t tops[3] = {0x01, 0x09, 0x0a};
      static const std::uint64_t masks[3] = {0xffff800000ULL, 0x3e06000000ULL, 0x3ffe000000ULL};
      const NewOp& nw = kNew[rng() % 22];
      std::uint64_t ctl = w & masks[rng() % 3];
      if (rng() & 1) ctl = (ctl & ~0x3e00000000ULL) | (std::uint64_t{kCondCode[rng() % 7]} << 33);
      std::uint64_t regs = w & 0xfff;
      if (rng() & 1) {
        if (!(nw.uses & 1)) regs &= 0x0ff;
        if (!(nw.uses & 4)) regs &= 0xff0;
      }
      w = (tops[k] << 40) | ctl | (std::uint64_t{nw.opcode} << 12) | regs;
    }
    if (it % 5 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++racc;
    ++g_checks;
    if (!same(lab::v8::decode(w), want)) expect(w, want, "random seed 0x8008 iter " + std::to_string(it));
  }
  std::printf("decoder.v8.sweep: op x cond x regs %ld accepted; compute field sweep %ld accepted; random seed 0x8008 "
              "%ld of %d accepted\n", ok2, accepted, racc, kNIter);
  if (accepted == 0 || racc < kNIter / 20) fail("sweeps accepted too few words to be meaningful");
}

// v0.7 regression: every TSV word; every top byte x bits 39-24 (2^24) with
// three low fields; every Type 2 compute field under TRUE and GE; Type 9 / 11
// control bits x fields; random words (seed 0x70008).
void run_v7_equiv(const std::vector<Row>& rows) {
  for (const auto& r : rows) check_v7(r.word, "cases_v8.tsv:" + std::to_string(r.line));
  for (std::uint64_t top = 0; top < 256; ++top)
    for (std::uint64_t v = 0; v < (1u << 16); ++v)
      for (std::uint64_t lo : {0x000000u, 0x7fffffu, 0x0021a5u})
        check_v7((top << 40) | (v << 24) | lo, "top x 39-24");
  for (std::uint64_t cond : {31u, 17u})
    for (std::uint64_t f = 0; f < (1u << 23); ++f) check_v7(0x010000000000ULL | (cond << 33) | f, "type2 compute field");
  for (std::uint64_t top : {0x09u, 0x0au})
    for (std::uint64_t v = 0; v < (1u << 17); ++v)
      for (std::uint64_t f : {0x000000u, 0x130123u, 0x58e41bu, 0x0f6612u, 0x002123u, 0x0e1abcu, 0x0a2120u, 0x00a045u})
        check_v7((top << 40) | (v << 23) | f, "type9/11 control bits");
  const long same_det = g_v7_same, only_det = g_v8_only;
  std::mt19937_64 rng(0x70008);
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) check_v7(rng() & 0xffffffffffffULL, "random seed 0x70008 iter " + std::to_string(it));
  std::printf("decoder.v8.v7_equiv: deterministic part %ld words as v7, %ld v0.8-only accepted; random seed 0x70008 "
              "%ld as v7, %ld v0.8-only accepted\n", same_det, only_det, g_v7_same - same_det, g_v8_only - only_det);
  if (only_det == 0) fail("v7_equiv: no v0.8-only words accepted in the deterministic part");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v7_equiv> cases_v8.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v7_equiv") run_v7_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
