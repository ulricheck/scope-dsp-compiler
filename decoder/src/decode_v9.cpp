// SHARC Lab decoder lane, G3h: lab::v9::decode (contract v0.9, D-029).
//
// v0.9 = every v0.8 form, plus DAG1 data moves (DOMAIN_V9 §1):
//   Type 3  (TR A-33/A-34)  Rn <-> DM(Ia, Mb) / DM(Mb, Ia)
//   Type 4  (TR A-35/A-36)  Rn <-> DM(Ia, <data6>) / DM(<data6>, Ia)
//   Type 17 (TR A-69)       Ia|Ma|La|Ba = <data32>      (DAG1 ureg)
//   Type 14 (TR A-63)       Ia|Ma|La|Ba <-> DM(<addr32>) (DAG1 ureg, G = DM)
//
// Structure: lab::v8::decode runs first. If it accepts the word, its result is
// returned unchanged (converted to v0.9 types), so every v0.8-valid word
// decodes identically by construction. Otherwise the word is examined here
// for the four v0.9 forms. None of them overlaps a v0.8-accepted word: Types
// 3 and 4 have top bits 010 / 0110, which v0.8 rejects entirely, and the
// Type 14 / Type 17 words accepted here carry a DAG1 ureg, while v0.8 accepts
// only R0-R15 there.
//
// Field rules (all in decoder/FIELDS_V9.md, with the TR page per field):
// G = 0 (DM / DAG1), COMPUTE = 0, COND = 31 (TRUE), data register R0-R15.
// D: 0 = read (load), 1 = write (store), as Table A-5 DMD (FIELDS_V2 U1).
// U: 0 = premodify, no update; 1 = postmodify with update (Table A-5 U).
// None of the four layouts has a blank bit (all 48 bits are named on the
// renders), so there is no blank-field check beyond the fixed opcode bits.
#include "lab/contract_v8.hpp"
#include "lab/contract_v9.hpp"

#include <cstdint>

namespace lab::v9 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// The first 48 Op values coincide (contract_v9.hpp lists them in v0.8 order),
// as do Cond and Error.
static_assert(static_cast<int>(Op::float_by_i32) == static_cast<int>(lab::v8::Op::float_by_i32));
static_assert(static_cast<int>(Op::do_lce_r) == static_cast<int>(lab::v8::Op::do_lce_r));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v8::Op::nop));
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v8::Op::mul_f32));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v8::Cond::gt));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v8::Error::bad_sequence));

Decoded from_v8(const lab::v8::Decoded& d) {
  if (d.error != lab::v8::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v8::Instruction& a = *d.instruction;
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

constexpr std::uint64_t kCondTrue = 31;  // UM Table 3-4

// Universal register code (TR Table A-9, p. A-26): bits 7-4 select the
// group, bits 3-0 the number. DAG1 is numbers 0-7 of the I (0001), M (0010),
// L (0011) and B (0100) groups.
bool dag1_ureg(std::uint64_t ureg, Dag& dag, unsigned& k) {
  if (bits(ureg, 3, 3) != 0) return false;  // 8-15: DAG2
  switch (bits(ureg, 7, 4)) {
    case 0b0001: dag = Dag::i; break;
    case 0b0010: dag = Dag::m; break;
    case 0b0011: dag = Dag::l; break;
    case 0b0100: dag = Dag::b; break;
    default: return false;
  }
  k = static_cast<unsigned>(bits(ureg, 2, 0));
  return true;
}

// Type 3 (TR A-34): 47-45 010, 44 U, 43-41 I, 40-38 M, 37-33 COND, 32 G,
// 31 D, 30-23 UREG, 22-0 COMPUTE.
Decoded type3(std::uint64_t w) {
  if (bits(w, 37, 33) != kCondTrue) return kUnsupported;
  if (bits(w, 32, 32) != 0) return kUnsupported;      // G = 1: PM / DAG2
  if (bits(w, 30, 27) != 0) return kUnsupported;      // UREG not R0-R15
  if (bits(w, 22, 0) != 0) return kUnsupported;       // COMPUTE
  const bool post = bits(w, 44, 44) == 1;
  const bool store = bits(w, 31, 31) == 1;
  Instruction ins{};
  ins.op = post ? (store ? Op::dm_store_post : Op::dm_load_post) : (store ? Op::dm_store_pre : Op::dm_load_pre);
  ins.ireg = static_cast<unsigned>(bits(w, 43, 41));
  ins.mreg = static_cast<unsigned>(bits(w, 40, 38));
  ins.rn = static_cast<unsigned>(bits(w, 26, 23));
  return {Error::ok, ins};
}

// Type 4 (TR A-36): 47-45 011, 44 0, 43-41 I, 40 G, 39 D, 38 U, 37-33 COND,
// 32-27 DATA, 26-23 DREG, 22-0 COMPUTE.
Decoded type4(std::uint64_t w) {
  if (bits(w, 44, 44) != 0) return kUnsupported;      // fixed opcode bit
  if (bits(w, 37, 33) != kCondTrue) return kUnsupported;
  if (bits(w, 40, 40) != 0) return kUnsupported;      // G = 1: PM / DAG2
  if (bits(w, 22, 0) != 0) return kUnsupported;       // COMPUTE
  const bool post = bits(w, 38, 38) == 1;
  const bool store = bits(w, 39, 39) == 1;
  Instruction ins{};
  ins.op = post ? (store ? Op::dm_store_post6 : Op::dm_load_post6) : (store ? Op::dm_store_pre6 : Op::dm_load_pre6);
  ins.ireg = static_cast<unsigned>(bits(w, 43, 41));
  ins.imm = static_cast<std::uint32_t>(bits(w, 32, 27));
  ins.rn = static_cast<unsigned>(bits(w, 26, 23));
  return {Error::ok, ins};
}

// Type 14 (TR A-63): 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR.
Decoded type14(std::uint64_t w) {
  if (bits(w, 41, 41) != 0) return kUnsupported;      // G = 1: PM
  Instruction ins{};
  if (!dag1_ureg(bits(w, 39, 32), ins.dag, ins.ireg)) return kUnsupported;
  ins.op = bits(w, 40, 40) == 0 ? Op::dag_load_abs : Op::dag_store_abs;
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

// Type 17 (TR A-69): 47-45 000, 44-40 01111, 39-32 UREG, 31-0 DATA.
Decoded type17(std::uint64_t w) {
  Instruction ins{};
  if (!dag1_ureg(bits(w, 39, 32), ins.dag, ins.ireg)) return kUnsupported;
  ins.op = Op::dag_load_imm;
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  const Decoded old = from_v8(lab::v8::decode(word));
  if (old.error == Error::ok) return old;
  switch (bits(word, 47, 45)) {
    case 0b010: return type3(word);
    case 0b011: return type4(word);
    case 0b000:
      if (bits(word, 44, 40) == 0b01111) return type17(word);
      if (bits(word, 44, 42) == 0b100) return type14(word);
      return old;
    default: return old;
  }
}

}  // namespace lab::v9
