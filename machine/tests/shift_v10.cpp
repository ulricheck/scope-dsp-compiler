// machine.v10.shift: hand cases for the D-030 shifter ops (DOMAIN_V10 §3, §4),
// with TR / UM page citations. Every op is run in both forms (Ry and the
// Type 6 immediate) where the operand fits:
//  - every n in -31..31 for LSHIFT, ASHIFT, ROT and the two OR forms, against
//    64-bit arithmetic (multiply / floor-divide by 2^|n|), plus literals;
//  - bit positions 0, 31, 32 and 127 for BCLR / BSET / BTGL / BTST;
//  - fields len6 = 1, len6 = 32, bit6 + len6 = 32, both SE signs, and the
//    UM pp. 2-44 / 2-45 figures;
//  - every rejection: counts +-32 and the shf8 / 32-bit ambiguous Ry values,
//    negative and > 127 positions, len6 = 0, bit6 + len6 = 33, Ry[31:12] != 0,
//    imm >= 4096, DATAEX != sext(DATA[7]), bad registers, and the order;
//  - flags: only sv / sz / ss change (UM p. 2-45), ss = 0, sv for left
//    shifts is n > 0 (HYP), sz of the OR forms is the final value (HYP).
#include "check_v10.hpp"

using namespace mt10;

namespace {
constexpr std::uint32_t all_other = 0x7ffffu;  // every ALU / multiplier / sticky bit

struct Res { Error e; std::uint32_t rn; bool sv, sz, ss; std::uint32_t other; };

// R1 = x, R2 = y, R3 = z (old Rn); run R3 = OP R1 BY R2 (or the imm form).
Res run(const Instruction& ins, std::uint32_t x, std::uint32_t y, std::uint32_t z, std::uint32_t st0, unsigned line) {
  Machine m = sentinel_machine();
  m.status = status_of(st0);
  m.r[1] = x; m.r[2] = y; m.r[3] = z;
  const Machine before = m;
  const Error e = exec_atomic(m, ins, line);
  if (e == Error::ok) {
    for (unsigned k = 0; k < 16; ++k)
      if (k != ins.rn && m.r[k] != before.r[k]) {
        std::fprintf(stderr, "FAIL line %u: r%u changed\n", line, k);
        ++failures;
      }
    if (m.pc != before.pc || !(m.dm == before.dm) || m.i != before.i || m.m != before.m || m.l != before.l ||
        m.b != before.b || m.pending_slots != before.pending_slots || m.pc_stack != before.pc_stack) {
      std::fprintf(stderr, "FAIL line %u: non-register state changed\n", line);
      ++failures;
    }
  }
  return {e, m.r[3], m.status.sv, m.status.sz, m.status.ss, mask(m.status) & all_other};
}
Instruction R(Op op) { return sr(op, 3, 1, 2); }
Instruction I(Op op, std::uint32_t imm) { return si(imm_of(op), 3, 1, imm); }

// Expect ok with R3 = v (or unchanged for btst) and flags sv, sz, ss = 0, every
// other status bit kept, from three start states (all 0; all 1; mixed with
// the shifter flags inverted).
void ok(const Instruction& ins, std::uint32_t x, std::uint32_t y, std::uint32_t z, std::uint32_t v, bool sv, bool sz,
        unsigned line, bool writes = true) {
  for (std::uint32_t st0 : {0u, all_other | shifter_bits, 0x2a5a5u | (sv ? 0u : 1u << 19) | (sz ? 0u : 1u << 20)}) {
    const Res r = run(ins, x, y, z, st0, line);
    const std::uint32_t want = writes ? v : z;
    if (r.e != Error::ok || r.rn != want || r.sv != sv || r.sz != sz || r.ss || r.other != (st0 & all_other)) {
      std::fprintf(stderr, "FAIL line %u: op%u x=%08x y=%08x z=%08x imm=%03x st0=%06x: %s r=%08x sv%d sz%d ss%d "
                   "other=%05x; want r=%08x sv%d sz%d\n", line, static_cast<unsigned>(ins.op), x, y, z, ins.imm, st0,
                   name(r.e), r.rn, r.sv, r.sz, r.ss, r.other, want, sv, sz);
      ++failures;
    }
  }
}
void err(const Instruction& ins, std::uint32_t x, std::uint32_t y, std::uint32_t z, Error want, unsigned line) {
  const Res r = run(ins, x, y, z, 0x2a5a5u, line);
  if (r.e != want) {
    std::fprintf(stderr, "FAIL line %u: op%u y=%08x imm=%03x: %s want %s\n", line, static_cast<unsigned>(ins.op), y,
                 ins.imm, name(r.e), name(want));
    ++failures;
  }
}
#define OK(...) ok(__VA_ARGS__, __LINE__)
#define OKB(ins, x, y, z, sv, sz) ok(ins, x, y, z, 0u, sv, sz, __LINE__, false)
#define ERR(...) err(__VA_ARGS__, __LINE__)

// 64-bit reference values for the n sweep (not the execute_v10 method).
std::uint32_t w32(std::int64_t v) { return static_cast<std::uint32_t>(static_cast<std::uint64_t>(v) & 0xffffffffu); }
std::int64_t s32(std::uint32_t v) { return v >= 0x80000000u ? std::int64_t{v} - (std::int64_t{1} << 32) : std::int64_t{v}; }
std::int64_t floordiv(std::int64_t a, std::int64_t b) { return a >= 0 ? a / b : -((-a + b - 1) / b); }
}  // namespace

int main() {
  // ---- n sweep, -31..31, both forms (TR pp. B-65..B-69) -----------------------
  const std::uint32_t xs[] = {0x80000001u, 0xdeadbeefu, 0x7fffffffu, 1u, 0u, 0xffffffffu, 0x00010000u};
  unsigned swept = 0;
  for (std::uint32_t x : xs)
    for (int n = -31; n <= 31; ++n) {
      const std::int64_t p = std::int64_t{1} << (n < 0 ? -n : n);
      const std::uint32_t l = n >= 0 ? w32(std::int64_t{x} * p) : w32(std::int64_t{x} / p);  // zero fill
      const std::uint32_t a = n >= 0 ? w32(std::int64_t{x} * p) : w32(floordiv(s32(x), p));  // sign fill
      const std::uint64_t dbl = (std::uint64_t{x} << 32) | x;
      const unsigned k = static_cast<unsigned>((n % 32 + 32) % 32);
      const std::uint32_t rt = static_cast<std::uint32_t>((dbl >> (32u - k)) & 0xffffffffu);  // rotate left k
      const std::uint32_t y = static_cast<std::uint32_t>(n);
      const bool left = n > 0;
      OK(R(Op::lshift_r), x, y, 0u, l, left, l == 0u);
      OK(I(Op::lshift_r, d8(n)), x, 0u, 0u, l, left, l == 0u);
      OK(R(Op::ashift_r), x, y, 0u, a, left, a == 0u);
      OK(I(Op::ashift_r, d8(n)), x, 0u, 0u, a, left, a == 0u);
      OK(R(Op::rot_r), x, y, 0u, rt, false, rt == 0u);
      OK(I(Op::rot_r, d8(n)), x, 0u, 0u, rt, false, rt == 0u);
      for (std::uint32_t z : {0x00f000f0u, 0u}) {
        OK(R(Op::or_lshift_r), x, y, z, l | z, left, (l | z) == 0u);
        OK(I(Op::or_lshift_r, d8(n)), x, 0u, z, l | z, left, (l | z) == 0u);
        OK(R(Op::or_ashift_r), x, y, z, a | z, left, (a | z) == 0u);
        OK(I(Op::or_ashift_r, d8(n)), x, 0u, z, a | z, left, (a | z) == 0u);
      }
      ++swept;
    }
  MT_CHECK(swept == 7u * 63u);

  // ---- literals (TR pp. B-65..B-69; UM p. 2-41) --------------------------------
  OK(R(Op::lshift_r), 1u, 31u, 0u, 0x80000000u, true, false);
  OK(R(Op::lshift_r), 0x80000000u, 0xffffffe1u, 0u, 1u, false, false);           // BY -31
  OK(R(Op::lshift_r), 0x80000000u, 1u, 0u, 0u, true, true);                      // sv = (n > 0) even if 0 (HYP)
  OK(R(Op::lshift_r), 0u, 1u, 0u, 0u, true, true);                               // HV-shsv: LSHIFT 0 BY 1
  OK(R(Op::lshift_r), 1u, 1u, 0u, 2u, true, false);                              // HV-shsv: LSHIFT 1 BY 1
  OK(R(Op::lshift_r), 0xdeadbeefu, 0u, 0u, 0xdeadbeefu, false, false);           // BY 0
  OK(R(Op::ashift_r), 0x80000000u, 0xffffffffu, 0u, 0xc0000000u, false, false);  // sign fill
  OK(R(Op::ashift_r), 0x80000000u, 0xffffffe1u, 0u, 0xffffffffu, false, false);  // -31
  OK(R(Op::ashift_r), 0x40000000u, 0xffffffe2u, 0u, 1u, false, false);
  OK(R(Op::ashift_r), 1u, 1u, 0u, 2u, true, false);                              // HV-shsv: ASHIFT 1 BY 1
  OK(R(Op::ashift_r), 0x7fffffffu, 0xffffffe1u, 0u, 0u, false, true);
  OK(I(Op::ashift_r, d8(-3)), 0xfffffff0u, 0u, 0u, 0xfffffffeu, false, false);   // ASHIFT BY -3
  OK(R(Op::rot_r), 0x80000001u, 1u, 0u, 3u, false, false);
  OK(R(Op::rot_r), 0x80000001u, 0xffffffffu, 0u, 0xc0000000u, false, false);
  OK(R(Op::rot_r), 0x12345678u, 0xffffffe1u, 0u, 0x2468acf0u, false, false);   // -31 = left 1
  OK(R(Op::or_lshift_r), 0u, 4u, 0x5u, 0x5u, true, false);                       // HV-orsz: shifted 0, final != 0
  OK(R(Op::or_ashift_r), 0u, 0xfffffffcu, 0u, 0u, false, true);
  // Rn = Rx and Rn = Ry (the same register).
  { Machine m = sentinel_machine(); m.r[4] = 0x0000ff00u; m.r[5] = 4u; m.r[6] = 3u;
    MT_ERR(exec_atomic(m, sr(Op::lshift_r, 4, 4, 5), __LINE__), Error::ok); MT_CHECK(m.r[4] == 0x000ff000u);
    MT_ERR(exec_atomic(m, sr(Op::or_lshift_r, 5, 4, 5), __LINE__), Error::ok); MT_CHECK(m.r[5] == 0x00ff0004u);
    MT_ERR(exec_atomic(m, sr(Op::rot_r, 6, 6, 6), __LINE__), Error::ok); MT_CHECK(m.r[6] == 24u); }

  // ---- count rejections (DOMAIN_V10 §3: HV-shcount, HV-shfill, HV-rot) -------
  for (Op op : {Op::lshift_r, Op::ashift_r, Op::rot_r, Op::or_lshift_r, Op::or_ashift_r}) {
    for (std::uint32_t y : {32u, 0xffffffe0u, 33u, 40u, 0xffffffd8u, 0x7fu, 0xffffff80u, 0x100u, 0xffffff00u,
                            0x101u, 0x80000000u, 0x7fffffffu})
      ERR(R(op), 0x12345678u, y, 0u, Error::unsupported_number);
    for (int n : {32, -32, 33, -33, 40, -40, 127, -128})
      ERR(I(op, d8(n)), 0x12345678u, 0u, 0u, Error::unsupported_number);
    OK(R(op), 0u, 31u, 0u, 0u, op != Op::rot_r, true);
  }

  // ---- bit ops (TR pp. B-70..B-73) --------------------------------------------
  const std::uint32_t bx = 0x7ffffffeu;
  for (unsigned p : {0u, 31u, 32u, 127u}) {
    const std::uint32_t bit = p <= 31u ? 1u << p : 0u;
    const bool sv = p > 31u;
    for (bool imm : {false, true}) {
      auto ins = [&](Op op) { return imm ? I(op, d8(static_cast<int>(p))) : R(op); };
      OK(ins(Op::bclr_r), bx, p, 0u, bx & ~bit, sv, false);
      OK(ins(Op::bset_r), bx, p, 0u, bx | bit, sv, false);
      OK(ins(Op::btgl_r), bx, p, 0u, bx ^ bit, sv, false);
      OK(ins(Op::bclr_r), ~bx, p, 0u, ~bx & ~bit, sv, false);
      OK(ins(Op::bset_r), ~bx, p, 0u, ~bx | bit, sv, false);
      OK(ins(Op::btgl_r), ~bx, p, 0u, ~bx ^ bit, sv, false);
      OKB(ins(Op::btst_r), bx, p, 0xabcdu, sv, sv || (bx & bit) == 0u);  // no register write
      OKB(ins(Op::btst_r), ~bx, p, 0xabcdu, sv, sv || (~bx & bit) == 0u);
      OK(ins(Op::bclr_r), bit, p, 0u, 0u, sv, true);                      // clears the only bit
      OK(ins(Op::btgl_r), bit, p, 0u, 0u, sv, true);
      OK(ins(Op::bset_r), 0u, p, 0u, bit, sv, sv);                        // p > 31: R = x = 0, sz = 1
    }
  }
  OKB(R(Op::btst_r), 0u, 127u, 0u, true, true);   // TR p. B-73: sz set for p > 31
  OKB(R(Op::btst_r), 0xffffffffu, 40u, 0u, true, true);
  OKB(R(Op::btst_r), 0xffffffffu, 31u, 0u, false, false);
  { Machine m = sentinel_machine();  // btst writes no register; rn is an unused field (ignored)
    m.r[1] = 1u; m.r[2] = 0u;
    Instruction t = sr(Op::btst_r, 99, 1, 2);
    const Machine before = m;
    MT_ERR(exec_atomic(m, t, __LINE__), Error::ok);
    MT_CHECK(m.r == before.r && !m.status.sz && !m.status.sv && !m.status.ss);
    t = si(Op::btst_i, 77, 1, d8(5)); t.ry = 200;
    MT_ERR(exec_atomic(m, t, __LINE__), Error::ok);
    MT_CHECK(m.r == before.r && m.status.sz); }
  for (Op op : {Op::bclr_r, Op::bset_r, Op::btgl_r, Op::btst_r}) {
    for (std::uint32_t y : {128u, 0xffffffffu, 0xffffff80u, 0x80000000u, 0x100u, 0xffffff00u, 0x7fffffffu})
      ERR(R(op), 1u, y, 0u, Error::unsupported_number);  // HV-bitneg, and the two count readings
    for (int n : {-1, -128, -32})
      ERR(I(op, d8(n)), 1u, 0u, 0u, Error::unsupported_number);
  }

  // ---- field ops (TR pp. B-74..B-85; UM pp. 2-42..2-45) ------------------------
  OK(R(Op::fdep_r), 0x000000ffu, 0x210u, 0u, 0x00ff0000u, false, false);  // UM p. 2-44 Figure 2-7
  OK(I(Op::fdep_r, 0x210u), 0x000000ffu, 0u, 0u, 0x00ff0000u, false, false);
  OK(R(Op::fext_r), 0x87880000u, 0x217u, 0u, 0x0000000fu, false, false);  // UM p. 2-45 Figure 2-8
  OK(I(Op::fext_r, 0x217u), 0x87880000u, 0u, 0u, 0x0000000fu, false, false);
  OK(R(Op::fdep_r), 0x3fffu, bl(13, 14), 0u, 0x07ffe000u, false, false);  // TR p. B-75 example shape
  struct FC { unsigned bit, len; std::uint32_t x, fdep, fdep_se, fext, fext_se; } fcs[] = {
    {0, 1, 0xfffffffeu, 0u, 0u, 0u, 0u},                                        // len 1, msb 0
    {0, 1, 0x00000001u, 1u, 0xffffffffu, 1u, 0xffffffffu},                      // len 1, msb 1
    {31, 1, 0x00000001u, 0x80000000u, 0x80000000u, 0u, 0u},                     // bit + len = 32
    {31, 1, 0x80000000u, 0u, 0u, 1u, 0xffffffffu},
    {0, 32, 0xdeadbeefu, 0xdeadbeefu, 0xdeadbeefu, 0xdeadbeefu, 0xdeadbeefu},   // len 32
    {0, 32, 0u, 0u, 0u, 0u, 0u},
    {4, 28, 0x08000001u, 0x80000010u, 0x80000010u, 0x00800000u, 0x00800000u},   // bit + len = 32
    {4, 28, 0x00000010u, 0x00000100u, 0x00000100u, 1u, 1u},
    {8, 8, 0x000000a5u, 0x0000a500u, 0xffffa500u, 0u, 0u},                      // SE sign 1 (fdep)
    {8, 8, 0x00005a00u, 0u, 0u, 0x5au, 0x5au},                                  // SE sign 0 (fext)
    {8, 8, 0x0000a55au, 0x00005a00u, 0x00005a00u, 0xa5u, 0xffffffa5u},          // SE 0 (fdep), 1 (fext)
    {16, 4, 0x000f000eu, 0x000e0000u, 0xfffe0000u, 0xfu, 0xffffffffu},
    {20, 12, 0xabc00fffu, 0xfff00000u, 0xfff00000u, 0xabcu, 0xfffffabcu},     // bit + len = 32
  };
  for (const FC& c : fcs)
    for (bool imm : {false, true}) {
      const std::uint32_t y = bl(c.bit, c.len);
      auto ins = [&](Op op) { return imm ? I(op, y) : R(op); };
      const std::uint32_t z = 0x01000010u;
      OK(ins(Op::fdep_r), c.x, y, 0u, c.fdep, false, c.fdep == 0u);        // TR p. B-74
      OK(ins(Op::fdep_se_r), c.x, y, 0u, c.fdep_se, false, c.fdep_se == 0u);  // TR p. B-78
      OK(ins(Op::fext_r), c.x, y, 0u, c.fext, false, c.fext == 0u);        // TR p. B-82
      OK(ins(Op::fext_se_r), c.x, y, 0u, c.fext_se, false, c.fext_se == 0u);  // TR p. B-84
      OK(ins(Op::or_fdep_r), c.x, y, z, c.fdep | z, false, false);          // TR p. B-76
      OK(ins(Op::or_fdep_se_r), c.x, y, z, c.fdep_se | z, false, false);    // TR p. B-80
      OK(ins(Op::or_fdep_r), c.x, y, 0u, c.fdep, false, c.fdep == 0u);
      OK(ins(Op::or_fdep_se_r), c.x, y, 0u, c.fdep_se, false, c.fdep_se == 0u);
    }
  for (Op op : {Op::fdep_r, Op::fdep_se_r, Op::or_fdep_r, Op::or_fdep_se_r, Op::fext_r, Op::fext_se_r}) {
    for (std::uint32_t y : {bl(0, 0), bl(5, 0), bl(1, 32), bl(31, 2), bl(0, 33), bl(32, 1), bl(63, 63), bl(16, 17),
                            bl(0, 1) | 0x1000u, bl(8, 8) | 0x80000000u, bl(0, 32) | 0xfffff000u})
      ERR(R(op), 0xffffffffu, y, 0u, Error::unsupported_number);  // HV-fd
    for (std::uint32_t imm : {bl(0, 0), bl(1, 32), bl(31, 2), bl(32, 1), bl(63, 63), bl(20, 13)})
      ERR(I(op, imm), 0xffffffffu, 0u, 0u, Error::unsupported_number);
    ERR(I(op, 0x1000u), 0xffffffffu, 0u, 0u, Error::unsupported);  // imm >= 4096
    OK(I(op, bl(0, 32)), 0u, 0u, 0u, 0u, false, true);             // all 12 imm bits are the field
  }

  // ---- *_i data8 field rules: imm >= 4096, DATAEX (DOMAIN_V10 §1, O10-1) -------
  for (unsigned k = 0; k < 9; ++k) {
    const Op op = static_cast<Op>(static_cast<unsigned>(Op::lshift_r) + k);
    ERR(I(op, 0x1000u), 1u, 0u, 0u, Error::unsupported);
    ERR(I(op, 0xffffffffu), 1u, 0u, 0u, Error::unsupported);
    ERR(I(op, 0x105u), 1u, 0u, 0u, Error::unsupported);  // DATAEX = 1, DATA[7] = 0
    ERR(I(op, 0x0f5u), 1u, 0u, 0u, Error::unsupported);  // DATAEX = 0, DATA[7] = 1
    ERR(I(op, 0x8f5u), 1u, 0u, 0u, Error::unsupported);
    ERR(I(op, 0xf05u), 1u, 0u, 0u, Error::unsupported);
    ERR(I(op, 0xff5u), 1u, 0u, 0u, k <= 4u ? Error::ok : Error::unsupported_number);  // -11: valid encoding
  }

  // ---- coordinator amendment O10-1 examples and the oracle-lane fixed rows ----
  ERR(si(Op::lshift_i, 3, 1, 0x0fdu), 1u, 0u, 0u, Error::unsupported);           // DATAEX != sext
  { Instruction t = si(Op::lshift_i, 3, 1, 0x0fdu); t.rx = 16;                   // field check first
    ERR(t, 1u, 0u, 0u, Error::unsupported); }
  OK(si(Op::lshift_i, 3, 1, 0xffdu), 0x80u, 0u, 0u, 0x10u, false, false);         // n = -3
  OKB(sr(Op::btst_r, 16, 1, 2), 1u, 0u, 0u, false, false);                        // btst_r rn = 16: ok
  { Instruction t = si(Op::lshift_i, 3, 1, d8(1)); t.ry = 17;                     // lshift_i ry = 17: ok
    OK(t, 1u, 0u, 0u, 2u, true, false); }
  { Instruction t = sr(Op::lshift_r, 3, 1, 2); t.imm = 0x1234u;                   // lshift_r imm = 0x1234: ok
    OK(t, 1u, 1u, 0u, 2u, true, false); }

  // ---- registers, condition and the error order (DOMAIN_V8 §5) ----------------
  for (unsigned k = 0; k < 30; ++k) {
    const Op op = static_cast<Op>(static_cast<unsigned>(Op::lshift_r) + k);
    const unsigned kd = k % 15u;
    const bool ri = k >= 15u, bt = kd == 8u;
    // An out-of-domain operand for this op: count 64, position 128 / -1, len6 = 0.
    const std::uint32_t bad_y = kd <= 4u ? 64u : kd <= 8u ? 128u : 0u;
    const std::uint32_t bad_imm = kd <= 4u ? d8(64) : kd <= 8u ? d8(-1) : 0u;
    const Instruction a = ri ? si(op, 3, 1, bad_imm) : sr(op, 3, 1, 2);
    ERR(a, 0u, bad_y, 0u, Error::unsupported_number);
    Instruction b = a; b.rx = 16;
    ERR(b, 0u, bad_y, 0u, Error::bad_register);                      // bad_register before the domain
    b = a; b.rn = 16 + k;
    ERR(b, 0u, bad_y, 0u, bt ? Error::unsupported_number : Error::bad_register);  // btst: rn unused
    b = a; b.ry = 40;
    ERR(b, 0u, bad_y, 0u, ri ? Error::unsupported_number : Error::bad_register);  // *_i: ry unused
    b = a; b.rx = 16; b.delayed = true;
    ERR(b, 0u, bad_y, 0u, Error::unsupported);                       // unsupported before bad_register
    b = a; b.rx = 16; b.cond = static_cast<Cond>(9);
    ERR(b, 0u, bad_y, 0u, Error::unsupported);
    b = a; b.count = 1;
    ERR(b, 0u, bad_y, 0u, Error::unsupported);
    b = a; b.dag = Dag::i;
    ERR(b, 0u, bad_y, 0u, Error::unsupported);
    b = a; b.cop = Op::lshift_r;
    ERR(b, 0u, bad_y, 0u, Error::unsupported);
    b = a; b.else_compute = true; b.cond = Cond::eq;
    ERR(b, 0u, bad_y, 0u, Error::unsupported);
    b = a; b.mreg = 99; b.ireg = 99; b.ra = 99; b.rs = 99; b.rxa = 99; b.rya = 99;  // unused: ignored
    if (!ri) b.imm = 0xdeadbeefu;
    ERR(b, 0u, bad_y, 0u, Error::unsupported_number);
    // IF c: false -> ok and nothing changes (no domain check); unknown -> unsupported_state.
    { Machine m = sentinel_machine(); m.status = status_of(0u); m.r[2] = bad_y;
      Instruction c = a; c.cond = Cond::eq;  // az = 0: false
      const Machine before = m;
      MT_ERR(exec_atomic(m, c, __LINE__), Error::ok);
      MT_CHECK(m == before);
      m.status.az = true; m.status.an = true;  // LT with az && an: unknown (DOMAIN_V3)
      c.cond = Cond::lt;
      MT_ERR(exec_atomic(m, c, __LINE__), Error::unsupported_state);
      m.status = status_of(1u);  // az: EQ true, so the domain check runs
      c.cond = Cond::eq;
      MT_ERR(exec_atomic(m, c, __LINE__), Error::unsupported_number);
      m.status = status_of(2u);  // av, !af: LT unknown (D-020) beats the domain
      c.cond = Cond::lt;
      MT_ERR(exec_atomic(m, c, __LINE__), Error::unsupported_state);
      c.rx = 16;  // bad_register before the condition
      c.cond = Cond::ne;
      MT_ERR(exec_atomic(m, c, __LINE__), Error::bad_register); }
  }
  // Every condition, true and false (v0.3 set).
  for (unsigned c = 1; c <= 6; ++c)
    for (std::uint32_t st : {0u, 1u, 4u}) {
      Machine m = sentinel_machine();
      m.status = status_of(st);
      m.r[1] = 1u; m.r[2] = 4u;
      const Cond cc = static_cast<Cond>(c);
      const bool az = st == 1u, an = st == 4u;
      const bool t = cc == Cond::eq ? az : cc == Cond::ne ? !az : cc == Cond::lt ? an : cc == Cond::ge ? !an
                   : cc == Cond::le ? (an || az) : !(an || az);
      const Machine before = m;
      MT_ERR(exec_atomic(m, sr(Op::lshift_r, 3, 1, 2, cc), __LINE__), Error::ok);
      if (t) MT_CHECK(m.r[3] == 16u && mask(m.status) == (st | (1u << 19)));
      else MT_CHECK(m == before);
      Machine q = before;
      MT_ERR(exec_atomic(q, si(Op::btst_i, 0, 1, d8(0), cc), __LINE__), Error::ok);
      if (t) MT_CHECK(q.r == before.r && mask(q.status) == st);  // bit 0 of 1 is 1: sz = sv = ss = 0
      else MT_CHECK(q == before);
    }

  return finish("machine.v10.shift");
}
