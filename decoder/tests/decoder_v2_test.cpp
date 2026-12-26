// decoder.v2.valid / decoder.v2.invalid / decoder.v2.sweep (contract v0.2)
//
// Usage: decoder_v2_test <valid|invalid|sweep> <path/to/cases_v2.tsv>
//
// Expected values for the table tests come from decoder/cases_v2.tsv, whose
// positive words were derived by hand from the ADSP-21065L Technical
// Reference (decoder/FIELDS_V2.md). The sweeps compare lab::v2::decode with
// an independent mask/value pattern oracle written in this file. Checks never
// use assert(), so they also fail in Release/NDEBUG builds.
#include "lab/contract_v2.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {

using lab::v2::Decoded;
using lab::v2::Error;
using lab::v2::Instruction;
using lab::v2::Op;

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

const char* op_name(Op o) {
  switch (o) {
    case Op::mul_f32: return "mul_f32";
    case Op::mul_ssfr: return "mul_ssfr";
    case Op::dm_load: return "dm_load";
    case Op::dm_store: return "dm_store";
    case Op::jump: return "jump";
  }
  return "?";
}

std::string ins_str(const Instruction& i) {
  char buf[160];
  std::snprintf(buf, sizeof buf, "%s rn=%u rx=%u ry=%u ireg=%u imm=%08x delayed=%d", op_name(i.op), i.rn,
                i.rx, i.ry, i.ireg, static_cast<unsigned>(i.imm), i.delayed ? 1 : 0);
  return buf;
}

// ---------------------------------------------------------------------------
// Independent oracle: each supported form is a (mask, value) pair over the
// fixed bits (from FIELDS_V2.md), and fixed operand-field positions.
struct Pattern {
  Op op;
  std::uint64_t mask, value;
};
constexpr Pattern kPatterns[] = {
    {Op::mul_f32, 0xfffffffff000ULL, 0x013e00130000ULL},   // bits 47-12 fixed
    {Op::mul_ssfr, 0xfffffffff000ULL, 0x013e00179000ULL},  // bits 47-12 fixed
    {Op::dm_load, 0xf1f000000000ULL, 0xa00000000000ULL},   // 47-44, 40, 39-36 fixed
    {Op::dm_store, 0xf1f000000000ULL, 0xa10000000000ULL},
    {Op::jump, 0xffffff000000ULL, 0x063e04000000ULL},      // bits 47-24 fixed
};

Decoded oracle(std::uint64_t w) {
  if ((w >> 48) != 0) return {Error::bad_word, std::nullopt};
  for (const auto& p : kPatterns) {
    if ((w & p.mask) != p.value) continue;
    Instruction i{};
    i.op = p.op;
    switch (p.op) {
      case Op::mul_f32:
      case Op::mul_ssfr:
        i.rn = static_cast<unsigned>((w >> 8) & 15);
        i.rx = static_cast<unsigned>((w >> 4) & 15);
        i.ry = static_cast<unsigned>(w & 15);
        break;
      case Op::dm_load:
      case Op::dm_store:
        i.rn = static_cast<unsigned>((w >> 32) & 15);
        i.ireg = static_cast<unsigned>((w >> 41) & 7);
        i.imm = static_cast<std::uint32_t>(w & 0xffffffffULL);
        break;
      case Op::jump:
        i.imm = static_cast<std::uint32_t>(w & 0xffffffULL);
        i.delayed = true;
        break;
    }
    return {Error::ok, i};
  }
  return {Error::unsupported, std::nullopt};
}

void expect(std::uint64_t w, const Decoded& want, const std::string& ctx) {
  ++g_checks;
  const Decoded got = lab::v2::decode(w);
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
// TSV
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

bool parse_dec(const std::string& s, unsigned limit, unsigned& v) {
  if (s.empty() || s.size() > 2 || (s.size() == 2 && s[0] == '0')) return false;
  v = 0;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<unsigned>(c - '0');
  }
  return v < limit;
}

bool parse_op(const std::string& s, Op& op) {
  for (Op o : {Op::mul_f32, Op::mul_ssfr, Op::dm_load, Op::dm_store, Op::jump})
    if (s == op_name(o)) { op = o; return true; }
  return false;
}

// Field order: word status op rn rx ry ireg imm delayed
bool parse_ok_row(const std::vector<std::string>& f, Row& r) {
  if (f[0].size() != 12 || !parse_op(f[2], r.ins.op)) return false;
  const bool mul = r.ins.op == Op::mul_f32 || r.ins.op == Op::mul_ssfr;
  const bool dm = r.ins.op == Op::dm_load || r.ins.op == Op::dm_store;
  std::uint64_t imm = 0;
  if (mul) {
    if (!parse_dec(f[3], 16, r.ins.rn) || !parse_dec(f[4], 16, r.ins.rx) || !parse_dec(f[5], 16, r.ins.ry))
      return false;
    if (f[6] != "-" || f[7] != "-" || f[8] != "0") return false;
  } else if (dm) {
    if (!parse_dec(f[3], 16, r.ins.rn) || f[4] != "-" || f[5] != "-" || !parse_dec(f[6], 8, r.ins.ireg))
      return false;
    if (!parse_hex(f[7], 8, imm) || f[8] != "0") return false;
  } else {
    if (f[3] != "-" || f[4] != "-" || f[5] != "-" || f[6] != "-") return false;
    if (!parse_hex(f[7], 8, imm) || imm >= (1ULL << 24) || f[8] != "1") return false;
    r.ins.delayed = true;
  }
  r.ins.imm = static_cast<std::uint32_t>(imm);
  return true;
}

bool load(const char* path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    ++n;
    const std::string where = "cases_v2.tsv:" + std::to_string(n);
    if (line.find('\r') != std::string::npos) { fail(where + ": CR found"); continue; }
    if (n == 1) {
      if (line != "word\tstatus\top\trn\trx\try\tireg\timm\tdelayed") { fail("bad header"); return false; }
      continue;
    }
    const auto f = split_tabs(line);
    if (f.size() != 9) { fail(where + ": expected 9 fields"); continue; }
    Row r{n, 0, f[1], Instruction{}};
    if (r.status == "ok") {
      if (!parse_hex(f[0], 12, r.word) || !parse_ok_row(f, r)) { fail(where + ": bad ok row"); continue; }
    } else if (r.status == "unsupported" || r.status == "bad_word") {
      const std::size_t digits = r.status == "bad_word" ? 16 : 12;
      if (!parse_hex(f[0], digits, r.word)) { fail(where + ": bad word"); continue; }
      if (r.status == "bad_word" && (r.word >> 48) == 0) { fail(where + ": bad_word row without bit >= 48"); continue; }
      bool dashes = true;
      for (std::size_t k = 2; k < 9; ++k) dashes = dashes && f[k] == "---";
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
int run_valid(const std::vector<Row>& rows) {
  int counts[5] = {0, 0, 0, 0, 0};
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    ++counts[static_cast<int>(r.ins.op)];
    const std::string ctx = "cases_v2.tsv:" + std::to_string(r.line);
    expect(r.word, Decoded{Error::ok, r.ins}, ctx);
    // The TSV and the oracle are independent statements of the same fields.
    const Decoded o = oracle(r.word);
    if (o.error != Error::ok || !(*o.instruction == r.ins)) fail(ctx + ": oracle disagrees with TSV");
  }
  for (int k = 0; k < 5; ++k)
    if (counts[k] < 3) fail(std::string("fewer than 3 positive rows for ") + op_name(static_cast<Op>(k)));
  std::printf("decoder.v2.valid: mul_f32=%d mul_ssfr=%d dm_load=%d dm_store=%d jump=%d\n", counts[0],
              counts[1], counts[2], counts[3], counts[4]);
  return counts[0] + counts[1] + counts[2] + counts[3] + counts[4];
}

void run_invalid(const std::vector<Row>& rows) {
  int unsup = 0, bad = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    const Error e = r.status == "bad_word" ? Error::bad_word : Error::unsupported;
    (e == Error::bad_word ? bad : unsup)++;
    expect(r.word, err(e), "cases_v2.tsv:" + std::to_string(r.line));
  }
  if (unsup < 20) fail("need at least 20 unsupported rows");
  if (bad < 1) fail("need at least one bad_word row");
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect(b | (std::uint64_t{1} << bit), err(Error::bad_word), "upper bit " + std::to_string(bit));
  std::printf("decoder.v2.invalid: %d unsupported rows, %d bad_word rows\n", unsup, bad);
}

std::uint64_t set_field(std::uint64_t w, unsigned hi, unsigned lo, std::uint64_t v) {
  const std::uint64_t m = ((std::uint64_t{1} << (hi - lo + 1)) - 1) << lo;
  return (w & ~m) | ((v << lo) & m);
}

void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  if (pos.size() < 15) { fail("too few positive rows"); return; }

  // 1) Single-bit flips of every positive word: compared with the oracle,
  //    plus explicit expectations per form for the fixed bits.
  for (const auto& r : pos) {
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases_v2.tsv:" + std::to_string(r.line);
      expect_oracle(w, ctx);
      Instruction want = r.ins;
      switch (r.ins.op) {
        case Op::mul_f32:
        case Op::mul_ssfr:
          if (bit >= 12) { expect(w, err(Error::unsupported), ctx); continue; }
          if (bit < 4) want.ry ^= 1u << bit;
          else if (bit < 8) want.rx ^= 1u << (bit - 4);
          else want.rn ^= 1u << (bit - 8);
          break;
        case Op::dm_load:
        case Op::dm_store:
          if (bit == 44 || (bit >= 36 && bit <= 39) || bit >= 45) { expect(w, err(Error::unsupported), ctx); continue; }
          if (bit < 32) want.imm ^= 1u << bit;
          else if (bit < 36) want.rn ^= 1u << (bit - 32);
          else if (bit == 40) want.op = r.ins.op == Op::dm_load ? Op::dm_store : Op::dm_load;
          else want.ireg ^= 1u << (bit - 41);
          break;
        case Op::jump:
          if (bit >= 24) { expect(w, err(Error::unsupported), ctx); continue; }
          want.imm ^= 1u << bit;
          break;
      }
      expect(w, Decoded{Error::ok, want}, ctx);
    }
  }

  // Bases of each form, taken from the TSV.
  std::uint64_t base[5] = {0, 0, 0, 0, 0};
  for (const auto& r : pos) if (base[static_cast<int>(r.ins.op)] == 0) base[static_cast<int>(r.ins.op)] = r.word;

  // 2) Field sweeps.
  for (int k : {0, 1}) {  // all 4096 register combinations
    for (unsigned n = 0; n < 16; ++n)
      for (unsigned x = 0; x < 16; ++x)
        for (unsigned y = 0; y < 16; ++y) {
          Instruction i{};
          i.op = static_cast<Op>(k);
          i.rn = n; i.rx = x; i.ry = y;
          expect((base[k] & ~std::uint64_t{0xfff}) | (n << 8) | (x << 4) | y, Decoded{Error::ok, i}, "register sweep");
        }
    for (std::uint64_t c = 0; c < 32; ++c)  // every COND
      expect(set_field(base[k], 37, 33, c), c == 31 ? oracle(base[k]) : err(Error::unsupported), "mul cond");
  }
  for (std::uint64_t cu = 0; cu < 4; ++cu)  // every CU/opcode byte, both single and multifunction
    for (std::uint64_t op = 0; op < 256; ++op)
      for (std::uint64_t mf = 0; mf < 2; ++mf) {
        const std::uint64_t w = set_field(set_field(set_field(base[1], 21, 20, cu), 19, 12, op), 22, 22, mf);
        const bool ok = mf == 0 && cu == 1 && (op == 0x30 || op == 0x79);
        if (!ok) expect(w, err(Error::unsupported), "cu/op sweep");
        expect_oracle(w, "cu/op sweep");
      }
  for (std::uint64_t ureg = 0; ureg < 256; ++ureg)  // every UREG code, load and store, G=DM and PM
    for (std::uint64_t d = 0; d < 2; ++d)
      for (std::uint64_t g = 0; g < 2; ++g) {
        const std::uint64_t w = set_field(set_field(set_field(base[2], 39, 32, ureg), 40, 40, d), 44, 44, g);
        if (ureg >= 16 || g == 1) expect(w, err(Error::unsupported), "ureg sweep");
        expect_oracle(w, "ureg sweep");
      }
  for (std::uint64_t i = 0; i < 8; ++i)  // every Ia
    for (std::uint64_t n = 0; n < 16; ++n) {
      Instruction ins{};
      ins.op = Op::dm_store; ins.ireg = static_cast<unsigned>(i); ins.rn = static_cast<unsigned>(n);
      ins.imm = 0x5a5aa5a5u;
      expect(0xa10000000000ULL | (i << 41) | (n << 32) | 0x5a5aa5a5ULL, Decoded{Error::ok, ins}, "ia sweep");
    }
  for (std::uint64_t v = 0; v < 512; ++v) {  // B, A, COND, J, CI over a jump base
    std::uint64_t w = base[4];
    w = set_field(w, 39, 39, v & 1);
    w = set_field(w, 38, 38, (v >> 1) & 1);
    w = set_field(w, 26, 26, (v >> 2) & 1);
    w = set_field(w, 24, 24, (v >> 3) & 1);
    w = set_field(w, 37, 33, (v >> 4) & 31);
    const bool ok = (v & 0xf) == 0x4 && ((v >> 4) & 31) == 31;
    if (!ok) expect(w, err(Error::unsupported), "jump field sweep");
    expect_oracle(w, "jump field sweep");
  }
  for (std::uint64_t t = 0; t < 256; ++t)  // every value of bits 47-40 under each base
    for (int k = 0; k < 5; ++k) expect_oracle(set_field(base[k], 47, 40, t), "type sweep");
  for (std::uint64_t blank = 0; blank < 128; ++blank) {  // jump blank bits 32-27 and 25
    std::uint64_t w = set_field(base[4], 32, 27, blank & 63);
    w = set_field(w, 25, 25, blank >> 6);
    expect(w, blank == 0 ? oracle(base[4]) : err(Error::unsupported), "jump blank");
  }
  for (std::uint64_t blank = 1; blank < 4096; ++blank) {  // Type 2 blank bits 39-38 and 32-23
    const std::uint64_t w = set_field(set_field(base[1], 39, 38, blank & 3), 32, 23, blank >> 2);
    expect(w, err(Error::unsupported), "type2 blank");
  }

  // 3) Random 48-bit words (fixed seed). Any word decoding ok must match the
  //    oracle exactly, and vice versa. Half are biased toward the patterns.
  constexpr std::uint64_t kSeed = 0x21065;
  std::mt19937_64 rng(kSeed);
  long accepted = 0;
  constexpr int kN = 1500000;
  for (int it = 0; it < kN; ++it) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (it % 2 == 0) {
      const Pattern& p = kPatterns[rng() % 5];
      w = (w & ~p.mask) | p.value;
      if (it % 4 == 0) w ^= std::uint64_t{1} << (rng() % 48);
    }
    const Decoded want = oracle(w);
    if (want.error == Error::ok) ++accepted;
    ++g_checks;
    const Decoded got = lab::v2::decode(w);
    const bool same = got.error == want.error && got.instruction.has_value() == want.instruction.has_value() &&
                      (!want.instruction || *got.instruction == *want.instruction);
    if (!same) expect(w, want, "random seed 0x21065 iter " + std::to_string(it));  // reports details
  }
  std::printf("decoder.v2.sweep: random seed 0x21065, %ld of %d accepted\n", accepted, kN);
  if (accepted < kN / 8) fail("random sweep accepted too few words to be meaningful");
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep> cases_v2.tsv\n", argv[0]); return 2; }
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
