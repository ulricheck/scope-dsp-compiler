// SHARC Lab decoder lane, G3g: lab::v8::decode (contract v0.8, D-027).
//
// v0.8 = every v0.7 form, plus 22 Type 2 single-function ALU computes
// (CU = 00), standalone with IF c and as the cop of Type 9 PC-relative /
// Type 11 RTS branch-with-compute words (DOMAIN_V8 §1).
//
// Structure: lab::v7::decode runs first. If it accepts the word, its result is
// returned unchanged (converted to v0.8 types), so every v0.7-valid word
// decodes identically by construction. If it rejects a word whose top byte is
// Type 2 (00000001), Type 9 PC-relative (00001001) or Type 11 RTS (00001010),
// the word is re-examined here and accepted only if its compute field is one
// of the v0.8 ops below and every other field obeys the v0.7 rules for that
// type. The new compute paths therefore accept nothing that v0.7 accepted.
//
// Compute field (TR p. B-2): 22 = 0, 21-20 CU (00 = ALU), 19-12 OPCODE,
// 11-8 RN, 7-4 RX, 3-0 RY. OPCODEs: TR Table B-1 (pp. B-3/B-4) and Table B-2
// (pp. B-4/B-5), checked on page renders. Every opcode is cited per op in
// decoder/FIELDS_V8.md. Register fields that the figure defines but the op
// does not use (COMP's RN; RY of the one-operand forms) must be zero
// (FIELDS_V3 U2), otherwise the word is `unsupported`.
//
// D-004: blank bits must be zero, as in v0.3/v0.6: Type 2 39-38 and 32-23;
// Type 9 23 (and A 38 = CI 24 = 0); Type 11 39-38, 32-27, 23 (and LR 24 = 0).
#include "lab/contract_v7.hpp"
#include "lab/contract_v8.hpp"

#include <cstdint>

namespace lab::v8 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// The first 26 Op values coincide (contract_v8.hpp lists them in v0.7 order),
// as do Cond and Error.
static_assert(static_cast<int>(Op::do_lce_r) == static_cast<int>(lab::v7::Op::do_lce_r));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v7::Op::nop));
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v7::Op::mul_f32));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v7::Cond::gt));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v7::Error::bad_sequence));

Decoded from_v7(const lab::v7::Decoded& d) {
  if (d.error != lab::v7::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v7::Instruction& a = *d.instruction;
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
  b.cop = static_cast<Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute;
  b.count = a.count;
  return {Error::ok, b};
}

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

enum Uses : unsigned { kRn = 1, kRx = 2, kRy = 4 };
constexpr unsigned kTwo = kRn | kRx | kRy;  // Rn = op(Rx, Ry) and the BY forms
constexpr unsigned kOne = kRn | kRx;        // Rn = op Rx

// The v0.8 single-function ALU ops (CU = 00), TR Tables B-1/B-2. Only these;
// every other OPCODE is left to lab::v7::decode (which accepts the five v0.3
// ones and rejects the rest).
bool v8_alu(std::uint64_t opc, Op& op, unsigned& uses) {
  switch (opc) {
    // Table B-1, fixed point (pp. B-3/B-4)
    case 0b0000'0010: op = Op::sub_i32; uses = kTwo; return true;       // Rn = Rx - Ry
    case 0b0000'0101: op = Op::add_ci_i32; uses = kTwo; return true;    // Rn = Rx + Ry + CI
    case 0b0000'0110: op = Op::sub_ci_i32; uses = kTwo; return true;    // Rn = Rx - Ry + CI - 1
    case 0b0000'1010: op = Op::comp_i32; uses = kRx | kRy; return true; // COMP(Rx, Ry)
    case 0b0010'0001: op = Op::pass_i32; uses = kOne; return true;      // Rn = PASS Rx
    case 0b0100'0000: op = Op::and_i32; uses = kTwo; return true;       // Rn = Rx AND Ry
    case 0b0100'0001: op = Op::or_i32; uses = kTwo; return true;        // Rn = Rx OR Ry
    case 0b0100'0010: op = Op::xor_i32; uses = kTwo; return true;       // Rn = Rx XOR Ry
    case 0b0100'0011: op = Op::not_i32; uses = kOne; return true;       // Rn = NOT Rx
    case 0b0110'0001: op = Op::min_i32; uses = kTwo; return true;       // Rn = MIN(Rx, Ry)
    case 0b0110'0010: op = Op::max_i32; uses = kTwo; return true;       // Rn = MAX(Rx, Ry)
    case 0b0110'0011: op = Op::clip_i32; uses = kTwo; return true;      // Rn = CLIP Rx BY Ry
    // Table B-2, floating point (pp. B-4/B-5)
    case 0b1010'0010: op = Op::neg_f32; uses = kOne; return true;       // Fn = -Fx
    case 0b1011'0000: op = Op::abs_f32; uses = kOne; return true;       // Fn = ABS Fx
    case 0b1110'0001: op = Op::min_f32; uses = kTwo; return true;       // Fn = MIN(Fx, Fy)
    case 0b1110'0010: op = Op::max_f32; uses = kTwo; return true;       // Fn = MAX(Fx, Fy)
    case 0b1100'1001: op = Op::fix_f32; uses = kOne; return true;       // Rn = FIX Fx
    case 0b1101'1001: op = Op::fix_by_f32; uses = kTwo; return true;    // Rn = FIX Fx BY Ry
    case 0b1100'1101: op = Op::trunc_f32; uses = kOne; return true;     // Rn = TRUNC Fx
    case 0b1101'1101: op = Op::trunc_by_f32; uses = kTwo; return true;  // Rn = TRUNC Fx BY Ry
    case 0b1100'1010: op = Op::float_i32; uses = kOne; return true;     // Fn = FLOAT Rx
    case 0b1101'1010: op = Op::float_by_i32; uses = kTwo; return true;  // Fn = FLOAT Rx BY Ry
    default: return false;
  }
}

// A 23-bit compute field holding a v0.8 op: fills op, rn, rx, ry of ins.
bool v8_compute(std::uint64_t f, Instruction& ins) {
  if (bits(f, 22, 22) != 0) return false;   // multifunction
  if (bits(f, 21, 20) != 0b00) return false;  // ALU only
  Op op{};
  unsigned uses = 0;
  if (!v8_alu(bits(f, 19, 12), op, uses)) return false;
  const auto rn = static_cast<unsigned>(bits(f, 11, 8));
  const auto rx = static_cast<unsigned>(bits(f, 7, 4));
  const auto ry = static_cast<unsigned>(bits(f, 3, 0));
  if ((!(uses & kRn) && rn != 0) || (!(uses & kRx) && rx != 0) || (!(uses & kRy) && ry != 0)) return false;
  ins.op = op;
  if (uses & kRn) ins.rn = rn;
  if (uses & kRx) ins.rx = rx;
  if (uses & kRy) ins.ry = ry;
  return true;
}

// Type 2 (TR p. A-32): 47-40 00000001, 39-38 blank, 37-33 COND, 32-23 blank,
// 22-0 COMPUTE.
Decoded type2(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 23) != 0) return kUnsupported;
  Instruction ins{};
  if (!cond_of(bits(w, 37, 33), ins.cond)) return kUnsupported;
  if (!v8_compute(bits(w, 22, 0), ins)) return kUnsupported;
  return {Error::ok, ins};
}

// Shared tail of Types 9 and 11 for a v0.8 cop: COND 37-33, J 26, E 25,
// COMPUTE 22-0 (non-zero by construction). DOMAIN_V6 §2 ELSE rules.
Decoded branch_compute(std::uint64_t w, Op op) {
  Instruction ins{};
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  if (!v8_compute(bits(w, 22, 0), ins)) return kUnsupported;
  ins.cop = ins.op;
  ins.op = op;
  ins.cond = c;
  ins.delayed = bits(w, 26, 26) == 1;
  ins.else_compute = bits(w, 25, 25) == 1;
  // E = 1 needs COND != TRUE; E = 0 with a compute needs COND = TRUE (HV-par).
  if (ins.else_compute != (c != Cond::always)) return kUnsupported;
  return {Error::ok, ins};
}

// Type 9 PC-relative (TR p. A-50): 47-40 00001001, 39 B, 38 A, 37-33 COND,
// 32-27 RELADDR (raw), 26 J, 25 E, 24 CI, 23 blank, 22-0 COMPUTE.
Decoded type9_pcrel(std::uint64_t w) {
  if (bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;
  Decoded d = branch_compute(w, bits(w, 39, 39) == 1 ? Op::call_pc6 : Op::jump_pc6);
  if (d.instruction) d.instruction->imm = static_cast<std::uint32_t>(bits(w, 32, 27));
  return d;
}

// Type 11 RTS (TR p. A-56): 47-40 00001010, 39-38 blank, 37-33 COND,
// 32-27 blank, 26 J, 25 E, 24 LR (0 only), 23 blank, 22-0 COMPUTE.
Decoded type11_rts(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 27) != 0) return kUnsupported;
  if (bits(w, 24, 24) != 0 || bits(w, 23, 23) != 0) return kUnsupported;
  return branch_compute(w, Op::rts);
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  const Decoded old = from_v7(lab::v7::decode(word));
  if (old.error == Error::ok) return old;
  switch (bits(word, 47, 40)) {
    case 0b0000'0001: return type2(word);
    case 0b0000'1001: return type9_pcrel(word);
    case 0b0000'1010: return type11_rts(word);
    default: return old;
  }
}

}  // namespace lab::v8
