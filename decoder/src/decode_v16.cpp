// SHARC Lab decoder lane, G3l: lab::v16::decode (contract v0.16, D-051).
//
// v0.16 = lab::v13::decode plus two condition codes (DOMAIN_V16 §2):
//   COND 8  = SZ     (true iff SZ = 1)  -> Cond::sz
//   COND 24 = NOT SZ (true iff SZ = 0)  -> Cond::not_sz
// Codes: UM Table 3-4, pp. 3-13 (8 SZ) and 3-14 (24 NOT SZ); TR Table A-2, pp. A-13 (SZ, ninth entry,
// code 8) and A-14 (NOT SZ, the 25th entry, code 24). The decoder accepts them in every condition field
// where v0.13/v0.15 accept eq..gt, and never as the DO UNTIL termination (Type 13 TERM stays
// `unsupported` for 8 and 24).
//
// Every v0.13 condition field is bits 37-33 (Types 2, 3, 6, 8, 9, 11; TR A-32, A-34, A-40, A-46/A-47,
// A-50, A-56; decoder/FIELDS_V16.md). Structure:
//   * lab::v13::decode runs first. Any result other than `unsupported` (ok, bad_word) is returned
//     converted (Op, Dag, Error are the same types; Cond values 0-6 coincide), so every word v0.13
//     accepts decodes identically by construction.
//   * A word v0.13 rejects is accepted only if bits 37-33 hold 8 or 24 and, for each of the six v0.13
//     codes (EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18), the same word with that code in 37-33 decodes under
//     lab::v13::decode to an instruction with exactly that condition, all other fields equal to the EQ
//     reading, and op != do_until. The result is the EQ reading with cond = sz / not_sz. So every field
//     rule other than the condition (blank bits, J/E/CI/A, ELSE, compute set, UREG, ...) is exactly
//     v0.13's, and bits 37-33 are proven to be the condition field of that word.
// Every other code (AC, AV, MV, MS, SV, flags, TF, BM, LCE, NOT ..., 31 where v0.13 rejects it) stays
// `unsupported`. Field derivations and worked words: decoder/FIELDS_V16.md.
#include "lab/contract_v13.hpp"
#include "lab/contract_v16.hpp"

#include <cstdint>
#include <type_traits>

namespace lab::v16 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

static_assert(std::is_same_v<Op, lab::v13::Op>);
static_assert(std::is_same_v<Dag, lab::v13::Dag>);
static_assert(std::is_same_v<Error, lab::v13::Error>);
static_assert(static_cast<int>(Cond::always) == static_cast<int>(lab::v13::Cond::always));
static_assert(static_cast<int>(Cond::eq) == static_cast<int>(lab::v13::Cond::eq));
static_assert(static_cast<int>(Cond::ne) == static_cast<int>(lab::v13::Cond::ne));
static_assert(static_cast<int>(Cond::lt) == static_cast<int>(lab::v13::Cond::lt));
static_assert(static_cast<int>(Cond::ge) == static_cast<int>(lab::v13::Cond::ge));
static_assert(static_cast<int>(Cond::le) == static_cast<int>(lab::v13::Cond::le));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v13::Cond::gt));
static_assert(static_cast<int>(Cond::sz) == 7 && static_cast<int>(Cond::not_sz) == 8);

Decoded from_v13(const lab::v13::Decoded& d) {
  if (d.error != Error::ok || !d.instruction) return {d.error, std::nullopt};
  const lab::v13::Instruction& a = *d.instruction;
  Instruction b{};
  b.op = a.op;
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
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
  b.cop = a.cop;
  b.else_compute = a.else_compute;
  b.count = a.count;
  b.mreg = a.mreg;
  b.dag = a.dag;
  return {Error::ok, b};
}

constexpr std::uint64_t kSz = 8;      // UM Table 3-4 p. 3-13
constexpr std::uint64_t kNotSz = 24;  // UM Table 3-4 p. 3-14

constexpr std::uint64_t with_code(std::uint64_t w, std::uint64_t code) {
  return (w & ~(std::uint64_t{0x1f} << 33)) | (code << 33);
}

struct Six { std::uint64_t code; Cond cond; };
constexpr Six kSix[6] = {{0, Cond::eq}, {1, Cond::lt}, {2, Cond::le},
                         {16, Cond::ne}, {17, Cond::ge}, {18, Cond::gt}};

}  // namespace

Decoded decode(std::uint64_t word) {
  const Decoded old = from_v13(lab::v13::decode(word));
  if (old.error != Error::unsupported) return old;  // ok, bad_word (>= 2^48)
  const std::uint64_t code = bits(word, 37, 33);
  if (code != kSz && code != kNotSz) return old;
  Decoded base = from_v13(lab::v13::decode(with_code(word, 0)));
  if (base.error != Error::ok || base.instruction->cond != Cond::eq) return kUnsupported;
  if (base.instruction->op == Op::do_until) return kUnsupported;  // TERM 8 / 24 (DOMAIN_V16 §2)
  for (const Six& s : kSix) {
    Decoded d = from_v13(lab::v13::decode(with_code(word, s.code)));
    if (d.error != Error::ok || d.instruction->cond != s.cond) return kUnsupported;
    d.instruction->cond = Cond::eq;
    if (!(*d.instruction == *base.instruction)) return kUnsupported;
  }
  base.instruction->cond = code == kSz ? Cond::sz : Cond::not_sz;
  return base;
}

}  // namespace lab::v16
