// decoder.v3.valid / decoder.v3.invalid / decoder.v3.sweep (contract v0.3)
//
// Usage: decoder_v3_test <valid|invalid|sweep> <path/to/cases_v3.tsv>
//
// Table tests use decoder/cases_v3.tsv (hand-derived, decoder/FIELDS_V3.md).
// Sweeps compare lab::v3::decode with an independent mask/value oracle in this
// file. No assert(): checks also fail in Release/NDEBUG builds.
#include "lab/contract_v3.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v3::Cond;
using lab::v3::Decoded;
using lab::v3::Error;
using lab::v3::Instruction;
using lab::v3::Op;

constexpr int kOps = 14;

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

const char* const kOpNames[kOps] = {"mul_f32", "mul_ssfr", "add_f32", "sub_f32", "pass_f32",
                                    "comp_f32", "add_i32", "dm_load", "dm_store", "dm_load_abs",
                                    "dm_store_abs", "load_imm", "jump", "nop"};
const char* const kCondNames[7] = {"always", "eq", "ne", "lt", "ge", "le", "gt"};

std::string ins_str(const Instruction& i) {
  char buf[200];
  std::snprintf(buf, sizeof buf, "%s cond=%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d",
                kOpNames[static_cast<int>(i.op)], kCondNames[static_cast<int>(i.cond)], i.rn, i.rx, i.ry,
                i.ireg, static_cast<unsigned>(i.imm), i.delayed ? 1 : 0);
  return buf;
}

// ---------------------------------------------------------------------------
// Independent oracle. Each form: a mask/value pair over its fixed bits
// (FIELDS_V3.md), a flag saying whether bits 37-33 carry a compute COND, and
// which operand fields are taken. Fields not taken are covered by the mask.
enum Take : unsigned { kN = 1, kX = 2, kY = 4, kI = 8, kImm32 = 16, kImm24 = 32, kNR = 64 /* rn from 35-32 */ };
struct Pattern {
  Op op;
  std::uint64_t mask, value;
  bool cond;
  unsigned take;
};
constexpr std::uint64_t kT2 = 0xffc1fffff000ULL;  // bits 47-12 except COND 37-33
constexpr Pattern kPatterns[] = {
    {Op::mul_f32, kT2, 0x010000130000ULL, true, kN | kX | kY},
    {Op::mul_ssfr, kT2, 0x010000179000ULL, true, kN | kX | kY},
    {Op::add_f32, kT2, 0x010000081000ULL, true, kN | kX | kY},
    {Op::sub_f32, kT2, 0x010000082000ULL, true, kN | kX | kY},
    {Op::pass_f32, kT2 | 0xfULL, 0x0100000a1000ULL, true, kN | kX},     // RY must be 0
    {Op::comp_f32, kT2 | 0xf00ULL, 0x01000008a000ULL, true, kX | kY},  // RN must be 0
    {Op::add_i32, kT2, 0x010000001000ULL, true, kN | kX | kY},
    {Op::dm_load, 0xf1f000000000ULL, 0xa00000000000ULL, false, kNR | kI | kImm32},
    {Op::dm_store, 0xf1f000000000ULL, 0xa10000000000ULL, false, kNR | kI | kImm32},
    {Op::dm_load_abs, 0xfff000000000ULL, 0x100000000000ULL, false, kNR | kImm32},
    {Op::dm_store_abs, 0xfff000000000ULL, 0x110000000000ULL, false, kNR | kImm32},
    {Op::load_imm, 0xfff000000000ULL, 0x0f0000000000ULL, false, kNR | kImm32},
    {Op::jump, 0xffffff000000ULL, 0x063e04000000ULL, false, kImm24},
    {Op::nop, 0xffffffffffffULL, 0, false, 0},
};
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
    if (p.take & kN) i.rn = static_cast<unsigned>((w >> 8) & 15);
    if (p.take & kX) i.rx = static_cast<unsigned>((w >> 4) & 15);
    if (p.take & kY) i.ry = static_cast<unsigned>(w & 15);
    if (p.take & kNR) i.rn = static_cast<unsigned>((w >> 32) & 15);
    if (p.take & kI) i.ireg = static_cast<unsigned>((w >> 41) & 7);
    if (p.take & kImm32) i.imm = static_cast<std::uint32_t>(w & 0xffffffffULL);
    if (p.take & kImm24) { i.imm = static_cast<std::uint32_t>(w & 0xffffffULL); i.delayed = true; }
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
  const Decoded got = lab::v3::decode(w);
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

// ---------------------------------------------------------------------------
// TSV: word status op cond rn rx ry ireg imm delayed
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

// "-" -> unused (value 0, used=false); decimal 0..limit-1 otherwise.
bool parse_field(const std::string& s, unsigned limit, bool want_used, unsigned& v) {
  v = 0;
  if (!want_used) return s == "-";
  if (s.empty() || s.size() > 2 || (s.size() == 2 && s[0] == '0')) return false;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<unsigned>(c - '0');
  }
  return v < limit;
}

bool parse_ok_row(const std::vector<std::string>& f, Row& r) {
  int op = -1, cond = -1;
  for (int k = 0; k < kOps; ++k) if (f[2] == kOpNames[k]) op = k;
  for (int k = 0; k < 7; ++k) if (f[3] == kCondNames[k]) cond = k;
  if (f[0].size() != 12 || op < 0 || cond < 0) return false;
  r.ins.op = static_cast<Op>(op);
  r.ins.cond = static_cast<Cond>(cond);
  const Op o = r.ins.op;
  const bool compute = op <= static_cast<int>(Op::add_i32);
  if (!compute && r.ins.cond != Cond::always) return false;
  const bool dm_i = o == Op::dm_load || o == Op::dm_store;
  const bool rn_used = (compute && o != Op::comp_f32) || dm_i || o == Op::dm_load_abs ||
                       o == Op::dm_store_abs || o == Op::load_imm;
  const bool rx_used = compute;
  const bool ry_used = compute && o != Op::pass_f32;
  const bool imm_used = dm_i || o == Op::dm_load_abs || o == Op::dm_store_abs || o == Op::load_imm || o == Op::jump;
  if (!parse_field(f[4], 16, rn_used, r.ins.rn) || !parse_field(f[5], 16, rx_used, r.ins.rx) ||
      !parse_field(f[6], 16, ry_used, r.ins.ry) || !parse_field(f[7], 8, dm_i, r.ins.ireg))
    return false;
  std::uint64_t imm = 0;
  if (imm_used) {
    if (!parse_hex(f[8], 8, imm)) return false;
    if (o == Op::jump && imm >= (1ULL << 24)) return false;
  } else if (f[8] != "-") {
    return false;
  }
  r.ins.imm = static_cast<std::uint32_t>(imm);
  if (f[9] != (o == Op::jump ? "1" : "0")) return false;
  r.ins.delayed = o == Op::jump;
  return true;
}

bool load(const char* path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = "cases_v3.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed") { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != 10) { fail(where + ": expected 10 fields"); continue; }
    Row r{n, 0, f[1], Instruction{}};
    if (r.status == "ok") {
      if (!parse_hex(f[0], 12, r.word) || !parse_ok_row(f, r)) { fail(where + ": bad ok row"); continue; }
    } else if (r.status == "unsupported" || r.status == "bad_word") {
      if (!parse_hex(f[0], r.status == "bad_word" ? 16 : 12, r.word)) { fail(where + ": bad word"); continue; }
      if (r.status == "bad_word" && (r.word >> 48) == 0) { fail(where + ": bad_word row without bit >= 48"); continue; }
      bool dashes = true;
      for (std::size_t k = 2; k < 10; ++k) dashes = dashes && f[k] == "---";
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
  int conds[7] = {};
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    ++counts[static_cast<int>(r.ins.op)];
    ++conds[static_cast<int>(r.ins.cond)];
    const std::string ctx = "cases_v3.tsv:" + std::to_string(r.line);
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    if (!same(oracle(r.word), Decoded{Error::ok, r.ins})) fail(ctx + ": oracle disagrees with TSV");
  }
  for (int k = 0; k < kOps; ++k) {
    // NOP has exactly one canonical word (all bits fixed, FIELDS_V3.md).
    const int need = static_cast<Op>(k) == Op::nop ? 1 : 3;
    if (counts[k] < need) fail(std::string("too few positive rows for ") + kOpNames[k]);
  }
  for (int k = 0; k < 7; ++k)
    if (conds[k] < 1) fail(std::string("no positive row for condition ") + kCondNames[k]);
  std::printf("decoder.v3.valid:");
  for (int k = 0; k < kOps; ++k) std::printf(" %s=%d", kOpNames[k], counts[k]);
  std::printf("\n");
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    expect(r.word, err(e), "cases_v3.tsv:" + std::to_string(r.line));
    if (!same(oracle(r.word), err(e))) fail("cases_v3.tsv:" + std::to_string(r.line) + ": oracle disagrees with TSV");
  }
  if (unsup < 40) fail("need at least 40 unsupported rows");
  if (bad < 1) fail("need at least one bad_word row");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  std::printf("decoder.v3.invalid: %d unsupported rows, %d bad_word rows\n", unsup, bad);
}

std::uint64_t set_field(std::uint64_t w, unsigned hi, unsigned lo, std::uint64_t v) {
  const std::uint64_t m = ((std::uint64_t{1} << (hi - lo + 1)) - 1) << lo;
  return (w & ~m) | ((v << lo) & m);
}

void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  if (pos.size() < 40) { fail("too few positive rows"); return; }

  // 1) Single-bit flips of every positive word, against the oracle, plus
  //    explicit expectations for the fixed (non-operand) bits.
  for (const auto& r : pos) {
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases_v3.tsv:" + std::to_string(r.line);
      expect_oracle(w, ctx);
      const Op o = r.ins.op;
      const bool compute = static_cast<int>(o) <= static_cast<int>(Op::add_i32);
      bool fixed = false;
      // Opcode bits 19-12 are left to the oracle: one flip links add_f32/add_i32
      // (bit 19), add_f32/pass_f32 (bit 17) and sub_f32/comp_f32 (bit 15).
      if (compute) fixed = bit >= 20 && !(bit >= 33 && bit <= 37);  // COND bits may map to another cond
      if (compute && o == Op::pass_f32 && bit < 4) fixed = true;
      if (compute && o == Op::comp_f32 && bit >= 8 && bit < 12) fixed = true;
      if (o == Op::dm_load || o == Op::dm_store) fixed = bit >= 44 || (bit >= 36 && bit <= 39);
      if (o == Op::dm_load_abs || o == Op::dm_store_abs || o == Op::load_imm)
        fixed = bit >= 41 || (bit >= 36 && bit <= 39);
      if (o == Op::jump) fixed = bit >= 24;
      if (o == Op::nop) fixed = true;
      // Bit 44 turns 000 00001 (Type 2) into 000 10001 (Type 14 store) and
      // 000 00000 (NOP) into 000 10000 (Type 14 load): left to the oracle.
      if ((compute || o == Op::nop) && bit == 44) fixed = false;
      if (fixed) expect(w, err(Error::unsupported), ctx);
    }
  }

  std::uint64_t base[kOps] = {};
  for (const auto& r : pos) if (base[static_cast<int>(r.ins.op)] == 0) base[static_cast<int>(r.ins.op)] = r.word;

  // 2) Field sweeps.
  for (int k = 0; k <= static_cast<int>(Op::add_i32); ++k) {
    for (unsigned v = 0; v < 4096; ++v) expect_oracle((base[k] & ~std::uint64_t{0xfff}) | v, "register sweep");
    for (std::uint64_t c = 0; c < 32; ++c) {
      const std::uint64_t w = set_field(base[k], 37, 33, c);
      const bool in = c == 31 || c == 0 || c == 16 || c == 1 || c == 17 || c == 2 || c == 18;
      if (!in) expect(w, err(Error::unsupported), "cond sweep");
      else expect_oracle(w, "cond sweep");
    }
  }
  for (std::uint64_t cu = 0; cu < 4; ++cu)
    for (std::uint64_t op = 0; op < 256; ++op)
      for (std::uint64_t mf = 0; mf < 2; ++mf) {
        const std::uint64_t w = set_field(set_field(set_field(base[0], 21, 20, cu), 19, 12, op), 22, 22, mf);
        const bool in = mf == 0 && ((cu == 1 && (op == 0x30 || op == 0x79)) ||
                                    (cu == 0 && (op == 0x01 || op == 0x81 || op == 0x82 || op == 0xa1 || op == 0x8a)));
        if (!in) expect(w, err(Error::unsupported), "cu/op sweep");
        else expect_oracle(w, "cu/op sweep");
      }
  for (std::uint64_t ureg = 0; ureg < 256; ++ureg) {
    for (std::uint64_t gd = 0; gd < 4; ++gd) {  // Type 14: G, D
      const std::uint64_t w = set_field(set_field(base[static_cast<int>(Op::dm_load_abs)], 39, 32, ureg), 41, 40, gd);
      if (ureg >= 16 || gd >= 2) expect(w, err(Error::unsupported), "type14 ureg sweep");
      else expect_oracle(w, "type14 ureg sweep");
    }
    const std::uint64_t w17 = set_field(base[static_cast<int>(Op::load_imm)], 39, 32, ureg);
    if (ureg >= 16) expect(w17, err(Error::unsupported), "type17 ureg sweep");
    else expect_oracle(w17, "type17 ureg sweep");
    for (std::uint64_t gd = 0; gd < 4; ++gd) {  // Type 15: G (44), D (40)
      std::uint64_t w = set_field(base[static_cast<int>(Op::dm_load)], 39, 32, ureg);
      w = set_field(set_field(w, 44, 44, gd >> 1), 40, 40, gd & 1);
      if (ureg >= 16 || gd >= 2) expect(w, err(Error::unsupported), "type15 ureg sweep");
      else expect_oracle(w, "type15 ureg sweep");
    }
  }
  for (std::uint64_t v = 0; v < 512; ++v) {  // Type 8: B, A, J, CI, COND
    std::uint64_t w = base[static_cast<int>(Op::jump)];
    w = set_field(w, 39, 39, v & 1);
    w = set_field(w, 38, 38, (v >> 1) & 1);
    w = set_field(w, 26, 26, (v >> 2) & 1);
    w = set_field(w, 24, 24, (v >> 3) & 1);
    w = set_field(w, 37, 33, (v >> 4) & 31);
    if (!((v & 0xf) == 0x4 && ((v >> 4) & 31) == 31)) expect(w, err(Error::unsupported), "jump field sweep");
    else expect_oracle(w, "jump field sweep");
  }
  for (std::uint64_t t = 0; t < 256; ++t)  // every value of bits 47-40 under each base
    for (int k = 0; k < kOps; ++k) expect_oracle(set_field(base[k], 47, 40, t), "type sweep");
  for (unsigned bit = 0; bit < 40; ++bit)  // NOP: every single body bit
    expect(std::uint64_t{1} << bit, err(Error::unsupported), "nop body bit");
  for (std::uint64_t blank = 1; blank < 4096; ++blank)  // Type 2 blank bits 39-38, 32-23
    for (int k : {0, 2, 6})
      expect(set_field(set_field(base[k], 39, 38, blank & 3), 32, 23, blank >> 2), err(Error::unsupported), "type2 blank");

  // 3) Random 48-bit words, seed 0x21065. Half are biased toward a pattern
  //    (with a random COND for compute forms), a quarter get one extra flip.
  std::mt19937_64 rng(0x21065);
  long accepted = 0;
  constexpr int kNIter = 2000000;
  for (int it = 0; it < kNIter; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 2 == 0) {
      const Pattern& p = kPatterns[rng() % kOps];
      w = (w & ~p.mask) | p.value;
      if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    }
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++accepted;
    ++g_checks;
    if (!same(lab::v3::decode(w), want)) expect(w, want, "random seed 0x21065 iter " + std::to_string(it));
  }
  std::printf("decoder.v3.sweep: random seed 0x21065, %ld of %d accepted\n", accepted, kNIter);
  if (accepted < kNIter / 10) fail("random sweep accepted too few words to be meaningful");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep> cases_v3.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") run_valid(rows);
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
