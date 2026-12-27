// SHARC Lab decoder lane, G3e: lab::v6::decode (contract v0.6, D-024).
//
// v0.6 = every v0.5 form (words that are not Type 8, Type 9 PC-relative or
// Type 11 RTS are decoded by lab::v5::decode, so the result is the same by
// construction), plus:
//   * Type 8 with B = 1: call (direct) and call_pc (PC-relative), with the
//     same field rules as the jumps (A = CI = 0, blank bits zero, D-004);
//   * Type 9 PC-relative: jump_pc6 (B = 0) and call_pc6 (B = 1), imm = the raw
//     6-bit RELADDR, with an optional compute (cop) and ELSE;
//   * Type 11 RTS (LR = 0): rts, with an optional compute and ELSE.
// The Type 9/11 COMPUTE field (22-0) is decoded exactly as a Type 2 compute
// field (lab::v5::decode of the Type 2 word with COND TRUE and the same field),
// except that an all-zero field is no compute (cop = nop). DOMAIN_V6 §2 ELSE
// rules: E = 1 needs COND != TRUE and cop != nop; E = 0 with cop != nop needs
// COND = TRUE. Everything else is `unsupported`; bits >= 48 are `bad_word`;
// errors carry no instruction; unused Instruction fields stay 0 / Cond::always
// / false / Op::nop.
// Every field is derived and cited in decoder/FIELDS_V6.md. "TR" = ADSP-21065L
// Technical Reference Rev 2.0, "UM" = User's Manual Rev 2.0.
//
// D-004: blank bits must be zero: Type 8 32-27 and 25; Type 9 23;
// Type 11 39-38, 32-27 and 23.
#include "lab/contract_v5.hpp"
#include "lab/contract_v6.hpp"

#include <cstdint>

namespace lab::v6 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// COND codes, UM Table 3-4 (pp. 3-13..3-15): EQ 0, LT 1, LE 2, NE 16, GE 17,
// GT 18, TRUE 31. All other codes are outside the contract.
bool cond_of(std::uint64_t code, Cond& c) {
  switch (code) {
    case 31: c = Cond::always; return true;
    case 0: c = Cond::eq; return true;
    case 16: c = Cond::ne; return true;
    case 1: c = Cond::lt; return true;
    case 17: c = Cond::ge; return true;
    case 2: c = Cond::le; return true;
    case 18: c = Cond::gt; return true;
    default: return false;
  }
}

// v0.5 instruction -> v0.6 instruction. The first 19 Op values coincide
// (contract_v6.hpp lists them in v0.5 order), as do Cond and Error.
Instruction from_v5_ins(const lab::v5::Instruction& a) {
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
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
  return b;
}

Decoded from_v5(const lab::v5::Decoded& d) {
  if (d.error != lab::v5::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  return {Error::ok, from_v5_ins(*d.instruction)};
}

static_assert(static_cast<int>(Op::jump_pc) == static_cast<int>(lab::v5::Op::jump_pc));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v5::Op::nop));
static_assert(static_cast<int>(Op::mf_mul_addsub) == static_cast<int>(lab::v5::Op::mf_mul_addsub));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v5::Cond::gt));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v5::Error::bad_sequence));

bool is_compute_op(Op o) {
  switch (o) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::pass_f32:
    case Op::comp_f32: case Op::add_i32: case Op::mf_mul_add: case Op::mf_mul_sub: case Op::addsub_f32:
    case Op::mf_mul_addsub:
      return true;
    default:
      return false;
  }
}

// Type 8 (TR pp. A-46, A-47): 47-45 000, 44-40 00110 (direct) or 00111
// (PC-relative), 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI,
// 23-0 ADDR / RELADDR. B: 0 jump, 1 call (Table A-5). A = 0, CI = 0 for both
// (D-004 policy; for calls the TR says A and CI are ignored). RELADDR raw.
Decoded type8(std::uint64_t w, bool pcrel) {
  if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0) return kUnsupported;
  if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  const bool call = bits(w, 39, 39) == 1;
  Instruction ins{};
  ins.op = call ? (pcrel ? Op::call_pc : Op::call) : (pcrel ? Op::jump_pc : Op::jump);
  ins.cond = c;
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  ins.delayed = bits(w, 26, 26) == 1;
  return {Error::ok, ins};
}

// Shared tail of Types 9 and 11: COND 37-33, J 26, E 25, COMPUTE 22-0.
// The caller has checked every other bit.
Decoded branch_compute(std::uint64_t w, Op op) {
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  Instruction ins{};
  const std::uint64_t f = bits(w, 22, 0);
  if (f != 0) {
    // The same field in a Type 2 word with COND TRUE (TR p. A-32).
    const std::uint64_t t2 = (std::uint64_t{0b0000'0001} << 40) | (std::uint64_t{31} << 33) | f;
    const lab::v5::Decoded d = lab::v5::decode(t2);
    if (d.error != lab::v5::Error::ok || !d.instruction) return kUnsupported;
    ins = from_v5_ins(*d.instruction);
    if (!is_compute_op(ins.op)) return kUnsupported;
    ins.cop = ins.op;
  }
  ins.op = op;
  ins.cond = c;
  ins.delayed = bits(w, 26, 26) == 1;
  ins.else_compute = bits(w, 25, 25) == 1;
  if (ins.else_compute) {
    if (c == Cond::always || ins.cop == Op::nop) return kUnsupported;
  } else if (ins.cop != Op::nop && c != Cond::always) {
    return kUnsupported;  // conditional branch + parallel compute (HV-par)
  }
  return {Error::ok, ins};
}

// Type 9 PC-relative (TR p. A-50): 47-40 00001001, 39 B, 38 A, 37-33 COND,
// 32-27 RELADDR (6-bit two's complement, kept raw), 26 J, 25 E, 24 CI,
// 23 blank, 22-0 COMPUTE.
Decoded type9_pcrel(std::uint64_t w) {
  if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;
  Decoded d = branch_compute(w, bits(w, 39, 39) == 1 ? Op::call_pc6 : Op::jump_pc6);
  if (d.instruction) d.instruction->imm = static_cast<std::uint32_t>(bits(w, 32, 27));
  return d;
}

// Type 11 RTS (TR p. A-56): 47-40 00001010, 39-38 blank, 37-33 COND,
// 32-27 blank, 26 J, 25 E, 24 LR, 23 blank, 22-0 COMPUTE. LR = 0 only.
Decoded type11_rts(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 27) != 0) return kUnsupported;
  if (bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;
  return branch_compute(w, Op::rts);
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  switch (bits(word, 47, 40)) {
    case 0b0000'0110: return type8(word, false);
    case 0b0000'0111: return type8(word, true);
    case 0b0000'1001: return type9_pcrel(word);
    case 0b0000'1010: return type11_rts(word);
    default: return from_v5(lab::v5::decode(word));
  }
}

}  // namespace lab::v6
