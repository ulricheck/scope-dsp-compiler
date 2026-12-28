// assembler.roundtrip: random valid lab::v10::Instructions (seeded) -> encode(). Checks, without any
// decoder: (1) every valid instruction encodes; (2) structural fields of the word (type code,
// COND, register nibbles, immediates) sit where the TR figures put them, written out here
// independently of encode.cpp; (3) injectivity: two different instructions never share a word;
// (4) the text printed for the instruction assembles (with random case and spacing) to the same
// word; (5) setting one unused field to a non-default value is rejected.
//
// usage: assembler_roundtrip_test <seed> <count>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <random>
#include <string>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"

namespace la = lab::assembler;
using lab::v10::Cond;
using lab::v10::Dag;
using lab::v10::Instruction;
using lab::v10::Op;
using u64 = std::uint64_t;

namespace {

std::mt19937_64 rng;
unsigned rnd(unsigned n) { return static_cast<unsigned>(rng() % n); }
unsigned b(bool v) { return v ? 1u : 0u; }

constexpr Op kComputeOps[] = {Op::mul_f32, Op::mul_ssfr, Op::add_f32, Op::sub_f32, Op::pass_f32, Op::comp_f32, Op::add_i32,
                              Op::mf_mul_add, Op::mf_mul_sub, Op::addsub_f32, Op::mf_mul_addsub, Op::sub_i32,
                              Op::add_ci_i32, Op::sub_ci_i32, Op::pass_i32, Op::comp_i32, Op::and_i32, Op::or_i32,
                              Op::xor_i32, Op::not_i32, Op::min_i32, Op::max_i32, Op::clip_i32, Op::abs_f32, Op::neg_f32,
                              Op::min_f32, Op::max_f32, Op::fix_f32, Op::trunc_f32, Op::fix_by_f32, Op::trunc_by_f32,
                              Op::float_i32, Op::float_by_i32,
                              // v0.10 shifter, Ry form (Type 2 CU = 10, and cop of Types 9/11)
                              Op::lshift_r, Op::ashift_r, Op::rot_r, Op::or_lshift_r, Op::or_ashift_r, Op::bclr_r,
                              Op::bset_r, Op::btgl_r, Op::btst_r, Op::fdep_r, Op::fdep_se_r, Op::or_fdep_r,
                              Op::or_fdep_se_r, Op::fext_r, Op::fext_se_r};
constexpr int kNumOps = static_cast<int>(Op::fext_se_i) + 1;
constexpr unsigned kNumCompute = sizeof kComputeOps / sizeof kComputeOps[0];
constexpr unsigned kCondCode[] = {31, 0, 16, 1, 17, 2, 18};  // UM Table 3-4, in lab::v10::Cond order
constexpr const char* kCondText[] = {"TRUE", "EQ", "NE", "LT", "GE", "LE", "GT"};

bool is_compute(Op op) {
  for (Op c : kComputeOps)
    if (c == op) return true;
  return false;
}
bool one_operand(Op op) {
  return op == Op::pass_f32 || op == Op::pass_i32 || op == Op::not_i32 || op == Op::abs_f32 || op == Op::neg_f32 ||
         op == Op::fix_f32 || op == Op::trunc_f32 || op == Op::float_i32;
}
bool is_comp(Op op) { return op == Op::comp_f32 || op == Op::comp_i32; }
// v0.10 shifter (TR Table B-6). Ops listed from lshift_* to fext_se_* in the same order for _r and _i.
bool is_shift_r(Op op) { return static_cast<int>(op) >= static_cast<int>(Op::lshift_r) && static_cast<int>(op) <= static_cast<int>(Op::fext_se_r); }
bool is_shift_i(Op op) { return static_cast<int>(op) >= static_cast<int>(Op::lshift_i) && static_cast<int>(op) <= static_cast<int>(Op::fext_se_i); }
int shift_index(Op op) { return static_cast<int>(op) - static_cast<int>(is_shift_i(op) ? Op::lshift_i : Op::lshift_r); }
bool is_btst(Op op) { return op == Op::btst_r || op == Op::btst_i; }
bool is_field(Op op) { return (is_shift_r(op) || is_shift_i(op)) && shift_index(op) >= 9; }  // fdep*, or_fdep*, fext*
// Table B-6 OPCODE per shift_index, written out again here (independent of encode.cpp).
constexpr unsigned kShiftOpcode[15] = {0x00, 0x04, 0x08, 0x20, 0x24, 0xC4, 0xC0, 0xC8, 0xCC, 0x44, 0x4C, 0x64, 0x6C, 0x40, 0x48};
bool no_rn(Op op) { return is_comp(op) || is_btst(op); }
bool is_multi(Op op) { return op == Op::mf_mul_add || op == Op::mf_mul_sub || op == Op::addsub_f32 || op == Op::mf_mul_addsub; }
bool branch_with_compute(Op op) { return op == Op::rts || op == Op::jump_pc6 || op == Op::call_pc6; }
bool is_t3(Op op) { return op == Op::dm_load_post || op == Op::dm_store_post || op == Op::dm_load_pre || op == Op::dm_store_pre; }
bool is_t4(Op op) {
  return op == Op::dm_load_post6 || op == Op::dm_store_post6 || op == Op::dm_load_pre6 || op == Op::dm_store_pre6;
}
bool is_dag(Op op) { return op == Op::dag_load_imm || op == Op::dag_load_abs || op == Op::dag_store_abs; }
bool is_v9(Op op) { return is_t3(op) || is_t4(op) || is_dag(op); }
bool is_store(Op op) {
  return op == Op::dm_store_post || op == Op::dm_store_pre || op == Op::dm_store_post6 || op == Op::dm_store_pre6 ||
         op == Op::dag_store_abs;
}
bool is_post(Op op) { return op == Op::dm_load_post || op == Op::dm_store_post || op == Op::dm_load_post6 || op == Op::dm_store_post6; }

void gen_compute(Instruction& i, Op op) {
  if (op == Op::mf_mul_add || op == Op::mf_mul_sub || op == Op::mf_mul_addsub) {
    i.rn = rnd(16); i.rx = rnd(4); i.ry = 4 + rnd(4); i.ra = rnd(16); i.rxa = 8 + rnd(4); i.rya = 12 + rnd(4);
    if (op == Op::mf_mul_addsub) do i.rs = rnd(16); while (i.rs == i.ra);
  } else if (op == Op::addsub_f32) {
    i.ra = rnd(16);
    do i.rs = rnd(16); while (i.rs == i.ra);
    i.rxa = rnd(16); i.rya = rnd(16);
  } else if (no_rn(op)) {
    i.rx = rnd(16); i.ry = rnd(16);
  } else if (one_operand(op)) {
    i.rn = rnd(16); i.rx = rnd(16);
  } else {
    i.rn = rnd(16); i.rx = rnd(16); i.ry = rnd(16);
  }
}

Instruction gen() {
  Instruction i{};
  i.op = static_cast<Op>(rnd(kNumOps));
  const Op op = i.op;
  if (is_shift_i(op)) {
    // Type 6: imm = {DATAEX, DATA}; data8 ops need DATAEX = sext(DATA[7]); field ops any bit6:len6.
    i.rn = is_btst(op) ? 0 : rnd(16);
    i.rx = rnd(16);
    if (is_field(op)) {
      i.imm = rnd(4096);
    } else {
      const unsigned d = rnd(256);
      i.imm = d | ((d & 0x80) ? 0xF00u : 0u);
    }
    i.cond = static_cast<Cond>(rnd(7));
    return i;
  }
  if (is_compute(op)) {
    gen_compute(i, op);
    i.cond = static_cast<Cond>(rnd(7));
    return i;
  }
  switch (op) {
    case Op::dm_load: case Op::dm_store:
      i.rn = rnd(16); i.ireg = rnd(8); i.imm = static_cast<std::uint32_t>(rng()); break;
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm:
      i.rn = rnd(16); i.imm = static_cast<std::uint32_t>(rng()); break;
    case Op::jump: case Op::jump_pc: case Op::call: case Op::call_pc:
      i.imm = static_cast<std::uint32_t>(rng() & 0xFFFFFF); i.delayed = rnd(2) == 1; i.cond = static_cast<Cond>(rnd(7)); break;
    case Op::rts: case Op::jump_pc6: case Op::call_pc6: {
      i.delayed = rnd(2) == 1;
      if (op != Op::rts) i.imm = rnd(64);
      const unsigned mode = rnd(3);  // 0 no compute, 1 parallel (TRUE), 2 ELSE (cond != TRUE)
      if (mode == 0) {
        i.cond = static_cast<Cond>(rnd(7));
      } else {
        i.cop = kComputeOps[rnd(kNumCompute)];
        gen_compute(i, i.cop);
        if (mode == 1) {
          i.cond = Cond::always;
        } else {
          i.cond = static_cast<Cond>(1 + rnd(6));
          i.else_compute = true;
        }
      }
      break;
    }
    case Op::do_lce: i.imm = static_cast<std::uint32_t>(rng() & 0xFFFFFF); i.count = rnd(65536); break;
    case Op::do_lce_r: i.imm = static_cast<std::uint32_t>(rng() & 0xFFFFFF); i.rx = rnd(16); break;
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre:
      i.rn = rnd(16); i.ireg = rnd(8); i.mreg = rnd(8); break;
    case Op::dm_load_post6: case Op::dm_store_post6: case Op::dm_load_pre6: case Op::dm_store_pre6:
      i.rn = rnd(16); i.ireg = rnd(8); i.imm = rnd(64); break;
    case Op::dag_load_imm: case Op::dag_load_abs: case Op::dag_store_abs:
      i.dag = static_cast<Dag>(1 + rnd(4)); i.ireg = rnd(8); i.imm = static_cast<std::uint32_t>(rng()); break;
    default: break;  // nop
  }
  return i;
}

// ---- independent structural expectations (TR figure positions) ----
unsigned type_code(Op op) {  // bits 47-40; 0x100 = Type 15 (fields in 44-40)
  switch (op) {
    case Op::nop: return 0x00;
    case Op::dm_load: case Op::dm_store: return 0x100;
    case Op::dm_load_abs: return 0x10;                // A-63: 000 100 G=0 D=0
    case Op::dm_store_abs: return 0x11;               //        D=1
    case Op::load_imm: return 0x0F;                   // A-69
    case Op::jump: case Op::call: return 0x06;        // A-46
    case Op::jump_pc: case Op::call_pc: return 0x07;  // A-47
    case Op::rts: return 0x0A;                        // A-56
    case Op::jump_pc6: case Op::call_pc6: return 0x09;  // A-50
    case Op::do_lce: return 0x0C;                     // A-58
    case Op::do_lce_r: return 0x0D;                   // A-59
    case Op::dag_load_imm: return 0x0F;               // A-69
    case Op::dag_load_abs: return 0x10;               // A-63
    case Op::dag_store_abs: return 0x11;
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre: return 0x200;  // A-34
    case Op::dm_load_post6: case Op::dm_store_post6: case Op::dm_load_pre6: case Op::dm_store_pre6: return 0x300;  // A-36
    default: return is_shift_i(op) ? 0x02 : 0x01;     // Type 6 A-40, else Type 2 A-32
  }
}

std::string why;
bool structural(const Instruction& i, u64 w) {
  auto bits = [&](int hi, int lo) { return static_cast<unsigned>((w >> lo) & ((u64{1} << (hi - lo + 1)) - 1)); };
  auto need = [&](bool c, const char* m) {
    if (!c) why = m;
    return c;
  };
  if (!need(w < (u64{1} << 48), "word >= 2^48")) return false;
  const unsigned tc = type_code(i.op);
  if (tc == 0x100)  // A-66: 101 G I(43-41) D UREG(39-32) DATA(31-0)
    return need(bits(47, 45) == 5 && bits(44, 44) == 0 && bits(43, 41) == i.ireg && bits(40, 40) == b(i.op == Op::dm_store) &&
                    bits(39, 32) == i.rn && bits(31, 0) == i.imm,
                "Type 15 fields");
  if (tc == 0x200)  // A-34: 010 U I(43-41) M(40-38) COND(37-33)=TRUE G=0 D UREG(30-23) COMPUTE=0
    return need(bits(47, 45) == 2 && bits(44, 44) == b(is_post(i.op)) && bits(43, 41) == i.ireg && bits(40, 38) == i.mreg &&
                    bits(37, 33) == 31 && bits(32, 32) == 0 && bits(31, 31) == b(is_store(i.op)) && bits(30, 23) == i.rn &&
                    bits(22, 0) == 0,
                "Type 3 fields");
  if (tc == 0x300)  // A-36: 011 0 I(43-41) G=0 D U COND=TRUE DATA(32-27) DREG(26-23) COMPUTE=0
    return need(bits(47, 45) == 3 && bits(44, 44) == 0 && bits(43, 41) == i.ireg && bits(40, 40) == 0 &&
                    bits(39, 39) == b(is_store(i.op)) && bits(38, 38) == b(is_post(i.op)) && bits(37, 33) == 31 &&
                    bits(32, 27) == i.imm && bits(26, 23) == i.rn && bits(22, 0) == 0,
                "Type 4 fields");
  if (!need(bits(47, 40) == tc, "type code")) return false;
  if (is_shift_i(i.op))  // A-40: COND 37-33, DATAEX 30-27, SHIFTOP 21-16 = OPCODE[7:2], DATA 15-8, RN 7-4, RX 3-0
    return need(bits(39, 38) == 0 && bits(37, 33) == kCondCode[static_cast<int>(i.cond)] && bits(32, 31) == 0 &&
                    bits(30, 27) == (i.imm >> 8) && bits(26, 22) == 0 &&
                    bits(21, 16) == (kShiftOpcode[shift_index(i.op)] >> 2) && bits(15, 8) == (i.imm & 0xFF) &&
                    bits(7, 4) == i.rn && bits(3, 0) == i.rx,
                "Type 6 fields");
  if (is_dag(i.op))  // Table A-9 p. A-26: class nibble I 1, M 2, L 3, B 4
    return need(bits(39, 36) == static_cast<unsigned>(i.dag) && bits(35, 32) == i.ireg && bits(31, 0) == i.imm,
                "DAG ureg fields");
  const unsigned cc = kCondCode[static_cast<int>(i.cond)];
  switch (i.op) {
    case Op::nop: return need(w == 0, "nop");
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm:
      return need(bits(39, 32) == i.rn && bits(31, 0) == i.imm, "Type 14/17 fields");
    case Op::jump: case Op::call: case Op::jump_pc: case Op::call_pc:
      return need(bits(39, 39) == b(i.op == Op::call || i.op == Op::call_pc) && bits(38, 38) == 0 && bits(37, 33) == cc &&
                      bits(32, 27) == 0 && bits(26, 26) == b(i.delayed) && bits(25, 24) == 0 && bits(23, 0) == i.imm,
                  "Type 8 fields");
    case Op::do_lce: return need(bits(39, 24) == i.count && bits(23, 0) == i.imm, "Type 12 imm fields");
    case Op::do_lce_r: return need(bits(39, 32) == i.rx && bits(31, 24) == 0 && bits(23, 0) == i.imm, "Type 12 ureg fields");
    default: break;
  }
  if (!need(bits(37, 33) == cc, "COND")) return false;
  if (i.op == Op::rts && !need(bits(39, 38) == 0 && bits(32, 27) == 0 && bits(26, 26) == b(i.delayed) &&
                                   bits(25, 25) == b(i.else_compute) && bits(24, 23) == 0,
                               "Type 11 fields"))
    return false;
  if ((i.op == Op::jump_pc6 || i.op == Op::call_pc6) &&
      !need(bits(39, 39) == b(i.op == Op::call_pc6) && bits(38, 38) == 0 && bits(32, 27) == i.imm &&
                bits(26, 26) == b(i.delayed) && bits(25, 25) == b(i.else_compute) && bits(24, 23) == 0,
            "Type 9 fields"))
    return false;
  if (tc == 0x01 && !need(bits(39, 38) == 0 && bits(32, 23) == 0, "Type 2 blank bits")) return false;
  const Op cop = branch_with_compute(i.op) ? i.cop : i.op;
  if (cop == Op::nop) return need(bits(22, 0) == 0, "empty compute");
  if (cop == Op::mf_mul_add || cop == Op::mf_mul_sub)  // B-101, Table B-10
    return need(bits(22, 22) == 1 && bits(21, 16) == (cop == Op::mf_mul_add ? 0x18u : 0x19u) && bits(15, 12) == i.rn &&
                    bits(11, 8) == i.ra && bits(7, 6) == i.rx && bits(5, 4) == i.ry - 4 && bits(3, 2) == i.rxa - 8 &&
                    bits(1, 0) == i.rya - 12,
                "parallel mul/ALU");
  if (cop == Op::mf_mul_addsub)  // B-104
    return need(bits(22, 20) == 7 && bits(19, 16) == i.rs && bits(15, 12) == i.rn && bits(11, 8) == i.ra &&
                    bits(7, 6) == i.rx && bits(5, 4) == i.ry - 4 && bits(3, 2) == i.rxa - 8 && bits(1, 0) == i.rya - 12,
                "parallel mul/dual");
  if (cop == Op::addsub_f32)  // B-98
    return need(bits(22, 16) == 0x0F && bits(15, 12) == i.rs && bits(11, 8) == i.ra && bits(7, 4) == i.rxa &&
                    bits(3, 0) == i.rya,
                "dual add/sub");
  const bool mul = (cop == Op::mul_f32 || cop == Op::mul_ssfr);  // B-2: CU 00 ALU, 01 multiplier, 10 shifter
  const unsigned cu = is_shift_r(cop) ? 2u : b(mul);
  if (is_shift_r(cop) && !need(bits(19, 12) == kShiftOpcode[shift_index(cop)], "shifter OPCODE (Table B-6)")) return false;
  return need(bits(22, 22) == 0 && bits(21, 20) == cu && bits(11, 8) == (no_rn(cop) ? 0 : i.rn) && bits(7, 4) == i.rx &&
                  bits(3, 0) == (one_operand(cop) ? 0 : i.ry),
              "single-function compute");
}

// ---- text printer (contract text forms) ----
std::string R(unsigned n) { return "R" + std::to_string(n); }
std::string F(unsigned n) { return "F" + std::to_string(n); }
std::string hex(std::uint32_t v) {
  char buf[16];
  std::snprintf(buf, sizeof buf, "0x%X", v);
  return buf;
}

std::string compute_text(const Instruction& i, Op op) {
  switch (op) {
    case Op::mul_f32: return F(i.rn) + " = " + F(i.rx) + " * " + F(i.ry);
    case Op::mul_ssfr: return R(i.rn) + " = " + R(i.rx) + " * " + R(i.ry) + " (SSFR)";
    case Op::add_f32: return F(i.rn) + " = " + F(i.rx) + " + " + F(i.ry);
    case Op::sub_f32: return F(i.rn) + " = " + F(i.rx) + " - " + F(i.ry);
    case Op::pass_f32: return F(i.rn) + " = PASS " + F(i.rx);
    case Op::comp_f32: return "COMP(" + F(i.rx) + ", " + F(i.ry) + ")";
    case Op::add_i32: return R(i.rn) + " = " + R(i.rx) + " + " + R(i.ry);
    case Op::sub_i32: return R(i.rn) + " = " + R(i.rx) + " - " + R(i.ry);
    case Op::add_ci_i32: return R(i.rn) + " = " + R(i.rx) + " + " + R(i.ry) + " + CI";
    case Op::sub_ci_i32: return R(i.rn) + " = " + R(i.rx) + " - " + R(i.ry) + " + CI - 1";
    case Op::pass_i32: return R(i.rn) + " = PASS " + R(i.rx);
    case Op::comp_i32: return "COMP(" + R(i.rx) + ", " + R(i.ry) + ")";
    case Op::and_i32: return R(i.rn) + " = " + R(i.rx) + " AND " + R(i.ry);
    case Op::or_i32: return R(i.rn) + " = " + R(i.rx) + " OR " + R(i.ry);
    case Op::xor_i32: return R(i.rn) + " = " + R(i.rx) + " XOR " + R(i.ry);
    case Op::not_i32: return R(i.rn) + " = NOT " + R(i.rx);
    case Op::min_i32: return R(i.rn) + " = MIN(" + R(i.rx) + ", " + R(i.ry) + ")";
    case Op::max_i32: return R(i.rn) + " = MAX(" + R(i.rx) + ", " + R(i.ry) + ")";
    case Op::clip_i32: return R(i.rn) + " = CLIP " + R(i.rx) + " BY " + R(i.ry);
    case Op::abs_f32: return F(i.rn) + " = ABS " + F(i.rx);
    case Op::neg_f32: return F(i.rn) + " = -" + F(i.rx);
    case Op::min_f32: return F(i.rn) + " = MIN(" + F(i.rx) + ", " + F(i.ry) + ")";
    case Op::max_f32: return F(i.rn) + " = MAX(" + F(i.rx) + ", " + F(i.ry) + ")";
    case Op::fix_f32: return R(i.rn) + " = FIX " + F(i.rx);
    case Op::trunc_f32: return R(i.rn) + " = TRUNC " + F(i.rx);
    case Op::fix_by_f32: return R(i.rn) + " = FIX " + F(i.rx) + " BY " + R(i.ry);
    case Op::trunc_by_f32: return R(i.rn) + " = TRUNC " + F(i.rx) + " BY " + R(i.ry);
    case Op::float_i32: return F(i.rn) + " = FLOAT " + R(i.rx);
    case Op::float_by_i32: return F(i.rn) + " = FLOAT " + R(i.rx) + " BY " + R(i.ry);
    case Op::mf_mul_add:
      return F(i.rn) + " = " + F(i.rx) + " * " + F(i.ry) + ", " + F(i.ra) + " = " + F(i.rxa) + " + " + F(i.rya);
    case Op::mf_mul_sub:
      return F(i.rn) + " = " + F(i.rx) + " * " + F(i.ry) + ", " + F(i.ra) + " = " + F(i.rxa) + " - " + F(i.rya);
    case Op::addsub_f32:
      return F(i.ra) + " = " + F(i.rxa) + " + " + F(i.rya) + ", " + F(i.rs) + " = " + F(i.rxa) + " - " + F(i.rya);
    case Op::mf_mul_addsub:
      return F(i.rn) + " = " + F(i.rx) + " * " + F(i.ry) + ", " + F(i.ra) + " = " + F(i.rxa) + " + " + F(i.rya) + ", " +
             F(i.rs) + " = " + F(i.rxa) + " - " + F(i.rya);
    default: break;
  }
  if (is_shift_r(op) || is_shift_i(op)) {
    static const char* const kWord[15] = {"LSHIFT", "ASHIFT", "ROT", "LSHIFT", "ASHIFT", "BCLR", "BSET", "BTGL", "BTST",
                                          "FDEP", "FDEP", "FDEP", "FDEP", "FEXT", "FEXT"};
    const int k = shift_index(op);
    const bool orf = (k == 3 || k == 4 || k == 11 || k == 12), se = (k == 10 || k == 12 || k == 14);
    std::string y;
    if (is_shift_r(op)) y = R(i.ry);
    else if (is_field(op)) y = std::to_string(i.imm & 0x3F) + ":" + std::to_string(i.imm >> 6);
    else y = std::to_string(static_cast<int>(static_cast<std::int8_t>(i.imm & 0xFF)));
    std::string t = std::string(kWord[k]) + " " + R(i.rx) + " BY " + y + (se ? " (SE)" : "");
    if (orf) t = R(i.rn) + " OR " + t;
    return is_btst(op) ? t : R(i.rn) + " = " + t;
  }
  return "?";
}

std::int32_t s24(std::uint32_t v) { return static_cast<std::int32_t>(v << 8) >> 8; }
std::int32_t s6(std::uint32_t v) { return static_cast<std::int32_t>(v << 26) >> 26; }

// Returns false if the instruction has no text form (documented in ENCODING.md).
bool text_of(const Instruction& i, std::string& t) {
  const std::string ifc = (i.cond != Cond::always) ? std::string("IF ") + kCondText[static_cast<int>(i.cond)] + " "
                                                   : (rnd(4) == 0 ? "IF TRUE " : "");
  const std::string db = i.delayed ? " (DB)" : "";
  switch (i.op) {
    case Op::nop: t = "NOP"; return true;
    case Op::dm_load: t = R(i.rn) + " = DM(" + hex(i.imm) + ", I" + std::to_string(i.ireg) + ")"; return true;
    case Op::dm_store: t = "DM(" + hex(i.imm) + ", I" + std::to_string(i.ireg) + ") = " + R(i.rn); return true;
    case Op::dm_load_abs: t = R(i.rn) + " = DM(" + hex(i.imm) + ")"; return true;
    case Op::dm_store_abs: t = "DM(" + hex(i.imm) + ") = " + R(i.rn); return true;
    case Op::load_imm: t = R(i.rn) + " = " + hex(i.imm); return true;
    case Op::jump: t = ifc + "JUMP " + hex(i.imm) + db; return true;
    case Op::call: t = ifc + "CALL " + hex(i.imm) + db; return true;
    case Op::jump_pc: t = ifc + "JUMP (PC, " + std::to_string(s24(i.imm)) + ")" + db; return true;
    case Op::call_pc: t = ifc + "CALL (PC, " + std::to_string(s24(i.imm)) + ")" + db; return true;
    case Op::rts: case Op::jump_pc6: case Op::call_pc6: {
      if (i.op != Op::rts && i.cop == Op::nop) return false;  // without a compute the text selects Type 8
      const std::string head = (i.op == Op::rts) ? std::string("RTS")
                                                 : std::string(i.op == Op::call_pc6 ? "CALL" : "JUMP") + " (PC, " +
                                                       std::to_string(s6(i.imm)) + ")";
      t = ifc + head + db;
      if (i.cop != Op::nop) t += std::string(", ") + (i.else_compute ? "ELSE " : "") + compute_text(i, i.cop);
      return true;
    }
    case Op::do_lce:
      if (i.count == 0) return false;  // rejected by the text assembler (ENCODING.md)
      t = "LCNTR = " + std::to_string(i.count) + ", DO (PC, " + std::to_string(s24(i.imm)) + ") UNTIL LCE";
      return true;
    case Op::do_lce_r: t = "LCNTR = " + R(i.rx) + ", DO (PC, " + std::to_string(s24(i.imm)) + ") UNTIL LCE"; return true;
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre: {
      const std::string ir = "I" + std::to_string(i.ireg), mr = "M" + std::to_string(i.mreg);
      const std::string a = is_post(i.op) ? "DM(" + ir + ", " + mr + ")" : "DM(" + mr + ", " + ir + ")";
      t = ifc + (is_store(i.op) ? a + " = " + (rnd(2) ? R(i.rn) : F(i.rn)) : (rnd(2) ? R(i.rn) : F(i.rn)) + " = " + a);
      return true;
    }
    case Op::dm_load_post6: case Op::dm_store_post6: {
      const std::string a = "DM(I" + std::to_string(i.ireg) + ", " + std::to_string(s6(i.imm)) + ")";
      t = ifc + (is_store(i.op) ? a + " = " + R(i.rn) : R(i.rn) + " = " + a);
      return true;
    }
    case Op::dm_load_pre6: case Op::dm_store_pre6: {
      // Only the IF TRUE spelling selects Type 4 premodify; without IF it is Type 15 (ENCODING.md).
      const std::string a = "DM(" + std::to_string(s6(i.imm)) + ", I" + std::to_string(i.ireg) + ")";
      t = "IF TRUE " + (is_store(i.op) ? a + " = " + R(i.rn) : R(i.rn) + " = " + a);
      return true;
    }
    case Op::dag_load_imm: case Op::dag_load_abs: case Op::dag_store_abs: {
      const std::string reg = std::string(1, "?IMLB"[static_cast<int>(i.dag)]) + std::to_string(i.ireg);
      if (i.op == Op::dag_load_imm) t = reg + " = " + hex(i.imm);
      else if (i.op == Op::dag_load_abs) t = reg + " = DM(" + hex(i.imm) + ")";
      else t = "DM(" + hex(i.imm) + ") = " + reg;
      return true;
    }
    default: t = ifc + compute_text(i, i.op); return true;
  }
}

std::string scramble(const std::string& s) {
  std::string o;
  const bool lower = rnd(2) == 1, squeeze = rnd(2) == 1;
  const std::string before = "=,(+*", after = "=,()*";
  for (std::size_t k = 0; k < s.size(); ++k) {
    char c = s[k];
    if (squeeze && c == ' ' && k > 0 && before.find(s[k - 1]) != std::string::npos) continue;
    if (squeeze && c == ' ' && k + 1 < s.size() && after.find(s[k + 1]) != std::string::npos) continue;
    if (lower && c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    o.push_back(c);
  }
  return o + ";";
}

// Set one field the instruction does not use to a non-default value. Returns false if none was found.
bool mutate_unused(Instruction& i) {
  const bool bwc = branch_with_compute(i.op);
  const Op regs = bwc ? i.cop : i.op;  // whose register fields are in use
  const unsigned tc = type_code(i.op);
  const bool shift_i = is_shift_i(i.op);
  const bool regless = regs == Op::nop || regs == Op::jump || regs == Op::call || regs == Op::jump_pc || regs == Op::call_pc ||
                       regs == Op::do_lce;
  for (int tries = 0; tries < 30; ++tries) {
    switch (rnd(16)) {
      case 0: if (i.op != Op::dm_load && i.op != Op::dm_store && !is_v9(i.op)) { i.ireg = 1 + rnd(7); return true; } break;
      case 1: if (i.op != Op::do_lce) { i.count = 1 + rnd(100); return true; } break;
      case 2: if (tc != 0x06 && tc != 0x07 && !bwc) { i.delayed = true; return true; } break;
      case 3: if (!bwc) { i.cop = Op::add_f32; return true; } break;
      case 4: if (!bwc) { i.else_compute = true; return true; } break;
      case 5: if (i.op == Op::rts || i.op == Op::nop || tc == 0x01 || is_t3(i.op)) { i.imm = 1 + rnd(1000); return true; } break;
      case 6:
        if (i.op == Op::dm_load || i.op == Op::dm_store || i.op == Op::dm_load_abs || i.op == Op::dm_store_abs ||
            i.op == Op::load_imm || i.op == Op::nop || i.op == Op::do_lce || i.op == Op::do_lce_r || is_v9(i.op)) {
          i.cond = static_cast<Cond>(1 + rnd(6));
          return true;
        }
        break;
      case 7: if (regs != Op::addsub_f32 && regs != Op::mf_mul_addsub) { i.rs = 1 + rnd(15); return true; } break;
      case 8: if (!is_multi(regs)) { i.ra = 1 + rnd(15); return true; } break;
      case 9: if (!is_multi(regs)) { i.rya = 1 + rnd(15); return true; } break;
      case 10: if (no_rn(regs) || regs == Op::addsub_f32 || regless || i.op == Op::do_lce_r || is_dag(i.op)) { i.rn = 1 + rnd(15); return true; } break;
      case 11:
        if (one_operand(regs) || regs == Op::addsub_f32 || regless || i.op == Op::dm_load || i.op == Op::dm_store ||
            i.op == Op::dm_load_abs || i.op == Op::dm_store_abs || i.op == Op::load_imm || i.op == Op::do_lce_r ||
            is_v9(i.op) || shift_i) {
          i.ry = 1 + rnd(15);
          return true;
        }
        break;
      case 12: if (!is_t3(i.op)) { i.mreg = 1 + rnd(7); return true; } break;
      case 13: if (!is_dag(i.op)) { i.dag = static_cast<Dag>(1 + rnd(4)); return true; } break;
      case 14: if (is_v9(i.op)) { i.rx = 1 + rnd(15); return true; } break;
      case 15:  // Type 6 data8: DATAEX != sext(DATA[7]) (DOMAIN_V10 s.1), or imm beyond 12 bits
        if (shift_i) { i.imm = is_field(i.op) ? i.imm | 0x1000u : i.imm ^ (0x100u << rnd(4)); return true; }
        break;
    }
  }
  return false;
}

}  // namespace

int main(int argc, char** argv) {
  const unsigned long long seed = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 21065;
  const long count = argc > 2 ? std::strtol(argv[2], nullptr, 10) : 200000;
  rng.seed(seed);
  std::map<u64, Instruction> seen;
  long failures = 0, texts = 0, mutants = 0;
  for (long n = 0; n < count && failures < 20; ++n) {
    const Instruction i = gen();
    const la::Encoded e = la::encode(i);
    if (e.error != la::EncodeError::ok || !e.word) {
      ++failures;
      std::printf("FAIL seed %llu #%ld: valid %s rejected: %s\n", seed, n, la::op_name(i.op), e.reason.c_str());
      continue;
    }
    const u64 w = *e.word;
    if (!structural(i, w)) {
      ++failures;
      std::printf("FAIL seed %llu #%ld: %s word %s: %s\n", seed, n, la::op_name(i.op), la::hex12(w).c_str(), why.c_str());
    }
    auto [it, fresh] = seen.emplace(w, i);
    if (!fresh && !(it->second == i)) {
      ++failures;
      std::printf("FAIL seed %llu #%ld: %s and %s share word %s\n", seed, n, la::op_name(i.op), la::op_name(it->second.op),
                  la::hex12(w).c_str());
    }
    std::string t;
    if (text_of(i, t)) {
      const std::string s = scramble(t);
      const la::Item a = la::assemble_statement(s, 0x9000);
      ++texts;
      if (!a.ok || a.word != w) {
        ++failures;
        std::printf("FAIL seed %llu #%ld: text '%s' -> %s %s, encode %s\n", seed, n, s.c_str(),
                    a.ok ? la::hex12(a.word).c_str() : "-", a.error.c_str(), la::hex12(w).c_str());
      }
    }
    if (i.op == Op::dm_load_pre6 || i.op == Op::dm_store_pre6) {
      // Type 4/15 overlap: the premodify text DM(<n>, Ia) selects Type 15 with DATA = sext(n).
      Instruction t15{};
      t15.op = (i.op == Op::dm_load_pre6) ? Op::dm_load : Op::dm_store;
      t15.rn = i.rn; t15.ireg = i.ireg; t15.imm = static_cast<std::uint32_t>(s6(i.imm));
      const std::string a = "DM(" + std::to_string(s6(i.imm)) + ", I" + std::to_string(i.ireg) + ")";
      const std::string s = scramble(i.op == Op::dm_load_pre6 ? R(i.rn) + " = " + a : a + " = " + R(i.rn));
      const la::Item ot = la::assemble_statement(s, 0x9000);
      const la::Encoded te = la::encode(t15);
      ++texts;
      if (!ot.ok || !te.word || ot.word != *te.word || ot.ins10.op != t15.op) {
        ++failures;
        std::printf("FAIL seed %llu #%ld: overlap text '%s' -> %s, want Type 15 %s\n", seed, n, s.c_str(),
                    ot.ok ? la::hex12(ot.word).c_str() : ot.error.c_str(), te.word ? la::hex12(*te.word).c_str() : "-");
      }
    }
    Instruction m = i;
    if (mutate_unused(m)) {
      ++mutants;
      const la::Encoded me = la::encode(m);
      if (me.error == la::EncodeError::ok) {
        ++failures;
        std::printf("FAIL seed %llu #%ld: %s with a non-default unused field encoded as %s\n", seed, n, la::op_name(m.op),
                    la::hex12(*me.word).c_str());
      }
    }
  }
  std::printf("assembler.roundtrip seed %llu: %ld instructions, %zu distinct words, %ld text round trips, %ld unused-field "
              "mutants rejected, %ld failures\n",
              seed, count, seen.size(), texts, mutants, failures);
  return failures ? 1 : 0;
}
