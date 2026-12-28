// decoder.v11.valid / decoder.v11.invalid / decoder.v11.sweep / decoder.v11.v10_equiv (contract v0.11)
//
// Usage: decoder_v11_test <valid|invalid|sweep|v10_equiv> <path/to/cases_v11.tsv>
//
// Table tests use decoder/cases_v11.tsv (hand-specified rows, decoder/FIELDS_V11.md,
// plus every cases_v10.tsv row as a regression row).
// The independent oracle in this file works by re-encoding: for a word, the
// candidate MODE1 store is read off the field positions (TR A-63 Type 14,
// A-66 Type 15), then this file's own encoder builds the canonical word for it
// (G = 0, D = 1, UREG = 0x7B from Table A-9, p. A-26). The word is a v0.11
// form iff the two are equal. Every other word must decode exactly as
// lab::v10::decode does, error included (lifted to v0.11 types);
// lab::v10::decode has its own oracle in decoder_v10_test.cpp.
// No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v10.hpp"
#include "lab/contract_v11.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <optional>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v11::Cond;
using lab::v11::Dag;
using lab::v11::Decoded;
using lab::v11::Error;
using lab::v11::Instruction;
using lab::v11::Op;
using U = std::uint64_t;

constexpr int kOps = 91;
constexpr int kFirstNew = static_cast<int>(Op::mode1_store_abs);  // 89

int g_failures = 0;
long g_checks = 0;

void fail(const std::string& msg) {
  ++g_failures;
  if (g_failures <= 50) std::fprintf(stderr, "FAIL: %s\n", msg.c_str());
}

std::string hex(U w) {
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
    "btst_i", "fdep_i", "fdep_se_i", "or_fdep_i", "or_fdep_se_i", "fext_i", "fext_se_i",
    "mode1_store_abs", "mode1_store"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};
const char* const kDagNames[5] = {"none", "i", "m", "l", "b"};

bool is_new(Op o) { return static_cast<int>(o) >= kFirstNew; }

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

// v0.10 decode -> v0.11 shape (op/cond/dag/error enumerators coincide by contract).
Decoded lift(const lab::v10::Decoded& d) {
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
// This file's encoder for the two v0.11 forms (field positions written out
// from the TR renders, independently of decode_v11.cpp).
constexpr U kMode1 = 0x7B;  // Table A-9 (A-26): bits 7-4 = 0111, bits 3-0 = 1011

// Type 14 (A-63): 000 | 100 | G | D | UREG(8) | ADDR(32)
U w14(U g, U d, U ureg, U addr) { return (U{0} << 45) | (U{4} << 42) | (g << 41) | (d << 40) | (ureg << 32) | addr; }
// Type 15 (A-66): 101 | G | I(3) | D | UREG(8) | DATA(32)
U w15(U g, U i, U d, U ureg, U data) {
  return (U{5} << 45) | (g << 44) | (i << 41) | (d << 40) | (ureg << 32) | data;
}

U encode(const Instruction& i) {
  if (i.op == Op::mode1_store_abs) return w14(0, 1, kMode1, i.imm);
  return w15(0, i.ireg, 1, kMode1, i.imm);
}

std::optional<Instruction> candidate(U w) {
  Instruction i{};
  if ((w >> 45) == 5) {
    i.op = Op::mode1_store;
    i.ireg = static_cast<unsigned>((w >> 41) & 7);
  } else if ((w >> 42) == 4) {
    i.op = Op::mode1_store_abs;
  } else {
    return std::nullopt;
  }
  i.imm = static_cast<std::uint32_t>(w & 0xffffffffULL);
  return i;
}

std::optional<Instruction> v11_form(U w) {
  auto c = candidate(w);
  if (c && encode(*c) == w) return c;
  return std::nullopt;
}

Decoded oracle(U w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  if (auto c = v11_form(w)) return {Error::ok, *c};
  return lift(lab::v10::decode(w));
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(U w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v11::decode(w);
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
  if (!same(lab::v11::decode(w), want)) expect(w, want, ctx);
}

// v0.10 regression rule: outside the v0.11 forms, v11 == v10 exactly (errors
// included); inside them v10 must return `unsupported` and v11 the oracle's
// instruction.
long g_v10_same = 0, g_v11_only = 0;
void check_v10(U w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = lift(lab::v10::decode(w));
  const Decoded b = lab::v11::decode(w);
  const auto f = (w >> 48) ? std::nullopt : v11_form(w);
  if (!f) {
    ++g_v10_same;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v11 differs from v10 outside the v0.11 forms");
    return;
  }
  ++g_v11_only;
  if (a.error != Error::unsupported || a.instruction) fail(ctx + " " + hex(w) + ": v10 does not reject a v0.11-form word");
  if (!same(b, Decoded{Error::ok, *f})) fail(ctx + " " + hex(w) + ": v0.11-form word not decoded as expected");
}

// ---------------------------------------------------------------------------
// TSV: the cases_v10.tsv layout.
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

bool parse_any(const std::string& s, unsigned& v) {
  v = 0;
  if (s == "-") return true;
  if (s.empty() || s.size() > 2 || (s.size() == 2 && s[0] == '0')) return false;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<unsigned>(c - '0');
  }
  return v <= 15;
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
  if (is_new(r.ins.cop)) return false;  // never a cop
  U imm = 0;
  if (is_new(r.ins.op)) {
    // Strict: v0.11 field usage (contract_v11.hpp).
    if (r.ins.cond != Cond::always || r.ins.cop != Op::nop || r.ins.else_compute || r.ins.delayed ||
        r.ins.dag != Dag::none)
      return false;
    for (int k : {4, 5, 6, 10, 11, 12, 13, 16, 17}) if (f[static_cast<std::size_t>(k)] != "-") return false;
    if (r.ins.op == Op::mode1_store) {
      if (f[7].size() != 1 || f[7][0] < '0' || f[7][0] > '7') return false;
      r.ins.ireg = static_cast<unsigned>(f[7][0] - '0');
    } else if (f[7] != "-") {
      return false;
    }
    if (!parse_hex(f[8], 8, imm)) return false;
    r.ins.imm = static_cast<std::uint32_t>(imm);
    return true;
  }
  // v0.10 op: fields as written (the v10 test owns their rules).
  unsigned* regs[] = {&r.ins.rn, &r.ins.rx, &r.ins.ry, &r.ins.ireg, nullptr, nullptr, &r.ins.ra, &r.ins.rs, &r.ins.rxa,
                      &r.ins.rya};
  for (std::size_t k = 0; k < 10; ++k)
    if (regs[k] && !parse_any(f[4 + k], *regs[k])) return false;
  if (!parse_any(f[17], r.ins.mreg)) return false;
  U count = 0;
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
    const std::string where = "cases_v11.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 20 fields"); continue; }
    const std::string& cm = f[kCols - 1];
    if (cm.size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{n, 0, f[1], Instruction{}, cm.rfind("v0.10 regression", 0) == 0};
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
    if (ws[k] == ws[k - 1]) fail("cases_v11.tsv: duplicate word " + hex(ws[k]));
  return true;
}

// Expected result of a Type 14 / Type 15 word built from explicit fields:
// a MODE1 store iff G = 0, D = 1, UREG = 0x7B; otherwise exactly v10's result.
Decoded expect_t14(U g, U d, U ureg, U addr) {
  const U w = w14(g, d, ureg, addr);
  if (g == 0 && d == 1 && ureg == 0x7B) {
    Instruction i{};
    i.op = Op::mode1_store_abs;
    i.imm = static_cast<std::uint32_t>(addr);
    return {Error::ok, i};
  }
  return lift(lab::v10::decode(w));
}
Decoded expect_t15(U g, U ir, U d, U ureg, U data) {
  const U w = w15(g, ir, d, ureg, data);
  if (g == 0 && d == 1 && ureg == 0x7B) {
    Instruction i{};
    i.op = Op::mode1_store;
    i.ireg = static_cast<unsigned>(ir);
    i.imm = static_cast<std::uint32_t>(data);
    return {Error::ok, i};
  }
  return lift(lab::v10::decode(w));
}

const U kLow[] = {0x0, 0x1, 0xC106, 0x7fffffff, 0x80000000, 0xffffffff, 0x0000003f, 0xa5a5a5a5};

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& rows) {
  int counts[kOps] = {};
  bool ireg_seen[8] = {};
  int imm_seen[2][6] = {};
  int regression_ok = 0;
  bool fixture_abs = false, fixture_ind = false;
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    const Op o = r.ins.op;
    ++counts[static_cast<int>(o)];
    if (r.regression) ++regression_ok;
    const std::string ctx = "cases_v11.tsv:" + std::to_string(r.line);
    if (is_new(o)) {
      if (r.regression) fail(ctx + ": v0.10 regression row holds a v0.11 form");
      if (encode(r.ins) != r.word) fail(ctx + ": TSV fields do not re-encode to the word");
      const int k = static_cast<int>(o) - kFirstNew;
      const std::uint32_t v = r.ins.imm;
      imm_seen[k][0] += v == 0;
      imm_seen[k][1] += v == 1;
      imm_seen[k][2] += v == 0x7fffffffu;
      imm_seen[k][3] += v == 0x80000000u;
      imm_seen[k][4] += v == 0xffffffffu;
      imm_seen[k][5] += v == 0xC106u;
      if (o == Op::mode1_store) ireg_seen[r.ins.ireg] = true;
      fixture_abs |= r.word == 0x117b0000c106ULL;
      fixture_ind |= r.word == 0xaf7b0000c106ULL;
    }
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
    check_v10(r.word, ctx);
  }
  for (int k = 0; k < kFirstNew; ++k) {
    const int need = static_cast<Op>(k) == Op::nop ? 1 : 3;
    if (counts[k] < need) fail(std::string("too few v0.10 regression rows for ") + kOpNames[k]);
  }
  for (int k = 0; k < 2; ++k) {
    if (counts[kFirstNew + k] < 16) fail(std::string("fewer than 16 rows for ") + kOpNames[kFirstNew + k]);
    for (int v = 0; v < 6; ++v)
      if (imm_seen[k][v] == 0) fail(std::string(kOpNames[kFirstNew + k]) + ": imm boundary " + std::to_string(v) + " missing");
  }
  for (int i = 0; i < 8; ++i) if (!ireg_seen[i]) fail("mode1_store: I" + std::to_string(i) + " missing");
  if (!fixture_abs || !fixture_ind) fail("the two g21k fixture texts are not both present");
  if (regression_ok < 1700) fail("fewer than 1700 v0.10 regression ok rows");
  std::printf("decoder.v11.valid: mode1_store_abs=%d mode1_store=%d (v0.10 regression ok rows %d)\n",
              counts[kFirstNew], counts[kFirstNew + 1], regression_ok);
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0, new_unsup = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    if (!r.regression && e == Error::unsupported) ++new_unsup;
    const std::string ctx = "cases_v11.tsv:" + std::to_string(r.line);
    expect(r.word, err(e), ctx);
    if (!same(oracle(r.word), err(e))) fail(ctx + ": oracle disagrees with TSV");
    check_v10(r.word, ctx);
  }
  if (unsup < 3000) fail("need at least 3000 unsupported rows");
  if (new_unsup < 400) fail("need at least 400 new unsupported rows");
  if (bad < 80) fail("need at least 80 bad_word rows");
  std::vector<U> bases{0, 0xffffffffffffULL, 0x117b0000c106ULL, 0xaf7b0000c106ULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (U{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  const Decoded unsupported = err(Error::unsupported);
  long n = 0;
  // Loads into MODE1 and PM forms, Types 14 / 15, every I.
  for (U lo : kLow) {
    expect(w14(0, 0, 0x7B, lo), unsupported, "T14 MODE1 load");
    expect(w14(1, 0, 0x7B, lo), unsupported, "T14 MODE1 PM load");
    expect(w14(1, 1, 0x7B, lo), unsupported, "T14 MODE1 PM store");
    n += 3;
    for (U i = 0; i < 8; ++i) {
      expect(w15(0, i, 0, 0x7B, lo), unsupported, "T15 MODE1 load");
      expect(w15(1, i, 0, 0x7B, lo), unsupported, "T15 MODE1 PM load");
      expect(w15(1, i, 1, 0x7B, lo), unsupported, "T15 MODE1 PM store");
      n += 3;
    }
  }
  // Neighbouring system registers stay unsupported in every G / D / I.
  for (U u : {U{0x79}, U{0x7A}, U{0x7C}}) {
    for (U lo : kLow) {
      for (U g = 0; g < 2; ++g)
        for (U d = 0; d < 2; ++d) {
          expect(w14(g, d, u, lo), unsupported, "T14 neighbour ureg");
          ++n;
          for (U i = 0; i < 8; ++i) { expect(w15(g, i, d, u, lo), unsupported, "T15 neighbour ureg"); ++n; }
        }
    }
  }
  // Type 3 (A-34): UREG 30-23 = MODE1, every U, I, M, G, D and a few COND.
  for (U u = 0; u < 2; ++u)
    for (U i = 0; i < 8; ++i)
      for (U m = 0; m < 8; ++m)
        for (U g = 0; g < 2; ++g)
          for (U d = 0; d < 2; ++d)
            for (U c : {U{31}, U{0}, U{18}}) {
              const U w = (U{2} << 45) | (u << 44) | (i << 41) | (m << 38) | (c << 33) | (g << 32) | (d << 31) |
                          (U{0x7B} << 23);
              expect(w, unsupported, "T3 MODE1");
              ++n;
            }
  // Type 5 (A-37): MODE1 as source or destination, every other ureg, every COND.
  for (U other = 0; other < 256; ++other)
    for (U c : {U{31}, U{0}, U{17}}) {
      expect((U{7} << 44) | (U{0x7B} << 36) | (c << 31) | (other << 23), unsupported, "T5 MODE1 src");
      expect((U{7} << 44) | (other << 36) | (c << 31) | (U{0x7B} << 23), unsupported, "T5 MODE1 dst");
      n += 2;
    }
  // Type 17 (A-69): MODE1 = <data32>.
  for (U lo : kLow) { expect((U{0x0F} << 40) | (U{0x7B} << 32) | lo, unsupported, "T17 MODE1"); ++n; }
  std::printf("decoder.v11.invalid: %d unsupported rows (%d new), %d bad_word rows; %ld explicit exclusion words\n",
              unsup, new_unsup, bad, n);
}

void run_sweep(const std::vector<Row>& rows) {
  // 1) Single-bit flips of every positive word against the oracle.
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    for (unsigned bit = 0; bit < 48; ++bit)
      expect_oracle(r.word ^ (U{1} << bit),
                    "flip bit " + std::to_string(bit) + " of cases_v11.tsv:" + std::to_string(r.line));
  }
  // 2) Field sweep with explicit expectations: Type 14 every G x D x UREG,
  //    Type 15 every G x I x D x UREG, times 8 low words.
  long acc14 = 0, acc15 = 0;
  for (U lo : kLow)
    for (U ureg = 0; ureg < 256; ++ureg)
      for (U g = 0; g < 2; ++g)
        for (U d = 0; d < 2; ++d) {
          const Decoded e14 = expect_t14(g, d, ureg, lo);
          if (e14.instruction && e14.instruction->op == Op::mode1_store_abs) ++acc14;
          expect(w14(g, d, ureg, lo), e14, "T14 field sweep");
          for (U i = 0; i < 8; ++i) {
            const Decoded e15 = expect_t15(g, i, d, ureg, lo);
            if (e15.instruction && e15.instruction->op == Op::mode1_store) ++acc15;
            expect(w15(g, i, d, ureg, lo), e15, "T15 field sweep");
          }
        }
  if (acc14 != 8 || acc15 != 64) fail("field sweep: MODE1 stores " + std::to_string(acc14) + "/" + std::to_string(acc15));
  // 3) Every value of bits 47-32 (2^16) x 8 low words, against the oracle:
  //    exactly 9 MODE1-store words per low word (1 Type 14, 8 Type 15).
  long acc = 0;
  for (U hi = 0; hi < (U{1} << 16); ++hi)
    for (U lo : kLow) {
      const U w = (hi << 32) | lo;
      if (v11_form(w)) ++acc;
      expect_oracle(w, "47-32 sweep");
    }
  if (acc != 9 * 8) fail("47-32 sweep: v0.11 forms " + std::to_string(acc));
  // 4) Random words biased to Types 14 / 15 with UREG near MODE1 (seed 0x11011).
  std::mt19937_64 rng(0x11011);
  long racc = 0;
  constexpr int kNIter = 3000000;
  for (int it = 0; it < kNIter; ++it) {
    U w = rng() & 0xffffffffffffULL;
    const U r = rng();
    switch (it % 4) {
      case 0: w = (w & ((U{1} << 42) - 1)) | (U{4} << 42); break;   // Type 14 head
      case 1: w = (w & ((U{1} << 45) - 1)) | (U{5} << 45); break;   // Type 15 head
      default: break;
    }
    if (it % 4 < 2) {
      if (r & 1) w = (w & ~(U{0xff} << 32)) | (U{(r & 8) ? 0x7B : 0x78 + ((r >> 4) & 7)} << 32);  // 0x78-0x7F
      if (r & 2) w &= ~(it % 4 == 0 ? U{1} << 41 : U{1} << 44);                  // G = 0
      if (r & 4) w |= U{1} << 40;                                                // D = 1
    }
    if (it % 9 == 0) w ^= U{1} << (rng() % 48);
    const Decoded want = oracle(w);
    if (want.error == Error::ok && is_new(want.instruction->op)) ++racc;
    ++g_checks;
    if (!same(lab::v11::decode(w), want)) expect(w, want, "random seed 0x11011 iter " + std::to_string(it));
  }
  std::printf("decoder.v11.sweep: field sweep %ld/%ld, 47-32 sweep %ld v0.11 forms; random seed 0x11011 %ld of %d "
              "are MODE1 stores\n", acc14, acc15, acc, racc, kNIter);
  if (racc < kNIter / 50) fail("random sweep hit too few MODE1 stores to be meaningful");
}

// v0.10 regression: every TSV word (all of cases_v10.tsv is included);
// every 47-32 (2^16) x 6 low words; random words, half with UREG = MODE1
// (seed 0x100011).
void run_v10_equiv(const std::vector<Row>& rows) {
  int reg = 0;
  for (const auto& r : rows) {
    check_v10(r.word, "cases_v11.tsv:" + std::to_string(r.line));
    reg += r.regression;
  }
  if (reg < 4651) fail("not every cases_v10.tsv row is present as a regression row");
  for (U hi = 0; hi < (U{1} << 16); ++hi)
    for (U lo : {U{0x00000000}, U{0x00ffffff}, U{0x013e0020}, U{0xff800000}, U{0x00200315}, U{0x0001fd01}})
      check_v10((hi << 32) | lo, "47-32 x low");
  const long same_det = g_v10_same, only_det = g_v11_only;
  std::mt19937_64 rng(0x100011);
  constexpr int kNIter = 4000000;
  for (int it = 0; it < kNIter; ++it) {
    U w = rng() & 0xffffffffffffULL;
    if (it % 2) w = (w & ~(U{0xff} << 32)) | (U{0x7B} << 32);
    check_v10(w, "random seed 0x100011 iter " + std::to_string(it));
  }
  std::printf("decoder.v11.v10_equiv: deterministic part %ld words as v10, %ld v0.11-form words; random seed 0x100011 "
              "%ld as v10, %ld v0.11-form words\n", same_det, only_det, g_v10_same - same_det, g_v11_only - only_det);
  if (only_det == 0 || g_v11_only == only_det) fail("v10_equiv: no v0.11-form words reached");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v10_equiv> cases_v11.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else if (mode == "v10_equiv") run_v10_equiv(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
