// SHARC Lab module lane: encoder tests (module.encoder.*).
//
//   external <gain.tsv> <review_cases.tsv>
//       (a) VALIDATION against words derived outside this lane and outside the
//           decoder lane: the coordinator's hand-assembled gain kernel and the
//           coordinator's review cases (ok rows). Prints the agreement count.
//   roundtrip
//       (b) CONSISTENCY ONLY: decode(encode(x)) == x with the real lab_decoder
//           over exhaustive / seeded field sweeps. This is not validation: two
//           lab implementations can share a misreading of the manual.
//   negative
//       rejected fields and forms.
//   golden
//       hand-computed words for field-isolation cases (each field toggled once),
//       computed in this file from the TR layout with plain arithmetic.
//
// All checks use explicit comparisons (no assert), so they fail in Release.
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "lab/contract_v2.hpp"
#include "lab_module/encoder.hpp"

namespace {

using lab::module::encode;
using lab::module::EncodeError;
using lab::v2::Instruction;
using lab::v2::Op;

int g_fail = 0;

void fail(const std::string& msg) {
  if (g_fail < 20) std::cerr << "FAIL: " << msg << "\n";
  ++g_fail;
}

std::string hex12(std::uint64_t w) {
  char buf[32];
  std::snprintf(buf, sizeof buf, "%012llx", static_cast<unsigned long long>(w));
  return buf;
}

std::vector<std::string> split_tabs(const std::string& line) {
  std::vector<std::string> out;
  std::string cur;
  std::istringstream ss(line);
  while (std::getline(ss, cur, '\t')) out.push_back(cur);
  return out;
}

bool parse_op(const std::string& s, Op& op) {
  if (s == "mul_f32") op = Op::mul_f32;
  else if (s == "mul_ssfr") op = Op::mul_ssfr;
  else if (s == "dm_load") op = Op::dm_load;
  else if (s == "dm_store") op = Op::dm_store;
  else if (s == "jump") op = Op::jump;
  else return false;
  return true;
}

unsigned dec_or_zero(const std::string& s) { return s == "-" ? 0u : static_cast<unsigned>(std::stoul(s, nullptr, 10)); }
std::uint64_t hex_or_zero(const std::string& s) { return s == "-" ? 0u : std::stoull(s, nullptr, 16); }

// ---------------------------------------------------------------- (a) external
int run_external(const std::string& gain_path, const std::string& review_path) {
  int agree = 0, rows = 0;
  {
    std::ifstream in(gain_path);
    if (!in) { fail("cannot open " + gain_path); return 1; }
    std::string line;
    std::getline(in, line);
    if (line.rfind("pm_addr\tword\top\trn\trx\try\tireg\timm\tdelayed", 0) != 0) fail("gain.tsv header changed: " + line);
    while (std::getline(in, line)) {
      if (line.empty()) continue;
      auto f = split_tabs(line);
      if (f.size() < 9) { fail("short gain row: " + line); continue; }
      Instruction ins{};
      if (!parse_op(f[2], ins.op)) { fail("unknown op " + f[2]); continue; }
      ins.rn = dec_or_zero(f[3]);
      ins.rx = dec_or_zero(f[4]);
      ins.ry = dec_or_zero(f[5]);
      ins.ireg = dec_or_zero(f[6]);
      ins.imm = static_cast<std::uint32_t>(hex_or_zero(f[7]));
      ins.delayed = f[8] == "1";
      ++rows;
      auto e = encode(ins);
      const std::uint64_t want = std::stoull(f[1], nullptr, 16);
      if (e.error != EncodeError::ok) fail("gain row " + f[0] + " rejected: " + lab::module::to_string(e.error));
      else if (e.word != want) fail("gain row " + f[0] + " encoded " + hex12(e.word) + " want " + f[1]);
      else ++agree;
    }
  }
  int review_ok = 0;
  {
    std::ifstream in(review_path);
    if (!in) { fail("cannot open " + review_path); return 1; }
    std::string line;
    std::getline(in, line);
    if (line != "word\tstatus\tdst\tlhs\trhs") fail("review_cases.tsv header changed: " + line);
    while (std::getline(in, line)) {
      auto f = split_tabs(line);
      if (f.size() != 5 || f[1] != "ok") continue;
      ++review_ok;
      ++rows;
      // v0.1 review cases are all Fn = Fx * Fy (contract.hpp, mul_f32).
      Instruction ins{Op::mul_f32, dec_or_zero(f[2]), dec_or_zero(f[3]), dec_or_zero(f[4]), 0, 0, false};
      auto e = encode(ins);
      const std::uint64_t want = std::stoull(f[0], nullptr, 16);
      if (e.error != EncodeError::ok || e.word != want) fail("review row " + f[0] + " encoded " + hex12(e.word));
      else ++agree;
    }
  }
  if (rows != 8 || review_ok != 3) fail("expected 5 gain rows + 3 review ok rows, got " + std::to_string(rows));
  std::cout << "external agreements: " << agree << "/" << rows << "\n";
  return g_fail == 0 ? 0 : 1;
}

// ---------------------------------------------------------------- golden
// Words computed here by plain arithmetic from the TR layouts (ENCODER.md §2),
// to isolate each field: base word plus a single field change.
int run_golden() {
  struct Case { Instruction ins; std::uint64_t want; const char* what; };
  const std::uint64_t t2 = (0x01ull << 40) | (31ull << 33);          // type 2, COND TRUE
  const std::uint64_t t15 = 0x5ull << 45;                           // 101
  const std::uint64_t t8 = (0x06ull << 40) | (31ull << 33) | (1ull << 26);
  const Case cases[] = {
      {{Op::mul_f32, 0, 0, 0, 0, 0, false}, t2 | (1ull << 20) | (0x30ull << 12), "F0=F0*F0"},
      {{Op::mul_f32, 15, 0, 0, 0, 0, false}, t2 | (1ull << 20) | (0x30ull << 12) | (15ull << 8), "rn field 11:8"},
      {{Op::mul_f32, 0, 15, 0, 0, 0, false}, t2 | (1ull << 20) | (0x30ull << 12) | (15ull << 4), "rx field 7:4"},
      {{Op::mul_f32, 0, 0, 15, 0, 0, false}, t2 | (1ull << 20) | (0x30ull << 12) | 15ull, "ry field 3:0"},
      {{Op::mul_ssfr, 0, 0, 0, 0, 0, false}, t2 | (1ull << 20) | (0x79ull << 12), "R0=R0*R0 (SSFR)"},
      {{Op::dm_load, 0, 0, 0, 0, 0, false}, t15, "R0=DM(0,I0)"},
      {{Op::dm_store, 0, 0, 0, 0, 0, false}, t15 | (1ull << 40), "D bit 40"},
      {{Op::dm_load, 15, 0, 0, 0, 0, false}, t15 | (15ull << 32), "UREG 39:32"},
      {{Op::dm_load, 0, 0, 0, 7, 0, false}, t15 | (7ull << 41), "I field 43:41"},
      {{Op::dm_load, 0, 0, 0, 0, 0xFFFFFFFFu, false}, t15 | 0xFFFFFFFFull, "DATA 31:0"},
      {{Op::jump, 0, 0, 0, 0, 0, true}, t8, "JUMP 0 (DB)"},
      {{Op::jump, 0, 0, 0, 0, 0xFFFFFF, true}, t8 | 0xFFFFFFull, "ADDR 23:0"},
  };
  for (const auto& c : cases) {
    auto e = encode(c.ins);
    if (e.error != EncodeError::ok || e.word != c.want)
      fail(std::string("golden ") + c.what + ": got " + hex12(e.word) + " want " + hex12(c.want));
  }
  return g_fail == 0 ? 0 : 1;
}

// ---------------------------------------------------------------- negative
int run_negative() {
  struct Case { Instruction ins; EncodeError want; const char* what; };
  const Case cases[] = {
      {{Op::mul_f32, 16, 0, 0, 0, 0, false}, EncodeError::bad_register, "rn 16"},
      {{Op::mul_ssfr, 0, 16, 0, 0, 0, false}, EncodeError::bad_register, "rx 16"},
      {{Op::mul_ssfr, 0, 0, 99, 0, 0, false}, EncodeError::bad_register, "ry 99"},
      {{Op::mul_f32, 0, 0, 0, 1, 0, false}, EncodeError::bad_field, "mul with ireg"},
      {{Op::mul_f32, 0, 0, 0, 0, 1, false}, EncodeError::bad_field, "mul with imm"},
      {{Op::mul_f32, 0, 0, 0, 0, 0, true}, EncodeError::unsupported, "mul delayed"},
      {{Op::dm_load, 16, 0, 0, 0, 0, false}, EncodeError::bad_register, "load R16"},
      {{Op::dm_store, 0, 0, 0, 8, 0, false}, EncodeError::bad_register, "store I8 (DAG2)"},
      {{Op::dm_load, 0, 1, 0, 0, 0, false}, EncodeError::bad_field, "load with rx"},
      {{Op::dm_store, 0, 0, 1, 0, 0, false}, EncodeError::bad_field, "store with ry"},
      {{Op::dm_load, 0, 0, 0, 0, 0, true}, EncodeError::unsupported, "load delayed"},
      {{Op::jump, 0, 0, 0, 0, 0, false}, EncodeError::unsupported, "non-delayed jump"},
      {{Op::jump, 0, 0, 0, 0, 1u << 24, true}, EncodeError::bad_field, "jump addr 2^24"},
      {{Op::jump, 0, 0, 0, 0, 0xFFFFFFFFu, true}, EncodeError::bad_field, "jump addr 2^32-1"},
      {{Op::jump, 1, 0, 0, 0, 0, true}, EncodeError::bad_field, "jump with rn"},
      {{Op::jump, 0, 0, 0, 7, 0, true}, EncodeError::bad_field, "jump with ireg"},
      {{static_cast<Op>(5), 0, 0, 0, 0, 0, false}, EncodeError::unsupported, "op outside enum"},
      {{static_cast<Op>(255), 0, 0, 0, 0, 0, false}, EncodeError::unsupported, "op 255"},
  };
  for (const auto& c : cases) {
    auto e = encode(c.ins);
    if (e.error != c.want)
      fail(std::string("negative ") + c.what + ": got " + lab::module::to_string(e.error) + " want " +
           lab::module::to_string(c.want));
    if (e.error != EncodeError::ok && e.word != 0) fail(std::string("negative ") + c.what + ": word not zero");
  }
  return g_fail == 0 ? 0 : 1;
}

// ---------------------------------------------------------------- (b) roundtrip
std::uint64_t g_checked = 0;

#if defined(LAB_MODULE_HAVE_DECODER)
void rt(const Instruction& ins) {
  auto e = encode(ins);
  if (e.error != EncodeError::ok) { fail("roundtrip: valid instruction rejected"); return; }
  if (e.word >> 48) { fail("roundtrip: word exceeds 48 bits " + hex12(e.word)); return; }
  auto d = lab::v2::decode(e.word);
  ++g_checked;
  if (d.error != lab::v2::Error::ok || !d.instruction || !(*d.instruction == ins))
    fail("roundtrip mismatch for word " + hex12(e.word));
}
#endif

int run_roundtrip() {
#if !defined(LAB_MODULE_HAVE_DECODER)
  std::cerr << "lab_decoder not available\n";
  return 1;
#else
  for (Op op : {Op::mul_f32, Op::mul_ssfr})
    for (unsigned n = 0; n < 16; ++n)
      for (unsigned x = 0; x < 16; ++x)
        for (unsigned y = 0; y < 16; ++y) rt({op, n, x, y, 0, 0, false});
  // dm forms: every (rn, ireg) with walking-one/zero modifiers plus seeded values.
  std::vector<std::uint32_t> imms = {0u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu, 0xC100u, 0xC104u};
  for (unsigned b = 0; b < 32; ++b) {
    imms.push_back(1u << b);
    imms.push_back(~(1u << b));
  }
  std::uint64_t s = 21065;  // seed (LCG, Knuth MMIX constants)
  for (int i = 0; i < 256; ++i) {
    s = s * 6364136223846793005ull + 1442695040888963407ull;
    imms.push_back(static_cast<std::uint32_t>(s >> 32));
  }
  for (Op op : {Op::dm_load, Op::dm_store})
    for (unsigned n = 0; n < 16; ++n)
      for (unsigned i = 0; i < 8; ++i)
        for (auto imm : imms) rt({op, n, 0, 0, i, imm, false});
  // jump: exhaustive over all 2^24 targets.
  for (std::uint32_t a = 0; a < (1u << 24); ++a) rt({Op::jump, 0, 0, 0, 0, a, true});
  std::cout << "roundtrip (consistency, not validation): " << g_checked << " instructions\n";
  return g_fail == 0 ? 0 : 1;
#endif
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 2) { std::cerr << "usage: module_encoder_test external|golden|negative|roundtrip ...\n"; return 2; }
  const std::string mode = argv[1];
  int rc = 2;
  if (mode == "external" && argc == 4) rc = run_external(argv[2], argv[3]);
  else if (mode == "golden") rc = run_golden();
  else if (mode == "negative") rc = run_negative();
  else if (mode == "roundtrip") rc = run_roundtrip();
  if (g_fail) std::cerr << g_fail << " failure(s)\n";
  return g_fail ? 1 : rc;
}
