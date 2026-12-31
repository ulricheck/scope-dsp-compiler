// SHARC Lab assembler lane (D-028): encoder. Every bit position below is cited to a TR page
// render (ADSP-21065L SHARC DSP Technical Reference); assembler/ENCODING.md has the full table.
#include "lab_assembler/encode.hpp"

#include "lab_assembler/probe_ext.hpp"

#include <array>
#include <string_view>
#include <type_traits>

namespace lab::assembler {
namespace {

using lab::v10::Cond;
using lab::v10::Dag;
using lab::v10::Instruction;
using lab::v10::Op;
using u64 = std::uint64_t;

constexpr int kOpCount = static_cast<int>(Op::fext_se_i) + 1;
constexpr int kV9OpCount = static_cast<int>(lab::v9::Op::dag_store_abs) + 1;
constexpr int kV8OpCount = static_cast<int>(lab::v8::Op::float_by_i32) + 1;
static_assert(kV8OpCount == static_cast<int>(lab::v9::Op::float_by_i32) + 1, "v0.9 Op must extend v0.8 Op");
static_assert(kV9OpCount == static_cast<int>(Op::dag_store_abs) + 1, "v0.10 Op must extend v0.9 Op");
static_assert(static_cast<int>(Op::fext_se_i) - static_cast<int>(Op::lshift_i) ==
                  static_cast<int>(Op::fext_se_r) - static_cast<int>(Op::lshift_r),
              "the *_i ops must list the *_r ops in the same order");
// A value inside the range of Op that names no enumerator: the stand-in for an out-of-range cop of
// an older contract (valid_op() is false for it).
constexpr Op kInvalidOp = static_cast<Op>(kOpCount);

constexpr std::array<const char*, kOpCount> kOpNames = {
    "mul_f32",      "mul_ssfr",     "add_f32",      "sub_f32",     "pass_f32",   "comp_f32",
    "add_i32",      "dm_load",      "dm_store",     "dm_load_abs", "dm_store_abs", "load_imm",
    "jump",         "nop",          "mf_mul_add",   "mf_mul_sub",  "addsub_f32", "mf_mul_addsub",
    "jump_pc",      "call",         "call_pc",      "rts",         "jump_pc6",   "call_pc6",
    "do_lce",       "do_lce_r",     "sub_i32",      "add_ci_i32",  "sub_ci_i32", "pass_i32",
    "comp_i32",     "and_i32",      "or_i32",       "xor_i32",     "not_i32",    "min_i32",
    "max_i32",      "clip_i32",     "abs_f32",      "neg_f32",     "min_f32",    "max_f32",
    "fix_f32",      "trunc_f32",    "fix_by_f32",   "trunc_by_f32", "float_i32", "float_by_i32",
    "dm_load_post", "dm_store_post", "dm_load_pre", "dm_store_pre", "dm_load_post6", "dm_store_post6",
    "dm_load_pre6", "dm_store_pre6", "dag_load_imm", "dag_load_abs", "dag_store_abs",
    "lshift_r",     "ashift_r",     "rot_r",       "or_lshift_r", "or_ashift_r", "bclr_r",
    "bset_r",       "btgl_r",       "btst_r",      "fdep_r",      "fdep_se_r",   "or_fdep_r",
    "or_fdep_se_r", "fext_r",       "fext_se_r",
    "lshift_i",     "ashift_i",     "rot_i",       "or_lshift_i", "or_ashift_i", "bclr_i",
    "bset_i",       "btgl_i",       "btst_i",      "fdep_i",      "fdep_se_i",   "or_fdep_i",
    "or_fdep_se_i", "fext_i",       "fext_se_i"};
constexpr std::array<const char*, 5> kDagNames = {"none", "i", "m", "l", "b"};

// COND codes: UM Table 3-4 (pp. 3-13..3-15). TR Table A-2 (pp. A-13/A-14) gives the names only.
// TRUE = 31, EQ = 0, LT = 1, LE = 2, NE = 16, GE = 17, GT = 18.
constexpr std::array<unsigned, 7> kCondCode = {31, 0, 16, 1, 17, 2, 18};
constexpr std::array<const char*, 7> kCondNames = {"always", "eq", "ne", "lt", "ge", "le", "gt"};

// Field-usage classes (contract_v10.hpp "Field usage").
enum Use : unsigned {
  U_RN = 1u << 0, U_RX = 1u << 1, U_RY = 1u << 2, U_IREG = 1u << 3, U_IMM = 1u << 4,
  U_DELAYED = 1u << 5, U_RA = 1u << 6, U_RS = 1u << 7, U_RXA = 1u << 8, U_RYA = 1u << 9,
  U_COP = 1u << 10, U_COUNT = 1u << 11, U_COND = 1u << 12, U_MREG = 1u << 13, U_DAG = 1u << 14,
};

// Single-function compute: CU (bits 21-20) and OPCODE (bits 19-12), TR p. B-2.
struct Single { Op op; unsigned cu; unsigned opcode; unsigned use; };
constexpr unsigned R3 = U_RN | U_RX | U_RY;
constexpr unsigned R2 = U_RN | U_RX;
constexpr unsigned RC = U_RX | U_RY;
constexpr std::array<Single, 44> kSingle = {{
    // Multiplier, TR Table B-3 (pp. B-50/B-51): Fn = Fx*Fy 0011 0000; Rn = Rx*Ry mod2 = 01yx f00r,
    // (SSFR) = y=1 x=1 f=1 r=1 (TR Table B-4, p. B-52) -> 0111 1001.
    {Op::mul_f32, 1, 0x30, R3},
    {Op::mul_ssfr, 1, 0x79, R3},
    // Floating-point ALU, TR Table B-2 (pp. B-4/B-5).
    {Op::add_f32, 0, 0x81, R3},
    {Op::sub_f32, 0, 0x82, R3},
    {Op::comp_f32, 0, 0x8A, RC},
    {Op::neg_f32, 0, 0xA2, R2},
    {Op::abs_f32, 0, 0xB0, R2},
    {Op::pass_f32, 0, 0xA1, R2},
    {Op::fix_by_f32, 0, 0xD9, R3},
    {Op::fix_f32, 0, 0xC9, R2},
    {Op::trunc_by_f32, 0, 0xDD, R3},
    {Op::trunc_f32, 0, 0xCD, R2},
    {Op::float_by_i32, 0, 0xDA, R3},
    {Op::float_i32, 0, 0xCA, R2},
    {Op::min_f32, 0, 0xE1, R3},
    {Op::max_f32, 0, 0xE2, R3},
    // Fixed-point ALU, TR Table B-1 (pp. B-3/B-4).
    {Op::add_i32, 0, 0x01, R3},
    {Op::sub_i32, 0, 0x02, R3},
    {Op::add_ci_i32, 0, 0x05, R3},
    {Op::sub_ci_i32, 0, 0x06, R3},
    {Op::comp_i32, 0, 0x0A, RC},
    {Op::pass_i32, 0, 0x21, R2},
    {Op::and_i32, 0, 0x40, R3},
    {Op::or_i32, 0, 0x41, R3},
    {Op::xor_i32, 0, 0x42, R3},
    {Op::not_i32, 0, 0x43, R2},
    {Op::min_i32, 0, 0x61, R3},
    {Op::max_i32, 0, 0x62, R3},
    {Op::clip_i32, 0, 0x63, R3},
    // Shifter, CU = 10 (TR p. B-2), OPCODE from TR Table B-6 (pp. B-63/B-64). BTST writes no
    // register: RN = 0 (DOMAIN_V10 s.1). The Ry ("_r") form; Type 6 uses OPCODE[7:2].
    {Op::lshift_r, 2, 0x00, R3},     // 0000 0000
    {Op::ashift_r, 2, 0x04, R3},     // 0000 0100
    {Op::rot_r, 2, 0x08, R3},        // 0000 1000
    {Op::or_lshift_r, 2, 0x20, R3},  // 0010 0000
    {Op::or_ashift_r, 2, 0x24, R3},  // 0010 0100
    {Op::bclr_r, 2, 0xC4, R3},       // 1100 0100
    {Op::bset_r, 2, 0xC0, R3},       // 1100 0000
    {Op::btgl_r, 2, 0xC8, R3},       // 1100 1000
    {Op::btst_r, 2, 0xCC, RC},       // 1100 1100
    {Op::fdep_r, 2, 0x44, R3},       // 0100 0100
    {Op::fdep_se_r, 2, 0x4C, R3},    // 0100 1100
    {Op::or_fdep_r, 2, 0x64, R3},    // 0110 0100
    {Op::or_fdep_se_r, 2, 0x6C, R3}, // 0110 1100
    {Op::fext_r, 2, 0x40, R3},       // 0100 0000
    {Op::fext_se_r, 2, 0x48, R3},    // 0100 1000
}};

const Single* find_single(Op op) {
  for (const auto& s : kSingle)
    if (s.op == op) return &s;
  return nullptr;
}

constexpr unsigned kMfUse = U_RN | U_RX | U_RY | U_RA | U_RXA | U_RYA;
constexpr unsigned kAddsubUse = U_RA | U_RS | U_RXA | U_RYA;
constexpr unsigned kMfAddsubUse = kMfUse | U_RS;

bool valid_op(Op op) {
  const int v = static_cast<int>(op);
  return v >= 0 && v < kOpCount;
}

bool is_shift_imm(Op op) {
  const int v = static_cast<int>(op);
  return v >= static_cast<int>(Op::lshift_i) && v <= static_cast<int>(Op::fext_se_i);
}
// The Ry form of a Type 6 op (same position in the Op list).
Op reg_form(Op op) {
  return static_cast<Op>(static_cast<int>(op) - static_cast<int>(Op::lshift_i) + static_cast<int>(Op::lshift_r));
}
bool is_field_op(Op r) {
  return r == Op::fdep_r || r == Op::fdep_se_r || r == Op::or_fdep_r || r == Op::or_fdep_se_r || r == Op::fext_r ||
         r == Op::fext_se_r;
}

// Register fields used by a compute op (for cop checks and Type 2).
unsigned compute_use(Op op) {
  if (const Single* s = find_single(op)) return s->use;
  switch (op) {
    case Op::mf_mul_add:
    case Op::mf_mul_sub: return kMfUse;
    case Op::addsub_f32: return kAddsubUse;
    case Op::mf_mul_addsub: return kMfAddsubUse;
    default: return 0;
  }
}

Encoded fail(EncodeError e, std::string why) { return Encoded{std::nullopt, e, std::move(why)}; }
Encoded ok(u64 w) { return Encoded{w, EncodeError::ok, {}}; }

// Checks that every field not in `use` is at its default. `use` may include U_COP (cop/else).
Encoded check_unused(const Instruction& i, unsigned use) {
  auto bad = [](const char* f) { return fail(EncodeError::bad_field, std::string("unused field ") + f + " is not at its default"); };
  if (!(use & U_RN) && i.rn != 0) return bad("rn");
  if (!(use & U_RX) && i.rx != 0) return bad("rx");
  if (!(use & U_RY) && i.ry != 0) return bad("ry");
  if (!(use & U_IREG) && i.ireg != 0) return bad("ireg");
  if (!(use & U_IMM) && i.imm != 0) return bad("imm");
  if (!(use & U_DELAYED) && i.delayed) return bad("delayed");
  if (!(use & U_RA) && i.ra != 0) return bad("ra");
  if (!(use & U_RS) && i.rs != 0) return bad("rs");
  if (!(use & U_RXA) && i.rxa != 0) return bad("rxa");
  if (!(use & U_RYA) && i.rya != 0) return bad("rya");
  if (!(use & U_COP) && i.cop != Op::nop) return fail(EncodeError::bad_cop, "cop is only allowed on rts, jump_pc6 and call_pc6");
  if (!(use & U_COP) && i.else_compute) return fail(EncodeError::bad_else, "else_compute is only allowed on rts, jump_pc6 and call_pc6");
  if (!(use & U_COUNT) && i.count != 0) return bad("count");
  if (!(use & U_COND) && i.cond != Cond::always) return fail(EncodeError::bad_cond, "this op takes no condition");
  if (!(use & U_MREG) && i.mreg != 0) return bad("mreg");
  if (!(use & U_DAG) && i.dag != Dag::none) return bad("dag");
  return ok(0);
}

Encoded check_regs(const Instruction& i, unsigned use) {
  auto bad = [](const char* f, unsigned v) { return fail(EncodeError::bad_register, std::string(f) + " = " + std::to_string(v) + " > 15"); };
  if ((use & U_RN) && i.rn > 15) return bad("rn", i.rn);
  if ((use & U_RX) && i.rx > 15) return bad("rx", i.rx);
  if ((use & U_RY) && i.ry > 15) return bad("ry", i.ry);
  if ((use & U_RA) && i.ra > 15) return bad("ra", i.ra);
  if ((use & U_RS) && i.rs > 15) return bad("rs", i.rs);
  if ((use & U_RXA) && i.rxa > 15) return bad("rxa", i.rxa);
  if ((use & U_RYA) && i.rya > 15) return bad("rya", i.rya);
  return ok(0);
}

// The 23-bit COMPUTE field (bits 22-0 of Types 2, 9 and 11), register fields taken from `c`
// for op `op`. Register/bank/overlap checks only; unused-field checks are the caller's.
Encoded compute_bits(Op op, const Instruction& c) {
  const unsigned use = compute_use(op);
  if (use == 0) return fail(EncodeError::bad_cop, std::string(op_name(op)) + " is not a compute op");
  if (auto r = check_regs(c, use); r.error != EncodeError::ok) return r;
  if (const Single* s = find_single(op)) {
    // Single-function compute field, TR p. B-2: bit 22 = 0, CU 21-20, OPCODE 19-12,
    // RN 11-8, RX 7-4, RY 3-0. Unused RN (COMP) / RY (one-operand) stay 0.
    const unsigned rn = (use & U_RN) ? c.rn : 0, rx = c.rx, ry = (use & U_RY) ? c.ry : 0;
    return ok((u64{s->cu} << 20) | (u64{s->opcode} << 12) | (u64{rn} << 8) | (u64{rx} << 4) | u64{ry});
  }
  if (op == Op::addsub_f32) {
    // Dual add/subtract (floating point), TR p. B-98: bit 22 = 0, 21-20 = 00, 19-16 = 1111,
    // FS 15-12, FA 11-8, FX 7-4, FY 3-0.
    if (c.ra == c.rs) return fail(EncodeError::bad_overlap, "addsub_f32 with ra == rs (two ALU results to one register)");
    return ok((u64{0xF} << 16) | (u64{c.rs} << 12) | (u64{c.ra} << 8) | (u64{c.rxa} << 4) | u64{c.rya});
  }
  // Parallel multiplier/ALU forms: banks of TR p. B-101 Table B-9 / p. B-105 Table B-11.
  if (c.rx > 3) return fail(EncodeError::bad_bank, "multiplier x operand must be F0-F3");
  if (c.ry < 4 || c.ry > 7) return fail(EncodeError::bad_bank, "multiplier y operand must be F4-F7");
  if (c.rxa < 8 || c.rxa > 11) return fail(EncodeError::bad_bank, "ALU x operand must be F8-F11");
  if (c.rya < 12) return fail(EncodeError::bad_bank, "ALU y operand must be F12-F15");
  const u64 operands = (u64{c.rx} << 6) | (u64{c.ry - 4} << 4) | (u64{c.rxa - 8} << 2) | u64{c.rya - 12};
  if (op == Op::mf_mul_addsub) {
    // Parallel multiplier and dual add/subtract (floating point), TR p. B-104:
    // bit 22 = 1, 21-20 = 11, FS 19-16, FM 15-12, FA 11-8, FXM 7-6, FYM 5-4, FXA 3-2, FYA 1-0.
    if (c.ra == c.rs) return fail(EncodeError::bad_overlap, "mf_mul_addsub with ra == rs (two ALU results to one register)");
    return ok((u64{1} << 22) | (u64{3} << 20) | (u64{c.rs} << 16) | (u64{c.rn} << 12) | (u64{c.ra} << 8) | operands);
  }
  // Parallel multiplier & ALU (floating point), TR p. B-101: bit 22 = 1, OPCODE 21-16,
  // FM 15-12, FA 11-8, FXM 7-6, FYM 5-4, FXA 3-2, FYA 1-0. OPCODE from TR Table B-10 (p. B-103):
  // Fm = F3-0 * F7-4, Fa = F11-8 + F15-12 -> 011000; ... - ... -> 011001.
  const unsigned opc = (op == Op::mf_mul_add) ? 0x18u : 0x19u;
  return ok((u64{1} << 22) | (u64{opc} << 16) | (u64{c.rn} << 12) | (u64{c.ra} << 8) | operands);
}

// COND field value, bits 37-33 in Types 2, 8, 9, 11 (TR pp. A-32, A-46/A-47, A-50, A-56).
std::optional<unsigned> cond_code(Cond c) {
  const int v = static_cast<int>(c);
  if (v < 0 || v >= static_cast<int>(kCondCode.size())) return std::nullopt;
  return kCondCode[static_cast<std::size_t>(v)];
}

}  // namespace

const char* to_string(EncodeError e) {
  switch (e) {
    case EncodeError::ok: return "ok";
    case EncodeError::bad_op: return "bad_op";
    case EncodeError::bad_register: return "bad_register";
    case EncodeError::bad_bank: return "bad_bank";
    case EncodeError::bad_cond: return "bad_cond";
    case EncodeError::bad_range: return "bad_range";
    case EncodeError::bad_overlap: return "bad_overlap";
    case EncodeError::bad_field: return "bad_field";
    case EncodeError::bad_cop: return "bad_cop";
    case EncodeError::bad_else: return "bad_else";
  }
  return "?";
}

const char* op_name(Op op) {
  return valid_op(op) ? kOpNames[static_cast<std::size_t>(op)] : "?";
}

std::optional<Op> op_from_name_v10(const std::string& name) {
  for (int i = 0; i < kOpCount; ++i)
    if (name == kOpNames[static_cast<std::size_t>(i)]) return static_cast<Op>(i);
  return std::nullopt;
}

const char* cond_name(Cond c) {
  const int v = static_cast<int>(c);
  return (v >= 0 && v < 7) ? kCondNames[static_cast<std::size_t>(v)] : "?";
}

std::optional<Cond> cond_from_name_v10(const std::string& name) {
  for (int i = 0; i < 7; ++i)
    if (name == kCondNames[static_cast<std::size_t>(i)]) return static_cast<Cond>(i);
  return std::nullopt;
}

const char* dag_name(Dag d) {
  const int v = static_cast<int>(d);
  return (v >= 0 && v < 5) ? kDagNames[static_cast<std::size_t>(v)] : "?";
}

std::optional<Dag> dag_from_name_v10(const std::string& name) {
  for (int i = 0; i < 5; ++i)
    if (name == kDagNames[static_cast<std::size_t>(i)]) return static_cast<Dag>(i);
  return std::nullopt;
}

bool is_compute_op(Op op) { return valid_op(op) && compute_use(op) != 0; }

Encoded encode_compute(const Instruction& c) {
  if (!valid_op(c.op)) return fail(EncodeError::bad_op, "op value out of range");
  const unsigned use = compute_use(c.op);
  if (use == 0) return fail(EncodeError::bad_op, std::string(op_name(c.op)) + " is not a compute op");
  if (auto r = check_unused(c, use | U_COND); r.error != EncodeError::ok) return r;
  if (!cond_code(c.cond)) return fail(EncodeError::bad_cond, "condition value out of range");
  return compute_bits(c.op, c);
}

Encoded encode(const Instruction& i) {
  if (!valid_op(i.op)) return fail(EncodeError::bad_op, "op value out of range");
  const auto cc = cond_code(i.cond);
  if (!cc) return fail(EncodeError::bad_cond, "condition value out of range");
  const u64 cond = u64{*cc} << 33;

  // Type 2 compute, TR p. A-32: bits 47-40 = 000 00001, COND 37-33, COMPUTE 22-0.
  if (is_compute_op(i.op)) {
    Encoded c = encode_compute(i);
    if (c.error != EncodeError::ok) return c;
    return ok((u64{0x01} << 40) | cond | *c.word);
  }

  switch (i.op) {
    case Op::nop:
      // Type 21, TR p. A-77: all defined bits 0 (bits 47-39 = 000 00000 0); blank bits 0.
      if (auto r = check_unused(i, 0); r.error != EncodeError::ok) return r;
      return ok(0);

    case Op::dm_load:
    case Op::dm_store: {
      // Type 15, TR p. A-66: 47-45 = 101, G 44 (0 = DM), I 43-41, D 40 (0 read, 1 write;
      // TR Table A-5 p. A-20 DMD), UREG 39-32 (R0-R15 = 0x00-0x0F, TR Table A-9 p. A-26),
      // DATA 31-0.
      if (auto r = check_unused(i, U_RN | U_IREG | U_IMM); r.error != EncodeError::ok) return r;
      if (i.rn > 15) return fail(EncodeError::bad_register, "rn > 15");
      if (i.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DM uses DAG1 I0-I7)");
      const u64 d = (i.op == Op::dm_store) ? 1 : 0;
      return ok((u64{0x5} << 45) | (u64{i.ireg} << 41) | (d << 40) | (u64{i.rn} << 32) | u64{i.imm});
    }

    case Op::dm_load_abs:
    case Op::dm_store_abs: {
      // Type 14, TR p. A-63: 47-45 = 000, 44-42 = 100, G 41 (0 = DM), D 40, UREG 39-32, ADDR 31-0.
      if (auto r = check_unused(i, U_RN | U_IMM); r.error != EncodeError::ok) return r;
      if (i.rn > 15) return fail(EncodeError::bad_register, "rn > 15");
      const u64 d = (i.op == Op::dm_store_abs) ? 1 : 0;
      return ok((u64{0x4} << 42) | (d << 40) | (u64{i.rn} << 32) | u64{i.imm});
    }

    case Op::load_imm:
      // Type 17, TR p. A-69: 47-40 = 000 01111, UREG 39-32, DATA 31-0.
      if (auto r = check_unused(i, U_RN | U_IMM); r.error != EncodeError::ok) return r;
      if (i.rn > 15) return fail(EncodeError::bad_register, "rn > 15");
      return ok((u64{0x0F} << 40) | (u64{i.rn} << 32) | u64{i.imm});

    case Op::jump:
    case Op::jump_pc:
    case Op::call:
    case Op::call_pc: {
      // Type 8, TR pp. A-46 (direct, 44-40 = 00110) and A-47 (PC-relative, 00111):
      // B 39 (1 = call), A 38 = 0, COND 37-33, J 26 (1 = delayed), CI 24 = 0, ADDR/RELADDR 23-0.
      if (auto r = check_unused(i, U_IMM | U_DELAYED | U_COND); r.error != EncodeError::ok) return r;
      if (i.imm >= (1u << 24)) return fail(EncodeError::bad_range, "imm >= 2^24");
      const bool rel = (i.op == Op::jump_pc || i.op == Op::call_pc);
      const bool b = (i.op == Op::call || i.op == Op::call_pc);
      return ok((u64{rel ? 0x07u : 0x06u} << 40) | (u64{b} << 39) | cond | (u64{i.delayed} << 26) | u64{i.imm});
    }

    case Op::rts:
    case Op::jump_pc6:
    case Op::call_pc6: {
      const bool is_rts = (i.op == Op::rts);
      const unsigned cop_use = (i.cop == Op::nop) ? 0 : compute_use(i.cop);
      if (i.cop != Op::nop && (!valid_op(i.cop) || cop_use == 0))
        return fail(EncodeError::bad_cop, "cop must be nop or an in-scope compute op");
      if (auto r = check_unused(i, cop_use | U_COP | U_DELAYED | U_COND | (is_rts ? 0u : U_IMM)); r.error != EncodeError::ok) return r;
      // DOMAIN_V6 s.2 (TR pp. A-48, A-55: "a condition must be specified if an ELSE compute
      // clause is specified"); conditional branch + parallel compute is excluded (HV-par).
      if (i.else_compute && i.cop == Op::nop) return fail(EncodeError::bad_else, "ELSE without a compute");
      if (i.else_compute && i.cond == Cond::always) return fail(EncodeError::bad_else, "ELSE requires a condition other than TRUE");
      if (!i.else_compute && i.cop != Op::nop && i.cond != Cond::always)
        return fail(EncodeError::bad_else, "conditional branch with a parallel compute (no ELSE) is outside the contract (HV-par)");
      u64 compute = 0;
      if (i.cop != Op::nop) {
        Encoded c = compute_bits(i.cop, i);
        if (c.error != EncodeError::ok) return c;
        compute = *c.word;
      }
      const u64 e = i.else_compute ? 1 : 0;
      if (is_rts) {
        // Type 11 RTS, TR p. A-56: 47-40 = 000 01010, COND 37-33, J 26, E 25, LR 24 = 0, COMPUTE 22-0.
        return ok((u64{0x0A} << 40) | cond | (u64{i.delayed} << 26) | (e << 25) | compute);
      }
      // Type 9 PC-relative, TR p. A-50: 47-40 = 000 01001, B 39, A 38 = 0, COND 37-33,
      // RELADDR 32-27 (6-bit two's complement, TR p. A-51), J 26, E 25, CI 24 = 0, COMPUTE 22-0.
      if (i.imm >= 64) return fail(EncodeError::bad_range, "imm >= 64 (6-bit RELADDR)");
      const bool b = (i.op == Op::call_pc6);
      return ok((u64{0x09} << 40) | (u64{b} << 39) | cond | (u64{i.imm} << 27) | (u64{i.delayed} << 26) | (e << 25) | compute);
    }

    case Op::do_lce: {
      // Type 12 immediate, TR p. A-58: 47-40 = 000 01100, DATA 39-24, RELADDR 23-0.
      // count = 0 is encodable (DATA is any 16-bit value); DOMAIN_V7 s.2 rejects it at run time.
      if (auto r = check_unused(i, U_IMM | U_COUNT); r.error != EncodeError::ok) return r;
      if (i.imm >= (1u << 24)) return fail(EncodeError::bad_range, "imm >= 2^24");
      if (i.count >= (1u << 16)) return fail(EncodeError::bad_range, "count >= 2^16");
      return ok((u64{0x0C} << 40) | (u64{i.count} << 24) | u64{i.imm});
    }

    case Op::do_lce_r: {
      // Type 12 ureg, TR p. A-59: 47-40 = 000 01101, UREG 39-32 (R0-R15 only, DOMAIN_V7),
      // 31-24 blank (0), RELADDR 23-0.
      if (auto r = check_unused(i, U_IMM | U_RX); r.error != EncodeError::ok) return r;
      if (i.rx > 15) return fail(EncodeError::bad_register, "rx > 15");
      if (i.imm >= (1u << 24)) return fail(EncodeError::bad_range, "imm >= 2^24");
      return ok((u64{0x0D} << 40) | (u64{i.rx} << 32) | u64{i.imm});
    }

    case Op::dm_load_post:
    case Op::dm_store_post:
    case Op::dm_load_pre:
    case Op::dm_store_pre: {
      // Type 3, TR p. A-34: 47-45 = 010, U 44 (1 = postmodify with update, 0 = premodify;
      // TR Table A-5 p. A-22), I 43-41, M 40-38, COND 37-33, G 32 (0 = DM, p. A-21), D 31
      // (0 read, 1 write, p. A-20), UREG 30-23 (R0-R15 = 0x00-0x0F, p. A-26), COMPUTE 22-0.
      // v0.9 (DOMAIN_V9 s.1): COND = TRUE, G = 0, COMPUTE = 0, UREG in R0-R15.
      if (auto r = check_unused(i, U_RN | U_IREG | U_MREG); r.error != EncodeError::ok) return r;
      if (i.rn > 15) return fail(EncodeError::bad_register, "rn > 15 (v0.9 Type 3 moves R0-R15 only)");
      if (i.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DM uses DAG1 I0-I7)");
      if (i.mreg > 7) return fail(EncodeError::bad_register, "mreg > 7 (DM uses DAG1 M0-M7)");
      const u64 u = (i.op == Op::dm_load_post || i.op == Op::dm_store_post) ? 1 : 0;
      const u64 d = (i.op == Op::dm_store_post || i.op == Op::dm_store_pre) ? 1 : 0;
      return ok((u64{0x2} << 45) | (u << 44) | (u64{i.ireg} << 41) | (u64{i.mreg} << 38) | cond | (d << 31) |
                (u64{i.rn} << 23));
    }

    case Op::dm_load_post6:
    case Op::dm_store_post6:
    case Op::dm_load_pre6:
    case Op::dm_store_pre6: {
      // Type 4, TR p. A-36: 47-45 = 011, 44 = 0, I 43-41, G 40 (0 = DM), D 39, U 38, COND 37-33,
      // DATA 32-27 (6-bit two's-complement modify), DREG 26-23, COMPUTE 22-0.
      if (auto r = check_unused(i, U_RN | U_IREG | U_IMM); r.error != EncodeError::ok) return r;
      if (i.rn > 15) return fail(EncodeError::bad_register, "rn > 15");
      if (i.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DM uses DAG1 I0-I7)");
      if (i.imm >= 64) return fail(EncodeError::bad_range, "imm >= 64 (6-bit DATA field)");
      const u64 u = (i.op == Op::dm_load_post6 || i.op == Op::dm_store_post6) ? 1 : 0;
      const u64 d = (i.op == Op::dm_store_post6 || i.op == Op::dm_store_pre6) ? 1 : 0;
      return ok((u64{0x3} << 45) | (u64{i.ireg} << 41) | (d << 39) | (u << 38) | cond | (u64{i.imm} << 27) |
                (u64{i.rn} << 23));
    }

    case Op::dag_load_imm:
    case Op::dag_load_abs:
    case Op::dag_store_abs: {
      // DAG1 universal registers, TR Table A-9 p. A-26: I0-I7 = 0x10-0x17, M0-M7 = 0x20-0x27,
      // L0-L7 = 0x30-0x37, B0-B7 = 0x40-0x47 (bits 7-4 = class, bits 3-0 = index).
      // Type 17 (p. A-69): 47-40 = 000 01111, UREG 39-32, DATA 31-0.
      // Type 14 (p. A-63): 47-42 = 000 100, G 41 = 0 (DM), D 40, UREG 39-32, ADDR 31-0.
      if (auto r = check_unused(i, U_IREG | U_IMM | U_DAG); r.error != EncodeError::ok) return r;
      const int dv = static_cast<int>(i.dag);
      if (dv < 1 || dv > 4) return fail(EncodeError::bad_field, "dag must be i, m, l or b");
      if (i.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (v0.9 dag ops use DAG1 registers 0-7)");
      const u64 ureg = (u64(static_cast<unsigned>(dv)) << 4) | u64{i.ireg};
      if (i.op == Op::dag_load_imm) return ok((u64{0x0F} << 40) | (ureg << 32) | u64{i.imm});
      const u64 d = (i.op == Op::dag_store_abs) ? 1 : 0;
      return ok((u64{0x4} << 42) | (d << 40) | (ureg << 32) | u64{i.imm});
    }

    default: break;
  }

  if (is_shift_imm(i.op)) {
    // Type 6 without data access, TR p. A-40: 47-40 = 000 00010, 39-38 blank, COND 37-33, 32-31 blank,
    // DATAEX 30-27, 26-23 blank, bit 22 = 0, SHIFTOP 21-16, DATA 15-8, RN 7-4, RX 3-0.
    // SHIFTOP = OPCODE[7:2] of TR Table B-6 (DOMAIN_V10 s.1; OBS from asm21k, e.g. the corpus word
    // R0 = ASHIFT R1 BY -3 -> 023e7801fd01). imm = {DATAEX, DATA}: data8 = imm[7:0] for the shift and
    // bit ops (DATAEX = sext(DATA[7])), bit6 = imm[5:0], len6 = imm[11:6] for FDEP/FEXT (TR p. A-40).
    const Op r = reg_form(i.op);
    const bool btst = (r == Op::btst_r);
    const unsigned use = U_RX | U_IMM | U_COND | (btst ? 0u : U_RN);
    if (auto e = check_unused(i, use); e.error != EncodeError::ok) return e;
    if (auto e = check_regs(i, use); e.error != EncodeError::ok) return e;
    if (i.imm >= 4096) return fail(EncodeError::bad_range, "imm >= 4096 (12-bit {DATAEX, DATA} field)");
    const unsigned dataex = i.imm >> 8, data = i.imm & 0xFFu;
    if (!is_field_op(r) && dataex != ((data & 0x80u) ? 0xFu : 0u))
      return fail(EncodeError::bad_range, "DATAEX (imm[11:8]) must be the sign extension of DATA[7] for a data8 shifter op");
    const Single* s = find_single(r);
    return ok((u64{0x02} << 40) | cond | (u64{dataex} << 27) | (u64{s->opcode >> 2} << 16) | (u64{data} << 8) |
              (u64{btst ? 0u : i.rn} << 4) | u64{i.rx});
  }
  return fail(EncodeError::bad_op, "unhandled op");
}

namespace {
// v0.9 -> v0.10 field copy. A cop outside lab::v9::Op becomes kInvalidOp, so it fails exactly as it
// did in the v0.9 encoder (bad_cop), instead of naming a v0.10 shifter op.
Instruction from_v9(const lab::v9::Instruction& v) {
  Instruction i{};
  i.op = static_cast<Op>(static_cast<int>(v.op));
  i.cond = static_cast<Cond>(static_cast<int>(v.cond));
  i.rn = v.rn; i.rx = v.rx; i.ry = v.ry; i.ireg = v.ireg; i.imm = v.imm; i.delayed = v.delayed;
  i.ra = v.ra; i.rs = v.rs; i.rxa = v.rxa; i.rya = v.rya;
  const int cop = static_cast<int>(v.cop);
  i.cop = (cop >= 0 && cop < kV9OpCount) ? static_cast<Op>(cop) : kInvalidOp;
  i.else_compute = v.else_compute; i.count = v.count;
  i.mreg = v.mreg;
  i.dag = static_cast<Dag>(static_cast<int>(v.dag));
  return i;
}
bool in_v9(lab::v9::Op op) { return static_cast<int>(op) >= 0 && static_cast<int>(op) < kV9OpCount; }
}  // namespace

Encoded encode(const lab::v9::Instruction& v) {
  if (!in_v9(v.op)) return fail(EncodeError::bad_op, "op value out of range");
  return encode(from_v9(v));
}

Encoded encode_compute(const lab::v9::Instruction& v) {
  if (!in_v9(v.op)) return fail(EncodeError::bad_op, "op value out of range");
  return encode_compute(from_v9(v));
}

bool is_compute_op(lab::v9::Op op) { return in_v9(op) && is_compute_op(static_cast<Op>(static_cast<int>(op))); }

const char* op_name(lab::v9::Op op) { return in_v9(op) ? op_name(static_cast<Op>(static_cast<int>(op))) : "?"; }

std::optional<lab::v9::Op> op_from_name(const std::string& name) {
  const auto o = op_from_name_v10(name);
  if (!o || static_cast<int>(*o) >= kV9OpCount) return std::nullopt;
  return static_cast<lab::v9::Op>(static_cast<int>(*o));
}

const char* cond_name(lab::v9::Cond c) { return cond_name(static_cast<Cond>(static_cast<int>(c))); }
std::optional<lab::v9::Cond> cond_from_name(const std::string& name) {
  const auto c = cond_from_name_v10(name);
  if (!c) return std::nullopt;
  return static_cast<lab::v9::Cond>(static_cast<int>(*c));
}
const char* dag_name(lab::v9::Dag d) { return dag_name(static_cast<Dag>(static_cast<int>(d))); }
std::optional<lab::v9::Dag> dag_from_name(const std::string& name) {
  const auto d = dag_from_name_v10(name);
  if (!d) return std::nullopt;
  return static_cast<lab::v9::Dag>(static_cast<int>(*d));
}

namespace {
// Contract v0.11 (D-033): mode1_store_abs and mode1_store follow fext_se_i in lab::v11::Op.
static_assert(static_cast<int>(lab::v11::Op::fext_se_i) == kOpCount - 1, "v0.11 Op must extend v0.10 Op");
static_assert(static_cast<int>(lab::v11::Op::mode1_store_abs) == kOpCount, "v0.11 numbering");
static_assert(static_cast<int>(lab::v11::Op::mode1_store) == kOpCount + 1, "v0.11 numbering");
constexpr int kV11OpCount = kOpCount + 2;
constexpr std::array<const char*, 2> kV11OpNames = {"mode1_store_abs", "mode1_store"};
// MODE1 universal register code, TR Table A-9 p. A-26: bits 7-4 = 0111, bits 3-0 = 1011.
constexpr u64 kUregMode1 = 0x7B;

bool in_v11(lab::v11::Op op) { return static_cast<int>(op) >= 0 && static_cast<int>(op) < kV11OpCount; }

// v0.11 -> v0.10 field copy for the v0.10 ops (and for the field checks of the mode1 ops, with op
// = nop). A cop that is not a v0.10 op (a mode1 op, or out of range) becomes kInvalidOp (bad_cop).
Instruction from_v11(const lab::v11::Instruction& v, Op op) {
  Instruction i{};
  i.op = op;
  i.cond = static_cast<Cond>(static_cast<int>(v.cond));
  i.rn = v.rn; i.rx = v.rx; i.ry = v.ry; i.ireg = v.ireg; i.imm = v.imm; i.delayed = v.delayed;
  i.ra = v.ra; i.rs = v.rs; i.rxa = v.rxa; i.rya = v.rya;
  const int cop = static_cast<int>(v.cop);
  i.cop = (cop >= 0 && cop < kOpCount) ? static_cast<Op>(cop) : kInvalidOp;
  i.else_compute = v.else_compute; i.count = v.count;
  i.mreg = v.mreg;
  i.dag = static_cast<Dag>(static_cast<int>(v.dag));
  return i;
}
}  // namespace

Encoded encode(const lab::v11::Instruction& v) {
  if (!in_v11(v.op)) return fail(EncodeError::bad_op, "op value out of range");
  const bool abs = (v.op == lab::v11::Op::mode1_store_abs);
  if (abs || v.op == lab::v11::Op::mode1_store) {
    const Instruction i = from_v11(v, Op::nop);
    if (auto r = check_unused(i, U_IMM | (abs ? 0u : U_IREG)); r.error != EncodeError::ok) return r;
    if (abs) {
      // Type 14, TR p. A-63: 47-45 = 000, 44-42 = 100, G 41 = 0 (DM), D 40 = 1 (write), UREG 39-32, ADDR 31-0.
      return ok((u64{0x4} << 42) | (u64{1} << 40) | (kUregMode1 << 32) | u64{v.imm});
    }
    // Type 15, TR p. A-66: 47-45 = 101, G 44 = 0 (DM), I 43-41, D 40 = 1 (write), UREG 39-32, DATA 31-0.
    if (v.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DM uses DAG1 I0-I7)");
    return ok((u64{0x5} << 45) | (u64{v.ireg} << 41) | (u64{1} << 40) | (kUregMode1 << 32) | u64{v.imm});
  }
  return encode(from_v11(v, static_cast<Op>(static_cast<int>(v.op))));
}

const char* op_name(lab::v11::Op op) {
  const int v = static_cast<int>(op);
  if (v >= kOpCount && v < kV11OpCount) return kV11OpNames[static_cast<std::size_t>(v - kOpCount)];
  return op_name(static_cast<Op>(v));
}
std::optional<lab::v11::Op> op_from_name_v11(const std::string& name) {
  for (std::size_t k = 0; k < kV11OpNames.size(); ++k)
    if (name == kV11OpNames[k]) return static_cast<lab::v11::Op>(kOpCount + static_cast<int>(k));
  const auto o = op_from_name_v10(name);
  if (!o) return std::nullopt;
  return static_cast<lab::v11::Op>(static_cast<int>(*o));
}
const char* cond_name(lab::v11::Cond c) { return cond_name(static_cast<Cond>(static_cast<int>(c))); }
std::optional<lab::v11::Cond> cond_from_name_v11(const std::string& name) {
  const auto c = cond_from_name_v10(name);
  if (!c) return std::nullopt;
  return static_cast<lab::v11::Cond>(static_cast<int>(*c));
}
const char* dag_name(lab::v11::Dag d) { return dag_name(static_cast<Dag>(static_cast<int>(d))); }
std::optional<lab::v11::Dag> dag_from_name_v11(const std::string& name) {
  const auto d = dag_from_name_v10(name);
  if (!d) return std::nullopt;
  return static_cast<lab::v11::Dag>(static_cast<int>(*d));
}

// ------------------------------------------------------------------------------------------ v0.13
// Contract v0.13 (DOMAIN_V13 s.2): Op is the v0.11 list followed by modify and do_until.
static_assert(static_cast<int>(lab::v13::Op::mode1_store) == kV11OpCount - 1, "v0.13 Op must extend v0.11 Op");
static_assert(static_cast<int>(lab::v13::Op::modify) == kV11OpCount, "v0.13 numbering");
static_assert(static_cast<int>(lab::v13::Op::do_until) == kV11OpCount + 1, "v0.13 numbering");
static_assert(std::is_same_v<lab::v13::Cond, lab::v11::Cond> && std::is_same_v<lab::v13::Dag, lab::v11::Dag>,
              "v0.13 reuses the v0.11 Cond and Dag");
namespace {
constexpr int kV13OpCount = kV11OpCount + 2;
constexpr std::array<const char*, 2> kV13OpNames = {"modify", "do_until"};

bool in_v13(lab::v13::Op op) { return static_cast<int>(op) >= 0 && static_cast<int>(op) < kV13OpCount; }

// v0.13 -> v0.11 field copy. A cop that is a v0.13-only op (modify, do_until) or out of range becomes a
// value outside lab::v11::Op, which encode(v11) rejects as bad_cop.
lab::v11::Instruction to_v11(const lab::v13::Instruction& v, lab::v11::Op op) {
  lab::v11::Instruction i{};
  i.op = op;
  i.cond = v.cond;
  i.rn = v.rn; i.rx = v.rx; i.ry = v.ry; i.ireg = v.ireg; i.imm = v.imm; i.delayed = v.delayed;
  i.ra = v.ra; i.rs = v.rs; i.rxa = v.rxa; i.rya = v.rya;
  const int cop = static_cast<int>(v.cop);
  i.cop = static_cast<lab::v11::Op>((cop >= 0 && cop < kV11OpCount) ? cop : kV11OpCount + 64);
  i.else_compute = v.else_compute; i.count = v.count;
  i.mreg = v.mreg;
  i.dag = v.dag;
  return i;
}

// One of the six v0.13 conditions EQ NE LT GE LE GT (B1, B3, B4); `always` and out-of-range values are not.
bool v13_cond(lab::v11::Cond c) {
  const int v = static_cast<int>(c);
  return v >= 1 && v < static_cast<int>(kCondCode.size());
}

// The word with COND (bits 37-33; Type 3 TR p. A-34, Type 9 TR p. A-50) replaced by the code of `c`.
u64 with_cond(u64 word, lab::v11::Cond c) {
  return (word & ~(u64{0x1F} << 33)) | (u64{kCondCode[static_cast<std::size_t>(c)]} << 33);
}
}  // namespace

Encoded encode(const lab::v13::Instruction& v) {
  using O13 = lab::v13::Op;
  if (!in_v13(v.op)) return fail(EncodeError::bad_op, "op value out of range");
  if (static_cast<int>(v.cond) < 0 || static_cast<int>(v.cond) >= static_cast<int>(kCondCode.size()))
    return fail(EncodeError::bad_cond, "condition value out of range");

  if (v.op == O13::modify || v.op == O13::do_until) {
    // Field checks as every other op: the v0.10 check_unused with op = nop.
    const bool mod = (v.op == O13::modify);
    lab::v11::Instruction t = to_v11(v, lab::v11::Op::nop);
    const Instruction i = from_v11(t, Op::nop);
    if (auto r = check_unused(i, mod ? (U_IREG | U_MREG) : (U_IMM | U_COND)); r.error != EncodeError::ok) return r;
    ProbeInstruction p;
    if (mod) {
      // B2: Type 7, TR p. A-42 (encode_probe P3): G = 0, COND = TRUE, I 32-30, M 29-27, COMPUTE = 0.
      if (v.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (MODIFY (Ia, Mb) uses DAG1 I0-I7)");
      if (v.mreg > 7) return fail(EncodeError::bad_register, "mreg > 7 (MODIFY (Ia, Mb) uses DAG1 M0-M7)");
      p.form = ProbeForm::modify;
      p.ireg = v.ireg;
      p.mreg = v.mreg;
    } else {
      // B4: Type 13, TR p. A-60 (encode_probe P5): TERM 37-33, RELADDR 23-0.
      if (!v13_cond(v.cond)) return fail(EncodeError::bad_cond, "do_until terminates on eq, ne, lt, ge, le or gt only (DOMAIN_V13 B4)");
      if (v.imm >= (1u << 24)) return fail(EncodeError::bad_range, "imm >= 2^24 (24-bit RELADDR)");
      p.form = ProbeForm::do_until;
      p.cond = v.cond;
      p.imm = v.imm;
    }
    return encode_probe(p);
  }

  const lab::v11::Op op = static_cast<lab::v11::Op>(static_cast<int>(v.op));
  // B1: jump_pc6 with a condition, a cop and neither ELSE nor (DB). Type 9 is the TRUE form with the
  // condition in COND (TR p. A-50: COND 37-33 is independent of E and COMPUTE).
  const bool b1 = v.op == O13::jump_pc6 && v.cond != lab::v11::Cond::always && v.cop != O13::nop && !v.else_compute &&
                  !v.delayed;
  // B3: dm_load_post / dm_store_post with a condition: Type 3, TR p. A-34, COND 37-33.
  const bool b3 = (v.op == O13::dm_load_post || v.op == O13::dm_store_post) && v.cond != lab::v11::Cond::always;
  if (b1 || b3) {
    lab::v11::Instruction t = to_v11(v, op);
    t.cond = lab::v11::Cond::always;
    const Encoded e = encode(t);
    if (e.error != EncodeError::ok) return e;
    return ok(with_cond(*e.word, v.cond));
  }
  return encode(to_v11(v, op));
}

const char* op_name(lab::v13::Op op) {
  const int v = static_cast<int>(op);
  if (v >= kV11OpCount && v < kV13OpCount) return kV13OpNames[static_cast<std::size_t>(v - kV11OpCount)];
  return op_name(static_cast<lab::v11::Op>(v));
}
std::optional<lab::v13::Op> op_from_name_v13(const std::string& name) {
  for (std::size_t k = 0; k < kV13OpNames.size(); ++k)
    if (name == kV13OpNames[k]) return static_cast<lab::v13::Op>(kV11OpCount + static_cast<int>(k));
  const auto o = op_from_name_v11(name);
  if (!o) return std::nullopt;
  return static_cast<lab::v13::Op>(static_cast<int>(*o));
}

// ------------------------------------------------------------------------------------------ v0.16
// Contract v0.16 (DOMAIN_V16 s.2, D-051): lab::v16::Cond = the v0.13 conditions followed by sz (COND 8) and
// not_sz (COND 24); Op, Dag and the field usage are lab::v13's.
static_assert(std::is_same_v<lab::v16::Op, lab::v13::Op> && std::is_same_v<lab::v16::Dag, lab::v13::Dag>,
              "v0.16 reuses the v0.13 Op and Dag");
static_assert(static_cast<int>(lab::v16::Cond::gt) == static_cast<int>(lab::v13::Cond::gt) &&
                  static_cast<int>(lab::v16::Cond::sz) == static_cast<int>(lab::v13::Cond::gt) + 1 &&
                  static_cast<int>(lab::v16::Cond::not_sz) == static_cast<int>(lab::v13::Cond::gt) + 2,
              "v0.16 Cond extends v0.13 Cond");
namespace {
// UM Table 3-4 (p. 3-13: "8 SZ Shifter zero SZ = 1"; p. 3-14: "24 NOT SZ not shifter zero SZ = 0").
constexpr unsigned kCondSz = 8, kCondNotSz = 24;
constexpr std::array<const char*, 2> kV16CondNames = {"sz", "not_sz"};
constexpr u64 kCondMask = u64{0x1F} << 33;  // COND 37-33 (Types 2, 3, 6, 8, 9, 11; TR pp. A-31..A-56)
}  // namespace

Encoded encode(const lab::v16::Instruction& v) {
  const int c = static_cast<int>(v.cond);
  if (c < 0 || c > static_cast<int>(lab::v16::Cond::not_sz)) return fail(EncodeError::bad_cond, "condition value out of range");
  const bool sz = v.cond == lab::v16::Cond::sz || v.cond == lab::v16::Cond::not_sz;
  lab::v13::Instruction t{};
  t.op = v.op; t.rn = v.rn; t.rx = v.rx; t.ry = v.ry; t.ireg = v.ireg; t.imm = v.imm; t.delayed = v.delayed;
  t.ra = v.ra; t.rs = v.rs; t.rxa = v.rxa; t.rya = v.rya; t.cop = v.cop; t.else_compute = v.else_compute;
  t.count = v.count; t.mreg = v.mreg; t.dag = v.dag;
  if (!sz) {
    t.cond = static_cast<lab::v13::Cond>(c);
    return encode(t);
  }
  // DOMAIN_V16 s.2: the DO UNTIL termination field keeps eq..gt.
  if (v.op == lab::v13::Op::do_until)
    return fail(EncodeError::bad_cond, "do_until does not terminate on sz or not_sz (DOMAIN_V16 s.2)");
  // SZ / NOT SZ are allowed exactly where eq..gt are: encode the eq form, check that its condition sits in
  // COND 37-33 (the ne form differs from it only there, 0 -> 16), and put 8 or 24 there.
  t.cond = lab::v13::Cond::eq;
  const Encoded e = encode(t);
  if (e.error != EncodeError::ok) return e;
  t.cond = lab::v13::Cond::ne;
  const Encoded n = encode(t);
  if (n.error != EncodeError::ok || (*e.word & kCondMask) != 0 || *n.word != (*e.word | (u64{16} << 33)))
    return fail(EncodeError::bad_cond, "internal: this op has no COND 37-33 field");
  return ok((*e.word & ~kCondMask) | (u64{v.cond == lab::v16::Cond::sz ? kCondSz : kCondNotSz} << 33));
}

const char* cond_name(lab::v16::Cond c) {
  const int v = static_cast<int>(c);
  if (v == static_cast<int>(lab::v16::Cond::sz) || v == static_cast<int>(lab::v16::Cond::not_sz))
    return kV16CondNames[static_cast<std::size_t>(v - static_cast<int>(lab::v16::Cond::sz))];
  return cond_name(static_cast<Cond>(v));
}
std::optional<lab::v16::Cond> cond_from_name_v16(const std::string& name) {
  if (name == kV16CondNames[0]) return lab::v16::Cond::sz;
  if (name == kV16CondNames[1]) return lab::v16::Cond::not_sz;
  const auto c = cond_from_name_v10(name);
  if (!c) return std::nullopt;
  return static_cast<lab::v16::Cond>(static_cast<int>(*c));
}

// ------------------------------------------------------------------------------------------ v0.17
// Contract v0.17 (DOMAIN_V17 s.1, D-053): lab::v17::Op = the v0.13 list followed by mode1_load_abs, bit_set_mode1,
// bit_clr_mode1; Cond and Dag are lab::v16's.
static_assert(std::is_same_v<lab::v17::Cond, lab::v16::Cond> && std::is_same_v<lab::v17::Dag, lab::v16::Dag>,
              "v0.17 reuses the v0.16 Cond and Dag");
static_assert(static_cast<int>(lab::v17::Op::do_until) == static_cast<int>(lab::v13::Op::do_until) &&
                  static_cast<int>(lab::v17::Op::mode1_load_abs) == kV13OpCount &&
                  static_cast<int>(lab::v17::Op::bit_set_mode1) == kV13OpCount + 1 &&
                  static_cast<int>(lab::v17::Op::bit_clr_mode1) == kV13OpCount + 2,
              "v0.17 Op extends v0.13 Op");
namespace {
constexpr int kV17OpCount = kV13OpCount + 3;
constexpr std::array<const char*, 3> kV17OpNames = {"mode1_load_abs", "bit_set_mode1", "bit_clr_mode1"};
// Type 18 (TR p. A-72): 47-45 = 000, 44-40 = 10100, BOP 39-37, bit 36 = 0 (blank in the layout), SREG 35-32,
// DATA 31-0. BOP (TR p. A-19): 000 Set, 001 Clear. SREG (TR p. A-23 "0-15", codes on pp. A-24..A-26): the system
// registers are column 0111 of Table A-9; the 4-bit SREG is the row, MODE1 = 1011.
constexpr u64 kType18 = u64{0x14} << 40;
constexpr u64 kBopSet = 0x0, kBopClr = 0x1;
constexpr u64 kSregMode1 = 0xB;
static_assert((kUregMode1 >> 4) == 0x7 && (kUregMode1 & 0xF) == kSregMode1, "MODE1: Table A-9 column 0111, row 1011");
}  // namespace

Encoded encode(const lab::v17::Instruction& v) {
  using O17 = lab::v17::Op;
  const int op = static_cast<int>(v.op);
  if (op < 0 || op >= kV17OpCount) return fail(EncodeError::bad_op, "op value out of range");
  if (op >= kV13OpCount) {
    // The three v0.17 forms: imm only; cond = always, cop = nop, every other field at its default.
    if (v.cond != lab::v17::Cond::always)
      return fail(EncodeError::bad_cond, std::string(kV17OpNames[static_cast<std::size_t>(op - kV13OpCount)]) +
                                             " has no condition field (Type 14 / Type 18; DOMAIN_V17 s.1)");
    if (v.cop != O17::nop) return fail(EncodeError::bad_cop, "a v0.17 MODE1 write takes no compute");
    lab::v17::Instruction d{};
    d.op = v.op;
    d.imm = v.imm;
    if (!(v == d)) return fail(EncodeError::bad_field, "unused field not at its default (only imm is used)");
    if (v.op == O17::mode1_load_abs) {
      // Type 14, TR p. A-63: 47-45 = 000, 44-42 = 100, G 41 = 0 (DM), D 40 = 0 (read), UREG 39-32 = 0x7B, ADDR 31-0.
      return ok((u64{0x4} << 42) | (kUregMode1 << 32) | u64{v.imm});
    }
    // The mask is not checked here: every 32-bit DATA is encodable. DOMAIN_V17 s.2 (mask == RND32) is the machine's
    // check; lab-asm --contract 17 refuses other masks in text (assembler/ENCODING.md "Contract v0.17").
    const u64 bop = v.op == O17::bit_set_mode1 ? kBopSet : kBopClr;
    return ok(kType18 | (bop << 37) | (kSregMode1 << 32) | u64{v.imm});
  }
  // Every v0.16 form unchanged. A v0.17 op as a cop becomes a value outside lab::v13::Op (bad_cop there).
  lab::v16::Instruction t{};
  t.op = static_cast<lab::v16::Op>(op);
  t.cond = v.cond;
  t.rn = v.rn; t.rx = v.rx; t.ry = v.ry; t.ireg = v.ireg; t.imm = v.imm; t.delayed = v.delayed;
  t.ra = v.ra; t.rs = v.rs; t.rxa = v.rxa; t.rya = v.rya;
  const int cop = static_cast<int>(v.cop);
  t.cop = static_cast<lab::v16::Op>((cop >= 0 && cop < kV13OpCount) ? cop : kV17OpCount + 64);
  t.else_compute = v.else_compute; t.count = v.count; t.mreg = v.mreg; t.dag = v.dag;
  return encode(t);
}

const char* op_name(lab::v17::Op op) {
  const int v = static_cast<int>(op);
  if (v >= kV13OpCount && v < kV17OpCount) return kV17OpNames[static_cast<std::size_t>(v - kV13OpCount)];
  return op_name(static_cast<lab::v13::Op>(v));
}
std::optional<lab::v17::Op> op_from_name_v17(const std::string& name) {
  for (std::size_t k = 0; k < kV17OpNames.size(); ++k)
    if (name == kV17OpNames[k]) return static_cast<lab::v17::Op>(kV13OpCount + static_cast<int>(k));
  const auto o = op_from_name_v13(name);
  if (!o) return std::nullopt;
  return static_cast<lab::v17::Op>(static_cast<int>(*o));
}

Encoded encode(const lab::v8::Instruction& v) {
  // Only op needs the v0.8 range: a cop value in the v0.9-only range is not a compute op, so the
  // v9 path rejects it exactly as an out-of-range cop (bad_cop).
  if (static_cast<int>(v.op) < 0 || static_cast<int>(v.op) >= kV8OpCount)
    return fail(EncodeError::bad_op, "op value out of range");
  lab::v9::Instruction i{};
  i.op = static_cast<lab::v9::Op>(static_cast<int>(v.op));
  i.cond = static_cast<lab::v9::Cond>(static_cast<int>(v.cond));
  i.rn = v.rn; i.rx = v.rx; i.ry = v.ry; i.ireg = v.ireg; i.imm = v.imm; i.delayed = v.delayed;
  i.ra = v.ra; i.rs = v.rs; i.rxa = v.rxa; i.rya = v.rya;
  i.cop = static_cast<lab::v9::Op>(static_cast<int>(v.cop));
  i.else_compute = v.else_compute; i.count = v.count;
  return encode(i);
}

}  // namespace lab::assembler
