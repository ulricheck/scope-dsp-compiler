// decoder.valid / decoder.invalid / decoder.sweep
//
// Usage: decoder_test <valid|invalid|sweep> <path/to/cases.tsv>
//
// The expected values come from decoder/cases.tsv, whose positive words were
// derived by hand from the ADSP-21065L Technical Reference (decoder/FIELDS.md).
// Checks never use assert(), so they also fail in Release/NDEBUG builds.
#include "lab/contract.hpp"

#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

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

const char* name(lab::Error e) {
  switch (e) {
    case lab::Error::ok: return "ok";
    case lab::Error::bad_word: return "bad_word";
    case lab::Error::unsupported: return "unsupported";
    case lab::Error::bad_register: return "bad_register";
    case lab::Error::unsupported_number: return "unsupported_number";
  }
  return "?";
}

struct Row {
  int line;
  std::uint64_t word;
  std::string status;
  unsigned dst, lhs, rhs;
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

bool parse_hex(const std::string& s, std::uint64_t& v) {
  if (s.size() != 12 && s.size() != 16) return false;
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
  if (s.empty() || s.size() > 2) return false;
  v = 0;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<unsigned>(c - '0');
  }
  return v < 16;
}

bool load(const char* path, std::vector<Row>& rows) {
  std::ifstream in(path, std::ios::binary);
  if (!in) { fail(std::string("cannot open ") + path); return false; }
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    ++n;
    if (n == 1) {
      if (line != "word\tstatus\tdst\tlhs\trhs") { fail("bad header"); return false; }
      continue;
    }
    auto f = split_tabs(line);
    if (f.size() != 5) { fail("line " + std::to_string(n) + ": expected 5 fields"); continue; }
    Row r{n, 0, f[1], 0, 0, 0};
    if (!parse_hex(f[0], r.word)) { fail("line " + std::to_string(n) + ": bad word"); continue; }
    if (r.status == "ok") {
      if (f[0].size() != 12 || !parse_reg(f[2], r.dst) || !parse_reg(f[3], r.lhs) ||
          !parse_reg(f[4], r.rhs)) {
        fail("line " + std::to_string(n) + ": bad ok row");
        continue;
      }
    } else if (r.status == "unsupported" || r.status == "bad_word") {
      if (f[2] != "---" || f[3] != "---" || f[4] != "---") {
        fail("line " + std::to_string(n) + ": error row needs ---");
        continue;
      }
    } else {
      fail("line " + std::to_string(n) + ": bad status " + r.status);
      continue;
    }
    rows.push_back(r);
  }
  return true;
}

void expect_ok(std::uint64_t w, unsigned d, unsigned l, unsigned r, const std::string& ctx) {
  ++g_checks;
  const lab::Decoded got = lab::decode(w);
  if (got.error != lab::Error::ok || !got.instruction) {
    fail(ctx + " " + hex(w) + ": expected ok, got " + name(got.error));
    return;
  }
  const lab::Instruction& i = *got.instruction;
  if (i.op != lab::Op::mul_f32 || i.dst != d || i.lhs != l || i.rhs != r) {
    fail(ctx + " " + hex(w) + ": wrong instruction dst=" + std::to_string(i.dst) +
         " lhs=" + std::to_string(i.lhs) + " rhs=" + std::to_string(i.rhs) +
         " expected " + std::to_string(d) + "," + std::to_string(l) + "," + std::to_string(r));
  }
}

void expect_err(std::uint64_t w, lab::Error e, const std::string& ctx) {
  ++g_checks;
  const lab::Decoded got = lab::decode(w);
  if (got.error != e) fail(ctx + " " + hex(w) + ": expected " + name(e) + ", got " + name(got.error));
  if (got.instruction) fail(ctx + " " + hex(w) + ": error result carries an instruction");
}

int run_valid(const std::vector<Row>& rows) {
  int ok_rows = 0, distinct = 0;
  for (const auto& r : rows) {
    if (r.status != "ok") continue;
    ++ok_rows;
    if (r.dst != r.lhs && r.lhs != r.rhs && r.dst != r.rhs) ++distinct;
    expect_ok(r.word, r.dst, r.lhs, r.rhs, "cases.tsv:" + std::to_string(r.line));
  }
  if (distinct < 2) fail("need at least two distinct-register positive rows");
  std::printf("decoder.valid: %d ok rows (%d distinct-register)\n", ok_rows, distinct);
  return ok_rows;
}

int run_invalid(const std::vector<Row>& rows) {
  int n = 0, unsup = 0, bad = 0;
  for (const auto& r : rows) {
    if (r.status == "ok") continue;
    ++n;
    const lab::Error e = r.status == "bad_word" ? lab::Error::bad_word : lab::Error::unsupported;
    (e == lab::Error::bad_word ? bad : unsup)++;
    expect_err(r.word, e, "cases.tsv:" + std::to_string(r.line));
  }
  if (unsup < 3) fail("need at least three unsupported rows");
  if (bad < 1) fail("need at least one bad_word row");
  // Every single upper bit, on top of every positive word and on zero.
  std::vector<std::uint64_t> bases{0, 0xffffffffffffULL};
  for (const auto& r : rows) if (r.status == "ok") bases.push_back(r.word);
  for (auto b : bases)
    for (unsigned bit = 48; bit < 64; ++bit)
      expect_err(b | (std::uint64_t{1} << bit), lab::Error::bad_word, "upper bit " + std::to_string(bit));
  std::printf("decoder.invalid: %d error rows (%d unsupported, %d bad_word)\n", n, unsup, bad);
  return n;
}

// Programmatic sweeps around the hand-derived words.
void run_sweep(const std::vector<Row>& rows) {
  std::vector<Row> pos;
  for (const auto& r : rows) if (r.status == "ok") pos.push_back(r);
  if (pos.empty()) { fail("no positive rows"); return; }

  // 1) Single-bit flips of every positive word. Bits 0..11 are the RY, RX,
  //    RN register fields and must change exactly that operand; every other
  //    bit flip must leave the multiply pattern and be rejected.
  for (const auto& r : pos) {
    for (unsigned bit = 0; bit < 48; ++bit) {
      const std::uint64_t w = r.word ^ (std::uint64_t{1} << bit);
      const std::string ctx = "flip bit " + std::to_string(bit) + " of cases.tsv:" + std::to_string(r.line);
      const unsigned m = 1u << (bit % 4);
      if (bit < 4) expect_ok(w, r.dst, r.lhs, r.rhs ^ m, ctx);
      else if (bit < 8) expect_ok(w, r.dst, r.lhs ^ m, r.rhs, ctx);
      else if (bit < 12) expect_ok(w, r.dst ^ m, r.lhs, r.rhs, ctx);
      else expect_err(w, lab::Error::unsupported, ctx);
    }
  }

  // 2) All 4096 register combinations on the first positive word's fixed bits.
  const std::uint64_t fixed = pos[0].word & ~std::uint64_t{0xfff};
  for (unsigned d = 0; d < 16; ++d)
    for (unsigned l = 0; l < 16; ++l)
      for (unsigned r = 0; r < 16; ++r)
        expect_ok(fixed | (d << 8) | (l << 4) | r, d, l, r, "register sweep");

  // 3) Every condition code other than TRUE (31) must be rejected.
  for (std::uint64_t c = 0; c < 31; ++c)
    expect_err((pos[0].word & ~(std::uint64_t{0x1f} << 33)) | (c << 33), lab::Error::unsupported,
               "cond " + std::to_string(c));

  // 4) Every other multiplier/ALU/shifter opcode byte and CU value.
  for (std::uint64_t cu = 0; cu < 4; ++cu)
    for (std::uint64_t op = 0; op < 256; ++op) {
      if (cu == 1 && op == 0x30) continue;
      const std::uint64_t w = (pos[0].word & ~(std::uint64_t{0x3ff} << 12)) | (cu << 20) | (op << 12);
      expect_err(w, lab::Error::unsupported, "cu " + std::to_string(cu) + " op " + std::to_string(op));
    }

  // 5) Random 48-bit words (fixed seed). A word may decode only if its
  //    upper 36 bits equal those of a hand-derived positive word.
  std::mt19937_64 rng(21065);
  long accepted = 0;
  for (int i = 0; i < 1000000; ++i) {
    std::uint64_t w = rng() & 0xffffffffffffULL;
    if (i % 4 == 0) w = fixed | (w & 0xfff);  // 25% near-miss: force pattern then
    if (i % 8 == 0) w ^= std::uint64_t{1} << (12 + (rng() % 36));  // flip one fixed bit
    const lab::Decoded got = lab::decode(w);
    const bool pattern = (w & ~std::uint64_t{0xfff}) == fixed;
    ++g_checks;
    if (got.error == lab::Error::ok) {
      ++accepted;
      if (!pattern) fail("random seed 21065 iter " + std::to_string(i) + " " + hex(w) + ": accepted non-pattern word");
      else if (!got.instruction || got.instruction->op != lab::Op::mul_f32 ||
               got.instruction->dst != ((w >> 8) & 15) || got.instruction->lhs != ((w >> 4) & 15) ||
               got.instruction->rhs != (w & 15))
        fail("random " + hex(w) + ": wrong fields");
    } else {
      if (pattern) fail("random seed 21065 iter " + std::to_string(i) + " " + hex(w) + ": rejected pattern word");
      if (got.error != lab::Error::unsupported || got.instruction)
        fail("random " + hex(w) + ": expected unsupported without instruction");
    }
  }
  std::printf("decoder.sweep: random seed 21065, %ld of 1000000 accepted\n", accepted);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) { std::fprintf(stderr, "usage: %s <valid|invalid|sweep> cases.tsv\n", argv[0]); return 2; }
  std::vector<Row> rows;
  if (!load(argv[2], rows)) return 1;
  const std::string mode = argv[1];
  if (mode == "valid") { if (run_valid(rows) < 2) fail("fewer than two ok rows"); }
  else if (mode == "invalid") run_invalid(rows);
  else if (mode == "sweep") run_sweep(rows);
  else { std::fprintf(stderr, "unknown mode %s\n", mode.c_str()); return 2; }
  std::printf("%ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
