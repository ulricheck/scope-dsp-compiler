// decoder.v16.valid / .invalid / .sweep / .v13_equiv (contract v0.16, D-051)
//
// Usage: decoder_v16_test <mode> <cases_v16.tsv> <decoder source dir>
//
// cases_v16.tsv holds hand-composed rows for COND 8 (SZ) and 24 (NOT SZ) (decoder/FIELDS_V16.md). The
// decoder source dir supplies every earlier decoder fixture (cases*.tsv): their ok rows of cases_v11.tsv and
// cases_v13.tsv are regression rows, and the words of all of them seed the sweeps.
//
// Oracle (DOMAIN_V16 §2), stated per word w with bits 37-33 = c:
//   * v13 accepts w (ok) or gives bad_word  ->  lab::v16::decode(w) is the same result, Cond mapped 1:1.
//   * c ∈ {8, 24} and v13 decodes w' = (w with 37-33 = EQ 0) to an instruction with cond = eq whose op is
//     not do_until  ->  ok, that instruction with cond = sz (8) / not_sz (24). (Structural equivalence.)
//   * otherwise unsupported.
// This file also states independently, from the TR layouts, which instruction types have a COND field in
// 37-33 (Types 2, 3, 6, 8, 9, 11; Type 13 has TERM there): a v0.16 sz/not_sz result outside them fails, and
// each of them must yield accepted words. No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v13.hpp"
#include "lab/contract_v16.hpp"

#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <map>
#include <optional>
#include <random>
#include <set>
#include <string>
#include <vector>

namespace {

using lab::v16::Cond;
using lab::v16::Dag;
using lab::v16::Decoded;
using lab::v16::Error;
using lab::v16::Instruction;
using lab::v16::Op;
using U = std::uint64_t;

constexpr int kOps = 93;
constexpr int kConds = 9;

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
const char* const kCondNames[kConds] = {"always", "eq", "ne", "lt", "ge", "le", "gt", "sz", "not_sz"};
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

std::string res_str(const Decoded& d) {
  return d.instruction ? ins_str(*d.instruction) : std::string(err_name(d.error));
}

Decoded err(Error e) { return {e, std::nullopt}; }

// v0.13 decode -> v0.16 shape (Op/Dag/Error are the same types; Cond 0-6 coincide).
Decoded v13(U w) {
  const lab::v13::Decoded d = lab::v13::decode(w);
  if (!d.instruction) return {d.error, std::nullopt};
  const auto& a = *d.instruction;
  Instruction b{};
  b.op = a.op;
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  b.cop = a.cop;
  b.else_compute = a.else_compute;
  b.count = a.count;
  b.mreg = a.mreg;
  b.dag = a.dag;
  return {d.error, b};
}

// ---------------------------------------------------------------------------
// Field positions (TR figures; FIELDS_V16.md). COND codes: UM Table 3-4 (pp. 3-13..3-15), TR Table A-2.
constexpr U kSz = 8, kNotSz = 24, kTrue = 31;
const U kSixCodes[6] = {0, 1, 2, 16, 17, 18};
const Cond kSixConds[6] = {Cond::eq, Cond::lt, Cond::le, Cond::ne, Cond::ge, Cond::gt};
constexpr U kCondMask = U{0x1f} << 33;
constexpr U kMask48 = (U{1} << 48) - 1;

U with_code(U w, U code) { return (w & ~kCondMask) | (code << 33); }
U code_of(U w) { return (w >> 33) & 0x1f; }

// Instruction types with a COND field in 37-33 (TR A-32 T2, A-34 T3, A-40 T6, A-46/A-47 T8, A-50 T9,
// A-56 T11). Type 13 (A-60) holds TERM there. -1: none of these.
int cond_type(U w) {
  if (((w >> 45) & 7) == 0b010) return 3;
  switch ((w >> 40) & 0xff) {
    case 0x01: return 2;
    case 0x02: return 6;
    case 0x06: case 0x07: return 8;
    case 0x09: return 9;
    case 0x0a: return 11;
    case 0x0e: return 13;
    default: return -1;
  }
}

// The v0.16 oracle.
Decoded oracle(U w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  const Decoded old = v13(w);
  if (old.error != Error::unsupported) return old;
  const U c = code_of(w);
  if (c != kSz && c != kNotSz) return old;
  Decoded e = v13(with_code(w, 0));
  if (e.error != Error::ok || e.instruction->cond != Cond::eq || e.instruction->op == Op::do_until)
    return err(Error::unsupported);
  e.instruction->cond = c == kSz ? Cond::sz : Cond::not_sz;
  return e;
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

std::map<std::string, long> g_accepts;  // "T<type> <op>" -> count of sz/not_sz words accepted

// Checks one word against the oracle, the type table and (for sz/not_sz) the six-code reading.
void check(U w, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v16::decode(w);
  const Decoded want = oracle(w);
  if (!same(got, want)) {
    fail(ctx + " " + hex(w) + ": got " + res_str(got) + ", expected " + res_str(want));
    return;
  }
  if (got.error != Error::ok && got.instruction) fail(ctx + " " + hex(w) + ": error carries an instruction");
  if (got.error != Error::ok) return;
  const Cond c = got.instruction->cond;
  if (c != Cond::sz && c != Cond::not_sz) return;
  const int t = cond_type(w);
  if (t < 0 || t == 13) { fail(ctx + " " + hex(w) + ": sz/not_sz outside Types 2/3/6/8/9/11"); return; }
  // Every v0.13 condition must be accepted in the same field with the same other fields.
  for (int k = 0; k < 6; ++k) {
    Decoded d = v13(with_code(w, kSixCodes[k]));
    if (d.error != Error::ok || d.instruction->cond != kSixConds[k]) {
      fail(ctx + " " + hex(w) + ": accepted, but v13 does not accept code " + std::to_string(kSixCodes[k]));
      return;
    }
    d.instruction->cond = c;
    if (!(*d.instruction == *got.instruction)) {
      fail(ctx + " " + hex(w) + ": fields differ under code " + std::to_string(kSixCodes[k]));
      return;
    }
  }
  ++g_accepts["T" + std::to_string(t) + " " + kOpNames[static_cast<int>(got.instruction->op)]];
}

// Codes outside {0,1,2,16,17,18,31,8,24}: in a word whose 37-33 is a COND/TERM field, unsupported.
void check_outside(U w, const std::string& ctx) {
  for (U c = 0; c < 32; ++c) {
    if (c <= 2 || (c >= 16 && c <= 18) || c == kTrue || c == kSz || c == kNotSz) continue;
    const U x = with_code(w, c);
    ++g_checks;
    const Decoded got = lab::v16::decode(x);
    if (got.error != Error::unsupported || got.instruction)
      fail(ctx + " " + hex(x) + ": code " + std::to_string(c) + " gave " + res_str(got));
  }
}

// ---------------------------------------------------------------------------
// TSV
const char* const kHeader =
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
  for (int k = 0; k < kConds; ++k) if (f[3] == kCondNames[k]) cond = k;
  const int cop = op_index(f[14]);
  int dag = -1;
  for (int k = 0; k < 5; ++k) if (f[18] == kDagNames[k]) dag = k;
  if (op < 0 || cond < 0 || cop < 0 || dag < 0) return false;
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
  return true;
}

bool load(const std::string& path, const std::string& name, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail("cannot open " + path); return false; }
  std::string line;
  int n = 0;
  std::set<U> seen;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = name + ":" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail(name + ": bad header"); return false; }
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

// Every word (first column) of every decoder fixture cases*.tsv in dir, whatever its header.
std::vector<U> fixture_words(const std::string& dir, int& files) {
  std::vector<U> out;
  files = 0;
  std::vector<std::filesystem::path> paths;
  for (const auto& e : std::filesystem::directory_iterator(dir)) {
    const std::string fn = e.path().filename().string();
    if (fn.rfind("cases", 0) == 0 && e.path().extension() == ".tsv") paths.push_back(e.path());
  }
  std::sort(paths.begin(), paths.end());
  for (const auto& p : paths) {
    std::ifstream in(p, std::ios::binary);
    std::string line;
    bool first = true;
    ++files;
    while (std::getline(in, line)) {
      if (first) { first = false; continue; }
      const std::string h = line.substr(0, line.find('\t'));
      U w = 0;
      if (!parse_hex(h, h.size(), w) || (h.size() != 12 && h.size() != 16)) {
        fail(p.filename().string() + ": bad word " + h);
        continue;
      }
      out.push_back(w);
    }
  }
  if (files < 13) fail("expected at least 13 decoder fixture files in " + dir);
  return out;
}

// ---------------------------------------------------------------------------
void run_valid(const std::vector<Row>& r16, const std::string& dir) {
  int sz = 0, nsz = 0;
  std::set<int> types;
  for (const Row& r : r16) {
    ++g_checks;
    const Decoded got = lab::v16::decode(r.word);
    const Error want = status_error(r.status);
    if (got.error != want) {
      fail(r.where + " " + hex(r.word) + ": expected " + r.status + ", got " + err_name(got.error));
      continue;
    }
    if (want != Error::ok) continue;
    if (!got.instruction || !(*got.instruction == r.ins)) {
      fail(r.where + " " + hex(r.word) + ": got " + res_str(got) + ", expected " + ins_str(r.ins));
      continue;
    }
    if (r.ins.cond == Cond::sz) ++sz;
    if (r.ins.cond == Cond::not_sz) ++nsz;
    types.insert(cond_type(r.word));
    check(r.word, r.where);
    // The same word with COND = EQ is the v13 instruction with cond = eq.
    ++g_checks;
    Decoded e = v13(with_code(r.word, 0));
    Instruction want_eq = r.ins;
    want_eq.cond = Cond::eq;
    if (e.error != Error::ok || !(*e.instruction == want_eq))
      fail(r.where + ": v13 reading under EQ is " + res_str(e) + ", expected " + ins_str(want_eq));
  }
  if (sz < 20 || nsz < 20) fail("cases_v16.tsv: fewer than 20 sz or not_sz rows");
  for (int t : {2, 3, 6, 8, 9, 11})
    if (!types.count(t)) fail("cases_v16.tsv: no ok row for Type " + std::to_string(t));
  // Regression: every ok row of cases_v11 / cases_v13 gives the same instruction under v16 (Cond names
  // coincide). An error row may become ok only through a later contract: v0.13 (then v13 accepts it; the v13
  // tests pin that) or v0.16 (COND 8 / 24, checked against the oracle and counted).
  int newly = 0;
  for (const char* name : {"cases_v11.tsv", "cases_v13.tsv"}) {
    std::vector<Row> rows;
    if (!load(dir + "/" + name, name, rows)) continue;
    for (const Row& r : rows) {
      ++g_checks;
      const Decoded got = lab::v16::decode(r.word);
      const Error want = status_error(r.status);
      if (want == Error::ok) {
        if (got.error != Error::ok || !(*got.instruction == r.ins))
          fail(r.where + " " + hex(r.word) + ": got " + res_str(got) + ", expected " + ins_str(r.ins));
        continue;
      }
      if (got.error == want) continue;
      check(r.word, r.where);
      const bool by_v13 = v13(r.word).error == Error::ok;
      const bool by_sz = got.instruction && (got.instruction->cond == Cond::sz || got.instruction->cond == Cond::not_sz);
      if (got.error != Error::ok || by_v13 == by_sz)
        fail(r.where + " " + hex(r.word) + ": expected " + r.status + ", got " + res_str(got));
      if (by_sz) ++newly;
    }
  }
  if (newly == 0) fail("valid: no earlier SZ / NOT SZ error row became ok");
  std::printf("valid: %d sz rows, %d not_sz rows, %zu types; %d earlier SZ/NOT SZ error rows now ok\n", sz, nsz,
              types.size(), newly);
}

void run_invalid(const std::vector<Row>& r16) {
  for (const Row& r : r16) {
    if (r.status == "ok") {
      for (unsigned b = 48; b < 64; ++b) {
        ++g_checks;
        const Decoded d = lab::v16::decode(r.word | (U{1} << b));
        if (d.error != Error::bad_word || d.instruction) fail(r.where + ": bit " + std::to_string(b) + " not bad_word");
      }
      check_outside(r.word, r.where);
      continue;
    }
    ++g_checks;
    const Decoded d = lab::v16::decode(r.word);
    if (d.error != status_error(r.status) || d.instruction)
      fail(r.where + " " + hex(r.word) + ": expected " + r.status + ", got " + res_str(d));
  }
  // TERM 8 / 24 in Type 13 (A-60: 00001110 | 39-38 | TERM | 32-24 | RELADDR): every RELADDR with zero blanks,
  // and every blank combination for a few RELADDRs. All unsupported; the same words with EQ are do_until.
  long term = 0;
  for (U t : {kSz, kNotSz}) {
    for (U rel = 0; rel < (U{1} << 24); ++rel) {
      const U w = (U{0x0e} << 40) | (t << 33) | rel;
      ++g_checks;
      const Decoded d = lab::v16::decode(w);
      if (d.error != Error::unsupported || d.instruction) fail("TERM " + std::to_string(t) + " " + hex(w) + " accepted");
      ++term;
    }
    for (U blank = 0; blank < (U{1} << 11); ++blank) {
      for (U rel : {U{0}, U{8}, U{0x800000}, U{0xffffff}}) {
        const U w = (U{0x0e} << 40) | ((blank >> 9) << 38) | (t << 33) | ((blank & 0x1ff) << 24) | rel;
        ++g_checks;
        if (lab::v16::decode(w).error != Error::unsupported) fail("TERM " + std::to_string(t) + " " + hex(w) + " accepted");
        ++term;
      }
    }
  }
  {
    ++g_checks;
    const Decoded d = v13((U{0x0e} << 40) | (U{0} << 33) | 8);
    if (d.error != Error::ok || d.instruction->op != Op::do_until) fail("Type 13 EQ control word is not do_until");
  }
  std::printf("invalid: %ld TERM 8/24 words rejected\n", term);
}

// Field generators. Each returns words of one type with the condition code left 0 (filled in by the caller).
struct Gen {
  const char* name;
  U fixed;      // opcode bits
  U control;    // bits enumerated exhaustively (not 37-33)
  U low;        // bits taken from the pool / random
};

U deposit(U v, U mask) {  // scatter the low bits of v into the set bits of mask
  U out = 0;
  for (U m = mask; m; m &= m - 1) {
    const U bit = m & (~m + 1);
    if (v & 1) out |= bit;
    v >>= 1;
  }
  return out;
}

void run_sweep(const std::string& dir) {
  int files = 0;
  const std::vector<U> seeds = fixture_words(dir, files);
  std::mt19937_64 rng(160051);
  // Low-field pools per head, from the fixture words (in-scope computes, addresses, data) plus random values.
  std::map<int, std::vector<U>> pool;
  for (U s : seeds) {
    if ((s >> 48) != 0) continue;
    const int t = cond_type(s);
    if (t == 8) pool[8].push_back(s & 0xffffff);
    else if (t == 6) pool[6].push_back(s & 0x7fffff);
    else if (t >= 0) pool[0].push_back(s & 0x7fffff);  // COMPUTE 22-0 of Types 2, 3, 9, 11
  }
  for (auto& [k, v] : pool) {
    for (int i = 0; i < 256; ++i) v.push_back(rng() & (k == 8 ? 0xffffff : 0x7fffff));
    v.push_back(0);
    std::sort(v.begin(), v.end());
    v.erase(std::unique(v.begin(), v.end()), v.end());
  }
  const Gen gens[] = {
      {"T2", U{0x01} << 40, (U{3} << 38) | (U{0x3ff} << 23), 0x7fffff},
      {"T6", U{0x02} << 40, (U{3} << 38) | (U{0x3f} << 27) | (U{0xf} << 23) | (U{1} << 22), 0x3fffff},
      {"T8d", U{0x06} << 40, (U{3} << 38) | (U{0x1ff} << 24), 0xffffff},
      {"T8r", U{0x07} << 40, (U{3} << 38) | (U{0x1ff} << 24), 0xffffff},
      {"T9", U{0x09} << 40, (U{3} << 38) | (U{0x3ff} << 23), 0x7fffff},
      {"T11", U{0x0a} << 40, (U{3} << 38) | (U{0x3ff} << 23), 0x7fffff},
      {"T3", U{2} << 45, (U{0x7f} << 38) | (U{0x3ff} << 23), 0x7fffff},
      {"T13", U{0x0e} << 40, (U{3} << 38) | (U{0x1ff} << 24), 0xffffff},
  };
  long words = 0;
  for (const Gen& g : gens) {
    const int t = cond_type(g.fixed);
    const std::vector<U>& pl = pool[t == 8 || t == 13 ? 8 : (t == 6 ? 6 : 0)];
    const int ctl_bits = std::popcount(g.control);
    const U combos = U{1} << ctl_bits;
    const int per = ctl_bits > 12 ? 4 : 48;
    for (U k = 0; k < combos; ++k) {
      const U ctl = deposit(k, g.control);
      // control combination 0 (all blanks / flags clear) gets the whole pool
      const std::size_t n = k == 0 ? pl.size() : static_cast<std::size_t>(per);
      for (std::size_t j = 0; j < n; ++j) {
        const U low = (k == 0 ? pl[j] : pl[rng() % pl.size()]) & g.low;
        const U w = g.fixed | ctl | low;
        for (U c : {kSz, kNotSz}) check(with_code(w, c), g.name);
        words += 2;
        if (oracle(with_code(w, 0)).error == Error::ok && (j & 7) == 0) check_outside(w, g.name);
      }
    }
  }
  // Every fixture word with COND 8 / 24, its single-bit flips (outside 37-33) and random double flips.
  for (U s : seeds) {
    const U w0 = s & kMask48;
    for (U c : {kSz, kNotSz}) {
      const U w = with_code(w0, c);
      check(w, "seed");
      ++words;
      for (unsigned b = 0; b < 48; ++b) {
        if (b >= 33 && b <= 37) continue;
        check(w ^ (U{1} << b), "seed flip");
        ++words;
      }
      for (int i = 0; i < 8; ++i) {
        unsigned b1 = static_cast<unsigned>(rng() % 43), b2 = static_cast<unsigned>(rng() % 43);
        b1 += b1 >= 33 ? 5 : 0;
        b2 += b2 >= 33 ? 5 : 0;
        check(w ^ (U{1} << b1) ^ (U{1} << b2), "seed flip2");
        ++words;
      }
    }
  }
  // Every opcode head (47-40) with random low bits and COND 8 / 24.
  for (U head = 0; head < 256; ++head) {
    for (int i = 0; i < 4096; ++i) {
      const U w = (head << 40) | (rng() & ((U{1} << 40) - 1));
      for (U c : {kSz, kNotSz}) check(with_code(w, c), "head");
      words += 2;
    }
  }
  std::printf("sweep: %d fixture files, %zu seed words, %ld words checked\n", files, seeds.size(), words);
  for (const auto& [k, v] : g_accepts) std::printf("  accepted %-22s %ld\n", k.c_str(), v);
  for (const char* t : {"T2 ", "T3 ", "T6 ", "T8 ", "T9 ", "T11 "}) {
    bool any = false;
    for (const auto& [k, v] : g_accepts) any = any || k.rfind(t, 0) == 0;
    if (!any) fail(std::string("sweep: no sz/not_sz word accepted for ") + t);
  }
  for (const char* op : {"jump", "call", "jump_pc", "call_pc", "jump_pc6", "call_pc6", "rts", "dm_load_post",
                         "dm_store_post", "lshift_i", "lshift_r", "mul_f32", "add_i32"}) {
    bool any = false;
    for (const auto& [k, v] : g_accepts) any = any || k.substr(k.find(' ') + 1) == op;
    if (!any) fail(std::string("sweep: no sz/not_sz word accepted for op ") + op);
  }
  if (g_accepts.count("T13 do_until")) fail("sweep: do_until accepted with TERM 8/24");
}

// lab::v16::decode == lab::v13::decode (Cond mapped) on every word v13 accepts; elsewhere only sz/not_sz added.
void equiv(U w, long& accepted, const char* ctx) {
  ++g_checks;
  const Decoded a = v13(w);
  const Decoded b = lab::v16::decode(w);
  if (a.error != Error::unsupported) {
    if (!same(a, b)) fail(std::string(ctx) + " " + hex(w) + ": v13 " + res_str(a) + ", v16 " + res_str(b));
    if (a.error == Error::ok) ++accepted;
    return;
  }
  if (b.error == Error::unsupported) return;
  const U c = code_of(w);
  if (b.error != Error::ok || !b.instruction || (c != kSz && c != kNotSz) ||
      b.instruction->cond != (c == kSz ? Cond::sz : Cond::not_sz))
    fail(std::string(ctx) + " " + hex(w) + ": v13 unsupported, v16 " + res_str(b));
}

void run_v13_equiv(const std::string& dir) {
  int files = 0;
  const std::vector<U> seeds = fixture_words(dir, files);
  std::mt19937_64 rng(160052);
  long accepted = 0, words = 0;
  for (U s : seeds) {
    equiv(s, accepted, "fixture");
    ++words;
    const U w0 = s & kMask48;
    for (unsigned b = 0; b < 48; ++b) { equiv(w0 ^ (U{1} << b), accepted, "fixture flip"); ++words; }
    for (U c = 0; c < 32; ++c) { equiv(with_code(w0, c), accepted, "fixture code"); ++words; }
  }
  for (long i = 0; i < 8'000'000; ++i) {
    U w = rng() & kMask48;
    if (i & 1) w = (w & ((U{1} << 40) - 1)) | ((static_cast<U>(i >> 1) & 0xff) << 40);  // every head equally
    equiv(w, accepted, "random");
    ++words;
  }
  if (accepted < 10000) fail("v13_equiv: too few v13-accepted words (" + std::to_string(accepted) + ")");
  std::printf("v13_equiv: %d fixture files, %ld words, %ld accepted by v13\n", files, words, accepted);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) {
    std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v13_equiv> cases_v16.tsv decoder_dir\n", argv[0]);
    return 2;
  }
  std::vector<Row> r16;
  if (!load(argv[2], "cases_v16.tsv", r16)) {
    std::printf("%ld checks, %d failures\n", g_checks, g_failures);
    return 1;
  }
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(r16, argv[3]);
  else if (mode == "invalid") run_invalid(r16);
  else if (mode == "sweep") run_sweep(argv[3]);
  else if (mode == "v13_equiv") run_v13_equiv(argv[3]);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
