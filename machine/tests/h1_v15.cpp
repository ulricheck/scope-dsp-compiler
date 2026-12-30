// machine.v15.h1: DOMAIN_V15 §1 (H1, the written overflowing product) for
// mul_f32 and the multiplier part of mf_mul_add / mf_mul_sub / mf_mul_addsub.
// Expected values come from the DOMAIN_V15 §1 table and hand derivation, not
// from the implementation:
//  - result +-Inf: r = sign | 0x7f800000, x = 0;
//  - mn = sign(a) xor sign(b), mv = 1, mu = mi = 0, mvs = 1, mos / mus / mis
//    unchanged (also when unknown), every other flag as v0.14 (ALU part of a
//    multifunction: 1 + 1, 1 - 1 by hand; mul_f32 leaves the ALU flags);
//  - every other register, memory, pc and stack unchanged.
// The OBS rows (1e38 x +-1e38, t4_mvw / t5_mvw / t5_mvx) and both sides of the
// DOMAIN_V12 L8 rule-4 boundary (operand pairs found and checked with exact
// rational arithmetic, see NOTES_V15.md) are run, and each case also through
// lab::v14 to confirm the unsupported_number (or the unchanged result) it
// replaces. Plus: RND32 = 1 stays unsupported_number; the same-destination
// multifunction stays G3; a later float read of the Inf register is
// unsupported_number, an integer read and a DM store see r; step() / run();
// a branch carrying the product as its compute. Never reads oracle files.
#include "check_v13.hpp"
#include "lab/contract_v14.hpp"
#include "lab/contract_v15.hpp"

#include <vector>

using namespace mt13;

namespace {

enum class K { zero, one, unk };
const char* kname(K k) { return k == K::zero ? "0" : k == K::one ? "1" : "unknown"; }
K state(const Machine& m, bool Status::* f) { return m.unknown.*f ? K::unk : (m.status.*f ? K::one : K::zero); }
void put(Machine& m, bool Status::* f, K k) { m.status.*f = k == K::one; m.unknown.*f = k == K::unk; }
constexpr K Z = K::zero, O = K::one, U = K::unk;

Error exec15(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v15::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  if (e == Error::ok && !canonical(m)) {
    std::fprintf(stderr, "FAIL line %u: result not canonical\n", line);
    ++failures;
  }
  return e;
}
#define EXEC15(m, ins) exec15((m), (ins), unsigned{__LINE__})

// F40 word from sign, biased exponent E and 32-bit significand S (bit 31 set).
constexpr std::uint64_t f40(bool neg, unsigned e, std::uint64_t s) {
  return (neg ? std::uint64_t{1} << 39 : 0u) | (std::uint64_t{e} << 31) | (s & 0x7fffffffu);
}
void set40(Machine& m, unsigned k, std::uint64_t w) {
  m.r[k] = static_cast<std::uint32_t>(w >> 8);
  m.x[k] = static_cast<std::uint8_t>(w & 0xffu);
}

constexpr std::uint32_t big = 0x7e967699u;  // 1e38 (float32), x = 0
constexpr std::uint32_t one = 0x3f800000u;
constexpr std::uint32_t pinf = 0x7f800000u, ninf = 0xff800000u;
constexpr std::uint32_t maxr = 0x7f7fffffu;  // largest finite F40: E = 254, S = 2^32 - 1 -> r 0x7f7fffff, x 0xff
constexpr std::uint8_t maxx = 0xffu;

const Op mops[] = {Op::mul_f32, Op::mf_mul_add, Op::mf_mul_sub, Op::mf_mul_addsub};
const char* opname(Op op) {
  return op == Op::mul_f32 ? "mul_f32" : op == Op::mf_mul_add ? "mf_mul_add" : op == Op::mf_mul_sub ? "mf_mul_sub"
                                                                                                    : "mf_mul_addsub";
}

// The product goes to R9 from R0 * R4; a multifunction's ALU part is R10 (and R11) from R8, R12 = 1.0, 1.0.
Instruction ins_for(Op op, unsigned rn = 9u) {
  if (op == Op::mul_f32) return op3(op, rn, 0, 4);
  return mf(op, rn, 10, 11, 0, 4, 8, 12);
}
Machine base(std::uint64_t a, std::uint64_t b, std::uint32_t mode1 = rnd32_0) {
  Machine m = machine(mode1);
  set40(m, 0, a);
  set40(m, 4, b);
  m.r[8] = one; m.r[12] = one;
  return m;
}

// Expected Machine after H1 from `before` (hand rules, DOMAIN_V15 §1).
Machine expect_h1(const Machine& before, Op op, bool neg) {
  Machine t = before;
  t.r[9] = neg ? ninf : pinf;
  t.x[9] = 0u;
  put(t, &Status::mn, neg ? O : Z);
  put(t, &Status::mv, O); put(t, &Status::mu, Z); put(t, &Status::mi, Z);
  put(t, &Status::mvs, O);  // mos, mus, mis: as before
  if (op != Op::mul_f32) {
    // ALU part as v0.14: 1 + 1 = 2.0; 1 - 1 = +0 (L6); dual: R10 = 2.0, R11 = +0, flags ORed.
    bool az = false;
    if (op == Op::mf_mul_sub) { t.r[10] = 0u; az = true; }
    else t.r[10] = 0x40000000u;
    t.x[10] = 0u;
    if (op == Op::mf_mul_addsub) { t.r[11] = 0u; t.x[11] = 0u; az = true; }
    put(t, &Status::az, az ? O : Z);
    put(t, &Status::an, Z);
    for (bool Status::* f : {&Status::av, &Status::ac, &Status::as, &Status::ai}) put(t, f, Z);
    put(t, &Status::af, O);
  }
  return t;
}

void diff(unsigned line, const char* what, const Machine& got, const Machine& want) {
  if (got == want) return;
  std::fprintf(stderr, "FAIL line %u: %s:", line, what);
  for (unsigned k = 0; k < 16; ++k)
    if (got.r[k] != want.r[k] || got.x[k] != want.x[k])
      std::fprintf(stderr, " R%u %08x.%02x want %08x.%02x", k, got.r[k], got.x[k], want.r[k], want.x[k]);
  for (unsigned k = 0; k < 22; ++k)
    if (state(got, fields[k]) != state(want, fields[k]))
      std::fprintf(stderr, " %s %s want %s", field_names[k], kname(state(got, fields[k])),
                   kname(state(want, fields[k])));
  std::fprintf(stderr, "\n");
  ++failures;
}

// One H1 case: v15 gives expect_h1, v14 gives unsupported_number and no change.
void h1(unsigned line, Op op, std::uint64_t a, std::uint64_t b, const Machine* preset = nullptr) {
  Machine m = preset ? *preset : base(a, b);
  if (preset) { set40(m, 0, a); set40(m, 4, b); }
  const bool neg = ((a ^ b) >> 39 & 1u) != 0u;
  const Machine before = m;
  const Instruction ins = ins_for(op);
  const Error e = exec15(m, ins, line);
  if (e != Error::ok) {
    std::fprintf(stderr, "FAIL line %u: %s %010llx * %010llx: %s want ok\n", line, opname(op),
                 static_cast<unsigned long long>(a), static_cast<unsigned long long>(b), name(e));
    ++failures;
    return;
  }
  diff(line, opname(op), m, expect_h1(before, op, neg));
  Machine v = before;
  const Error e14 = lab::v14::execute(v, ins);
  if (e14 != Error::unsupported_number || !(v == before)) {
    std::fprintf(stderr, "FAIL line %u: v14 %s %s want unsupported_number, unchanged\n", line, opname(op), name(e14));
    ++failures;
  }
}
#define H1(op, a, b) h1(__LINE__, (op), (a), (b))

// A finite product: v15 equals v14 exactly (both ok), and the product is `want` (40 bits) with mv = 0.
void finite(unsigned line, Op op, std::uint64_t a, std::uint64_t b, std::uint32_t wr, std::uint8_t wx) {
  Machine m = base(a, b);
  const Machine before = m;
  const Instruction ins = ins_for(op);
  const Error e = exec15(m, ins, line);
  Machine v = before;
  const Error e14 = lab::v14::execute(v, ins);
  const bool neg = ((a ^ b) >> 39 & 1u) != 0u;
  const std::uint32_t want_r = wr | (neg ? 0x80000000u : 0u);
  if (e != Error::ok || e14 != Error::ok || m.r[9] != want_r || m.x[9] != wx || state(m, &Status::mv) != Z ||
      state(m, &Status::mn) != (neg ? O : Z)) {
    std::fprintf(stderr, "FAIL line %u: finite %s: %s/%s r %08x.%02x want %08x.%02x\n", line, opname(op), name(e),
                 name(e14), m.r[9], m.x[9], want_r, wx);
    ++failures;
  }
  diff(line, "finite v15 == v14", m, v);
}

// ---- H1 rows and sticky bits -----------------------------------------------------------
void rows() {
  for (const Op op : mops) {
    for (int sign = 0; sign < 4; ++sign) {  // ++, +-, -+, --
      const bool sa = sign >= 2, sb = (sign & 1) != 0;
      const std::uint64_t a = std::uint64_t{(sa ? 0x80000000u : 0u) | big} << 8;
      const std::uint64_t b = std::uint64_t{(sb ? 0x80000000u : 0u) | big} << 8;
      // mvs, mus, mis, mos before: each 0, 1 or unknown (81); mn..mi known 0 or unknown; ALU flags varied.
      for (unsigned old = 0; old < 81; ++old) {
        for (const bool mul_unknown : {false, true}) {
          Machine m = base(a, b);
          bool Status::* const st[4] = {&Status::mvs, &Status::mus, &Status::mis, &Status::mos};
          unsigned v = old;
          for (bool Status::* f : st) { put(m, f, v % 3u == 0u ? Z : v % 3u == 1u ? O : U); v /= 3u; }
          if (mul_unknown) for (bool Status::* f : {&Status::mn, &Status::mv, &Status::mu, &Status::mi}) put(m, f, U);
          if (old % 2u == 0u) { put(m, &Status::az, O); put(m, &Status::av, U); put(m, &Status::aos, O); }
          if (old % 5u == 0u) { put(m, &Status::sv, U); put(m, &Status::ac, O); }
          h1(__LINE__, op, a, b, &m);
        }
      }
    }
  }
  // The recorded rows by name (DOMAIN_V15 §1, OBS): t5_mvw pos from STKY = 0 -> mvs = 1, mos still 0;
  // t5_mvx: F9 = F0 * F4 with 1e38 x 1e38 and 1e38 x -1e38 -> +Inf, -Inf.
  {
    Machine m = base(std::uint64_t{big} << 8, std::uint64_t{big} << 8);
    MT13_ERR(EXEC15(m, ins_for(Op::mf_mul_add)), Error::ok);
    MT13_CHECK(m.r[9] == pinf && m.x[9] == 0u && m.r[10] == 0x40000000u);  // F10 = 2.0 (OBS)
    MT13_CHECK(state(m, &Status::mvs) == O && state(m, &Status::mos) == Z && state(m, &Status::mus) == Z &&
               state(m, &Status::mis) == Z && state(m, &Status::mv) == O && state(m, &Status::mn) == Z);
    for (const std::uint32_t s : {0u, 0x80000000u}) {
      Machine k = base(std::uint64_t{big} << 8, std::uint64_t{s | big} << 8);
      MT13_ERR(EXEC15(k, ins_for(Op::mul_f32)), Error::ok);
      MT13_CHECK(k.r[9] == (s != 0u ? ninf : pinf) && k.x[9] == 0u);
      MT13_CHECK(state(k, &Status::mn) == (s != 0u ? O : Z) && state(k, &Status::mvs) == O);
    }
  }
}

// ---- the L8 rule-4 boundary ----------------------------------------------------------
// Pairs (NOTES_V15.md, checked with exact rationals; F40 = sign, E, S):
//  A  2^127 (254, 2^31) x (2 - 2^-31) (127, 2^32 - 1): exact, the largest finite;
//  B  (254, 0x80005a83) x (127, 0xffff4afa): rounds down to the largest finite (remainder below half);
//  C  (254, 0x80000001) x (127, 0xfffffffe): rounds up to 2^128 (remainder above half) -> overflow;
//  D  (254, 0xe0000000) x (127, 0x92492492): exact value (2^32 - 1 + 1/2) * 2^96, a tie with odd LSB -> 2^128;
//  E  2^127 x 2.0 (128, 2^31): exact 2^128 -> overflow;
//  F  (254, 2^32 - 1) x (127, 2^31 + 1): (2 + 2^-31 - 2^-62) * 2^127 -> overflow.
void boundary() {
  struct P { unsigned ea; std::uint64_t sa; unsigned eb; std::uint64_t sb; bool ovf; };
  const P ps[] = {{254, 0x80000000u, 127, 0xffffffffu, false}, {254, 0x80005a83u, 127, 0xffff4afau, false},
                  {254, 0x80000001u, 127, 0xfffffffeu, true},  {254, 0xe0000000u, 127, 0x92492492u, true},
                  {254, 0x80000000u, 128, 0x80000000u, true},  {254, 0xffffffffu, 127, 0x80000001u, true}};
  for (const Op op : mops)
    for (const P& p : ps)
      for (int sign = 0; sign < 4; ++sign) {
        const std::uint64_t a = f40(sign >= 2, p.ea, p.sa), b = f40((sign & 1) != 0, p.eb, p.sb);
        if (p.ovf) H1(op, a, b);
        else finite(__LINE__, op, a, b, maxr, maxx);
      }
  // Just inside the old domain and far from the bound: 1e19 x 1e19 stays finite and equal to v14.
  for (const Op op : mops) {
    Machine m = base(std::uint64_t{0x5f0ac723u} << 8, std::uint64_t{0xdf0ac723u} << 8);
    const Machine before = m;
    MT13_ERR(EXEC15(m, ins_for(op)), Error::ok);
    Machine v = before;
    MT13_ERR(lab::v14::execute(v, ins_for(op)), Error::ok);
    diff(__LINE__, "1e19 x -1e19", m, v);
  }
}

// ---- unchanged cases -----------------------------------------------------------------
void unchanged() {
  for (const Op op : mops) {
    // RND32 = 1: written and discarded overflowing products stay unsupported_number (v14 too).
    for (const std::uint32_t s : {0u, 0x80000000u}) {
      for (const unsigned rn : {9u, 10u}) {
        if (op == Op::mul_f32 && rn == 10u) continue;
        Machine m = base(std::uint64_t{big} << 8, std::uint64_t{s | big} << 8, rnd32_1);
        MT13_ERR(EXEC15(m, ins_for(op, rn)), Error::unsupported_number);
        Machine v = base(std::uint64_t{big} << 8, std::uint64_t{s | big} << 8, rnd32_1);
        MT13_ERR(lab::v14::execute(v, ins_for(op, rn)), Error::unsupported_number);
      }
    }
    if (op == Op::mul_f32) continue;
    // Same destination (rn = ra; rn = rs for mf_mul_addsub): G3, identical to v14.
    for (const unsigned rn : {10u, 11u}) {
      if (rn == 11u && op != Op::mf_mul_addsub) continue;
      for (const std::uint32_t s : {0u, 0x80000000u}) {
        Machine m = base(std::uint64_t{big} << 8, std::uint64_t{s | big} << 8);
        put(m, &Status::mus, U); put(m, &Status::mis, O);
        const Machine before = m;
        MT13_ERR(EXEC15(m, ins_for(op, rn)), Error::ok);
        Machine v = before;
        MT13_ERR(lab::v14::execute(v, ins_for(op, rn)), Error::ok);
        diff(__LINE__, "same destination == v14 (G3)", m, v);
        MT13_CHECK(m.r[rn] != pinf && m.r[rn] != ninf);  // the ALU value
        MT13_CHECK(state(m, &Status::mn) == (s != 0u ? O : Z) && state(m, &Status::mv) == O &&
                   state(m, &Status::mvs) == O && state(m, &Status::mus) == U && state(m, &Status::mis) == O);
      }
    }
    // rn equal to an ALU input (R8), not an ALU destination: written; the ALU reads the old R8 = 1.0.
    {
      Machine m = base(std::uint64_t{big} << 8, std::uint64_t{big} << 8);
      MT13_ERR(EXEC15(m, ins_for(op, 8u)), Error::ok);
      MT13_CHECK(m.r[8] == pinf && m.x[8] == 0u && m.r[10] == (op == Op::mf_mul_sub ? 0u : 0x40000000u));
    }
    // An ALU part outside the domain (a denormal operand) still rejects the whole instruction.
    {
      Machine m = base(std::uint64_t{big} << 8, std::uint64_t{big} << 8);
      m.r[12] = 0x00000001u;
      MT13_ERR(EXEC15(m, ins_for(op)), Error::unsupported_number);
    }
  }
  // Operands outside N0_40 (denormal, Inf) times a big operand: still unsupported_number.
  for (const Op op : mops) {
    for (const std::uint32_t bad : {0x00000001u, pinf, ninf}) {
      Machine m = base(std::uint64_t{bad} << 8, std::uint64_t{big} << 8);
      MT13_ERR(EXEC15(m, ins_for(op)), Error::unsupported_number);
    }
  }
  // A false condition: no change (as v14).
  {
    Machine m = base(std::uint64_t{big} << 8, std::uint64_t{big} << 8);
    const Machine before = m;  // az = 0 -> EQ false
    MT13_ERR(EXEC15(m, op3(Op::mul_f32, 9, 0, 4, Cond::eq)), Error::ok);
    MT13_CHECK(m == before);
    MT13_ERR(EXEC15(m, op3(Op::mul_f32, 9, 0, 4, Cond::ne)), Error::ok);
    MT13_CHECK(m.r[9] == pinf);
  }
}

// ---- consumers ------------------------------------------------------------------------
void consumers() {
  for (const std::uint32_t s : {0u, 0x80000000u}) {
    const std::uint32_t inf = s != 0u ? ninf : pinf;
    Machine m = base(std::uint64_t{big} << 8, std::uint64_t{s | big} << 8);
    MT13_ERR(EXEC15(m, ins_for(Op::mul_f32)), Error::ok);
    MT13_CHECK(m.r[9] == inf && m.x[9] == 0u);
    // Later float reads of R9: unsupported_number (and v14 says the same for an Inf operand).
    m.r[1] = one; m.x[1] = 0u;
    for (const Instruction& i : {op3(Op::add_f32, 2, 9, 1), op3(Op::sub_f32, 2, 1, 9), op3(Op::mul_f32, 2, 9, 1),
                                 op3(Op::pass_f32, 2, 9, 0), op3(Op::comp_f32, 0, 9, 1)}) {
      MT13_ERR(EXEC15(m, i), Error::unsupported_number);
      Machine v = m;
      MT13_ERR(lab::v14::execute(v, i), Error::unsupported_number);
    }
    {
      Machine k = m;
      k.r[8] = inf;  // the Inf as a multifunction ALU operand
      MT13_ERR(EXEC15(k, mf(Op::mf_mul_add, 3, 10, 11, 1, 5, 8, 12)), Error::unsupported_number);
      Machine j = m;
      j.r[0] = inf;  // and as a multiplier operand
      MT13_ERR(EXEC15(j, mf(Op::mf_mul_add, 3, 10, 11, 0, 5, 8, 12)), Error::unsupported_number);
    }
    // Integer read: R2 = R9 + R3 (R3 = 0) -> the bits of r.
    m.r[3] = 0u;
    MT13_ERR(EXEC15(m, op3(Op::add_i32, 2, 9, 3)), Error::ok);
    MT13_CHECK(m.r[2] == inf);
    // DM store of R9 writes r.
    m.regions.push_back({0x2000u, 0x20ffu, true, true});
    Instruction st;
    st.op = Op::dm_store_abs; st.rn = 9; st.imm = 0x2010u;
    MT13_ERR(EXEC15(m, st), Error::ok);
    MT13_CHECK(m.dm.count(0x2010u) == 1u && m.dm[0x2010u] == inf);
    // ... and a load of it back gives the same r with x = 0 (a later float read is still rejected).
    Instruction ld;
    ld.op = Op::dm_load_abs; ld.rn = 5; ld.imm = 0x2010u;
    MT13_ERR(EXEC15(m, ld), Error::ok);
    MT13_CHECK(m.r[5] == inf && m.x[5] == 0u);
  }
}

// ---- step(), run(), a branch compute ---------------------------------------------------
void sequencing() {
  for (const Op op : mops) {
    Machine m = base(std::uint64_t{0x80000000u | big} << 8, std::uint64_t{big} << 8);
    load(m, 0x40, {ins_for(op), nop()});
    m.pc = 0x40;
    const Machine before = m;
    MT13_ERR(lab::v15::step(m), Error::ok);
    Machine want = expect_h1(before, op, true);
    want.pc = 0x41;
    diff(__LINE__, "step", m, want);
    Machine v = before;
    MT13_ERR(lab::v14::step(v), Error::unsupported_number);
    MT13_CHECK(v == before);
    Machine r = before;
    const RunResult rr = lab::v15::run(r, 0x42, 10);
    MT13_CHECK(rr.error == Error::ok && rr.steps == 2u && r.r[9] == ninf);
    Machine r14 = before;
    const RunResult q = lab::v14::run(r14, 0x42, 10);
    MT13_CHECK(q.error == Error::unsupported_number && q.steps == 0u);
  }
  // jump_pc6 (+3) carrying R9 = R0 * R4: taken, the compute runs, then the jump.
  {
    Machine m = base(std::uint64_t{big} << 8, std::uint64_t{big} << 8);
    m.pc = 0x100;
    Instruction j;
    j.op = Op::jump_pc6; j.imm = 3u; j.cop = Op::mul_f32; j.rn = 9; j.rx = 0; j.ry = 4;
    const Machine before = m;
    MT13_ERR(EXEC15(m, j), Error::ok);
    MT13_CHECK(m.pc == 0x103u && m.r[9] == pinf && state(m, &Status::mvs) == O);
    Machine v = before;
    MT13_ERR(lab::v14::execute(v, j), Error::unsupported_number);
    // NOTES_V15.md R15-1: with the target out of range the error order (5 then 6) gives the position-6
    // unsupported_state once the product no longer fails at 5; v14 stopped at 5.
    Machine k = before;
    k.pc = 0u;
    j.imm = 0x3fu;  // -1 -> target -1
    MT13_ERR(EXEC15(k, j), Error::unsupported_state);
    Machine k14 = before;
    k14.pc = 0u;
    MT13_ERR(lab::v14::execute(k14, j), Error::unsupported_number);
  }
}

}  // namespace

int main() {
  rows();
  boundary();
  unchanged();
  consumers();
  sequencing();
  return finish("machine.v15.h1");
}
