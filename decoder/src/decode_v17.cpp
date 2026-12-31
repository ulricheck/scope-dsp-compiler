// SHARC Lab decoder lane, G3m: lab::v17::decode (contract v0.17, D-053).
//
// v0.17 = lab::v16::decode plus three MODE1 writes (DOMAIN_V17 §1):
//   mode1_load_abs  MODE1 = DM(<addr32>)    Type 14 (TR A-63/A-64): G = 0 (DM), D = 0 (read), UREG 0x7B
//   bit_set_mode1   BIT SET MODE1 <data32>  Type 18 (TR A-71/A-72): BOP 000 (Set),   SREG MODE1
//   bit_clr_mode1   BIT CLR MODE1 <data32>  Type 18 (TR A-71/A-72): BOP 001 (Clear), SREG MODE1
//
// Structure: lab::v16::decode runs first. Any result other than `unsupported` (ok, bad_word) is returned
// converted (the first 93 Op values coincide; Cond, Dag and Error are the same types), so every word v0.16
// accepts decodes identically by construction. Only a word v0.16 rejects is re-examined, and only for the
// three forms (decoder.v17.v16_equiv checks that nothing else changes).
//
// Fields (citations per field in decoder/FIELDS_V17.md):
//   Type 14 (A-63): 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR. No blank bit, no COND.
//     G = 0 / 1: DM / PM (Table A-5, p. A-21); D = 0 read (Table A-5 DMD/PMD, pp. A-20/A-21, the v0.2..v0.11 reading;
//     asm21k `MODE1=DM(0xC106);` = 107b0000c106, research/g21k/fixtures/v11_mode1_words.tsv).
//     UREG 0x7B = MODE1 (Table A-9, p. A-26: bits 7-4 0111, bits 3-0 1011).
//   Type 18 (A-72): 47-45 000, 44-40 10100, 39-37 BOP, 36 blank, 35-32 SREG, 31-0 DATA.
//     BOP (Table A-5, p. A-19): 000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR.
//     SREG (Table A-5, p. A-22: "System Register code 0-15, see Universal Register Codes on page A-24"):
//     the register number (bits 3-0) of the system-register column 0111 of Table A-9 (p. A-26), so
//     MODE1 = 1011 (0xB). asm21k agrees: `BIT SET MODE1 0x1000;` = 140b00001000 and `BIT CLR MODE1 0x1000;` =
//     142b00001000 (research/g21k/fixtures/asm21k_words.tsv, f10_misc.asm lines 14-15).
// Still `unsupported`: BIT TGL / TST / XOR, BOP 011 / 110 / 111, every other SREG, bit 36 = 1 (D-004
// blank-bit policy), MODE1 loads with G = 1 (PM), MODE1 loads in Types 3, 5, 15 and 17, and loads of every
// other system register. The MODE1 value domain (DOMAIN_V17 §2) is an execution rule, not a decode rule:
// any DATA / ADDR decodes.
#include "lab/contract_v16.hpp"
#include "lab/contract_v17.hpp"

#include <cstdint>
#include <type_traits>

namespace lab::v17 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// The first 93 Op values coincide (contract_v17.hpp lists them in v0.13 order); Cond, Dag and Error are
// the same types.
static_assert(std::is_same_v<Cond, lab::v16::Cond>);
static_assert(std::is_same_v<Dag, lab::v16::Dag>);
static_assert(std::is_same_v<Error, lab::v16::Error>);
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v16::Op::mul_f32));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v16::Op::nop));
static_assert(static_cast<int>(Op::fext_se_i) == static_cast<int>(lab::v16::Op::fext_se_i));
static_assert(static_cast<int>(Op::mode1_store_abs) == static_cast<int>(lab::v16::Op::mode1_store_abs));
static_assert(static_cast<int>(Op::do_until) == static_cast<int>(lab::v16::Op::do_until));
static_assert(static_cast<int>(Op::do_until) == 92);
static_assert(static_cast<int>(Op::mode1_load_abs) == 93);

Decoded from_v16(const lab::v16::Decoded& d) {
  if (d.error != Error::ok || !d.instruction) return {d.error, std::nullopt};
  const lab::v16::Instruction& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = a.cond;
  b.rn = a.rn;
  b.rx = a.rx;
  b.ry = a.ry;
  b.ireg = a.ireg;
  b.imm = a.imm;
  b.delayed = a.delayed;
  b.ra = a.ra;
  b.rs = a.rs;
  b.rxa = a.rxa;
  b.rya = a.rya;
  b.cop = static_cast<Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute;
  b.count = a.count;
  b.mreg = a.mreg;
  b.dag = a.dag;
  return {Error::ok, b};
}

constexpr std::uint64_t kUregMode1 = 0x7B;  // TR Table A-9 (p. A-26): 0111 1011
constexpr std::uint64_t kSregMode1 = 0xB;   // TR Table A-5 SREG (p. A-22) -> Table A-9 column 0111, row 1011
constexpr std::uint64_t kBopSet = 0b000;    // TR Table A-5 BOP (p. A-19)
constexpr std::uint64_t kBopClr = 0b001;

// Type 14 (TR A-63): 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR.
Decoded type14(std::uint64_t w) {
  if (bits(w, 41, 41) != 0) return kUnsupported;           // G = 1: PM
  if (bits(w, 40, 40) != 0) return kUnsupported;           // D = 1: store (v0.11 accepts MODE1 there)
  if (bits(w, 39, 32) != kUregMode1) return kUnsupported;  // other ureg
  Instruction ins{};
  ins.op = Op::mode1_load_abs;
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

// Type 18 (TR A-72): 47-45 000, 44-40 10100, 39-37 BOP, 36 blank, 35-32 SREG, 31-0 DATA.
Decoded type18(std::uint64_t w) {
  if (bits(w, 36, 36) != 0) return kUnsupported;           // blank bit (D-004)
  if (bits(w, 35, 32) != kSregMode1) return kUnsupported;  // other system register
  Instruction ins{};
  const std::uint64_t bop = bits(w, 39, 37);
  if (bop == kBopSet) ins.op = Op::bit_set_mode1;
  else if (bop == kBopClr) ins.op = Op::bit_clr_mode1;
  else return kUnsupported;  // TGL 010, TST 100, XOR 101, undefined 011 / 110 / 111
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  const Decoded old = from_v16(lab::v16::decode(word));
  if (old.error != Error::unsupported) return old;  // ok, bad_word (>= 2^48)
  if (bits(word, 47, 42) == 0b000'100) return type14(word);
  if (bits(word, 47, 40) == 0b0001'0100) return type18(word);
  return old;
}

}  // namespace lab::v17
