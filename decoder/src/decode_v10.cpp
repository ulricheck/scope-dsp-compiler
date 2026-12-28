// SHARC Lab decoder lane, G3i: lab::v10::decode (contract v0.10, D-030).
//
// v0.10 = every v0.9 form, plus the 15 in-scope shifter ops (DOMAIN_V10 §1):
//   Type 2 compute, CU = 10 (TR B-2; opcodes TR Table B-6, B-63/B-64):
//     standalone [IF c], and as the cop of Type 9 PC-relative (jump_pc6,
//     call_pc6) and Type 11 RTS (rts) under the v0.6 ELSE rules  -> *_r ops
//   Type 6 without data access (TR A-40, 47-40 = 000 00010)       -> *_i ops
//
// Structure: lab::v9::decode runs first. If it accepts the word, its result is
// returned unchanged (converted to v0.10 types, op indices 1:1), so every
// v0.9-valid word decodes identically by construction. Otherwise a word whose
// top byte is 00000001 (Type 2), 00001001 (Type 9 PC-relative), 00001010
// (Type 11 RTS) or 00000010 (Type 6 without access) is re-examined here and
// accepted only with a shifter compute. v0.9 accepts no compute with CU = 10
// and nothing with top byte 00000010, so the new paths accept nothing that
// v0.9 accepted (decoder.v10.v9_equiv checks this).
//
// Compute field (TR B-2): 22 = 0, 21-20 CU (10 = shifter), 19-12 OPCODE,
// 11-8 RN, 7-4 RX, 3-0 RY. BTST has no result register: RN must be 0.
// Type 6 (TR A-40): 47-40 00000010, 39-38 blank, 37-33 COND, 32-31 blank,
// 30-27 DATAEX, 26-23 blank, 22 = 0, 21-16 SHIFTOP, 15-8 DATA, 7-4 RN,
// 3-0 RX. Blank bits and bit 22 must be 0 (DOMAIN_V10 §1, HYP). SHIFTOP =
// OPCODE[7:2] (DOMAIN_V10 §1: OBS from asm21k, not stated in the TR). imm =
// {DATAEX, DATA}. For the data8 ops (shifts, ROT, bit ops) DATAEX must equal
// sext(DATA[7]) (DOMAIN_V10 §1). BTST requires RN = 0.
// EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK, every other CU = 10 opcode,
// CU = 11, and Type 6 with a data access (47-45 = 100) are `unsupported`.
// Citations per field: decoder/FIELDS_V10.md.
#include "lab/contract_v10.hpp"
#include "lab/contract_v9.hpp"

#include <cstdint>

namespace lab::v10 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// The first 59 Op values coincide (contract_v10.hpp lists them in v0.9 order),
// as do Cond, Dag and Error.
static_assert(static_cast<int>(Op::dag_store_abs) == static_cast<int>(lab::v9::Op::dag_store_abs));
static_assert(static_cast<int>(Op::dm_load_post) == static_cast<int>(lab::v9::Op::dm_load_post));
static_assert(static_cast<int>(Op::float_by_i32) == static_cast<int>(lab::v9::Op::float_by_i32));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v9::Op::nop));
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v9::Op::mul_f32));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v9::Cond::gt));
static_assert(static_cast<int>(Dag::b) == static_cast<int>(lab::v9::Dag::b));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v9::Error::bad_sequence));

Decoded from_v9(const lab::v9::Decoded& d) {
  if (d.error != lab::v9::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v9::Instruction& a = *d.instruction;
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
  b.mreg = a.mreg;
  b.dag = static_cast<Dag>(static_cast<int>(a.dag));
  return {Error::ok, b};
}

// COND codes, UM Table 3-4 (pp. 3-13..3-15): EQ 0, LT 1, LE 2, NE 16, GE 17,
// GT 18, TRUE 31. All other codes (SV, SZ, ...) are outside the contract.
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

// The 15 in-scope shifter OPCODEs, TR Table B-6 (B-63/B-64, render checked).
// r = the Ry form, i = the Type 6 immediate form; data8 = true for the ops
// whose immediate is <data8> (false: <bit6>:<len6>).
struct ShiftOp {
  Op r, i;
  bool data8;
};

bool shifter(std::uint64_t opc, ShiftOp& s) {
  switch (opc) {
    case 0b0000'0000: s = {Op::lshift_r, Op::lshift_i, true}; return true;          // LSHIFT
    case 0b0010'0000: s = {Op::or_lshift_r, Op::or_lshift_i, true}; return true;    // Rn OR LSHIFT
    case 0b0000'0100: s = {Op::ashift_r, Op::ashift_i, true}; return true;          // ASHIFT
    case 0b0010'0100: s = {Op::or_ashift_r, Op::or_ashift_i, true}; return true;    // Rn OR ASHIFT
    case 0b0000'1000: s = {Op::rot_r, Op::rot_i, true}; return true;                // ROT
    case 0b1100'0100: s = {Op::bclr_r, Op::bclr_i, true}; return true;              // BCLR
    case 0b1100'0000: s = {Op::bset_r, Op::bset_i, true}; return true;              // BSET
    case 0b1100'1000: s = {Op::btgl_r, Op::btgl_i, true}; return true;              // BTGL
    case 0b1100'1100: s = {Op::btst_r, Op::btst_i, true}; return true;              // BTST
    case 0b0100'0100: s = {Op::fdep_r, Op::fdep_i, false}; return true;             // FDEP
    case 0b0110'0100: s = {Op::or_fdep_r, Op::or_fdep_i, false}; return true;       // Rn OR FDEP
    case 0b0100'1100: s = {Op::fdep_se_r, Op::fdep_se_i, false}; return true;       // FDEP (SE)
    case 0b0110'1100: s = {Op::or_fdep_se_r, Op::or_fdep_se_i, false}; return true; // Rn OR FDEP (SE)
    case 0b0100'0000: s = {Op::fext_r, Op::fext_i, false}; return true;             // FEXT
    case 0b0100'1000: s = {Op::fext_se_r, Op::fext_se_i, false}; return true;       // FEXT (SE)
    default: return false;  // EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK, unlisted
  }
}

// A 23-bit compute field holding a shifter op (Ry form): fills op, rn, rx, ry.
bool shifter_compute(std::uint64_t f, Instruction& ins) {
  if (bits(f, 22, 22) != 0) return false;     // multifunction (never a shifter op, TR B-94)
  if (bits(f, 21, 20) != 0b10) return false;  // shifter only
  ShiftOp s{};
  if (!shifter(bits(f, 19, 12), s)) return false;
  const auto rn = static_cast<unsigned>(bits(f, 11, 8));
  if (s.r == Op::btst_r && rn != 0) return false;  // BTST writes no register
  ins.op = s.r;
  ins.rn = rn;
  ins.rx = static_cast<unsigned>(bits(f, 7, 4));
  ins.ry = static_cast<unsigned>(bits(f, 3, 0));
  return true;
}

// Type 2 (TR p. A-32): 47-40 00000001, 39-38 blank, 37-33 COND, 32-23 blank,
// 22-0 COMPUTE.
Decoded type2(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 23) != 0) return kUnsupported;
  Instruction ins{};
  if (!cond_of(bits(w, 37, 33), ins.cond)) return kUnsupported;
  if (!shifter_compute(bits(w, 22, 0), ins)) return kUnsupported;
  return {Error::ok, ins};
}

// Shared tail of Types 9 and 11 with a shifter cop: COND 37-33, J 26, E 25,
// COMPUTE 22-0. DOMAIN_V6 §2 ELSE rules.
Decoded branch_compute(std::uint64_t w, Op op) {
  Instruction ins{};
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  if (!shifter_compute(bits(w, 22, 0), ins)) return kUnsupported;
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

// Type 6 without data access (TR p. A-40): 47-40 00000010, 39-38 blank,
// 37-33 COND, 32-31 blank, 30-27 DATAEX, 26-23 blank, 22 = 0,
// 21-16 SHIFTOP, 15-8 DATA, 7-4 RN, 3-0 RX.
Decoded type6(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 31) != 0 || bits(w, 26, 23) != 0) return kUnsupported;
  if (bits(w, 22, 22) != 0) return kUnsupported;
  Instruction ins{};
  if (!cond_of(bits(w, 37, 33), ins.cond)) return kUnsupported;
  ShiftOp s{};
  if (!shifter(bits(w, 21, 16) << 2, s)) return kUnsupported;  // SHIFTOP = OPCODE[7:2] (OBS)
  const std::uint64_t dataex = bits(w, 30, 27);
  const std::uint64_t data = bits(w, 15, 8);
  if (s.data8 && dataex != (bits(data, 7, 7) == 1 ? 0xFu : 0u)) return kUnsupported;
  const auto rn = static_cast<unsigned>(bits(w, 7, 4));
  if (s.i == Op::btst_i && rn != 0) return kUnsupported;
  ins.op = s.i;
  ins.rn = rn;
  ins.rx = static_cast<unsigned>(bits(w, 3, 0));
  ins.imm = static_cast<std::uint32_t>((dataex << 8) | data);
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  const Decoded old = from_v9(lab::v9::decode(word));
  if (old.error == Error::ok) return old;
  switch (bits(word, 47, 40)) {
    case 0b0000'0001: return type2(word);
    case 0b0000'0010: return type6(word);
    case 0b0000'1001: return type9_pcrel(word);
    case 0b0000'1010: return type11_rts(word);
    default: return old;
  }
}

}  // namespace lab::v10
