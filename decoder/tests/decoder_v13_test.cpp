// decoder.v13.valid / .invalid / .sweep / .v11_equiv / .fixtures (contract v0.13, D-042)
//
// Usage: decoder_v13_test <mode> <cases_v13.tsv> <cases_v11.tsv> <probe_ext fixture dir>
//
// cases_v13.tsv holds the new rows only (decoder/FIELDS_V13.md); every cases_v11.tsv row is a
// regression row (v13 must give the v11 row's result).
//
// Oracle (independent of decode_v13.cpp, which substitutes COND = TRUE and asks lab::v11::decode):
//   * B2 Type 7 and B4 Type 13: this file reads a candidate off the TR field positions and
//     re-encodes it with its own encoder; the word is a v0.13 form iff the two are equal.
//   * B3 Type 3 with a condition: the same re-encoding (U = 1, G = 0, R0-R15, COMPUTE = 0).
//   * B1 Type 9 with a condition and a cop: the control bits are re-encoded here; the cop is
//     taken from lab::v11::decode of the ELSE form of the same word (E = 1, same condition),
//     which v0.11 accepts for exactly the in-scope cops (DOMAIN_V6 §2). A different v0.11 path
//     from the one decode_v13.cpp uses.
//   * every other word: lab::v11::decode, lifted (that decoder has its own tests).
// The fixtures mode checks against the asm21k words and the g21k lane's field columns
// (research/g21k/fixtures/probe_ext_*.tsv), which do not come from this lane.
// No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v11.hpp"
#include "lab/contract_v13.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <map>
#include <optional>
#include <random>
#include <set>
#include <string>
#include <vector>

namespace {

using lab::v13::Cond;
using lab::v13::Dag;
using lab::v13::Decoded;
using lab::v13::Error;
using lab::v13::Instruction;
using lab::v13::Op;
using U = std::uint64_t;

constexpr int kOps = 93;
constexpr int kFirstNew = static_cast<int>(Op::modify);  // 91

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
    "mode1_store_abs", "mode1_store", "modify", "do_until"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};
const char* const kDagNames[5] = {"none", "i", "m", "l", "b"};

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

// v0.11 decode -> v0.13 shape (Op values 0-90 coincide; Cond/Error/Dag are the same types).
Decoded lift(const lab::v11::Decoded& d) {
  if (!d.instruction) return {d.error, std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = a.cond;
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  b.cop = static_cast<Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute;
  b.count = a.count;
  b.mreg = a.mreg;
  b.dag = a.dag;
  return {d.error, b};
}
Decoded v11(U w) { return lift(lab::v11::decode(w)); }

// ---------------------------------------------------------------------------
// This file's field positions (TR renders, written out independently of decode_v13.cpp).
// COND / TERM codes: UM Table 3-4 (pp. 3-13..3-15), TR Table A-2 (A-13/A-14).
constexpr U kTrue = 31;
const U kSixCodes[6] = {0, 1, 2, 16, 17, 18};
std::optional<Cond> six(U code) {
  switch (code) {
    case 0: return Cond::eq;
    case 1: return Cond::lt;
    case 2: return Cond::le;
    case 16: return Cond::ne;
    case 17: return Cond::ge;
    case 18: return Cond::gt;
    default: return std::nullopt;
  }
}
U code_of(Cond c) {
  switch (c) {
    case Cond::eq: return 0;
    case Cond::lt: return 1;
    case Cond::le: return 2;
    case Cond::ne: return 16;
    case Cond::ge: return 17;
    case Cond::gt: return 18;
    default: return kTrue;
  }
}

// Type 7 (A-42): 000 | 00100 | blank 39 | G 38 | COND 37-33 | I 32-30 | M 29-27 | blank 26-23 | COMPUTE 22-0
U w7(U b39, U g, U cond, U i, U m, U blank, U comp) {
  return (U{0x04} << 40) | (b39 << 39) | (g << 38) | (cond << 33) | (i << 30) | (m << 27) | (blank << 23) | comp;
}
// Type 13 (A-60): 000 | 01110 | blank 39-38 | TERM 37-33 | blank 32-24 | RELADDR 23-0
U w13(U hi, U term, U mid, U rel) { return (U{0x0E} << 40) | (hi << 38) | (term << 33) | (mid << 24) | rel; }
// Type 3 (A-34): 010 | U 44 | I 43-41 | M 40-38 | COND 37-33 | G 32 | D 31 | UREG 30-23 | COMPUTE 22-0
U w3(U u, U i, U m, U cond, U g, U d, U ureg, U comp) {
  return (U{2} << 45) | (u << 44) | (i << 41) | (m << 38) | (cond << 33) | (g << 32) | (d << 31) | (ureg << 23) | comp;
}
// Type 4 (A-36): 011 | 0 | I 43-41 | G 40 | D 39 | U 38 | COND 37-33 | DATA 32-27 | DREG 26-23 | COMPUTE
U w4(U i, U g, U d, U u, U cond, U data, U dreg) {
  return (U{3} << 45) | (i << 41) | (g << 40) | (d << 39) | (u << 38) | (cond << 33) | (data << 27) | (dreg << 23);
}
// Type 9 PC-relative (A-50): 00001001 | B 39 | A 38 | COND 37-33 | RELADDR 32-27 | J 26 | E 25 | CI 24 | 23 | COMPUTE
U w9(U bb, U a, U cond, U rel, U j, U e, U ci, U b23, U comp) {
  return (U{0x09} << 40) | (bb << 39) | (a << 38) | (cond << 33) | (rel << 27) | (j << 26) | (e << 25) | (ci << 24) |
         (b23 << 23) | comp;
}
// Type 11 RTS (A-56): 00001010 | 39-38 | COND | 32-27 | J 26 | E 25 | LR 24 | 23 | COMPUTE
U w11(U cond, U j, U e, U comp) { return (U{0x0A} << 40) | (cond << 33) | (j << 26) | (e << 25) | comp; }

U encode_new(const Instruction& i) {
  switch (i.op) {
    case Op::modify: return w7(0, 0, kTrue, i.ireg, i.mreg, 0, 0);
    case Op::do_until: return w13(0, code_of(i.cond), 0, i.imm);
    case Op::dm_load_post: return w3(1, i.ireg, i.mreg, code_of(i.cond), 0, 0, i.rn, 0);
    case Op::dm_store_post: return w3(1, i.ireg, i.mreg, code_of(i.cond), 0, 1, i.rn, 0);
    default: return ~U{0};
  }
}

// The v0.13-only forms (words v0.11 rejects that v0.13 accepts).
std::optional<Instruction> v13_form(U w) {
  if ((w >> 48) != 0) return std::nullopt;
  const U head = w >> 40;
  Instruction c{};
  if (head == 0x04) {
    c.op = Op::modify;
    c.ireg = static_cast<unsigned>((w >> 30) & 7);
    c.mreg = static_cast<unsigned>((w >> 27) & 7);
  } else if (head == 0x0E) {
    const auto t = six((w >> 33) & 0x1f);
    if (!t) return std::nullopt;
    c.op = Op::do_until;
    c.cond = *t;
    c.imm = static_cast<std::uint32_t>(w & 0xffffff);
  } else if ((w >> 45) == 2) {
    const auto t = six((w >> 33) & 0x1f);
    if (!t) return std::nullopt;
    c.op = ((w >> 31) & 1) ? Op::dm_store_post : Op::dm_load_post;
    c.cond = *t;
    c.ireg = static_cast<unsigned>((w >> 41) & 7);
    c.mreg = static_cast<unsigned>((w >> 38) & 7);
    c.rn = static_cast<unsigned>((w >> 23) & 15);
  } else if (head == 0x09) {
    const auto t = six((w >> 33) & 0x1f);
    if (!t) return std::nullopt;
    const U rel = (w >> 27) & 0x3f, comp = w & 0x7fffff;
    if (comp == 0 || w9(0, 0, (w >> 33) & 0x1f, rel, 0, 0, 0, 0, comp) != w) return std::nullopt;
    const Decoded e = v11(w | (U{1} << 25));  // ELSE form of the same word
    if (e.error != Error::ok || e.instruction->op != Op::jump_pc6 || !e.instruction->else_compute ||
        e.instruction->cop == Op::nop || e.instruction->cond != *t || e.instruction->imm != rel)
      return std::nullopt;
    Instruction r = *e.instruction;
    r.else_compute = false;
    return r;
  } else {
    return std::nullopt;
  }
  if (encode_new(c) != w) return std::nullopt;
  return c;
}

Decoded oracle(U w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  if (auto c = v13_form(w)) return {Error::ok, *c};
  return v11(w);
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

void expect(U w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v13::decode(w);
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
  if (!same(lab::v13::decode(w), want)) expect(w, want, ctx);
}

Decoded ok(const Instruction& i) { return {Error::ok, i}; }
const Decoded kUnsup = err(Error::unsupported);

// v0.11 regression rule: outside the v0.13-only forms v13 == v11 exactly (errors included);
// inside them v11 returns `unsupported`.
long g_same = 0, g_only = 0;
void check_v11(U w, const std::string& ctx) {
  ++g_checks;
  const Decoded a = v11(w);
  const Decoded b = lab::v13::decode(w);
  const auto f = v13_form(w);
  if (!f) {
    ++g_same;
    if (!same(a, b)) fail(ctx + " " + hex(w) + ": v13 differs from v11 outside the v0.13 forms");
    return;
  }
  ++g_only;
  if (a.error != Error::unsupported || a.instruction) fail(ctx + " " + hex(w) + ": v11 does not reject a v0.13 word");
  if (!same(b, ok(*f))) fail(ctx + " " + hex(w) + ": v0.13 word not decoded as expected");
}

// ---------------------------------------------------------------------------
// TSV (cases_v11.tsv layout).
constexpr const char* kHeader =
    "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcount\tmreg\tdag\tcomment";
constexpr std::size_t kCols = 20;

struct Row {
  std::string where;
  U word;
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

bool parse_hex(const std::string& s, std::size_t digits, U& v) {
  if (s.size() != digits || s.empty()) return false;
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

bool parse_reg(const std::string& s, unsigned& v) {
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

bool parse_ok_row(const std::vector<std::string>& f, Instruction& in) {
  const int op = op_index(f[2]);
  int cond = -1;
  for (int k = 0; k < 7; ++k) if (f[3] == kCondNames[k]) cond = k;
  const int cop = op_index(f[14]);
  int dag = -1;
  for (int k = 0; k < 5; ++k) if (f[18] == kDagNames[k]) dag = k;
  if (op < 0 || cond < 0 || cop < 0 || dag < 0 || cop >= kFirstNew) return false;
  if ((f[9] != "0" && f[9] != "1") || (f[15] != "0" && f[15] != "1")) return false;
  in.op = static_cast<Op>(op);
  in.cond = static_cast<Cond>(cond);
  in.cop = static_cast<Op>(cop);
  in.dag = static_cast<Dag>(dag);
  in.delayed = f[9] == "1";
  in.else_compute = f[15] == "1";
  unsigned* regs[] = {&in.rn, &in.rx, &in.ry, &in.ireg, nullptr, nullptr, &in.ra, &in.rs, &in.rxa, &in.rya};
  for (std::size_t k = 0; k < 10; ++k)
    if (regs[k] && !parse_reg(f[4 + k], *regs[k])) return false;
  if (!parse_reg(f[17], in.mreg)) return false;
  U imm = 0, count = 0;
  if (f[8] != "-" && !parse_hex(f[8], 8, imm)) return false;
  if (f[16] != "-" && !parse_hex(f[16], 8, count)) return false;
  in.imm = static_cast<std::uint32_t>(imm);
  in.count = static_cast<std::uint32_t>(count);
  if (static_cast<int>(in.op) >= kFirstNew) {
    // contract_v13.hpp field usage for modify / do_until.
    if (in.cop != Op::nop || in.else_compute || in.delayed || in.dag != Dag::none || in.count != 0) return false;
    for (int k : {4, 5, 6, 10, 11, 12, 13, 16}) if (f[static_cast<std::size_t>(k)] != "-") return false;
    if (in.op == Op::modify && (in.cond != Cond::always || f[8] != "-" || in.ireg > 7 || in.mreg > 7 ||
                                f[7] == "-" || f[17] == "-"))
      return false;
    if (in.op == Op::do_until && (in.cond == Cond::always || f[7] != "-" || f[17] != "-" || f[8] == "-")) return false;
  }
  return true;
}

bool load(const char* path, const char* name, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  std::set<U> seen;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = std::string(name) + ":" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail(std::string(name) + ": bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != kCols) { fail(where + ": expected 20 fields"); continue; }
    if (f[kCols - 1].size() < 10) { fail(where + ": comment column needs the bit-level working"); continue; }
    Row r{where, 0, f[1], Instruction{}};
    if (r.status == "ok") {
      if (!parse_hex(f[0], 12, r.word) || !parse_ok_row(f, r.ins)) { fail(where + ": bad ok row"); continue; }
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
    if (!seen.insert(r.word).second) fail(where + ": duplicate word " + hex(r.word));
    rows.push_back(r);
  }
  return true;
}

Error status_error(const std::string& s) {
  if (s == "ok") return Error::ok;
  return s == "bad_word" ? Error::bad_word : Error::unsupported;
}

const U kRel24[] = {0x000000, 0x000001, 0x000002, 0x7fffff, 0x800000, 0xffffff, 0x123456};

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& r13, const std::vector<Row>& r11) {
  std::map<std::pair<int, int>, int> per;  // (op, cond) -> rows
  std::set<int> b1_cops;
  bool b3_r[2][16] = {}, b3_i[8] = {}, b3_m[8] = {}, mod[8][8] = {};
  bool rel_seen[6][7] = {};
  for (const auto& r : r13) {
    if (r.status != "ok") continue;
    const Instruction& i = r.ins;
    expect(r.word, ok(i), r.where);
    if (!same(oracle(r.word), ok(i))) fail(r.where + ": oracle disagrees with the TSV row");
    check_v11(r.word, r.where);
    const bool is13 = v13_form(r.word).has_value();
    if (!is13) continue;  // a v0.11 neighbour kept for contrast
    ++per[{static_cast<int>(i.op), static_cast<int>(i.cond)}];
    if (i.op == Op::jump_pc6) {
      b1_cops.insert(static_cast<int>(i.cop));
      if (i.cond == Cond::always || i.cop == Op::nop || i.else_compute || i.delayed) fail(r.where + ": not a B1 row");
      const U rel = (r.word >> 27) & 0x3f;
      if (i.imm != rel || ((r.word >> 33) & 0x1f) != code_of(i.cond)) fail(r.where + ": B1 imm/cond not at A-50 bits");
    } else {
      if (encode_new(i) != r.word) fail(r.where + ": TSV fields do not re-encode to the word");
    }
    if (i.op == Op::dm_load_post || i.op == Op::dm_store_post) {
      b3_r[i.op == Op::dm_store_post][i.rn] = true;
      b3_i[i.ireg] = b3_m[i.mreg] = true;
    }
    if (i.op == Op::modify) mod[i.ireg][i.mreg] = true;
    if (i.op == Op::do_until)
      for (int k = 0; k < 7; ++k)
        if (i.imm == kRel24[k]) rel_seen[static_cast<int>(i.cond) - 1][k] = true;
  }
  for (int c = 1; c < 7; ++c) {
    for (Op o : {Op::jump_pc6, Op::dm_load_post, Op::dm_store_post, Op::do_until}) {
      const int need = o == Op::jump_pc6 ? 60 : 8;
      if (per[{static_cast<int>(o), c}] < need)
        fail(std::string("too few ") + kOpNames[static_cast<int>(o)] + " rows for cond " + kCondNames[c]);
    }
    for (int k = 0; k < 7; ++k) if (!rel_seen[c - 1][k]) fail(std::string("do_until RELADDR edge missing for ") + kCondNames[c]);
  }
  if (b1_cops.size() < 25) fail("B1: fewer than 25 distinct cops");
  for (int k = 0; k < 16; ++k) if (!b3_r[0][k] || !b3_r[1][k]) fail("B3: R" + std::to_string(k) + " missing");
  for (int k = 0; k < 8; ++k) {
    if (!b3_i[k] || !b3_m[k]) fail("B3: I/M " + std::to_string(k) + " missing");
    for (int m = 0; m < 8; ++m) if (!mod[k][m]) fail("modify: (I" + std::to_string(k) + ",M" + std::to_string(m) + ") missing");
  }
  // cases_v11.tsv: every ok row decodes as the row says (lifted), and as v11.
  int reg_ok = 0;
  for (const auto& r : r11) {
    if (r.status != "ok") continue;
    ++reg_ok;
    expect(r.word, ok(r.ins), r.where);
    check_v11(r.word, r.where);
  }
  if (reg_ok < 1800) fail("fewer than 1800 cases_v11.tsv ok rows");
  std::printf("decoder.v13.valid: B1 jump_pc6 %d rows (%zu cops), B3 %d/%d, modify %d, do_until %d; cases_v11 ok rows %d\n",
              [&] { int s = 0; for (int c = 1; c < 7; ++c) s += per[{static_cast<int>(Op::jump_pc6), c}]; return s; }(),
              b1_cops.size(),
              [&] { int s = 0; for (int c = 1; c < 7; ++c) s += per[{static_cast<int>(Op::dm_load_post), c}]; return s; }(),
              [&] { int s = 0; for (int c = 1; c < 7; ++c) s += per[{static_cast<int>(Op::dm_store_post), c}]; return s; }(),
              per[{static_cast<int>(Op::modify), 0}],
              [&] { int s = 0; for (int c = 1; c < 7; ++c) s += per[{static_cast<int>(Op::do_until), c}]; return s; }(),
              reg_ok);
}

void run_invalid(const std::vector<Row>& r13, const std::vector<Row>& r11) {
  int n13 = 0, n11 = 0, lifted = 0;
  for (const auto* rows : {&r13, &r11})
    for (const auto& r : *rows) {
      if (r.status == "ok") continue;
      (rows == &r13 ? n13 : n11)++;
      Decoded want = err(status_error(r.status));
      if (rows == &r11) {
        if (auto f = v13_form(r.word)) {  // a v0.11 negative that v0.13 accepts (B1-B4)
          want = ok(*f);
          ++lifted;
        }
      } else if (v13_form(r.word)) {
        fail(r.where + ": cases_v13.tsv error row is a v0.13 form");
      }
      expect(r.word, want, r.where);
      if (!same(oracle(r.word), want)) fail(r.where + ": oracle disagrees with the TSV row");
    }
  for (const auto* rows : {&r13, &r11})
    for (const auto& r : *rows)
      if (r.status == "ok")
        for (unsigned bit = 48; bit < 64; ++bit) expect(r.word | (U{1} << bit), err(Error::bad_word), "upper bit");
  long n = 0;
  // B1 neighbours, for every v11 jump_pc6 / rts row with a cop (its compute field is in scope).
  std::set<U> comps;
  for (const auto& r : r11)
    if (r.status == "ok" && (r.ins.op == Op::jump_pc6 || r.ins.op == Op::rts) && r.ins.cop != Op::nop)
      comps.insert(r.word & 0x7fffff);
  if (comps.size() < 40) fail("too few in-scope compute fields in cases_v11.tsv");
  for (U comp : comps)
    for (U c = 0; c < 32; ++c)
      for (U rel : {U{0}, U{0x1f}, U{0x20}, U{0x3f}}) {
        const bool s6 = six(c).has_value();
        expect(w9(0, 0, c, rel, 1, 0, 0, 0, comp), c == kTrue ? v11(w9(0, 0, c, rel, 1, 0, 0, 0, comp)) : kUnsup,
               "B1 delayed");
        expect(w9(1, 0, c, rel, 0, 0, 0, 0, comp), c == kTrue ? v11(w9(1, 0, c, rel, 0, 0, 0, 0, comp)) : kUnsup,
               "call_pc6 cond+cop");
        expect(w9(1, 0, c, rel, 1, 0, 0, 0, comp), c == kTrue ? v11(w9(1, 0, c, rel, 1, 0, 0, 0, comp)) : kUnsup,
               "call_pc6 (DB) cond+cop");
        expect(w11(c, 0, 0, comp), c == kTrue ? v11(w11(c, 0, 0, comp)) : kUnsup, "rts cond+cop");
        expect(w11(c, 1, 0, comp), c == kTrue ? v11(w11(c, 1, 0, comp)) : kUnsup, "rts (DB) cond+cop");
        if (!s6 && c != kTrue) expect(w9(0, 0, c, rel, 0, 0, 0, 0, comp), kUnsup, "B1 other cond");
        expect(w9(0, 1, c, rel, 0, 0, 0, 0, comp), kUnsup, "B1 A=1");
        expect(w9(0, 0, c, rel, 0, 0, 1, 0, comp), kUnsup, "B1 CI=1");
        expect(w9(0, 0, c, rel, 0, 0, 0, 1, comp), kUnsup, "B1 bit 23");
        n += 9;
      }
  // B2 neighbours: G = 1, conditions, computes, blanks; every I, M.
  for (U i = 0; i < 8; ++i)
    for (U m = 0; m < 8; ++m) {
      for (U c = 0; c < 32; ++c) {
        expect(w7(0, 1, c, i, m, 0, 0), kUnsup, "T7 G=1");
        if (c != kTrue) expect(w7(0, 0, c, i, m, 0, 0), kUnsup, "T7 cond");
        n += 2;
      }
      for (U comp : comps) { expect(w7(0, 0, kTrue, i, m, 0, comp), kUnsup, "T7 compute"); ++n; }
      expect(w7(1, 0, kTrue, i, m, 0, 0), kUnsup, "T7 blank 39");
      for (U bl = 1; bl < 16; ++bl) expect(w7(0, 0, kTrue, i, m, bl, 0), kUnsup, "T7 blank 26-23");
      n += 16;
    }
  // B3 neighbours: premodify with a condition, Type 4 with a condition.
  for (U c : kSixCodes)
    for (U i = 0; i < 8; ++i)
      for (U m = 0; m < 8; ++m)
        for (U d = 0; d < 2; ++d)
          for (U r = 0; r < 16; ++r) {
            expect(w3(0, i, m, c, 0, d, r, 0), kUnsup, "T3 premodify cond");
            expect(w3(1, i, m, c, 1, d, r, 0), kUnsup, "T3 G=1 cond");
            expect(w4(i, 0, d, m & 1, c, m * 9 % 64, r), kUnsup, "T4 cond");
            n += 3;
          }
  // B4 neighbours: every TERM outside the six, every blank bit.
  for (U t = 0; t < 32; ++t)
    for (U rel : kRel24) {
      if (!six(t)) { expect(w13(0, t, 0, rel), kUnsup, "T13 term"); ++n; }
      for (unsigned bit : {38u, 39u}) { expect(w13(0, t, 0, rel) | (U{1} << bit), kUnsup, "T13 blank"); ++n; }
      for (unsigned bit = 24; bit <= 32; ++bit) { expect(w13(0, t, 0, rel) | (U{1} << bit), kUnsup, "T13 blank"); ++n; }
    }
  std::printf("decoder.v13.invalid: %d cases_v13 error rows, %d cases_v11 error rows (%d of them v0.13 forms now), "
              "%ld explicit neighbour words\n", n13, n11, lifted, n);
  if (n13 < 3000) fail("fewer than 3000 cases_v13.tsv error rows");
}

void run_sweep(const std::vector<Row>& r13) {
  // 1) Single-bit flips of every ok row.
  for (const auto& r : r13)
    if (r.status == "ok")
      for (unsigned bit = 0; bit < 48; ++bit) expect_oracle(r.word ^ (U{1} << bit), "flip " + std::to_string(bit) + " of " + r.where);
  // 2) Type 7: every value of bits 39-23 x 4 compute fields, explicit expectation.
  long a7 = 0;
  for (U f = 0; f < (U{1} << 17); ++f)
    for (U comp : {U{0}, U{0x001123}, U{0x000001}, U{0x400000}}) {
      const U w = (U{0x04} << 40) | (f << 23) | comp;
      const U b39 = f >> 16, g = (f >> 15) & 1, c = (f >> 10) & 31, i = (f >> 7) & 7, m = (f >> 4) & 7, bl = f & 15;
      Decoded want = kUnsup;
      if (b39 == 0 && g == 0 && c == kTrue && bl == 0 && comp == 0) {
        Instruction x{};
        x.op = Op::modify; x.ireg = static_cast<unsigned>(i); x.mreg = static_cast<unsigned>(m);
        want = ok(x);
        ++a7;
      }
      expect(w, want, "T7 sweep");
    }
  if (a7 != 64) fail("T7 sweep accepted " + std::to_string(a7) + ", expected 64");
  // 3) Type 13: every value of bits 39-24 x RELADDR edges, explicit expectation.
  long a13 = 0;
  for (U f = 0; f < (U{1} << 16); ++f)
    for (U rel : kRel24) {
      const U w = (U{0x0E} << 40) | (f << 24) | rel;
      const U hi = f >> 14, t = (f >> 9) & 31, mid = f & 0x1ff;
      Decoded want = kUnsup;
      if (hi == 0 && mid == 0 && six(t)) {
        Instruction x{};
        x.op = Op::do_until; x.cond = *six(t); x.imm = static_cast<std::uint32_t>(rel);
        want = ok(x);
        ++a13;
      }
      expect(w, want, "T13 sweep");
    }
  if (a13 != 6 * 7) fail("T13 sweep accepted " + std::to_string(a13));
  // Every 24-bit RELADDR under GT.
  for (U rel = 0; rel < (U{1} << 24); ++rel) {
    Instruction x{};
    x.op = Op::do_until; x.cond = Cond::gt; x.imm = static_cast<std::uint32_t>(rel);
    ++g_checks;
    if (!same(lab::v13::decode(w13(0, 18, 0, rel)), ok(x))) expect(w13(0, 18, 0, rel), ok(x), "T13 every RELADDR");
  }
  // 4) Type 3: every value of bits 44-23 x 2 compute fields, against the oracle; count new forms.
  long a3 = 0;
  for (U f = 0; f < (U{1} << 22); ++f)
    for (U comp : {U{0}, U{0x001123}}) {
      const U w = (U{2} << 45) | (f << 23) | comp;
      if (v13_form(w)) ++a3;
      expect_oracle(w, "T3 sweep");
    }
  if (a3 != 6 * 8 * 8 * 2 * 16) fail("T3 sweep: v0.13 forms " + std::to_string(a3));
  // 5) Type 9: every value of bits 39-23 x compute fields, against the oracle.
  long a9 = 0;
  const U comps[] = {0x001123, 0x081123, 0x130456, 0x200031, 0x000000, 0x400000, 0x7fffff};
  for (U f = 0; f < (U{1} << 17); ++f)
    for (U comp : comps) {
      const U w = (U{0x09} << 40) | (f << 23) | comp;
      if (v13_form(w)) ++a9;
      expect_oracle(w, "T9 sweep");
    }
  if (a9 != 4 * 6 * 64) fail("T9 sweep: v0.13 forms " + std::to_string(a9));
  // 6) Every compute field (2^23) under IF GT JUMP (PC, 0x2a): accepted exactly when v0.11
  //    accepts the same field as a parallel cop under TRUE.
  long acc_gt = 0, acc_true = 0;
  for (U comp = 1; comp < (U{1} << 23); ++comp) {
    const U wt = w9(0, 0, kTrue, 0x2a, 0, 0, 0, 0, comp), wg = w9(0, 0, 18, 0x2a, 0, 0, 0, 0, comp);
    Decoded t = v11(wt);
    const Decoded g = lab::v13::decode(wg);
    ++g_checks;
    if (t.error == Error::ok) {
      ++acc_true;
      t.instruction->cond = Cond::gt;
    }
    if (g.error == Error::ok) ++acc_gt;
    if (!same(g, t)) expect(wg, t, "compute field sweep");
  }
  if (acc_gt != acc_true || acc_gt < 100000) fail("compute sweep: " + std::to_string(acc_gt) + " vs " + std::to_string(acc_true));
  // 7) Random words biased to the four heads (seed 0x13013).
  std::mt19937_64 rng(0x13013);
  long racc = 0;
  constexpr int kN = 3000000;
  for (int it = 0; it < kN; ++it) {
    U w = rng() & 0xffffffffffffULL;
    const U r = rng();
    switch (it % 5) {
      case 0: w = (w & ((U{1} << 40) - 1)) | (U{0x04} << 40); if (r & 1) w &= ~((U{1} << 39) | (U{1} << 38) | (U{0xf} << 23) | 0x7fffff); break;
      case 1: w = (w & ((U{1} << 40) - 1)) | (U{0x0E} << 40); if (r & 1) w &= ~((U{3} << 38) | (U{0x1ff} << 24)); break;
      case 2: w = (w & ((U{1} << 45) - 1)) | (U{2} << 45); if (r & 1) w &= ~((U{1} << 32) | (U{0xf} << 27) | 0x7fffff); break;
      case 3: w = (w & ((U{1} << 40) - 1)) | (U{0x09} << 40); if (r & 1) w = (w & ~((U{0x7fffff}) | (U{1} << 39) | (U{1} << 38) | (U{0xf} << 23))) | 0x001123; break;
      default: break;
    }
    if (r & 2) w = (w & ~(U{0x1f} << 33)) | (kSixCodes[(r >> 8) % 6] << 33);
    const Decoded want = oracle(w);
    if (v13_form(w)) ++racc;
    ++g_checks;
    if (!same(lab::v13::decode(w), want)) expect(w, want, "random seed 0x13013 iter " + std::to_string(it));
  }
  std::printf("decoder.v13.sweep: T7 %ld, T13 %ld, T3 %ld, T9 %ld v0.13 forms; compute fields under GT %ld (= TRUE %ld); "
              "random %ld of %d\n", a7, a13, a3, a9, acc_gt, acc_true, racc, kN);
  if (racc < kN / 50) fail("random sweep hit too few v0.13 forms");
}

void run_v11_equiv(const std::vector<Row>& r13, const std::vector<Row>& r11) {
  for (const auto* rows : {&r13, &r11})
    for (const auto& r : *rows) check_v11(r.word, r.where);
  for (U hi = 0; hi < (U{1} << 24); ++hi)
    for (U lo : {U{0x000000}, U{0x001123}, U{0x800000}, U{0xffffff}})
      check_v11((hi << 24) | lo, "47-24 x low");
  const long sd = g_same, od = g_only;
  std::mt19937_64 rng(0x110013);
  constexpr int kN = 4000000;
  for (int it = 0; it < kN; ++it) {
    U w = rng() & 0xffffffffffffULL;
    if (it % 2) w = (w & ~(U{0x1f} << 33)) | (kSixCodes[it % 6] << 33);
    check_v11(w, "random seed 0x110013 iter " + std::to_string(it));
  }
  std::printf("decoder.v13.v11_equiv: deterministic %ld as v11, %ld v0.13-only; random %ld as v11, %ld v0.13-only\n", sd, od,
              g_same - sd, g_only - od);
  if (od == 0 || g_only == od) fail("v11_equiv: no v0.13-only words reached");
}

// ---------------------------------------------------------------------------
// Fixtures: research/g21k/fixtures/probe_ext_*.tsv (asm21k words; g21k lane's field columns).
struct Table {
  std::vector<std::string> head;
  std::vector<std::vector<std::string>> rows;
  std::size_t col(const std::string& n) const {
    for (std::size_t k = 0; k < head.size(); ++k) if (head[k] == n) return k;
    fail("fixture column missing: " + n);
    return 0;
  }
};

bool read_table(const std::string& path, Table& t) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail("cannot open " + path); return false; }
  std::string line;
  bool first = true;
  while (std::getline(in, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    auto f = split_tabs(line);
    if (first) { t.head = f; first = false; continue; }
    if (f.size() != t.head.size()) { fail(path + ": ragged row"); continue; }
    t.rows.push_back(f);
  }
  return !first;
}

bool word_of(const std::string& s, U& w) { return s.size() == 12 && parse_hex(s, 12, w); }

std::optional<Cond> cond_name(const std::string& s) {
  if (s == "EQ") return Cond::eq;
  if (s == "NE") return Cond::ne;
  if (s == "LT") return Cond::lt;
  if (s == "GE") return Cond::ge;
  if (s == "LE") return Cond::le;
  if (s == "GT") return Cond::gt;
  if (s == "TRUE" || s == "-") return Cond::always;
  return std::nullopt;  // SV, NOTSZ, LCE, ...
}

long parse_dec(const std::string& s) { return std::stol(s); }

void run_fixtures(const std::string& dir) {
  Table fl;
  if (!read_table(dir + "/probe_ext_fields.tsv", fl)) return;
  const std::size_t c_src = fl.col("source"), c_form = fl.col("form"), c_text = fl.col("text"), c_word = fl.col("word"),
                    c_link = fl.col("linked"), c_type = fl.col("type"), c_cond = fl.col("cond"), c_g = fl.col("g"),
                    c_d = fl.col("d"), c_u = fl.col("u"), c_i = fl.col("i"), c_m = fl.col("m"), c_ureg = fl.col("ureg"),
                    c_rel = fl.col("reladdr"), c_comp = fl.col("compute"), c_flags = fl.col("flags"), c_rsv = fl.col("rsv"),
                    c_trw = fl.col("tr_word"), c_trs = fl.col("tr_status"), c_agree = fl.col("agree");
  std::map<std::string, int> accepted;
  int rows = 0, disagree = 0, tr_excl = 0;
  for (const auto& f : fl.rows) {
    U w = 0;
    const bool linked = f[c_link] != "-";
    if (!word_of(linked ? f[c_link] : f[c_word], w)) continue;
    ++rows;
    const std::string ctx = "probe_ext_fields " + f[c_src] + " '" + f[c_text] + "'";
    const std::string& ty = f[c_type];
    const auto cond = cond_name(f[c_cond]);
    const bool cond6 = cond && *cond != Cond::always;
    const bool plain = f[c_flags] == "-" && (f[c_rsv] == "000000000000" || f[c_rsv] == "-");
    Decoded want = v11(w);  // types outside the four, and v0.11 forms
    if (ty == "T7") {
      want = kUnsup;
      if (plain && cond && *cond == Cond::always && f[c_g] == "dm" && f[c_comp] == "000000") {
        Instruction x{};
        x.op = Op::modify;
        x.ireg = static_cast<unsigned>(parse_dec(f[c_i]));
        x.mreg = static_cast<unsigned>(parse_dec(f[c_m]));
        want = ok(x);
      }
    } else if (ty == "T13") {
      want = kUnsup;
      if (plain && cond6) {
        Instruction x{};
        x.op = Op::do_until;
        x.cond = *cond;
        x.imm = static_cast<std::uint32_t>(static_cast<U>(parse_dec(f[c_rel])) & 0xffffff);
        want = ok(x);
      }
    } else if (ty == "T3") {
      want = kUnsup;
      U ureg = 0;
      const bool rreg = f[c_ureg].size() == 2 && parse_hex(f[c_ureg], 2, ureg) && ureg < 16;
      if (plain && cond && f[c_g] == "dm" && f[c_u] == "1" && f[c_comp] == "000000" && rreg) {
        Instruction x{};
        x.op = f[c_d] == "write" ? Op::dm_store_post : Op::dm_load_post;
        x.cond = *cond;
        x.ireg = static_cast<unsigned>(parse_dec(f[c_i]));
        x.mreg = static_cast<unsigned>(parse_dec(f[c_m]));
        x.rn = static_cast<unsigned>(ureg);
        want = ok(x);
      }
    } else if (ty == "T9") {
      // jump_pc6 with a cop: the cop is the Type 2 reading of the same COMPUTE field (TR A-32),
      // via lab::v11::decode of a Type 2 word with COND TRUE.
      U comp = 0;
      if (!parse_hex(f[c_comp], 6, comp)) comp = 0;
      const Decoded t2 = v11((U{0x01} << 40) | (kTrue << 33) | comp);
      if (plain && cond && comp != 0 && t2.error == Error::ok) {
        Instruction x = *t2.instruction;
        x.cop = x.op;
        x.op = Op::jump_pc6;
        x.cond = *cond;
        x.imm = static_cast<std::uint32_t>(static_cast<U>(parse_dec(f[c_rel])) & 0x3f);
        want = ok(x);
      } else if (!cond6 && f[c_cond] != "TRUE") {
        want = kUnsup;  // SV, NOT SZ, AC, ...
      } else if (f[c_flags] == "J" || f[c_flags] == "A") {
        want = kUnsup;
      }  // ELSE forms: v0.11 (want = v11)
    }
    expect(w, want, ctx);
    expect_oracle(w, ctx + " (oracle)");
    check_v11(w, ctx);
    if (want.error == Error::ok && v13_form(w)) ++accepted[kOpNames[static_cast<int>(want.instruction->op)]];
    // The unlinked word (relocation field not yet filled) is a word too.
    U wu = 0;
    if (word_of(f[c_word], wu) && wu != w) { expect_oracle(wu, ctx + " (unlinked)"); check_v11(wu, ctx + " (unlinked)"); }
    if (f[c_trs] != "word" && f[c_trs] != "filler") ++tr_excl;
    if (f[c_agree] == "DISAGREE") {
      // Departure: the TR word wins for the text. Both words are P1 forms (probe-only, DOMAIN_V13 §4).
      ++disagree;
      U wt = 0;
      if (!word_of(f[c_trw], wt)) fail(ctx + ": departure without a TR word");
      expect(w, kUnsup, ctx + " departure asm21k word");
      expect(wt, kUnsup, ctx + " departure TR word");
      if (f[c_form] != "neg" || (ty != "T14" && ty != "T15")) fail(ctx + ": unexpected departure kind");
    }
  }
  if (rows < 500) fail("probe_ext_fields.tsv: fewer than 500 rows with a word");
  if (disagree != 2) fail("expected exactly 2 TR departures, found " + std::to_string(disagree));
  if (accepted["modify"] < 64 || accepted["jump_pc6"] < 50 || accepted["dm_load_post"] + accepted["dm_store_post"] < 48 ||
      accepted["do_until"] < 30)
    fail("fixtures: too few v0.13 forms accepted");
  // Every word in the other fixture tables: decoder == oracle, and v11 regression.
  long other = 0;
  for (const char* name : {"probe_ext_words.tsv", "probe_ext_linked.tsv", "probe_ext_departures.tsv"}) {
    Table t;
    if (!read_table(dir + "/" + name, t)) continue;
    std::vector<std::size_t> cols;
    for (const char* c : {"word", "tr_word"})
      for (std::size_t k = 0; k < t.head.size(); ++k) if (t.head[k] == c) cols.push_back(k);
    for (const auto& f : t.rows)
      for (std::size_t k : cols) {
        U w = 0;
        if (!word_of(f[k], w)) continue;
        expect_oracle(w, std::string(name));
        check_v11(w, std::string(name));
        ++other;
      }
  }
  if (other < 1000) fail("fixture word tables: too few words");
  std::printf("decoder.v13.fixtures: %d probe_ext_fields rows; v0.13 forms accepted: modify %d, jump_pc6 %d, "
              "dm_load_post %d, dm_store_post %d, do_until %d; %d TR-excluded texts; %d departures (both words "
              "unsupported); %ld words from words/linked/departures\n",
              rows, accepted["modify"], accepted["jump_pc6"], accepted["dm_load_post"], accepted["dm_store_post"],
              accepted["do_until"], tr_excl, disagree, other);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 5) {
    std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v11_equiv|fixtures> cases_v13.tsv cases_v11.tsv fixture_dir\n",
                 argv[0]);
    return 2;
  }
  std::vector<Row> r13, r11;
  if (!load(argv[2], "cases_v13.tsv", r13) || !load(argv[3], "cases_v11.tsv", r11)) {
    std::printf("%ld checks, %d failures\n", g_checks, g_failures);
    return 1;
  }
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(r13, r11);
  else if (mode == "invalid") run_invalid(r13, r11);
  else if (mode == "sweep") run_sweep(r13);
  else if (mode == "v11_equiv") run_v11_equiv(r13, r11);
  else if (mode == "fixtures") run_fixtures(argv[4]);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
