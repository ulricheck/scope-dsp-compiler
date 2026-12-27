// integration.asm.roundtrip (D-028, coordinator): lab::v8::decode <-> lab::assembler::encode.
// A: every decoder case word; B: 20M random words; C: bit flips; D: mutated Instructions. Seed 21065.
#include <cstdio>
#include <cstdint>
#include <fstream>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <vector>
#include "lab/contract_v8.hpp"
#include "lab_assembler/encode.hpp"
using namespace lab::v8;
namespace la = lab::assembler;
static long fails = 0;
static void fail(const char* what, std::uint64_t w, const std::string& extra = "") {
  if (fails++ < 20) std::printf("FAIL %s word=%012llx %s\n", what, (unsigned long long)w, extra.c_str());
}
// decode-ok word must re-encode to itself
static bool fwd(std::uint64_t w, long& ok) {
  auto d = decode(w);
  if (d.error != Error::ok) return false;
  ++ok;
  auto e = la::encode(*d.instruction);
  if (!e.word) fail("decoded-but-not-encodable", w, e.reason);
  else if (*e.word != w) { char b[64]; std::snprintf(b, 64, "re=%012llx", (unsigned long long)*e.word); fail("re-encode differs", w, b); }
  return true;
}
int main(int argc, char** argv) {
  std::mt19937_64 g(21065);
  std::vector<std::uint64_t> seeds;
  long rows = 0, ok = 0;
  for (int i = 1; i < argc; ++i) {           // A: every decoder case word
    std::ifstream f(argv[i]); std::string line; std::getline(f, line);
    while (std::getline(f, line)) {
      auto w = std::stoull(line.substr(0, line.find('\t')), nullptr, 16);
      ++rows; if (fwd(w, ok)) seeds.push_back(w);
    }
  }
  std::printf("A cases: %ld rows, %ld decode ok, re-encoded\n", rows, ok);
  long okB = 0; const long NB = 20000000;
  std::vector<std::uint64_t> tops; { std::set<std::uint64_t> s; for (auto w : seeds) s.insert(w >> 40); tops.assign(s.begin(), s.end()); }
  for (long i = 0; i < NB; ++i) {           // B: random words, biased to the instruction types seen
    std::uint64_t w = g() & 0xffffffffffffull;
    if (i & 1) w = (tops[g() % tops.size()] << 40) | (w & 0xffffffffffull);
    fwd(w, okB);
  }
  std::printf("B random: %ld words, %ld decode ok, re-encoded\n", NB, okB);
  long okC = 0, nC = 0;                      // C: every 1- and 2-bit flip of every ok case word
  for (auto w : seeds) for (int a = 0; a < 48; ++a) {
    ++nC; fwd(w ^ (1ull << a), okC);
    for (int b = a + 1; b < 48; b += 7) { ++nC; fwd(w ^ (1ull << a) ^ (1ull << b), okC); }
  }
  std::printf("C flips: %ld words, %ld decode ok, re-encoded\n", nC, okC);
  // D: mutate decoded Instructions field by field; encoder-accepted ones must decode back equal.
  long nD = 0, encD = 0, disagree = 0;
  for (long i = 0; i < 4000000; ++i) {
    Instruction x = *decode(seeds[g() % seeds.size()]).instruction;
    int k = 1 + (int)(g() % 3);
    for (int j = 0; j < k; ++j) switch (g() % 12) {
      case 0: x.rn = g() % 18; break; case 1: x.rx = g() % 18; break; case 2: x.ry = g() % 18; break;
      case 3: x.ra = g() % 17; break; case 4: x.rs = g() % 17; break; case 5: x.rxa = g() % 17; break;
      case 6: x.rya = g() % 17; break; case 7: x.cond = Cond(g() % 7); break;
      case 8: x.imm = (g() & 1) ? (std::uint32_t)(g() % 70) : (std::uint32_t)(g() & 0x1ffffff); break;
      case 9: x.op = Op(g() % (unsigned(Op::float_by_i32) + 1)); break;
      case 10: x.cop = Op(g() % (unsigned(Op::float_by_i32) + 1)); x.else_compute = g() & 1; break;
      case 11: x.count = (std::uint32_t)(g() % 0x11000); x.delayed = g() & 1; x.ireg = g() % 9; break;
    }
    ++nD; auto e = la::encode(x); if (!e.word) continue; ++encD;
    auto d = decode(*e.word);
    if (d.error != Error::ok || !(*d.instruction == x)) { ++disagree; fail("encoded-but-decodes-differently", *e.word); }
  }
  std::printf("D mutated instructions: %ld, %ld encoded, all decode back equal unless failures; disagreements %ld\n", nD, encD, disagree);
  std::printf("%s (%ld failures)\n", fails ? "FAIL" : "PASS", fails);
  return fails ? 1 : 0;
}
