// SHARC Lab decoder lane, G3k: lab::v13::decode (contract v0.13, D-042).
//
// v0.13 = every v0.11 form, plus four forms (DOMAIN_V13 §2, PROBE-EXT P2-P5):
//   B1  jump_pc6 IF cond with a parallel compute, no ELSE, nondelayed   Type 9  (TR A-48..A-51)
//   B2  modify    MODIFY (Ia, Mb), COND TRUE, DAG1, no compute          Type 7  (TR A-42/A-43)
//   B3  dm_load_post / dm_store_post with cond                          Type 3  (TR A-33/A-34)
//   B4  do_until  DO <reladdr24> UNTIL cond                             Type 13 (TR A-60/A-61)
// cond ∈ {EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18} (UM Table 3-4, pp. 3-13..3-15; TR Table A-2,
// pp. A-13/A-14: one code table for IF conditions and DO UNTIL terminations).
//
// Structure: lab::v11::decode runs first. Any result other than `unsupported`
// (ok, or bad_word for bits >= 48) is returned converted (op indices 1:1;
// Cond, Error and Dag are the same types), so every v0.11 word decodes
// identically by construction. Only a word v0.11 rejects is re-examined:
//   * B1 / B3: the word with COND replaced by TRUE (31) is decoded by
//     lab::v11::decode. If that gives jump_pc6 with a cop (B1), or
//     dm_load_post / dm_store_post (B3), the result is returned with the
//     original condition. So every other field rule (blank bits, A, CI, J, E,
//     the in-scope compute set, G, UREG, COMPUTE = 0) is exactly v0.11's.
//     v0.11 accepts neither combination (DOMAIN_V6 §2, DOMAIN_V9 §1), so
//     these paths accept nothing v0.11 accepted.
//   * B2 Type 7 and B4 Type 13: v0.11 rejects every word with 47-40 = 0x04
//     or 0x0e; they are decoded here.
// Everything else stays `unsupported`. Field derivations: decoder/FIELDS_V13.md.
#include "lab/contract_v11.hpp"
#include "lab/contract_v13.hpp"

#include <cstdint>
#include <type_traits>

namespace lab::v13 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

static_assert(std::is_same_v<Cond, lab::v11::Cond>);
static_assert(std::is_same_v<Error, lab::v11::Error>);
static_assert(std::is_same_v<Dag, lab::v11::Dag>);
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v11::Op::mul_f32));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v11::Op::nop));
static_assert(static_cast<int>(Op::jump_pc6) == static_cast<int>(lab::v11::Op::jump_pc6));
static_assert(static_cast<int>(Op::dm_load_post) == static_cast<int>(lab::v11::Op::dm_load_post));
static_assert(static_cast<int>(Op::dm_store_post) == static_cast<int>(lab::v11::Op::dm_store_post));
static_assert(static_cast<int>(Op::fext_se_i) == static_cast<int>(lab::v11::Op::fext_se_i));
static_assert(static_cast<int>(Op::mode1_store) == static_cast<int>(lab::v11::Op::mode1_store));
static_assert(static_cast<int>(Op::mode1_store) == 90);
static_assert(static_cast<int>(Op::modify) == 91 && static_cast<int>(Op::do_until) == 92);

Decoded from_v11(const lab::v11::Decoded& d) {
  if (d.error != Error::ok || !d.instruction) return {d.error, std::nullopt};
  const lab::v11::Instruction& a = *d.instruction;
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

constexpr std::uint64_t kTrue = 31;  // UM Table 3-4: TRUE (IF) / FOREVER (DO UNTIL)

// The six v0.13 conditions, UM Table 3-4 / TR Table A-2. Every other code
// (TRUE/FOREVER 31, LCE 15, AC, SV, NOT ..., flags) is outside the contract.
bool cond6(std::uint64_t code, Cond& c) {
  switch (code) {
    case 0: c = Cond::eq; return true;
    case 1: c = Cond::lt; return true;
    case 2: c = Cond::le; return true;
    case 16: c = Cond::ne; return true;
    case 17: c = Cond::ge; return true;
    case 18: c = Cond::gt; return true;
    default: return false;
  }
}

// Types 3 and 9 both keep COND in 37-33 (TR A-34, A-50).
constexpr std::uint64_t with_true(std::uint64_t w) { return (w & ~(std::uint64_t{0x1f} << 33)) | (kTrue << 33); }

// B1. Type 9 PC-relative (TR A-50): 47-40 00001001, 39 B, 38 A, 37-33 COND,
// 32-27 RELADDR, 26 J, 25 E, 24 CI, 23 blank, 22-0 COMPUTE.
// Accepted: B = 0 (jump), J = 0, E = 0, COND in the six, and a word that
// v0.11 decodes under COND TRUE as jump_pc6 with cop != nop.
Decoded type9_cond_cop(std::uint64_t w) {
  Cond c{};
  if (!cond6(bits(w, 37, 33), c)) return kUnsupported;
  if (bits(w, 39, 39) != 0) return kUnsupported;  // B = 1: call_pc6 stays excluded
  if (bits(w, 26, 26) != 0) return kUnsupported;  // J = 1: delayed stays excluded
  if (bits(w, 25, 25) != 0) return kUnsupported;  // E = 1: ELSE form is v0.11's (already decided there)
  Decoded d = from_v11(lab::v11::decode(with_true(w)));
  if (d.error != Error::ok || d.instruction->op != Op::jump_pc6 || d.instruction->cop == Op::nop ||
      d.instruction->delayed || d.instruction->else_compute)
    return kUnsupported;
  d.instruction->cond = c;
  return d;
}

// B3. Type 3 (TR A-34): 47-45 010, 44 U, 43-41 I, 40-38 M, 37-33 COND, 32 G,
// 31 D, 30-23 UREG, 22-0 COMPUTE. Accepted: COND in the six, and a word that
// v0.11 decodes under COND TRUE as dm_load_post / dm_store_post (U = 1, G = 0,
// R0-R15, COMPUTE = 0). Premodify (U = 0) with a condition stays excluded.
Decoded type3_cond(std::uint64_t w) {
  Cond c{};
  if (!cond6(bits(w, 37, 33), c)) return kUnsupported;
  Decoded d = from_v11(lab::v11::decode(with_true(w)));
  if (d.error != Error::ok) return kUnsupported;
  if (d.instruction->op != Op::dm_load_post && d.instruction->op != Op::dm_store_post) return kUnsupported;
  d.instruction->cond = c;
  return d;
}

// B2. Type 7 (TR A-42): 47-45 000, 44-40 00100, 39 blank, 38 G, 37-33 COND,
// 32-30 I, 29-27 M, 26-23 blank, 22-0 COMPUTE.
// Accepted: blanks 0 (D-004), G = 0 (DAG1), COND = TRUE, COMPUTE = 0.
Decoded type7(std::uint64_t w) {
  if (bits(w, 39, 39) != 0 || bits(w, 26, 23) != 0) return kUnsupported;  // blank
  if (bits(w, 38, 38) != 0) return kUnsupported;                           // G = 1: DAG2
  if (bits(w, 37, 33) != kTrue) return kUnsupported;                       // conditional MODIFY
  if (bits(w, 22, 0) != 0) return kUnsupported;                            // compute
  Instruction ins{};
  ins.op = Op::modify;
  ins.ireg = static_cast<unsigned>(bits(w, 32, 30));
  ins.mreg = static_cast<unsigned>(bits(w, 29, 27));
  return {Error::ok, ins};
}

// B4. Type 13 (TR A-60): 47-45 000, 44-40 01110, 39-38 blank, 37-33 TERM,
// 32-24 blank, 23-0 RELADDR (kept raw). Accepted: blanks 0 (D-004), TERM in
// the six.
Decoded type13(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 24) != 0) return kUnsupported;  // blank
  Instruction ins{};
  if (!cond6(bits(w, 37, 33), ins.cond)) return kUnsupported;            // LCE, FOREVER, ...
  ins.op = Op::do_until;
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  const Decoded old = from_v11(lab::v11::decode(word));
  if (old.error != Error::unsupported) return old;  // ok, bad_word (>= 2^48)
  if (bits(word, 47, 45) == 0b010) return type3_cond(word);
  switch (bits(word, 47, 40)) {
    case 0b0000'0100: return type7(word);
    case 0b0000'1001: return type9_cond_cop(word);
    case 0b0000'1110: return type13(word);
    default: return old;
  }
}

}  // namespace lab::v13
