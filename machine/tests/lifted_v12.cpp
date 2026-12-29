// machine.v12.lifted: every DOMAIN_V12 lifted case L1-L10 on both sides of its
// v0.11 bound, with the §3 values and flags (known / unknown), the "not lifted"
// list of §2 still rejected, and the RND32 = 1 variants of L6-L8 still
// rejected. Hand-derived vectors; the shifter/bit/field rows of the studio T3
// tables (OBS, integration/studio_kit/observed/t3-20261228-224105.tsv) and the
// t3r2 HV-prec / HV-circ / HV-imm6wrap / truncneg / zero-sign values are used as
// expected values where the probe mapping is plain from the table.
// Every call goes through EXEC (atomicity on error, canonical result).
#include "check_v12.hpp"
#include "stub11.hpp"

using namespace mt12;

namespace {

// Shifter / ALU register op: R1 = x, R2 = y, R3 = z (the old Rn of OR forms); Rn = R3.
struct Out { Error e; Machine m; };
Out sh(Op op, std::uint32_t x, std::uint32_t y, std::uint32_t z = 0u, std::uint32_t mode1 = rnd32_0) {
  Machine m = machine(mode1);
  m.r[1] = x; m.r[2] = y; m.r[3] = z;
  m.x[3] = 0x5a;  // a fixed-point result clears it
  const Error e = EXEC(m, op3(op, 3, 1, 2));
  return {e, m};
}
// Value, sz and sv (sv_unk: sv unknown), ss = 0, every other flag untouched.
void check_shift(unsigned line, const Out& o, std::uint32_t v, bool sv, bool sv_unk) {
  Status want{}, want_u{};
  want.sz = v == 0u;
  want.sv = sv_unk ? false : sv;
  want_u.sv = sv_unk;
  if (o.e != Error::ok || o.m.r[3] != v || o.m.x[3] != 0u || !(o.m.status == want) || !(o.m.unknown == want_u)) {
    std::fprintf(stderr, "FAIL line %u: got %s r3=%08x x3=%02x unk=%s sv=%d sz=%d; want %08x sv=%s\n", line,
                 name(o.e), o.m.r[3], o.m.x[3], list(o.m.unknown).c_str(), o.m.status.sv, o.m.status.sz, v,
                 sv_unk ? "unknown" : (sv ? "1" : "0"));
    ++failures;
  }
}
#define SH(op, x, y, z, v, sv, svu) check_shift(__LINE__, sh(op, x, y, z), v, sv, svu)
#define SH_REJ(op, x, y, err) MT12_ERR(sh(op, x, y).e, err)

// ---- L1 -------------------------------------------------------------------------
void l1() {
  // lshift: |n| <= 31 as V10 (sv = n > 0); |n| >= 32 -> 0, sv unknown.
  SH(Op::lshift_r, 1u, 31u, 0u, 0x80000000u, true, false);
  SH(Op::lshift_r, 1u, 32u, 0u, 0u, false, true);
  SH(Op::lshift_r, 0x80000000u, 0xffffffe1u, 0u, 1u, false, false);  // n = -31
  SH(Op::lshift_r, 0x80000000u, 0xffffffe0u, 0u, 0u, false, true);   // n = -32
  SH(Op::lshift_r, 0xffffffffu, 0x7fffffffu, 0u, 0u, false, true);
  SH(Op::lshift_r, 0xffffffffu, 0x80000000u, 0u, 0u, false, true);
  // ashift: n >= 32 -> 0; n <= -32 -> sign fill.
  SH(Op::ashift_r, 0x80000000u, 0xffffffe1u, 0u, 0xffffffffu, false, false);  // -31 (V10)
  SH(Op::ashift_r, 0x80000000u, 0xffffffe0u, 0u, 0xffffffffu, false, true);   // -32
  SH(Op::ashift_r, 0x40000000u, 0xffffffe0u, 0u, 0u, false, true);
  SH(Op::ashift_r, 0xffffffffu, 0x80000000u, 0u, 0xffffffffu, false, true);   // INT_MIN
  SH(Op::ashift_r, 0xffffffffu, 32u, 0u, 0u, false, true);
  SH(Op::ashift_r, 1u, 31u, 0u, 0x80000000u, true, false);
  // rot: n mod 32 (mathematical), sv = 0 known.
  SH(Op::rot_r, 0x12345678u, 31u, 0u, 0x091a2b3cu, false, false);
  SH(Op::rot_r, 0x12345678u, 32u, 0u, 0x12345678u, false, false);
  SH(Op::rot_r, 0x12345678u, 33u, 0u, 0x2468acf0u, false, false);
  SH(Op::rot_r, 0x12345678u, 0xffffffd8u, 0u, 0x78123456u, false, false);  // -40 -> 24
  SH(Op::rot_r, 0x80000001u, 0x80000000u, 0u, 0x80000001u, false, false);  // INT_MIN mod 32 = 0
  SH(Op::rot_r, 0x80000001u, 0x7fffffffu, 0u, 0xc0000000u, false, false);  // 31
  // OR forms: z | value, also when the value is 0; sz of the final Rn.
  SH(Op::or_lshift_r, 0xffffffffu, 40u, 0x00ff0000u, 0x00ff0000u, false, true);
  SH(Op::or_lshift_r, 0xffffffffu, 40u, 0u, 0u, false, true);
  SH(Op::or_ashift_r, 0x80000000u, 0xffffffd8u, 0x0f000000u, 0xffffffffu, false, true);
  SH(Op::or_ashift_r, 0x00000001u, 0xffffffe1u, 0x0f000000u, 0x0f000000u, false, false);  // -31 (V10): 0 | z
  SH(Op::or_lshift_r, 0x1u, 4u, 0x1u, 0x11u, true, false);
  // OBS T3-S1 (t3_shift rows: lshift, ashift, rot, or_lshift, or_ashift).
  struct Row { std::uint32_t x, n, z, v[5]; };
  const Row rows[] = {
      {0x12345678u, 0x00000100u, 0u, {0u, 0u, 0x12345678u, 0u, 0u}},
      {0x12345678u, 0xffffff00u, 0u, {0u, 0u, 0x12345678u, 0u, 0u}},
      {0x12345678u, 0x000001ffu, 0u, {0u, 0u, 0x091a2b3cu, 0u, 0u}},
      {0x12345678u, 0x00000104u, 0u, {0u, 0u, 0x23456781u, 0u, 0u}},
      {0x12345678u, 0x00000120u, 0u, {0u, 0u, 0x12345678u, 0u, 0u}},
      {0x80000000u, 0xffffffe0u, 0u, {0u, 0xffffffffu, 0x80000000u, 0u, 0xffffffffu}},
      {0x80000000u, 0xffffffd8u, 0u, {0u, 0xffffffffu, 0x00800000u, 0u, 0xffffffffu}},
      {0xffffffffu, 0x00000020u, 0u, {0u, 0u, 0xffffffffu, 0u, 0u}},
      {0xffffffffu, 0x00000028u, 0u, {0u, 0u, 0xffffffffu, 0u, 0u}},
      {0xffffffffu, 0xffffffe0u, 0u, {0u, 0xffffffffu, 0xffffffffu, 0u, 0xffffffffu}},
      {0xffffffffu, 0xffffffd8u, 0u, {0u, 0xffffffffu, 0xffffffffu, 0u, 0xffffffffu}},
      {0x12345678u, 0x00000021u, 0u, {0u, 0u, 0x2468acf0u, 0u, 0u}},
      {0xf0f0f0f0u, 0xffffffe1u, 0x0f000000u, {1u, 0xffffffffu, 0xe1e1e1e1u, 0x0f000001u, 0xffffffffu}},
  };
  const Op ops[5] = {Op::lshift_r, Op::ashift_r, Op::rot_r, Op::or_lshift_r, Op::or_ashift_r};
  for (const Row& r : rows)
    for (unsigned k = 0; k < 5; ++k) {
      const bool orf = k >= 3u;
      const Out o = sh(ops[k], r.x, r.n, orf ? r.z : 0u);
      if (o.e != Error::ok || o.m.r[3] != r.v[k]) {
        std::fprintf(stderr, "FAIL OBS T3-S1 x=%08x n=%08x op %u: got %s %08x want %08x\n", r.x, r.n, k,
                     name(o.e), o.m.r[3], r.v[k]);
        ++failures;
      }
    }
  // Not lifted: the immediate forms (DATA8 = 32 / -32 and -128).
  for (const Op op : {Op::lshift_i, Op::ashift_i, Op::rot_i, Op::or_lshift_i, Op::or_ashift_i})
    for (const std::uint32_t imm : {0x020u, 0xfe0u, 0xf80u}) {
      Machine m = machine();
      Instruction i; i.op = op; i.rn = 3; i.rx = 1; i.imm = imm;
      MT12_ERR(EXEC(m, i), Error::unsupported_number);
      i.imm = imm == 0x020u ? 0x01fu : 0xfe1u;  // 31 / -31: in domain
      MT12_ERR(EXEC(m, i), Error::ok);
    }
}

// ---- L2 -------------------------------------------------------------------------
void l2() {
  // p in 0..31: the bit; 32..127: R = x, sv = 1 (V10); outside 0..127: R = x, sv unknown.
  SH(Op::bset_r, 0u, 31u, 0u, 0x80000000u, false, false);
  SH(Op::bset_r, 0u, 32u, 0u, 0u, true, false);
  SH(Op::bset_r, 5u, 127u, 0u, 5u, true, false);
  SH(Op::bset_r, 5u, 128u, 0u, 5u, false, true);
  SH(Op::bset_r, 5u, 0xffffffffu, 0u, 5u, false, true);
  SH(Op::bset_r, 0u, 0xffffffe0u, 0u, 0u, false, true);
  SH(Op::bclr_r, 0xffffffffu, 0u, 0u, 0xfffffffeu, false, false);
  SH(Op::bclr_r, 0xffffffffu, 0xffffffffu, 0u, 0xffffffffu, false, true);
  SH(Op::bclr_r, 0xffffffffu, 0x80000000u, 0u, 0xffffffffu, false, true);
  SH(Op::btgl_r, 1u, 0u, 0u, 0u, false, false);
  SH(Op::btgl_r, 1u, 0x7fffffffu, 0u, 1u, false, true);
  SH(Op::btgl_r, 0u, 0x100u, 0u, 0u, false, true);
  // OBS T3-B1 (t3_bit rows: bset, bclr, btgl).
  struct Row { std::uint32_t x, p, v[3]; };
  const Row rows[] = {{0u, 0xffffffffu, {0u, 0u, 0u}},
                      {0xffffffffu, 0xffffffffu, {0xffffffffu, 0xffffffffu, 0xffffffffu}},
                      {0u, 0xffffffe0u, {0u, 0u, 0u}},
                      {0u, 0x100u, {0u, 0u, 0u}},
                      {0u, 0x101u, {0u, 0u, 0u}},
                      {0u, 5u, {0x20u, 0u, 0x20u}}};
  const Op ops[3] = {Op::bset_r, Op::bclr_r, Op::btgl_r};
  for (const Row& r : rows)
    for (unsigned k = 0; k < 3; ++k) {
      const Out o = sh(ops[k], r.x, r.p);
      if (o.e != Error::ok || o.m.r[3] != r.v[k]) {
        std::fprintf(stderr, "FAIL OBS T3-B1 x=%08x p=%08x op %u: got %s %08x\n", r.x, r.p, k, name(o.e), o.m.r[3]);
        ++failures;
      }
    }
  // Not lifted: the *_i bit ops keep 0 <= p <= 127 (DATA8 = s8; integration.v12.ops finding).
  for (const Op op : {Op::bclr_i, Op::bset_i, Op::btgl_i, Op::btst_i})
    for (const std::uint32_t imm : {0xfffu, 0xf80u, 0x000u, 0x01fu, 0x020u, 0x07fu}) {
      Machine m = machine();
      m.r[1] = 0x12345678u;
      Instruction i; i.op = op; i.rn = op == Op::btst_i ? 0u : 3u; i.rx = 1; i.imm = imm;
      const bool neg = imm >= 0x80u;
      const Error e = EXEC(m, i);
      MT12_ERR(e, neg ? Error::unsupported_number : Error::ok);
      if (e == Error::ok) {
        const unsigned p = imm & 0x7fu;
        MT12_CHECK(none(m.unknown) && m.status.sv == (p > 31u));
        if (op != Op::btst_i) {
          const std::uint32_t b = p <= 31u ? 1u << p : 0u;
          MT12_CHECK(m.r[3] == (op == Op::bclr_i ? 0x12345678u & ~b : op == Op::bset_i ? 0x12345678u | b : 0x12345678u ^ b));
        }
      }
    }
  // Not lifted: btst_r outside 0..127, and the *_i forms keep their V10 domain.
  {
    Machine m = machine();
    m.r[1] = 1u; m.r[2] = 128u;
    MT12_ERR(EXEC(m, op3(Op::btst_r, 0, 1, 2)), Error::unsupported_number);
    m.r[2] = 0xffffffffu;
    MT12_ERR(EXEC(m, op3(Op::btst_r, 0, 1, 2)), Error::unsupported_number);
    m.r[2] = 127u;
    MT12_ERR(EXEC(m, op3(Op::btst_r, 0, 1, 2)), Error::ok);
    MT12_CHECK(m.status.sz && m.status.sv && none(m.unknown));
  }
}

// ---- L3 -------------------------------------------------------------------------
std::uint32_t fy(unsigned bit, unsigned len, std::uint32_t hi = 0u) { return hi | (len << 6) | bit; }
void l3() {
  // Inside the V10 domain sv = 0 known; just outside, sv unknown.
  SH(Op::fdep_r, 0xffu, fy(24, 8), 0u, 0xff000000u, false, false);   // bit + len = 32
  SH(Op::fdep_r, 0xffu, fy(25, 8), 0u, 0xfe000000u, false, true);    // 33: clipped
  SH(Op::fext_r, 0xff000000u, fy(24, 8), 0u, 0xffu, false, false);
  SH(Op::fext_r, 0xff000000u, fy(25, 8), 0u, 0x7fu, false, true);    // k = 7
  // fext_se clipping: k < w -> no sign extension; k = w -> sign extended.
  SH(Op::fext_se_r, 0x80000000u, fy(31, 1), 0u, 0xffffffffu, false, false);
  SH(Op::fext_se_r, 0x80000000u, fy(31, 2), 0u, 0x00000001u, false, true);
  SH(Op::fext_se_r, 0x80000000u, fy(24, 8), 0u, 0xffffff80u, false, false);
  SH(Op::fext_se_r, 0x80000000u, fy(25, 8), 0u, 0x00000040u, false, true);
  SH(Op::fext_se_r, 0xdeadbeefu, fy(0, 40), 0u, 0xdeadbeefu, false, true);  // w = 32: no extension
  SH(Op::fext_se_r, 0x80u, fy(0, 8, 0x1000u), 0u, 0xffffff80u, false, true);  // y[31:12] != 0
  // fdep_se clipping: sext_w(f) << bit6 mod 2^32.
  SH(Op::fdep_se_r, 0x88u, fy(24, 8), 0u, 0x88000000u, false, false);
  SH(Op::fdep_se_r, 0x88u, fy(28, 8), 0u, 0x80000000u, false, true);
  SH(Op::fdep_se_r, 0x80u, fy(28, 8), 0u, 0u, false, true);
  SH(Op::fdep_se_r, 0x2u, fy(4, 2), 0u, 0xffffffe0u, false, false);
  SH(Op::fdep_se_r, 0x2u, fy(31, 2), 0u, 0u, false, true);
  SH(Op::fdep_se_r, 0x3u, fy(31, 2), 0u, 0x80000000u, false, true);
  // len6 = 0 and bit6 >= 32 -> 0 (OR forms: z).
  SH(Op::fdep_r, 0xffffffffu, fy(0, 0), 0u, 0u, false, true);
  SH(Op::fext_r, 0xffffffffu, fy(32, 1), 0u, 0u, false, true);
  SH(Op::fext_se_r, 0xffffffffu, fy(63, 63), 0u, 0u, false, true);
  SH(Op::or_fdep_r, 0xffffffffu, fy(0, 0), 0x0f000000u, 0x0f000000u, false, true);
  SH(Op::or_fdep_se_r, 0xffffffffu, fy(40, 4), 0x00000000u, 0u, false, true);
  SH(Op::or_fdep_r, 0x1u, fy(31, 1), 0x1u, 0x80000001u, false, false);
  SH(Op::or_fdep_se_r, 0x3u, fy(31, 2), 0x1u, 0x80000001u, false, true);
  // OBS T3-F1 (t3_fd rows: fdep, fdep_se, fext, fext_se, or_fdep, or_fdep_se).
  struct Row { std::uint32_t y, v[6]; };
  const std::uint32_t x = 0xa5c3f00fu, z = 0x0f000000u;
  const Row rows[] = {
      {0x00000204u, {0xf0u, 0xf0u, 0u, 0u, 0x0f0000f0u, 0x0f0000f0u}},
      {0x00000218u, {0x0f000000u, 0x0f000000u, 0xa5u, 0xffffffa5u, 0x0f000000u, 0x0f000000u}},
      {0x00000800u, {x, x, x, x, 0xafc3f00fu, 0xafc3f00fu}},
      {0x00000004u, {0u, 0u, 0u, 0u, z, z}},
      {0x00000840u, {x, x, x, x, 0xafc3f00fu, 0xafc3f00fu}},
      {0x00000a00u, {x, x, x, x, 0xafc3f00fu, 0xafc3f00fu}},
      {0x0000021cu, {0xf0000000u, 0xf0000000u, 0xau, 0xau, 0xff000000u, 0xff000000u}},
      {0x0000007fu, {0u, 0u, 0u, 0u, z, z}},
      {0x00001204u, {0xf0u, 0xf0u, 0u, 0u, 0x0f0000f0u, 0x0f0000f0u}},
      {0xfffff204u, {0xf0u, 0xf0u, 0u, 0u, 0x0f0000f0u, 0x0f0000f0u}},
  };
  const Op ops[6] = {Op::fdep_r, Op::fdep_se_r, Op::fext_r, Op::fext_se_r, Op::or_fdep_r, Op::or_fdep_se_r};
  for (const Row& r : rows)
    for (unsigned k = 0; k < 6; ++k) {
      const Out o = sh(ops[k], x, r.y, k >= 4u ? z : 0u);
      if (o.e != Error::ok || o.m.r[3] != r.v[k]) {
        std::fprintf(stderr, "FAIL OBS T3-F1 y=%08x op %u: got %s %08x want %08x\n", r.y, k, name(o.e), o.m.r[3],
                     r.v[k]);
        ++failures;
      }
    }
  // Not lifted: the *_i field forms keep the V10 domain.
  for (const Op op : {Op::fdep_i, Op::fdep_se_i, Op::or_fdep_i, Op::or_fdep_se_i, Op::fext_i, Op::fext_se_i}) {
    Machine m = machine();
    Instruction i; i.op = op; i.rn = 3; i.rx = 1;
    i.imm = fy(25, 8);
    MT12_ERR(EXEC(m, i), Error::unsupported_number);
    i.imm = fy(0, 0);
    MT12_ERR(EXEC(m, i), Error::unsupported_number);
    i.imm = fy(24, 8);
    MT12_ERR(EXEC(m, i), Error::ok);
  }
}

// ---- L4 / L5 ----------------------------------------------------------------------
Out cvt(Op op, std::uint32_t f, std::uint8_t fx, std::uint32_t s, std::uint32_t mode1 = rnd32_0, Status st = {}) {
  Machine m = machine(mode1);
  m.r[1] = f; m.x[1] = fx; m.r[2] = s;
  m.x[3] = 0x77u;
  m.status = st;
  const Error e = EXEC(m, op3(op, 3, 1, 2));
  return {e, m};
}
void l4_l5() {
  const Op all[4] = {Op::fix_f32, Op::trunc_f32, Op::fix_by_f32, Op::trunc_by_f32};
  for (const Op op : all) {
    const bool by = op == Op::fix_by_f32 || op == Op::trunc_by_f32;
    for (const std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
      // +2^31: 0xFFFFFFFF, an / av / avs unknown; -2^31: 0x80000000, an = 1 known.
      const std::uint32_t pos = by ? 0x3f800000u : 0x4f000000u, neg = pos | 0x80000000u, s = by ? 31u : 0u;
      Out o = cvt(op, pos, 0, s, mode1);
      MT12_ERR(o.e, Error::ok);
      MT12_CHECK(o.m.r[3] == 0xffffffffu && o.m.x[3] == 0u);
      Status w{}, wu{};
      w.af = true;
      wu.an = wu.av = wu.avs = true;
      wu.ai = wu.ais = true;  // ruling D12-1
      MT12_CHECK(o.m.status == w && o.m.unknown == wu);
      o = cvt(op, neg, 0, s, mode1);
      MT12_ERR(o.e, Error::ok);
      MT12_CHECK(o.m.r[3] == 0x80000000u && o.m.x[3] == 0u);
      w.an = true; wu.an = false;
      MT12_CHECK(o.m.status == w && o.m.unknown == wu);
      // avs already 1 stays known 1; other stickies unchanged.
      Status st{};
      st.avs = st.aos = st.mvs = st.ais = true;
      st.ac = st.as = true;  // written known 0
      o = cvt(op, pos, 0, s, mode1, st);
      MT12_CHECK(o.e == Error::ok && o.m.status.avs && !o.m.unknown.avs && o.m.status.aos && o.m.status.mvs);
      MT12_CHECK(o.m.status.ais && !o.m.unknown.ais && o.m.unknown.ai && !o.m.status.ac && !o.m.status.as);
      MT12_CHECK(!o.m.unknown.ac && !o.m.unknown.as);
      MT12_CHECK(o.m.unknown.an && o.m.unknown.av && !o.m.unknown.aos);
      // Just beyond: |R| > 2^31 stays unsupported_number.
      MT12_ERR(cvt(op, pos + 1u, 0, s, mode1).e, Error::unsupported_number);
      MT12_ERR(cvt(op, neg + 1u, 0, s, mode1).e, Error::unsupported_number);
      MT12_ERR(cvt(op, by ? pos : 0x4f800000u, 0, by ? 32u : 0u, mode1).e, Error::unsupported_number);
      // Just below: 2^31 - 128 (24-bit) in the v0.11 domain, known flags.
      o = cvt(op, by ? 0x3f7fffffu : 0x4effffffu, 0, s, mode1);
      MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0x7fffff80u && none(o.m.unknown));
      o = cvt(op, by ? 0xbf7fffffu : 0xceffffffu, 0, s, mode1);
      MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0x80000080u && none(o.m.unknown) && o.m.status.an);
    }
    // 40-bit operand 2^31 - 1/2 (O11-1): FIX -> 2^31 (tie to even) lifted; TRUNC -> 2^31 - 1 (v0.11 domain).
    const bool fix = op == Op::fix_f32 || op == Op::fix_by_f32;
    const std::uint32_t s = by ? 0xffffffffu : 0u;  // BY -1 of 2^32 - 1: same v
    const std::uint32_t r = by ? 0x4f7fffffu : 0x4effffffu;
    Out o = cvt(op, r, 0xff, s);
    MT12_ERR(o.e, Error::ok);
    MT12_CHECK(o.m.r[3] == (fix ? 0xffffffffu : 0x7fffffffu));
    MT12_CHECK(fix ? (o.m.unknown.an && o.m.unknown.av) : none(o.m.unknown));
    o = cvt(op, r | 0x80000000u, 0xff, s);
    MT12_CHECK(o.e == Error::ok && o.m.r[3] == (fix ? 0x80000000u : 0x80000001u));
    MT12_CHECK(fix ? (o.m.unknown.av && !o.m.unknown.an && o.m.status.an) : none(o.m.unknown));
    // Under RND32 = 1 the extension is flushed: 2^31 - 128 (r of 0x4effffff).
    o = cvt(op, r, 0xff, s, rnd32_1);
    MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0x7fffff80u && none(o.m.unknown));
  }
  // L5: TRUNC of -1 < v < 0 -> 0 (OBS T3 r2: -0.25, -0.5, -0.75); FIX unchanged.
  for (const std::uint32_t mode1 : {rnd32_0, rnd32_1})
    for (const std::uint32_t f : {0xbe800000u, 0xbf000000u, 0xbf400000u, 0xbf7fffffu, 0x80800000u}) {
      Status st{};
      st.aus = st.avs = true;
      st.av = st.an = true;
      Out o = cvt(Op::trunc_f32, f, 0, 0, mode1, st);
      MT12_ERR(o.e, Error::ok);
      Status w{};
      w.az = w.af = true;
      w.aus = w.avs = true;
      MT12_CHECK(o.m.r[3] == 0u && o.m.x[3] == 0u && o.m.status == w && none(o.m.unknown));
      o = cvt(Op::trunc_by_f32, f, 0, 0, mode1);
      MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0u);
    }
  MT12_CHECK(cvt(Op::trunc_f32, 0xbf800000u, 0, 0).m.r[3] == 0xffffffffu);   // -1 -> -1 (v0.11)
  MT12_CHECK(cvt(Op::fix_f32, 0xbf400000u, 0, 0).m.r[3] == 0xffffffffu);     // FIX -0.75 -> -1
  MT12_CHECK(cvt(Op::fix_f32, 0xbe800000u, 0, 0).m.r[3] == 0u);              // FIX -0.25 -> 0
  MT12_CHECK(cvt(Op::trunc_by_f32, 0xbf800000u, 0, 0xffffffffu).m.r[3] == 0u);  // -1 BY -1 = -0.5
  {  // 40-bit: -(1 - 2^-32) -> 0
    const Out o = cvt(Op::trunc_f32, 0xbf7fffffu, 0xff, 0);
    MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0u && o.m.status.az);
  }
  // The DOMAIN_V8 lower bound stands: |v| < 2^-126 (v != 0) still rejected.
  MT12_ERR(cvt(Op::trunc_by_f32, 0xbf800000u, 0, 0xffffff81u).e, Error::unsupported_number);  // -2^-127
  MT12_ERR(cvt(Op::trunc_by_f32, 0xbf800000u, 0, 0xffffff82u).e, Error::ok);                  // -2^-126
  // -0 and other non-N0 operands, scale bound: unchanged.
  MT12_ERR(cvt(Op::trunc_f32, 0x80000000u, 0, 0).e, Error::unsupported_number);
  MT12_ERR(cvt(Op::fix_by_f32, 0x3f800000u, 0, 128u).e, Error::unsupported_number);
}

// ---- L6 / L7 / L8 -------------------------------------------------------------------
Out f2(Op op, std::uint32_t x, std::uint8_t xx, std::uint32_t y, std::uint8_t yx, std::uint32_t mode1 = rnd32_0,
       Status st = {}) {
  Machine m = machine(mode1);
  m.r[1] = x; m.x[1] = xx; m.r[2] = y; m.x[2] = yx;
  m.x[3] = 0x44u;
  m.status = st;
  const Error e = EXEC(m, op3(op, 3, 1, 2));
  return {e, m};
}
Status alu_zero(Status st = {}) {
  st.az = true; st.an = false; st.av = st.ac = st.as = st.ai = false; st.af = true;
  return st;
}
void l6() {
  Status sticky{};
  sticky.aus = sticky.avs = sticky.aos = sticky.ais = true;
  for (const Status st : {Status{}, sticky}) {
    struct Z { Op op; std::uint32_t x; std::uint8_t xx; std::uint32_t y; std::uint8_t yx; };
    const Z zs[] = {{Op::add_f32, 0x40a00000u, 0, 0xc0a00000u, 0},   // 5 + (-5) (OBS)
                    {Op::add_f32, 0xc0a00000u, 0, 0x40a00000u, 0},   // -5 + 5 (OBS)
                    {Op::sub_f32, 0x40a00000u, 0, 0x40a00000u, 0},
                    {Op::sub_f32, 0xbfc00000u, 0, 0xbfc00000u, 0},
                    {Op::add_f32, 0u, 0, 0u, 0},                     // +0 + +0
                    {Op::sub_f32, 0u, 0, 0u, 0},
                    {Op::add_f32, 0x7f7fffffu, 0xff, 0xff7fffffu, 0xff},  // largest F40
                    {Op::sub_f32, 0x00800000u, 0x01, 0x00800000u, 0x01}};  // smallest normal + x
    for (const Z& z : zs) {
      Out o = f2(z.op, z.x, z.xx, z.y, z.yx, rnd32_0, st);
      MT12_ERR(o.e, Error::ok);
      MT12_CHECK(o.m.r[3] == 0u && o.m.x[3] == 0u && o.m.status == alu_zero(st) && none(o.m.unknown));
      MT12_ERR(f2(z.op, z.x, z.xx, z.y, z.yx, rnd32_1, st).e, Error::unsupported_number);  // RND32 = 1
    }
  }
  // The v0.11 side: a one-ulp difference is not zero (az = 0).
  {
    const Out o = f2(Op::add_f32, 0x3f800000u, 0, 0xbf800000u, 0x01);  // 1 - (1 + 2^-31)
    MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0xb0000000u && o.m.x[3] == 0u && !o.m.status.az && o.m.status.an);
    // Under RND32 = 1 the operand extension is flushed: 1 - 1 is the zero sum, still rejected.
    MT12_ERR(f2(Op::add_f32, 0x3f800000u, 0, 0xbf800000u, 0x01, rnd32_1).e, Error::unsupported_number);
  }
  // Not lifted: -0 operands.
  MT12_ERR(f2(Op::add_f32, 0x80000000u, 0, 0u, 0).e, Error::unsupported_number);
  MT12_ERR(f2(Op::sub_f32, 0x80000000u, 0, 0x80000000u, 0).e, Error::unsupported_number);
  // Multifunction ALU parts.
  for (const std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    Machine m = machine(mode1);
    m.r[0] = 0x40000000u; m.r[4] = 0x40400000u;   // product 6
    m.r[8] = 0x3f800000u; m.r[12] = 0xbf800000u;  // 1 + (-1)
    Machine a = m;
    MT12_ERR(EXEC(a, mf(Op::mf_mul_add, 1, 2, 0, 0, 4, 8, 12)), mode1 == rnd32_0 ? Error::ok : Error::unsupported_number);
    if (mode1 == rnd32_0) {
      MT12_CHECK(a.r[1] == 0x40c00000u && a.r[2] == 0u && a.status.az && !a.status.an && a.status.af);
      MT12_CHECK(!a.status.mn && none(a.unknown));
    }
    a = m;
    a.r[12] = 0x3f800000u;  // 1 - 1
    MT12_ERR(EXEC(a, mf(Op::mf_mul_sub, 1, 2, 0, 0, 4, 8, 12)), mode1 == rnd32_0 ? Error::ok : Error::unsupported_number);
    if (mode1 == rnd32_0) MT12_CHECK(a.r[2] == 0u && a.status.az);
    // addsub: x = y -> a = 2x, s = +0; flags ORed (az = 1, an = sign(2x)).
    for (const std::uint32_t v : {0x3f800000u, 0xbf800000u}) {
      a = m;
      a.r[8] = v; a.r[12] = v;
      Instruction i = mf(Op::addsub_f32, 0, 2, 3, 0, 0, 8, 12);
      MT12_ERR(EXEC(a, i), mode1 == rnd32_0 ? Error::ok : Error::unsupported_number);
      if (mode1 == rnd32_0) {
        MT12_CHECK(a.r[2] == (v + 0x00800000u) && a.r[3] == 0u && a.status.az && a.status.an == (v >> 31 != 0u));
        MT12_CHECK(a.status.af && !a.status.av && none(a.unknown));
      }
      a = m;
      a.r[8] = v; a.r[12] = v;
      MT12_ERR(EXEC(a, mf(Op::mf_mul_addsub, 1, 2, 3, 0, 4, 8, 12)), mode1 == rnd32_0 ? Error::ok : Error::unsupported_number);
      if (mode1 == rnd32_0) MT12_CHECK(a.r[1] == 0x40c00000u && a.r[3] == 0u && a.status.az);
    }
    // x = -y: a = +0, s = 2x.
    a = m;
    Instruction i = mf(Op::addsub_f32, 0, 2, 3, 0, 0, 8, 12);
    MT12_ERR(EXEC(a, i), mode1 == rnd32_0 ? Error::ok : Error::unsupported_number);
    if (mode1 == rnd32_0) MT12_CHECK(a.r[2] == 0u && a.r[3] == 0x40000000u && a.status.az && !a.status.an);
    // +0 and +0: both parts zero.
    a = m;
    a.r[8] = a.r[12] = 0u;
    MT12_ERR(EXEC(a, i), mode1 == rnd32_0 ? Error::ok : Error::unsupported_number);
    if (mode1 == rnd32_0) MT12_CHECK(a.r[2] == 0u && a.r[3] == 0u && a.status.az && !a.status.an);
  }
}

void l7() {
  for (const std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    for (const auto& [x, y] : {std::pair{0u, 0xbf800000u}, std::pair{0xc0a00000u, 0u}, std::pair{0u, 0xff7fffffu}}) {
      Status st{};
      st.mn = false; st.mv = st.mu = st.mi = true; st.mvs = st.mus = true;
      const Out o = f2(Op::mul_f32, x, 0, y, 0, mode1, st);
      if (mode1 == rnd32_1) {
        MT12_ERR(o.e, Error::unsupported_number);
        continue;
      }
      MT12_ERR(o.e, Error::ok);
      Status w{}, wu{};
      w.mvs = w.mus = true;
      wu.mn = true;
      MT12_CHECK(o.m.r[3] == 0x80000000u && o.m.x[3] == 0u && o.m.status == w && o.m.unknown == wu);
      // -0 is outside N0_40: a later float consumer still rejects it.
      Machine m = o.m;
      MT12_ERR(EXEC(m, op3(Op::add_f32, 4, 3, 1)), Error::unsupported_number);
      MT12_ERR(EXEC(m, op3(Op::mul_f32, 4, 3, 1)), Error::unsupported_number);  // 5 x (-0) style
      MT12_ERR(EXEC(m, op3(Op::pass_f32, 4, 3, 0)), Error::unsupported_number);
      MT12_ERR(EXEC(m, op3(Op::fix_f32, 4, 3, 0)), Error::unsupported_number);
      // A later known MUL write absorbs mn.
      m.r[5] = 0x3f800000u;
      MT12_ERR(EXEC(m, op3(Op::mul_f32, 4, 5, 5)), Error::ok);
      MT12_CHECK(none(m.unknown) && !m.status.mn);
    }
    // +0 products stay in the v0.11 domain, mn = 0 known.
    const Out o = f2(Op::mul_f32, 0u, 0, 0x3f800000u, 0, mode1);
    MT12_CHECK(o.e == Error::ok && o.m.r[3] == 0u && !o.m.status.mn && none(o.m.unknown));
    MT12_ERR(f2(Op::mul_f32, 0x40a00000u, 0, 0x80000000u, 0, mode1).e, Error::unsupported_number);  // 5 x (-0)
  }
  // Multiplier part: -0 written to rn (rn != ra), mn unknown, ALU flags known.
  Machine m = machine(rnd32_0);
  m.r[0] = 0u; m.r[4] = 0xbf800000u; m.r[8] = 0x3f800000u; m.r[12] = 0x3f800000u;
  MT12_ERR(EXEC(m, mf(Op::mf_mul_add, 1, 2, 0, 0, 4, 8, 12)), Error::ok);
  MT12_CHECK(m.r[1] == 0x80000000u && m.r[2] == 0x40000000u && m.unknown.mn && !m.unknown.az);
  Machine k = machine(rnd32_1);
  k.r = m.r;
  k.r[1] = 0x1001u;
  MT12_ERR(EXEC(k, mf(Op::mf_mul_add, 1, 2, 0, 0, 4, 8, 12)), Error::unsupported_number);
}

void l8() {
  // OBS t3_prec: rn = ra, xm * ym, xa + ya -> the sum; c_sum / negzero / ovf.
  const std::uint32_t big = 0x7e967699u;
  struct Case { Op op; unsigned rn, ra, rs; };
  const Case cases[] = {{Op::mf_mul_add, 9, 9, 0},     {Op::mf_mul_sub, 9, 9, 0},
                        {Op::mf_mul_addsub, 9, 9, 10}, {Op::mf_mul_addsub, 10, 9, 10}};
  for (const Case& c : cases) {
    Machine m = machine(rnd32_0);
    m.r[0] = big; m.r[4] = big; m.r[8] = 0x3f800000u; m.r[12] = 0x3f800000u;
    if (c.op != Op::mf_mul_sub) m.r[12] = 0x3f800000u;
    const Instruction i = mf(c.op, c.rn, c.ra, c.rs, 0, 4, 8, 12);
    // Discarded (rn = ra or rn = rs): mn mv mu mi unknown, mvs mus mis unknown unless 1, mos unchanged.
    Machine a = m;
    a.status.mos = true; a.status.mvs = true; a.status.mn = true;
    MT12_ERR(EXEC(a, i), Error::ok);
    const bool dual = c.op == Op::mf_mul_addsub;
    const std::uint32_t sum = c.op == Op::mf_mul_sub ? 0u : 0x40000000u;
    MT12_CHECK(a.r[c.ra] == sum);
    if (dual) MT12_CHECK(a.r[c.rs] == 0u);
    Status wu{};
    wu.mn = wu.mv = wu.mu = wu.mi = true;
    wu.mus = wu.mis = true;
    MT12_CHECK(a.unknown == wu);
    MT12_CHECK(a.status.mos && a.status.mvs && !a.status.mn && a.status.af);
    MT12_CHECK(a.status.az == (c.op == Op::mf_mul_sub || dual));
    // Under RND32 = 1: still rejected.
    a = m;
    a.mode1 = rnd32_1;
    MT12_ERR(EXEC(a, i), Error::unsupported_number);
    // rn != ra (and != rs): the overflowing product is not discarded: rejected.
    a = m;
    Instruction j = i;
    j.rn = 1;
    MT12_ERR(EXEC(a, j), Error::unsupported_number);
    // A tiny product (rule 3) and a non-N0 operand are not lifted, even when discarded.
    a = m;
    a.r[0] = 0x00800000u; a.r[4] = 0x3f000000u;  // 2^-127
    MT12_ERR(EXEC(a, i), Error::unsupported_number);
    a = m;
    a.r[0] = 0x80000000u;  // -0 operand
    MT12_ERR(EXEC(a, i), Error::unsupported_number);
    a = m;
    a.r[0] = 0x7f800000u;  // infinity
    MT12_ERR(EXEC(a, i), Error::unsupported_number);
    // The largest finite product is in the v0.11 domain (known flags).
    a = m;
    a.r[0] = 0x5f7fffffu; a.r[4] = 0x5f800000u;  // (2 - 2^-23) * 2^63 * 2^64
    MT12_ERR(EXEC(a, i), Error::ok);
    MT12_CHECK(none(a.unknown));
    // A discarded -0 product is L7: mn unknown, mv mu mi 0 known, stickies unchanged.
    a = m;
    a.r[0] = 0u; a.r[4] = 0xbf800000u;
    a.status.mv = true;
    MT12_ERR(EXEC(a, i), Error::ok);
    Status nu{};
    nu.mn = true;
    MT12_CHECK(a.unknown == nu && !a.status.mv && !a.status.mvs && a.r[c.ra] == sum);
    // ALU part out of domain: still rejected.
    a = m;
    a.r[8] = 0x80000000u;
    MT12_ERR(EXEC(a, i), Error::unsupported_number);
  }
  // OBS t3_prec rows (all three give the sum 2.0 in rn = ra).
  for (const auto& [xm, ym] : {std::pair{0x40000000u, 0x40400000u}, std::pair{0xbf800000u, 0u}, std::pair{big, big}}) {
    Machine m = machine(lab::v12::mode1_pulsar2);
    m.r[0] = xm; m.r[4] = ym; m.r[8] = 0x3f800000u; m.r[12] = 0x3f800000u;
    MT12_ERR(EXEC(m, mf(Op::mf_mul_add, 9, 9, 0, 0, 4, 8, 12)), Error::ok);
    MT12_CHECK(m.r[9] == 0x40000000u);
  }
}

// ---- L9 / L10 -------------------------------------------------------------------------
Machine dag_machine(std::uint32_t i, std::uint32_t mreg_value, std::uint32_t l, std::uint32_t b, unsigned k = 1) {
  Machine m = machine();
  m.i[k] = i; m.m[2] = mreg_value; m.l[k] = l; m.b[k] = b;
  m.regions.push_back({0x1000u, 0x10ffu, true, true});
  for (std::uint32_t a = 0x1000u; a < 0x1010u; ++a) m.dm[a] = 0x100u + a;
  return m;
}
Instruction post3(bool load, unsigned k = 1) {
  Instruction i; i.op = load ? Op::dm_load_post : Op::dm_store_post; i.rn = 5; i.ireg = k; i.mreg = 2;
  return i;
}
Instruction post6(bool load, std::uint32_t imm, unsigned k = 1) {
  Instruction i; i.op = load ? Op::dm_load_post6 : Op::dm_store_post6; i.rn = 5; i.ireg = k; i.imm = imm;
  return i;
}
void l9_l10() {
  for (const bool load : {true, false}) {
    // L9: M = L -> I' = I, access at I (OBS HV-circ m_eq_l).
    for (const std::uint32_t i : {0x1000u, 0x1001u, 0x1003u}) {
      Machine m = dag_machine(i, 4u, 4u, 0x1000u);
      m.r[5] = 0xabcdu;
      MT12_ERR(EXEC(m, post3(load)), Error::ok);
      MT12_CHECK(m.i[1] == i);
      MT12_CHECK(load ? m.r[5] == 0x100u + i : m.dm[i] == 0xabcdu);
      MT12_CHECK(none(m.unknown) && m.status == Status{});
    }
    // |M| < L as v0.11; M = -L and |M| > L still unsupported_state.
    {
      Machine m = dag_machine(0x1001u, 3u, 4u, 0x1000u);
      MT12_ERR(EXEC(m, post3(load)), Error::ok);
      MT12_CHECK(m.i[1] == 0x1000u);
      m = dag_machine(0x1001u, 0xfffffffcu, 4u, 0x1000u);
      MT12_ERR(EXEC(m, post3(load)), Error::unsupported_state);
      m = dag_machine(0x1001u, 5u, 4u, 0x1000u);
      MT12_ERR(EXEC(m, post3(load)), Error::unsupported_state);
      m = dag_machine(0x1000u, 1u, 1u, 0x1000u);  // L = 1, M = 1 = L
      MT12_ERR(EXEC(m, post3(load)), Error::ok);
      MT12_CHECK(m.i[1] == 0x1000u);
      m = dag_machine(0x1000u, 0xffffffffu, 1u, 0x1000u);  // M = -1 = -L
      MT12_ERR(EXEC(m, post3(load)), Error::unsupported_state);
      // The other Type 3 requirements stand (I outside [B, B + L)).
      m = dag_machine(0x1004u, 4u, 4u, 0x1000u);
      MT12_ERR(EXEC(m, post3(load)), Error::unsupported_state);
      // I7 still unsupported_state.
      m = dag_machine(0x1001u, 4u, 4u, 0x1000u, 7);
      MT12_ERR(EXEC(m, post3(load, 7)), Error::unsupported_state);
      // bad_address after the domain: the access at I.
      m = dag_machine(0x1001u, 4u, 4u, 0x1000u);
      m.regions.clear();
      MT12_ERR(EXEC(m, post3(load)), Error::bad_address);
    }
    // L10: Type 4 circular (OBS HV-imm6wrap: +1, -1, +3 with L = 4).
    struct C { std::uint32_t i, imm, want; };
    const C cs[] = {{0x1003u, 1u, 0x1000u}, {0x1000u, 0x3fu, 0x1003u}, {0x1001u, 3u, 0x1000u},
                    {0x1002u, 0x3du, 0x1003u}, {0x1001u, 0u, 0x1001u}, {0x1001u, 1u, 0x1002u}};
    for (const C& c : cs) {
      Machine m = dag_machine(c.i, 0u, 4u, 0x1000u);
      m.r[5] = 0x5555u;
      MT12_ERR(EXEC(m, post6(load, c.imm)), Error::ok);
      MT12_CHECK(m.i[1] == c.want);
      MT12_CHECK(load ? m.r[5] == 0x100u + c.i : m.dm[c.i] == 0x5555u);
    }
    {
      // |M| = L (also M = L for Type 4) and |M| > L, I outside, I7: unsupported_state.
      for (const std::uint32_t imm : {4u, 0x3cu, 5u, 0x20u}) {
        Machine m = dag_machine(0x1001u, 0u, 4u, 0x1000u);
        MT12_ERR(EXEC(m, post6(load, imm)), Error::unsupported_state);
      }
      Machine m = dag_machine(0x0fffu, 0u, 4u, 0x1000u);
      MT12_ERR(EXEC(m, post6(load, 1u)), Error::unsupported_state);
      m = dag_machine(0xffffffffu, 0u, 2u, 0xffffffffu);  // B + L > 2^32
      MT12_ERR(EXEC(m, post6(load, 1u)), Error::unsupported_state);
      m = dag_machine(0x1001u, 0u, 0x80000000u, 0x1000u);  // L > 2^31 - 1
      MT12_ERR(EXEC(m, post6(load, 1u)), Error::unsupported_state);
      m = dag_machine(0x1001u, 0u, 4u, 0x1000u, 7);
      MT12_ERR(EXEC(m, post6(load, 1u, 7)), Error::unsupported_state);
      // L = 0: linear as before.
      m = dag_machine(0x100fu, 0u, 0u, 0x1000u);
      MT12_ERR(EXEC(m, post6(load, 1u)), Error::ok);
      MT12_CHECK(m.i[1] == 0x1010u);
      // Large L with a short wrap: I = B + L - 1, +31.
      m = dag_machine(0x100fu, 0u, 32u, 0x0ff0u);
      MT12_ERR(EXEC(m, post6(load, 31u)), Error::ok);
      MT12_CHECK(m.i[1] == 0x100fu + 31u - 32u);
    }
  }
}

// ---- step() path (decode = lab::v11::decode, stub words) and a cop ---------------------
void via_step() {
  Machine m = machine();
  m.r[1] = 0xffffffffu; m.r[2] = 40u;
  m.pm[0x100] = stub11::word(op3(Op::lshift_r, 3, 1, 2));
  m.pm[0x101] = stub11::word(op3(Op::lshift_r, 4, 1, 1));  // n = -1: sv known 0
  m.pc = 0x100;
  const RunResult r = lab::v12::run(m, 0x102, 10);
  MT12_ERR(r.error, Error::ok);
  MT12_CHECK(r.steps == 2u && m.r[3] == 0u && m.r[4] == 0x7fffffffu && none(m.unknown) && !m.status.sv);
  // As the cop of a Type 9 jump: the lifted shifter runs and sv is unknown.
  Machine c = machine();
  c.pc = 0x200;
  c.r[1] = 0xffffffffu; c.r[2] = 32u;
  Instruction j; j.op = Op::jump_pc6; j.imm = 5u; j.cop = Op::lshift_r; j.rn = 3; j.rx = 1; j.ry = 2;
  MT12_ERR(EXEC(c, j), Error::ok);
  MT12_CHECK(c.pc == 0x205u && c.r[3] == 0u && c.unknown.sv && c.status.sz);
  // As the cop with RND32 = 1 / a rejected lifted case: the branch is not taken.
  Machine d = machine(rnd32_1);
  d.pc = 0x200;
  d.r[1] = 0u; d.r[2] = 0xbf800000u;
  j.cop = Op::mul_f32;
  MT12_ERR(EXEC(d, j), Error::unsupported_number);
  d.mode1 = rnd32_0;
  MT12_ERR(EXEC(d, j), Error::ok);
  MT12_CHECK(d.pc == 0x205u && d.r[3] == 0x80000000u && d.unknown.mn);
}

}  // namespace

int main() {
  l1();
  l2();
  l3();
  l4_l5();
  l6();
  l7();
  l8();
  l9_l10();
  via_step();
  return finish("machine.v12.lifted");
}
