// decoder.v17.type14_reloc (ASYNC-PADS.md §8 OPEN-1): a Type 14 load `Rn = DM(<addr32>)` decodes to the same
// Instruction for every 32-bit address, with only `imm` changing, so a type-3 `input<i>` relocation (and the
// daemon's later low-16-bit rewire, sysmsg 6) cannot change what the word is.
//
// Usage: decoder_v17_reloc_test <research/g21k/fixtures dir>
//
// Oracle (TR p. A-63, Type 14: 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR; decoder/FIELDS_V3.md,
// FIELDS_V9.md, FIELDS_V17.md; derivation in decoder/FIELDS_V17.md "Type 14 relocation"):
//   * the relocation field of type 3 is bytes 2..5 of the big-endian 48-bit word = bits 31-0 = ADDR
//     (module/loader/reimpl_check.py relocate_section `p, nb = 6 * off + 2, 4`; asm21k R_ADDR32 field_bits 31:0);
//   * for every load form F (bits 47-32 fixed) and every A in [0, 2^32): decode(F | A) is ok, its Instruction
//     with imm cleared equals decode(F)'s, and imm == A.
// Forms: Rn = DM(A) for n = 0..15 (UREG 0000 nnnn; Fn = DM(A) is the same word, asm21k `F4 = DM(_priv + 0x10)`
// = 100400000010); the DAG1 loads Ia/Ma/La/Ba = DM(A) (sharc-kc puts a param step into M this way) and
// MODE1 = DM(A). The store forms (D = 1) are checked the same way, to show a relocation cannot turn a load into
// a store or the reverse. No assert(): checks also fail in Release/NDEBUG.
#include "lab/contract_v17.hpp"

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <random>
#include <sstream>
#include <string>
#include <vector>

namespace {

using lab::v17::Decoded;
using lab::v17::Error;
using lab::v17::Instruction;
using lab::v17::Op;
using U = std::uint64_t;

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

// The loader's type-3 patch, byte for byte as module/loader/reimpl_check.py relocate_section does it on the
// 6-byte big-endian PM word: p = 2, nb = 4.
U patch_type3(U w, std::uint32_t v) {
  unsigned char b[6];
  for (int i = 0; i < 6; ++i) b[i] = static_cast<unsigned char>(w >> (8 * (5 - i)));
  for (int i = 0; i < 4; ++i) b[2 + i] = static_cast<unsigned char>(v >> (8 * (3 - i)));
  U out = 0;
  for (int i = 0; i < 6; ++i) out = (out << 8) | b[i];
  return out;
}

// sysmsg 6 (module/HANDOFF.md op tuples): the low 16 bits of the PM word := value.
U patch_low16(U w, std::uint32_t v) { return (w & ~U{0xFFFF}) | (v & 0xFFFF); }

struct Form {
  U top;  // bits 47-32 of the word, ADDR = 0
  Op op;
  std::string name;
};

std::vector<Form> forms() {
  std::vector<Form> f;
  for (unsigned n = 0; n < 16; ++n) {
    f.push_back({U{0x1000} | n, Op::dm_load_abs, "R" + std::to_string(n) + " = DM(A)"});
    f.push_back({U{0x1100} | n, Op::dm_store_abs, "DM(A) = R" + std::to_string(n)});
  }
  const char* dag = "IMLB";
  for (unsigned g = 0; g < 4; ++g)
    for (unsigned k = 0; k < 8; ++k) {
      const std::string r = std::string(1, dag[g]) + std::to_string(k);
      f.push_back({U{0x1000} | ((g + 1) << 4) | k, Op::dag_load_abs, r + " = DM(A)"});
      f.push_back({U{0x1100} | ((g + 1) << 4) | k, Op::dag_store_abs, "DM(A) = " + r});
    }
  f.push_back({U{0x107B}, Op::mode1_load_abs, "MODE1 = DM(A)"});
  f.push_back({U{0x117B}, Op::mode1_store_abs, "DM(A) = MODE1"});
  return f;
}

// One form at one address: decode must give the reference Instruction with imm = A.
void check_at(const Form& f, const Instruction& ref, std::uint32_t a) {
  const U w = (f.top << 32) | a;
  ++g_checks;
  const Decoded d = lab::v17::decode(w);
  if (d.error != Error::ok || !d.instruction) {
    fail(f.name + " " + hex(w) + ": not ok");
    return;
  }
  Instruction got = *d.instruction;
  if (got.imm != a) fail(f.name + " " + hex(w) + ": imm != ADDR");
  got.imm = 0;
  if (!(got == ref)) fail(f.name + " " + hex(w) + ": Instruction differs from ADDR = 0 in a field other than imm");
}

std::vector<std::uint32_t> addresses() {
  std::vector<std::uint32_t> a;
  for (std::uint32_t v = 0; v < 0x20000; ++v) a.push_back(v);  // 16-bit input range and the short-word region
  for (std::uint32_t h = 0; h < 0x10000; ++h) {                // every upper half
    a.push_back(h << 16);
    a.push_back((h << 16) | 0xFFFF);
    a.push_back((h << 16) | 0xC514);                           // _null, the unlinked input
  }
  for (unsigned i = 0; i < 32; ++i)
    for (unsigned j = i; j < 32; ++j) {
      const std::uint32_t m = (std::uint32_t{1} << i) | (std::uint32_t{1} << j);
      a.push_back(m);
      a.push_back(~m);
    }
  for (std::uint32_t v : {0x7FFFFFFFu, 0x80000000u, 0xFFFFFFFEu, 0xFFFFFFFFu, 0x0000C100u, 0x0000C300u,
                          0x0000C0E4u, 0x8000C017u})
    a.push_back(v);
  return a;
}

void run_sweep() {
  const std::vector<std::uint32_t> addr = addresses();
  std::mt19937_64 rng(0x0E1A17);  // seed 924183; reproduce with the same value
  for (const Form& f : forms()) {
    const Decoded d0 = lab::v17::decode(f.top << 32);
    ++g_checks;
    if (d0.error != Error::ok || !d0.instruction || d0.instruction->op != f.op || d0.instruction->imm != 0) {
      fail(f.name + ": ADDR = 0 does not decode to the expected op");
      continue;
    }
    const Instruction ref = *d0.instruction;
    // Rn loads (the OPEN-1 form) get every address of the list; the other forms every 16th.
    const std::size_t stride = f.op == Op::dm_load_abs ? 1 : 16;
    for (std::size_t i = 0; i < addr.size(); i += stride) check_at(f, ref, addr[i]);
    const int n_random = f.op == Op::dm_load_abs ? 200000 : 20000;
    for (int i = 0; i < n_random; ++i) check_at(f, ref, static_cast<std::uint32_t>(rng()));
  }
}

// The byte-level type-3 patch touches exactly bits 31-0, and the sysmsg 6 patch exactly bits 15-0.
void run_patch_model() {
  std::mt19937_64 rng(0x0E1A18);
  for (int i = 0; i < 100000; ++i) {
    const U w = rng() & ((U{1} << 48) - 1);
    const auto v = static_cast<std::uint32_t>(rng());
    ++g_checks;
    if (patch_type3(w, v) != ((w & ~U{0xFFFFFFFF}) | v)) fail("type-3 patch is not bits 31-0 of " + hex(w));
    ++g_checks;
    if (patch_low16(w, v) >> 16 != w >> 16) fail("low-16 patch touches bits above 15 of " + hex(w));
  }
}

std::vector<std::string> split(const std::string& line) {
  std::vector<std::string> out;
  std::string cur;
  std::istringstream s(line);
  while (std::getline(s, cur, '\t')) out.push_back(cur);
  return out;
}

// asm21k / ld21000 evidence (research/g21k/fixtures/reloc_*_relocs.tsv): every Type 14 site with a relocation is
// R_ADDR32 type 3 on field bits 31:0, the assembled word holds the addend there, and the linker's field is the
// only change. Decode both and check the invariance; then link it to the loader's input values and rewire it.
void run_fixtures(const std::string& dir) {
  int rows = 0, f4 = 0;
  for (const char* name : {"reloc_g4_relocs.tsv", "reloc_kmod_relocs.tsv"}) {
    std::ifstream in(dir + "/" + name);
    if (!in) {
      fail(std::string("cannot open ") + dir + "/" + name);
      continue;
    }
    std::string line;
    std::getline(in, line);
    const std::vector<std::string> head = split(line);
    if (head.size() < 18 || head[3] != "r_type" || head[9] != "field_bits" || head[10] != "field" ||
        head[13] != "word" || head[14] != "linked_field" || head[17] != "text") {
      fail(std::string(name) + ": unexpected header");
      continue;
    }
    while (std::getline(in, line)) {
      const std::vector<std::string> c = split(line);
      if (c.size() < 18) continue;
      const U w = std::stoull(c[13], nullptr, 16);
      const U top = w >> 40;
      if (top != 0x10 && top != 0x11) continue;  // Type 14 DM, G = 0
      ++rows;
      const std::string where = std::string(name) + " " + c[0] + "[" + c[2] + "] " + c[17];
      ++g_checks;
      if (c[3] != "3" || c[9] != "31:0") fail(where + ": not a type-3 relocation on bits 31:0");
      const auto field = static_cast<std::uint32_t>(std::stoull(c[10], nullptr, 16));
      ++g_checks;
      if ((w & 0xFFFFFFFF) != field) fail(where + ": field is not bits 31-0 of the word");
      const Decoded d = lab::v17::decode(w);
      ++g_checks;
      if (d.error != Error::ok || !d.instruction || d.instruction->imm != field) {
        fail(where + ": does not decode with imm = field");
        continue;
      }
      Instruction ref = *d.instruction;
      ref.imm = 0;
      std::vector<U> linked;
      if (c[14] != "-") linked.push_back(patch_type3(w, static_cast<std::uint32_t>(std::stoull(c[14], nullptr, 16))));
      for (std::uint32_t s : {0x0001u, 0xC000u, 0xC100u, 0xC514u, 0xFFFFu}) {  // inputN values the loader accepts
        const U l = patch_type3(w, static_cast<std::uint32_t>(s + field));
        linked.push_back(l);
        for (std::uint32_t v : {0x0001u, 0xC0E4u, 0xC514u, 0xFFFFu}) linked.push_back(patch_low16(l, v));
      }
      for (U l : linked) {
        const Decoded e = lab::v17::decode(l);
        ++g_checks;
        if (e.error != Error::ok || !e.instruction) {
          fail(where + ": linked " + hex(l) + " not ok");
          continue;
        }
        Instruction got = *e.instruction;
        if (got.imm != (l & 0xFFFFFFFF)) fail(where + ": linked " + hex(l) + " imm != field");
        got.imm = 0;
        if (!(got == ref)) fail(where + ": linked " + hex(l) + " decodes to a different Instruction");
      }
      if (c[17].rfind("F4 = DM(_priv + 0x10);", 0) == 0) {
        ++f4;
        ++g_checks;
        if (w != 0x100400000010ULL || d.instruction->op != Op::dm_load_abs || d.instruction->rn != 4)
          fail(where + ": Fn load is not the Rn word");
      }
    }
  }
  ++g_checks;
  if (rows < 20) fail("fewer than 20 Type 14 relocation rows in the fixtures (" + std::to_string(rows) + ")");
  ++g_checks;
  if (f4 != 1) fail("the asm21k F4 = DM(_priv + 0x10) row is missing");
  std::printf("fixtures: %d Type 14 relocation rows\n", rows);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    std::fprintf(stderr, "usage: %s <research/g21k/fixtures dir>\n", argv[0]);
    return 2;
  }
  run_sweep();
  run_patch_model();
  run_fixtures(argv[1]);
  std::printf("decoder.v17.type14_reloc: %ld checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
