// decoder.v17.valid / .invalid / .sweep / .v16_equiv / .manual / .fixtures (contract v0.17, D-053)
//
// Usage: decoder_v17_test <mode> <cases_v17.tsv> <decoder source dir> <research/g21k/fixtures dir>
//
// cases_v17.tsv holds rows composed from the TR layouts (decoder/FIELDS_V17.md) for the three v0.17 forms
// and their neighbours. The decoder source dir supplies every earlier decoder fixture (cases*.tsv); their
// words seed the sweeps. The g21k fixtures dir supplies asm21k words with their source text.
//
// Oracle (DOMAIN_V17 §1), stated per word w as mask / value pairs on bits 47-32 (TR A-63, A-72; Table A-5
// BOP p. A-19, SREG p. A-22; Table A-9 p. A-26):
//   * w >= 2^48                                   -> bad_word
//   * lab::v16::decode(w) is ok                   -> the same instruction (Op index 1:1)
//   * (w & 0xffff00000000) == 0x107b00000000      -> mode1_load_abs, imm = w[31:0]   (T14 G=0 D=0 UREG 0x7B)
//   * (w & 0xffff00000000) == 0x140b00000000      -> bit_set_mode1,  imm = w[31:0]   (T18 BOP 000 SREG 1011)
//   * (w & 0xffff00000000) == 0x142b00000000      -> bit_clr_mode1,  imm = w[31:0]   (T18 BOP 001 SREG 1011)
//   * otherwise                                   -> unsupported
// The sweep also proves that v16 accepts no word of the three patterns, so the order above is immaterial.
// No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v16.hpp"
#include "lab/contract_v17.hpp"

#include <algorithm>
#include <cctype>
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

using lab::v17::Cond;
using lab::v17::Dag;
using lab::v17::Decoded;
using lab::v17::Error;
using lab::v17::Instruction;
using lab::v17::Op;
using U = std::uint64_t;

constexpr int kOps = 96;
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
    "mode1_store_abs", "mode1_store", "modify", "do_until",
    "mode1_load_abs", "bit_set_mode1", "bit_clr_mode1"};
static_assert(static_cast<int>(Op::bit_clr_mode1) == kOps - 1);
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

bool is_new(Op op) { return op == Op::mode1_load_abs || op == Op::bit_set_mode1 || op == Op::bit_clr_mode1; }

// v0.16 decode -> v0.17 shape (the first 93 Op values coincide; Cond/Dag/Error are the same types).
Decoded v16(U w) {
  const lab::v16::Decoded d = lab::v16::decode(w);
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

// ---------------------------------------------------------------------------
// Patterns (bits 47-32). Composed here from the TR fields, not taken from the decoder.
constexpr U kHi = U{0xffff} << 32;
constexpr U t14(U g, U d, U ureg) { return (U{0b000} << 45) | (U{0b100} << 42) | (g << 41) | (d << 40) | (ureg << 32); }
constexpr U t18(U bop, U b36, U sreg) {
  return (U{0b000} << 45) | (U{0b10100} << 40) | (bop << 37) | (b36 << 36) | (sreg << 32);
}
constexpr U kLoad = t14(0, 0, 0x7B);
constexpr U kSet = t18(0b000, 0, 0xB);
constexpr U kClr = t18(0b001, 0, 0xB);
static_assert(kLoad == 0x107b00000000 && kSet == 0x140b00000000 && kClr == 0x142b00000000);

std::optional<Op> pattern(U w) {
  if ((w & kHi) == kLoad) return Op::mode1_load_abs;
  if ((w & kHi) == kSet) return Op::bit_set_mode1;
  if ((w & kHi) == kClr) return Op::bit_clr_mode1;
  return std::nullopt;
}

Decoded expect_new(Op op, U w) {
  Instruction i{};
  i.op = op;
  i.imm = static_cast<std::uint32_t>(w & 0xffffffffu);
  return {Error::ok, i};
}

Decoded oracle(U w) {
  if ((w >> 48) != 0) return err(Error::bad_word);
  const Decoded old = v16(w);
  if (old.error == Error::ok) return old;
  if (const auto p = pattern(w)) return expect_new(*p, w);
  return err(Error::unsupported);
}

bool same(const Decoded& a, const Decoded& b) {
  return a.error == b.error && a.instruction.has_value() == b.instruction.has_value() &&
         (!a.instruction || *a.instruction == *b.instruction);
}

std::map<std::string, long> g_accepts;

void check(U w, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v17::decode(w);
  const Decoded want = oracle(w);
  if (!same(got, want)) {
    fail(ctx + " " + hex(w) + ": got " + res_str(got) + ", expected " + res_str(want));
    return;
  }
  if (got.error != Error::ok && got.instruction) fail(ctx + " " + hex(w) + ": error carries an instruction");
  if (got.error == Error::ok && is_new(got.instruction->op)) {
    ++g_accepts[kOpNames[static_cast<int>(got.instruction->op)]];
    // v16 must reject every word of the three patterns.
    const Decoded old = v16(w);
    if (old.error != Error::unsupported) fail(ctx + " " + hex(w) + ": v16 does not reject a v0.17 pattern word");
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

bool load(const std::string& path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail("cannot open " + path); return false; }
  std::string line;
  int n = 0;
  std::set<U> seen;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = "cases_v17.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != kHeader) { fail("cases_v17.tsv: bad header"); return false; }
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

// Every word (first column) of every decoder fixture cases*.tsv in dir, whatever its header.
std::vector<U> fixture_words(const std::string& dir) {
  std::vector<std::filesystem::path> paths;
  for (const auto& e : std::filesystem::directory_iterator(dir)) {
    const std::string fn = e.path().filename().string();
    if (fn.rfind("cases", 0) == 0 && e.path().extension() == ".tsv") paths.push_back(e.path());
  }
  std::sort(paths.begin(), paths.end());
  std::vector<U> out;
  for (const auto& p : paths) {
    std::ifstream in(p, std::ios::binary);
    std::string line;
    bool first = true;
    while (std::getline(in, line)) {
      if (first) { first = false; continue; }
      const std::string w = line.substr(0, line.find('\t'));
      U v = 0;
      if (parse_hex(w, 12, v) || parse_hex(w, 16, v)) out.push_back(v);
    }
  }
  if (paths.size() < 13) fail("fewer than 13 decoder cases*.tsv files in " + dir);
  return out;
}

// DATA / ADDR pool: edge values, every single bit, and seeded random values.
std::vector<U> low_pool(std::mt19937_64& rng, int nrandom) {
  std::vector<U> p = {0, 0xffffffff, 0x00010000, 0x00001000, 0x0000c106, 0x80000000, 0x00ffffff, 0xff000000,
                      0x7fffffff, 0x00000001, 0x12345678, 0xa5a5a5a5};
  for (int b = 0; b < 32; ++b) p.push_back(U{1} << b);
  for (int k = 0; k < nrandom; ++k) p.push_back(rng() & 0xffffffff);
  return p;
}

// ---------------------------------------------------------------------------
int run_valid(const std::vector<Row>& rows, const std::string& dir) {
  std::map<std::string, int> ok_per_op;
  for (const Row& r : rows) {
    ++g_checks;
    const Decoded got = lab::v17::decode(r.word);
    Decoded want = r.status == "ok" ? Decoded{Error::ok, r.ins}
                 : err(r.status == "bad_word" ? Error::bad_word : Error::unsupported);
    if (!same(got, want)) fail(r.where + " " + hex(r.word) + ": got " + res_str(got) + ", row says " + res_str(want));
    check(r.word, r.where);
    if (r.status == "ok") {
      ++ok_per_op[kOpNames[static_cast<int>(r.ins.op)]];
      if (!is_new(r.ins.op)) fail(r.where + ": ok row of an old op (regression rows live in earlier tables)");
      if (r.ins.cond != Cond::always) fail(r.where + ": cond must be always");
    }
  }
  for (const char* op : {"mode1_load_abs", "bit_set_mode1", "bit_clr_mode1"})
    if (ok_per_op[op] < 5) fail(std::string("cases_v17.tsv: fewer than 5 ok rows for ") + op);
  // Regression: every word of the earlier decoder tables decodes exactly as under v16.
  for (U w : fixture_words(dir)) {
    ++g_checks;
    if (pattern(w)) continue;  // cases_v17 rows themselves
    const Decoded a = lab::v17::decode(w);
    const Decoded b = (w >> 48) ? err(Error::bad_word) : v16(w);
    if (!same(a, b)) fail("regression " + hex(w) + ": v17 " + res_str(a) + ", v16 " + res_str(b));
  }
  return 0;
}

int run_invalid(const std::vector<Row>& rows) {
  std::mt19937_64 rng(170531);
  const std::vector<U> pool = low_pool(rng, 64);
  for (const Row& r : rows) {
    if (r.status == "ok") {
      for (int b = 48; b < 64; ++b) {
        const U x = r.word | (U{1} << b);
        ++g_checks;
        const Decoded d = lab::v17::decode(x);
        if (d.error != Error::bad_word || d.instruction) fail(r.where + " bit " + std::to_string(b) + ": " + res_str(d));
      }
    }
  }
  // Type 18: every BOP x bit 36 x SREG with the DATA pool: only BOP 000 / 001, bit 36 = 0, SREG 1011 decode.
  for (U bop = 0; bop < 8; ++bop)
    for (U b36 = 0; b36 < 2; ++b36)
      for (U s = 0; s < 16; ++s)
        for (U lo : pool) {
          const U w = t18(bop, b36, s) | lo;
          check(w, "T18");
          const Decoded d = lab::v17::decode(w);
          const bool want_ok = b36 == 0 && s == 0xB && bop <= 1;
          if ((d.error == Error::ok) != want_ok) fail("T18 " + hex(w) + ": " + res_str(d));
        }
  // Type 14: every G x D x UREG with the DATA pool. Only G=0 D=0 UREG 7B is new; v16 keeps its own forms.
  for (U g = 0; g < 2; ++g)
    for (U d = 0; d < 2; ++d)
      for (U u = 0; u < 256; ++u)
        for (U lo : pool) {
          const U w = t14(g, d, u) | lo;
          check(w, "T14");
          const Decoded r = lab::v17::decode(w);
          if (r.error == Error::ok && r.instruction->op == Op::mode1_load_abs && !(g == 0 && d == 0 && u == 0x7B))
            fail("T14 " + hex(w) + ": mode1_load_abs outside G=0 D=0 UREG 7B");
        }
  // MODE1 (UREG 0x7B) loads in other types stay unsupported (TR A-34 T3, A-66 T15, A-69 T17; asm21k words).
  for (U w : {U{0xae7b0000c106}, U{0xa47b00000002}, U{0x503e3d800000}, U{0x0f7b00010000}}) {
    ++g_checks;
    const Decoded d = lab::v17::decode(w);
    if (d.error != Error::unsupported) fail("MODE1 load in another type " + hex(w) + ": " + res_str(d));
    check(w, "other type");
  }
  return 0;
}

int run_sweep(const std::vector<Row>& rows, const std::string& dir) {
  std::mt19937_64 rng(170532);
  const std::vector<U> pool = low_pool(rng, 4);
  // Every value of bits 47-32 with the DATA pool (65536 x 48).
  for (U hi = 0; hi < 0x10000; ++hi)
    for (U lo : pool) check((hi << 32) | lo, "hi16");
  // Single-bit and random double flips of every cases_v17 row and every decoder fixture word.
  std::vector<U> seeds;
  for (const Row& r : rows) seeds.push_back(r.word);
  for (U w : fixture_words(dir)) seeds.push_back(w);
  for (U w : seeds) {
    w &= (U{1} << 48) - 1;
    check(w, "seed");
    for (int b = 0; b < 48; ++b) check(w ^ (U{1} << b), "flip");
    for (int k = 0; k < 8; ++k) check(w ^ (U{1} << (rng() % 48)) ^ (U{1} << (rng() % 48)), "flip2");
  }
  // Random words: half forced onto the three patterns.
  const U pats[3] = {kLoad, kSet, kClr};
  for (int k = 0; k < 2000000; ++k) {
    U w = rng() & ((U{1} << 48) - 1);
    if (k & 1) w = pats[(k >> 1) % 3] | (w & 0xffffffff);
    check(w, "random");
  }
  for (const char* op : {"mode1_load_abs", "bit_set_mode1", "bit_clr_mode1"})
    if (g_accepts[op] == 0) fail(std::string("sweep accepted no ") + op);
  return 0;
}

int run_v16_equiv(const std::vector<Row>& rows, const std::string& dir) {
  std::mt19937_64 rng(170533);
  std::vector<U> words;
  for (const Row& r : rows) words.push_back(r.word);
  for (U w : fixture_words(dir)) words.push_back(w);
  const std::size_t n0 = words.size();
  for (std::size_t k = 0; k < n0; ++k)
    for (int b = 0; b < 64; ++b) words.push_back(words[k] ^ (U{1} << b));
  for (int k = 0; k < 8000000; ++k) words.push_back(k % 4 == 0 ? rng() : rng() & ((U{1} << 48) - 1));
  long v16_ok = 0, newly = 0;
  for (U w : words) {
    ++g_checks;
    const lab::v16::Decoded a = lab::v16::decode(w);
    const Decoded b = lab::v17::decode(w);
    if (a.error != Error::unsupported) {
      const Decoded c = a.error == Error::ok ? v16(w) : err(a.error);
      if (!same(b, c)) fail("v16_equiv " + hex(w) + ": v16 " + res_str(c) + ", v17 " + res_str(b));
      if (a.error == Error::ok) ++v16_ok;
      continue;
    }
    if (b.error == Error::unsupported && !b.instruction) continue;
    if (b.error == Error::ok && is_new(b.instruction->op) && pattern(w) == b.instruction->op) { ++newly; continue; }
    fail("v16_equiv " + hex(w) + ": v16 unsupported, v17 " + res_str(b));
  }
  std::printf("v16_equiv: %zu words, %ld v16-ok, %ld newly accepted\n", words.size(), v16_ok, newly);
  if (v16_ok < 1000 || newly < 10) fail("v16_equiv: too few accepted words in the input");
  return 0;
}

// Manual examples. TR p. A-71: BIT SET MODE2 0x00000070; BIT TST ASTAT 0x00002000 (both refused).
// UM p. 2-11: BIT SET MODE1 SRRFL (SRRFL = MODE1 bit 10, UM p. 2-11). UM p. 9-95: bit set mode1 IRPTEN
// (IRPTEN = MODE1 bit 12, UM p. 3-46). Words composed from TR A-72 here.
int run_manual() {
  struct Ex { const char* text; U word; Error e; Op op; std::uint32_t imm; };
  const Ex ex[] = {
      {"BIT SET MODE2 0x00000070 (TR A-71)", t18(0b000, 0, 0xA) | 0x70, Error::unsupported, Op::nop, 0},
      {"BIT TST ASTAT 0x00002000 (TR A-71)", t18(0b100, 0, 0xC) | 0x2000, Error::unsupported, Op::nop, 0},
      {"BIT SET MODE1 SRRFL (UM 2-11)", t18(0b000, 0, 0xB) | (U{1} << 10), Error::ok, Op::bit_set_mode1, 1u << 10},
      {"bit set mode1 IRPTEN (UM 9-95)", t18(0b000, 0, 0xB) | (U{1} << 12), Error::ok, Op::bit_set_mode1, 1u << 12},
  };
  static_assert(t18(0b000, 0, 0xA) == 0x140a00000000 && t18(0b100, 0, 0xC) == 0x148c00000000);
  for (const Ex& x : ex) {
    ++g_checks;
    const Decoded d = lab::v17::decode(x.word);
    const Decoded want = x.e == Error::ok ? expect_new(x.op, x.imm) : err(x.e);
    if (!same(d, want)) fail(std::string(x.text) + " " + hex(x.word) + ": " + res_str(d));
    check(x.word, x.text);
  }
  return 0;
}

// asm21k corpus: every *.tsv in the fixtures dir (recursively) with `text` and `word` columns. Text forms
// `BIT SET MODE1 <n>;`, `BIT CLR MODE1 <n>;` and `MODE1 = DM(<n>);` (n a number) must decode to the v0.17
// op with imm = n; every other word must decode exactly as under v16.
std::string norm(const std::string& s) {
  std::string o;
  for (char c : s) if (!std::isspace(static_cast<unsigned char>(c))) o.push_back(static_cast<char>(std::toupper(static_cast<unsigned char>(c))));
  return o;
}

bool parse_num(const std::string& s, U& v) {
  if (s.size() > 2 && s[0] == '0' && s[1] == 'X') {
    v = 0;
    for (std::size_t k = 2; k < s.size(); ++k) {
      const char c = s[k];
      if (!std::isxdigit(static_cast<unsigned char>(c))) return false;
      v = v * 16 + static_cast<U>(std::isdigit(static_cast<unsigned char>(c)) ? c - '0' : c - 'A' + 10);
    }
    return s.size() <= 10;
  }
  if (s.empty() || s.size() > 10) return false;
  v = 0;
  for (char c : s) { if (!std::isdigit(static_cast<unsigned char>(c))) return false; v = v * 10 + static_cast<U>(c - '0'); }
  return v <= 0xffffffff;
}

std::optional<std::pair<Op, U>> text_form(const std::string& text) {
  std::string t = norm(text);
  if (t.empty() || t.back() != ';') return std::nullopt;
  t.pop_back();
  U v = 0;
  auto tail = [&](const std::string& pre, Op op) -> std::optional<std::pair<Op, U>> {
    if (t.rfind(pre, 0) == 0 && parse_num(t.substr(pre.size()), v)) return std::make_pair(op, v);
    return std::nullopt;
  };
  if (auto r = tail("BITSETMODE1", Op::bit_set_mode1)) return r;
  if (auto r = tail("BITCLRMODE1", Op::bit_clr_mode1)) return r;
  if (t.rfind("MODE1=DM(", 0) == 0 && t.back() == ')' && parse_num(t.substr(9, t.size() - 10), v))
    return std::make_pair(Op::mode1_load_abs, v);
  return std::nullopt;
}

int run_fixtures(const std::string& fdir) {
  std::map<std::string, long> hits;
  long words = 0;
  std::vector<std::filesystem::path> paths;
  for (const auto& e : std::filesystem::recursive_directory_iterator(fdir))
    if (e.is_regular_file() && e.path().extension() == ".tsv") paths.push_back(e.path());
  std::sort(paths.begin(), paths.end());
  for (const auto& p : paths) {
    std::ifstream in(p, std::ios::binary);
    std::string line;
    if (!std::getline(in, line)) continue;
    const auto h = split_tabs(line);
    int ct = -1, cw = -1, cr = -1;
    for (int k = 0; k < static_cast<int>(h.size()); ++k) {
      if (h[static_cast<std::size_t>(k)] == "text") ct = k;
      if (h[static_cast<std::size_t>(k)] == "word") cw = k;
      if (h[static_cast<std::size_t>(k)] == "reloc") cr = k;
    }
    if (ct < 0 || cw < 0) continue;
    int n = 1;
    while (std::getline(in, line)) {
      ++n;
      const auto f = split_tabs(line);
      if (static_cast<int>(f.size()) <= std::max(ct, cw)) continue;
      U w = 0;
      if (!parse_hex(f[static_cast<std::size_t>(cw)], 12, w)) continue;
      const bool reloc = cr >= 0 && static_cast<int>(f.size()) > cr && f[static_cast<std::size_t>(cr)] != "-";
      const std::string where = p.filename().string() + ":" + std::to_string(n);
      ++words;
      ++g_checks;
      const Decoded got = lab::v17::decode(w);
      const auto tf = text_form(f[static_cast<std::size_t>(ct)]);
      if (tf && !reloc) {
        const Decoded want = expect_new(tf->first, tf->second);
        if (!same(got, want)) fail(where + " " + f[static_cast<std::size_t>(ct)] + " " + hex(w) + ": " + res_str(got));
        ++hits[kOpNames[static_cast<int>(tf->first)]];
      } else {
        const Decoded want = v16(w);
        if (!same(got, want)) fail(where + " " + hex(w) + ": v17 " + res_str(got) + ", v16 " + res_str(want));
      }
      check(w, where);
    }
  }
  std::printf("fixtures: %ld asm21k words, set %ld clr %ld load %ld\n", words, hits["bit_set_mode1"],
              hits["bit_clr_mode1"], hits["mode1_load_abs"]);
  for (const char* op : {"mode1_load_abs", "bit_set_mode1", "bit_clr_mode1"})
    if (hits[op] == 0) fail(std::string("no asm21k word for ") + op);
  if (words < 1000) fail("fewer than 1000 asm21k words");
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 5) {
    std::fprintf(stderr, "usage: %s <valid|invalid|sweep|v16_equiv|manual|fixtures> cases_v17.tsv decoder_dir fixtures_dir\n",
                 argv[0]);
    return 2;
  }
  const std::string mode = argv[1];
  std::vector<Row> rows;
  if (!load(argv[2], rows)) {
    std::fprintf(stderr, "%d failures\n", g_failures);
    return 1;
  }
  if (mode == "valid") run_valid(rows, argv[3]);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows, argv[3]);
  else if (mode == "v16_equiv") run_v16_equiv(rows, argv[3]);
  else if (mode == "manual") run_manual();
  else if (mode == "fixtures") run_fixtures(argv[4]);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("decoder.v17.%s: %ld checks, %d failures\n", mode.c_str(), g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
