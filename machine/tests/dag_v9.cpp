// machine.v9.dag: hand-derived DOMAIN_V9 cases for the D-029 DAG1 moves.
// Every expected Machine is the input with the documented edits applied by
// hand, compared whole (so nothing else may change, status included).
// Pages: UM = User's Manual rev 2.0, TR = Technical Reference rev 2.0.
#include "check_v9.hpp"

using namespace mt9;

namespace {

// Run ins on m; on ok, the result must equal want; on error, m must be unchanged.
void expect(const Machine& m, const Instruction& ins, Error e, const Machine& want, unsigned line) {
  Machine got = m;
  const Error g = exec_atomic(got, ins, line);
  if (g != e) {
    std::fprintf(stderr, "FAIL line %u: got %s want %s\n", line, name(g), name(e));
    ++failures;
    return;
  }
  if (e == Error::ok && !(got == want)) {
    std::fprintf(stderr, "FAIL line %u: wrong machine (i=%08x..)\n", line, got.i[ins.ireg]);
    ++failures;
  }
}
#define EXPECT(m, ins, e, want) expect((m), (ins), (e), (want), __LINE__)
#define REJECT(m, ins, e) expect((m), (ins), (e), (m), __LINE__)

constexpr std::uint32_t u(std::int64_t v) { return static_cast<std::uint32_t>(v); }

// A postmodify through ireg a with L, B, I and the modify value given; returns
// the expected machine for a load into rn from address I (I updated to inew).
struct Post {
  Machine m, want;
};
Post post_load(unsigned a, std::uint32_t b, std::uint32_t l, std::uint32_t i, std::uint32_t mval,
               unsigned mreg, std::uint32_t inew, unsigned rn) {
  Post p;
  p.m = sentinel_machine();
  p.m.b[a] = b; p.m.l[a] = l; p.m.i[a] = i; p.m.m[mreg] = mval;
  if (p.m.dm.count(i) == 0u) p.m.dm[i] = 0xd0000000u ^ i;
  p.m.regions.push_back({i, i, true, true});
  p.want = p.m;
  p.want.r[rn] = p.m.dm.at(i);
  p.want.i[a] = inew;
  return p;
}

void type3_linear() {
  // TR p. A-33: postmodify (I, M order) updates I; premodify (M, I) does not.
  // UM p. 4-7 Figure 4-3; L = 0 disables the circular buffer (UM p. 4-11).
  {
    Post p = post_load(0, 0u, 0u, 0x5000u, 5u, 1, 0x5005u, 0);
    EXPECT(p.m, t3(Op::dm_load_post, 0, 0, 1), Error::ok, p.want);
  }
  {
    Post p = post_load(3, 0x12345u, 0u, 0x5010u, 0xffffffffu, 6, 0x500fu, 15);  // M = -1, B ignored at L = 0
    EXPECT(p.m, t3(Op::dm_load_post, 15, 3, 6), Error::ok, p.want);
  }
  {  // linear wrap mod 2^32 (DOMAIN_V9 §3): I = 2^32 - 1, M = 1 -> I' = 0
    Post p = post_load(2, 0u, 0u, 0xffffffffu, 1u, 2, 0u, 4);
    EXPECT(p.m, t3(Op::dm_load_post, 4, 2, 2), Error::ok, p.want);
  }
  {  // I = 0, M = -1 -> I' = 2^32 - 1; M = INT_MIN at L = 0 is fine
    Post p = post_load(5, 0u, 0u, 0u, 0xffffffffu, 0, 0xffffffffu, 9);
    EXPECT(p.m, t3(Op::dm_load_post, 9, 5, 0), Error::ok, p.want);
    Post q = post_load(5, 0u, 0u, 0x10u, 0x80000000u, 0, 0x80000010u, 9);
    EXPECT(q.m, t3(Op::dm_load_post, 9, 5, 0), Error::ok, q.want);
  }
  {  // store, postmodify: DM(I1, M2) = R3
    Machine m = sentinel_machine();
    m.i[1] = 0x7004u; m.m[2] = 8u;
    Machine w = m;
    w.dm[0x7004u] = m.r[3];
    w.i[1] = 0x700cu;
    EXPECT(m, t3(Op::dm_store_post, 3, 1, 2), Error::ok, w);
  }
  {  // premodify load R1 = DM(M1, I0): A = I + M, I unchanged
    Machine m = sentinel_machine();
    m.i[0] = 0x5000u; m.m[1] = 0x20u;
    Machine w = m;
    w.r[1] = m.dm.at(0x5020u);
    EXPECT(m, t3(Op::dm_load_pre, 1, 0, 1), Error::ok, w);
  }
  {  // premodify store with negative M
    Machine m = sentinel_machine();
    m.i[4] = 0x6010u; m.m[7] = u(-0x1000);
    Machine w = m;
    w.dm[0x5010u] = m.r[8];
    EXPECT(m, t3(Op::dm_store_pre, 8, 4, 7), Error::ok, w);
  }
  {  // premodify wraps mod 2^32: 0xffffff10 + 0x100 = 0x10
    Machine m = sentinel_machine();
    m.i[6] = 0xffffff10u; m.m[3] = 0x100u;
    m.dm[0x10u] = 0x01020304u;
    Machine w = m;
    w.r[2] = 0x01020304u;
    EXPECT(m, t3(Op::dm_load_pre, 2, 6, 3), Error::ok, w);
  }
  {  // UM p. 4-6: premodify ignores L and B ("always linear"), even far outside the buffer,
     // and through I7 (only postmodify through I7 is excluded)
    for (unsigned a : {0u, 7u}) {
      Machine m = sentinel_machine();
      m.i[a] = 0x5000u; m.l[a] = 4u; m.b[a] = 0x5000u; m.m[0] = 0x40u;
      Machine w = m;
      w.r[0] = m.dm.at(0x5040u);
      EXPECT(m, t3(Op::dm_load_pre, 0, a, 0), Error::ok, w);
      // also with I outside [B, B + L) and L > 2^31 - 1
      m.l[a] = 0xffffffffu; m.b[a] = 0x9000u;
      w = m;
      w.dm[0x5040u] = m.r[0];
      EXPECT(m, t3(Op::dm_store_pre, 0, a, 0), Error::ok, w);
    }
  }
}

void type4() {
  // TR p. A-36: DATA is a 6-bit two's-complement modify value.
  const std::int64_t ds[] = {0, 1, 31, -32, -1, 17};
  for (std::int64_t d : ds) {
    Post p = post_load(1, 0x777u, 0u, 0x5080u, 0u, 0, u(0x5080 + d), 5);
    EXPECT(p.m, t4(Op::dm_load_post6, 5, 1, d), Error::ok, p.want);
    Machine m = sentinel_machine();
    m.i[2] = 0x7040u;
    Machine w = m;
    w.dm[0x7040u] = m.r[6];
    w.i[2] = u(0x7040 + d);
    EXPECT(m, t4(Op::dm_store_post6, 6, 2, d), Error::ok, w);
    // premodify
    m = sentinel_machine();
    m.i[3] = 0x5040u;
    w = m;
    w.r[7] = m.dm.at(u(0x5040 + d));
    EXPECT(m, t4(Op::dm_load_pre6, 7, 3, d), Error::ok, w);
    // premodify with L != 0 is fine (UM p. 4-6), incl. I7
    m.l[7] = 4u; m.b[7] = 0x5040u; m.i[7] = 0x5043u;
    w = m;
    w.dm[u(0x5043 + d)] = m.r[11];
    EXPECT(m, t4(Op::dm_store_pre6, 11, 7, d), Error::ok, w);
  }
  {  // raw field 0x20 is -32: postmodify from 0x10 wraps to 0xfffffff0
    Machine m = sentinel_machine();
    m.i[0] = 0x10u;
    m.dm[0x10u] = 0x55aa55aau;
    Machine w = m;
    w.r[0] = m.dm.at(0x10u);
    w.i[0] = 0xfffffff0u;
    Instruction ins = t4(Op::dm_load_post6, 0, 0, 0);
    ins.imm = 0x20u;
    EXPECT(m, ins, Error::ok, w);
  }
  {  // Type 4 postmodify with L != 0 -> unsupported_state (A9-2, HV-imm6wrap), even d = 0 / in-buffer
    Machine m = sentinel_machine();
    m.i[2] = 0x5020u; m.b[2] = 0x5020u; m.l[2] = 8u;
    REJECT(m, t4(Op::dm_load_post6, 0, 2, 1), Error::unsupported_state);
    REJECT(m, t4(Op::dm_load_post6, 0, 2, 0), Error::unsupported_state);
    REJECT(m, t4(Op::dm_store_post6, 0, 2, -1), Error::unsupported_state);
    m.l[2] = 1u;
    REJECT(m, t4(Op::dm_store_post6, 0, 2, 0), Error::unsupported_state);
    // ... and it comes before bad_address
    m.i[2] = 0x9000u;
    REJECT(m, t4(Op::dm_load_post6, 0, 2, 0), Error::unsupported_state);
  }
}

void type15() {
  // DOMAIN_V9 §3: Type 15 is premodify, L and B ignored; v0.2's L != 0 rejection is gone.
  Machine m = sentinel_machine();
  m.i[3] = 0x5000u; m.l[3] = 2u; m.b[3] = 0x5000u;
  Machine w = m;
  w.r[2] = m.dm.at(0x5033u);
  EXPECT(m, mem(Op::dm_load, 2, 0x33u, 3), Error::ok, w);
  w = m;
  w.dm[0x5033u] = m.r[2];
  EXPECT(m, mem(Op::dm_store, 2, 0x33u, 3), Error::ok, w);
  m.l[7] = 0x80000000u; m.i[7] = 0x6000u;  // I7 and any L
  w = m;
  w.r[0] = m.dm.at(0x6001u);
  EXPECT(m, mem(Op::dm_load, 0, 1u, 7), Error::ok, w);
  m.i[7] = 0x6000u;
  REJECT(m, mem(Op::dm_store, 0, 1u, 7), Error::bad_address);  // read-only region
}

void circular() {
  // UM p. 4-10: M >= 0: I' = I + M if I + M < B + L, else I + M - L;
  //             M < 0:  I' = I + M if I + M >= B, else I + M + L.
  struct C { std::uint32_t b, l, i; std::int64_t m; std::uint32_t inew; };
  const C cs[] = {
      {0x5020u, 4u, 0x5023u, 1, 0x5020u},          // I = B + L - 1, M = +1 -> B
      {0x5020u, 4u, 0x5020u, -1, 0x5023u},         // I = B, M = -1 -> B + L - 1
      {0x5020u, 4u, 0x5021u, 3, 0x5020u},          // |M| = L - 1, wraps up
      {0x5020u, 4u, 0x5021u, -3, 0x5022u},         // |M| = L - 1, wraps down
      {0x5020u, 4u, 0x5020u, 3, 0x5023u},          // |M| = L - 1, no wrap
      {0x5020u, 4u, 0x5023u, -3, 0x5020u},         // |M| = L - 1, no wrap (I + M = B)
      {0x5020u, 4u, 0x5023u, 3, 0x5022u},          // I + M = B + 2L - 2
      {0x5020u, 4u, 0x5022u, 1, 0x5023u},          // I + M = B + L - 1, no wrap
      {0x5020u, 4u, 0x5022u, 2, 0x5020u},          // I + M = B + L exactly -> B
      {0x5020u, 4u, 0x5021u, -2, 0x5023u},         // I + M = B - 1 -> B + L - 1
      {0x5020u, 4u, 0x5022u, 0, 0x5022u},          // M = 0
      {0x5030u, 1u, 0x5030u, 0, 0x5030u},          // L = 1, M = 0
      {0xfffffffeu, 2u, 0xffffffffu, 1, 0xfffffffeu},   // B + L = 2^32, wrap at the top
      {0xfffffffeu, 2u, 0xfffffffeu, -1, 0xffffffffu},  // B + L = 2^32, wrap down
      {0xfffffffeu, 2u, 0xfffffffeu, 1, 0xffffffffu},   // B + L = 2^32, no wrap
      {0xffffff00u, 0x100u, 0xffffffffu, 0x80, 0xffffff7fu},
      {0xffffff00u, 0x100u, 0xffffff00u, -0xff, 0xffffff01u},
      {0u, 0x7fffffffu, 0u, 1, 1u},                 // L = 2^31 - 1 accepted
      {0u, 0x7fffffffu, 0x7ffffffeu, 1, 0u},
      {0u, 0x7fffffffu, 0u, -0x7ffffffe, 1u},       // |M| = L - 1 at the largest L
      {0x80000001u, 0x7fffffffu, 0xffffffffu, 0x7ffffffe, 0xfffffffeu},  // B + L = 2^32, largest L
      {0u, 2u, 0u, -1, 1u},                         // B = 0, wrap below 0 is exact (no mod 2^32)
  };
  for (const C& c : cs) {
    Post p = post_load(4, c.b, c.l, c.i, u(c.m), 2, c.inew, 3);
    EXPECT(p.m, t3(Op::dm_load_post, 3, 4, 2), Error::ok, p.want);
    Machine m = p.m;
    Machine w = m;
    w.dm[c.i] = m.r[12];
    w.i[4] = c.inew;
    EXPECT(m, t3(Op::dm_store_post, 12, 4, 2), Error::ok, w);
  }
  {  // UM p. 4-9 Figure 4-4: L = 11, B = 0, M = 4 visits 0 4 8 1 5 9 2 6 10 3 7, then 0 again
    Machine m = sentinel_machine();
    m.b[0] = 0u; m.l[0] = 11u; m.i[0] = 0u; m.m[0] = 4u;
    for (std::uint32_t a = 0; a < 11u; ++a) m.dm[a] = 100u + a;
    const std::uint32_t order[12] = {0, 4, 8, 1, 5, 9, 2, 6, 10, 3, 7, 0};
    for (unsigned k = 0; k < 12; ++k) {
      MT_CHECK(m.i[0] == order[k]);
      MT_ERR(exec_atomic(m, t3(Op::dm_load_post, 1, 0, 0), __LINE__), Error::ok);
      MT_CHECK(m.r[1] == 100u + order[k]);
    }
    // the same with M = -4 visits it backwards
    m.i[0] = 0u; m.m[0] = u(-4);
    const std::uint32_t back[4] = {0, 7, 3, 10};
    for (unsigned k = 0; k < 4; ++k) {
      MT_CHECK(m.i[0] == back[k]);
      MT_ERR(exec_atomic(m, t3(Op::dm_load_post, 1, 0, 0), __LINE__), Error::ok);
    }
  }
  // Rejections (DOMAIN_V9 §3, all unsupported_state, machine unchanged).
  struct R { std::uint32_t b, l, i, m; };
  const R rs[] = {
      {0u, 0x80000000u, 0u, 1u},            // L > 2^31 - 1 (UM p. 4-11)
      {0u, 0xffffffffu, 0u, 1u},
      {0xffffffffu, 2u, 0xffffffffu, 0u},   // B + L = 2^32 + 1
      {0x80000002u, 0x7fffffffu, 0xffffffffu, 0u},
      {0x5020u, 4u, 0x501fu, 1u},           // I < B
      {0x5020u, 4u, 0x5024u, u(-1)},        // I = B + L
      {0x5020u, 4u, 0u, 1u},                // I far below
      {0x5020u, 4u, 0x5020u, 4u},           // |M| = L
      {0x5020u, 4u, 0x5023u, u(-4)},        // |M| = L, negative
      {0x5020u, 4u, 0x5020u, 0x80000000u},  // M = INT_MIN
      {0u, 0x7fffffffu, 0u, 0x80000000u},   // |INT_MIN| = 2^31 > L
      {0u, 0x7fffffffu, 0u, 0x7fffffffu},   // |M| = L at the largest L
      {0x5030u, 1u, 0x5030u, 1u},           // L = 1, M = +1
      {0x5030u, 1u, 0x5030u, u(-1)},        // L = 1, M = -1
  };
  for (const R& r : rs) {
    Machine m = sentinel_machine();
    m.b[1] = r.b; m.l[1] = r.l; m.i[1] = r.i; m.m[5] = r.m;
    REJECT(m, t3(Op::dm_load_post, 0, 1, 5), Error::unsupported_state);
    REJECT(m, t3(Op::dm_store_post, 0, 1, 5), Error::unsupported_state);
  }
}

void i7_and_order() {
  // A9-4 / HV-cb7: every postmodify through I7 is unsupported_state, also linear (L = 0)
  // and also with M = 0 (UM p. 4-12: B7/I7/L7 drive the CB7I interrupt).
  Machine m = sentinel_machine();
  m.i[7] = 0x5000u; m.m[0] = 0u;
  REJECT(m, t3(Op::dm_load_post, 0, 7, 0), Error::unsupported_state);
  REJECT(m, t3(Op::dm_store_post, 0, 7, 0), Error::unsupported_state);
  REJECT(m, t4(Op::dm_load_post6, 0, 7, 1), Error::unsupported_state);
  REJECT(m, t4(Op::dm_store_post6, 0, 7, 0), Error::unsupported_state);
  m.l[7] = 4u; m.b[7] = 0x5000u;
  REJECT(m, t3(Op::dm_load_post, 0, 7, 0), Error::unsupported_state);
  m.i[7] = 0x9000u;  // and before bad_address
  REJECT(m, t3(Op::dm_load_post, 0, 7, 0), Error::unsupported_state);
  // I0-I6 postmodify with L = 0 are fine (checked above); I6 here:
  {
    Post p = post_load(6, 0u, 0u, 0x5000u, 1u, 7, 0x5001u, 0);
    EXPECT(p.m, t3(Op::dm_load_post, 0, 6, 7), Error::ok, p.want);
  }
  // bad_address (DOMAIN_V9 §3 "Access"): the I update does not happen either.
  m = sentinel_machine();
  m.i[0] = 0x5100u; m.m[0] = 1u;                                      // unmapped
  REJECT(m, t3(Op::dm_load_post, 0, 0, 0), Error::bad_address);
  REJECT(m, t3(Op::dm_store_post, 0, 0, 0), Error::bad_address);
  m.i[0] = 0x7000u;                                                    // write-only: load fails
  REJECT(m, t3(Op::dm_load_post, 0, 0, 0), Error::bad_address);
  REJECT(m, t4(Op::dm_load_post6, 0, 0, 3), Error::bad_address);
  m.i[0] = 0x6000u;                                                    // read-only: store fails
  REJECT(m, t3(Op::dm_store_post, 0, 0, 0), Error::bad_address);
  REJECT(m, t4(Op::dm_store_post6, 0, 0, 3), Error::bad_address);
  m.i[0] = 0x50ffu; m.dm.erase(0x50ffu);                               // uninitialised
  REJECT(m, t3(Op::dm_load_post, 0, 0, 0), Error::bad_address);
  REJECT(m, t4(Op::dm_load_pre6, 0, 0, 0), Error::bad_address);
  m.i[0] = 0x50feu; m.m[0] = 1u;                                       // premodify lands on it
  REJECT(m, t3(Op::dm_load_pre, 0, 0, 0), Error::bad_address);
  // circular in-domain with a bad address: bad_address, I unchanged
  m.b[0] = 0x50fcu; m.l[0] = 4u; m.i[0] = 0x50ffu;
  REJECT(m, t3(Op::dm_load_post, 0, 0, 0), Error::bad_address);

  // Error order (DOMAIN_V9 §4): unsupported > bad_register > unsupported_state > bad_address.
  m = sentinel_machine();
  m.i[7] = 0x9000u;
  REJECT(m, t3(Op::dm_load_post, 16, 7, 0), Error::bad_register);
  REJECT(m, t3(Op::dm_load_post, 0, 8, 0), Error::bad_register);
  REJECT(m, t3(Op::dm_load_post, 0, 0, 8), Error::bad_register);
  REJECT(m, t3(Op::dm_store_pre, 0, 0, 99), Error::bad_register);
  REJECT(m, t4(Op::dm_load_pre6, 16, 0, 0), Error::bad_register);
  REJECT(m, t4(Op::dm_store_post6, 0, 8, 0), Error::bad_register);
  {
    Instruction i = t3(Op::dm_load_post, 16, 7, 0);
    i.cond = Cond::eq;
    REJECT(m, i, Error::unsupported);  // A9-6: COND != TRUE
    i = t4(Op::dm_load_post6, 16, 7, 0);
    i.imm = 64u;
    REJECT(m, i, Error::unsupported);  // raw 6-bit field
    i.imm = 0xffffffffu;
    REJECT(m, i, Error::unsupported);
    i = t3(Op::dm_store_post, 16, 8, 8); i.delayed = true;
    REJECT(m, i, Error::unsupported);
    i = t3(Op::dm_store_post, 16, 8, 8); i.cop = Op::add_f32;
    REJECT(m, i, Error::unsupported);
    i = t3(Op::dm_store_post, 16, 8, 8); i.else_compute = true;
    REJECT(m, i, Error::unsupported);
    i = t3(Op::dm_store_post, 16, 8, 8); i.count = 1u;
    REJECT(m, i, Error::unsupported);
    i = t3(Op::dm_store_post, 16, 8, 8); i.dag = Dag::i;
    REJECT(m, i, Error::unsupported);
    i = mem(Op::dm_load, 0, 0u, 0); i.dag = Dag::b;  // dag on a v0.8 op too
    REJECT(m, i, Error::unsupported);
  }
  // Unused fields are ignored: mreg / imm on Type 4 / Type 3, rx/ry/ra.. everywhere.
  {
    Post p = post_load(2, 0u, 0u, 0x5000u, 3u, 1, 0x5003u, 4);
    Instruction i = t3(Op::dm_load_post, 4, 2, 1);
    i.imm = 0xdeadbeefu; i.rx = 99; i.ry = 77; i.ra = 55; i.rs = 44; i.rxa = 33; i.rya = 22;
    EXPECT(p.m, i, Error::ok, p.want);
    Machine w = p.m;
    w.r[4] = p.m.dm.at(0x5000u);
    w.i[2] = 0x5005u;
    i = t4(Op::dm_load_post6, 4, 2, 5);
    i.mreg = 99; i.rx = 99;
    EXPECT(p.m, i, Error::ok, w);
  }
}

void dag_loads() {
  // Type 17 (TR p. A-69): ureg = <data32>. UM p. 4-11: loading B also loads I;
  // loading I does not change B. L writes change only L (HYP, HV-lwrite).
  for (unsigned k = 0; k < 8; ++k) {
    const Machine m = sentinel_machine();
    Machine w = m;
    w.i[k] = 0x12345678u;
    EXPECT(m, dag(Op::dag_load_imm, Dag::i, k, 0x12345678u), Error::ok, w);
    w = m;
    w.m[k] = 0xfffffffcu;
    EXPECT(m, dag(Op::dag_load_imm, Dag::m, k, 0xfffffffcu), Error::ok, w);
    w = m;
    w.l[k] = 0x80000000u;  // any value may be loaded; the domain is checked at use
    EXPECT(m, dag(Op::dag_load_imm, Dag::l, k, 0x80000000u), Error::ok, w);
    w = m;
    w.b[k] = 0xc220u; w.i[k] = 0xc220u;
    EXPECT(m, dag(Op::dag_load_imm, Dag::b, k, 0xc220u), Error::ok, w);
  }
  // Type 14 (TR p. A-63): ureg = DM(<addr32>), DM(<addr32>) = ureg.
  for (Dag d : {Dag::i, Dag::m, Dag::l, Dag::b}) {
    Machine m = sentinel_machine();
    m.i[3] = 0x11u; m.m[3] = 0x22u; m.l[3] = 0x33u; m.b[3] = 0x44u;
    Machine w = m;
    const std::uint32_t v = m.dm.at(0x6010u);
    switch (d) {
      case Dag::i: w.i[3] = v; break;
      case Dag::m: w.m[3] = v; break;
      case Dag::l: w.l[3] = v; break;
      default: w.b[3] = v; w.i[3] = v; break;
    }
    EXPECT(m, dag(Op::dag_load_abs, d, 3, 0x6010u), Error::ok, w);
    w = m;
    w.dm[0x7008u] = d == Dag::i ? 0x11u : d == Dag::m ? 0x22u : d == Dag::l ? 0x33u : 0x44u;
    EXPECT(m, dag(Op::dag_store_abs, d, 3, 0x7008u), Error::ok, w);
    w = m;
    w.dm[0xffffffffu] = d == Dag::i ? 0x11u : d == Dag::m ? 0x22u : d == Dag::l ? 0x33u : 0x44u;
    EXPECT(m, dag(Op::dag_store_abs, d, 3, 0xffffffffu), Error::ok, w);
    // bad_address: unreadable, uninitialised, read-only store, unmapped
    REJECT(m, dag(Op::dag_load_abs, d, 3, 0x7008u), Error::bad_address);
    REJECT(m, dag(Op::dag_load_abs, d, 3, 0x8000u), Error::bad_address);
    m.dm.erase(0x50aau);
    REJECT(m, dag(Op::dag_load_abs, d, 3, 0x50aau), Error::bad_address);
    REJECT(m, dag(Op::dag_store_abs, d, 3, 0x6000u), Error::bad_address);
    REJECT(m, dag(Op::dag_store_abs, d, 3, 0x8000u), Error::bad_address);
    // bad_register before bad_address; unsupported before bad_register
    REJECT(m, dag(Op::dag_load_abs, d, 8, 0x8000u), Error::bad_register);
    REJECT(m, dag(Op::dag_load_imm, d, 99, 0u), Error::bad_register);
    Instruction i = dag(Op::dag_store_abs, d, 8, 0x8000u);
    i.cond = Cond::ne;
    REJECT(m, i, Error::unsupported);
  }
  const Machine m = sentinel_machine();
  REJECT(m, dag(Op::dag_load_imm, Dag::none, 0, 1u), Error::unsupported);
  REJECT(m, dag(Op::dag_load_abs, Dag::none, 9, 0x5000u), Error::unsupported);
  REJECT(m, dag(Op::dag_store_abs, static_cast<Dag>(5), 0, 0x5000u), Error::unsupported);
  REJECT(m, dag(Op::dag_load_imm, static_cast<Dag>(200), 0, 0u), Error::unsupported);
  // Unused fields of dag ops (rn, rx, mreg...) are ignored.
  Instruction i = dag(Op::dag_load_imm, Dag::m, 2, 7u);
  i.rn = 99; i.mreg = 42; i.rx = 31;
  Machine w = m;
  w.m[2] = 7u;
  EXPECT(m, i, Error::ok, w);
  // B then circular access through the freshly set up buffer (V9 kernel style).
  Machine c = sentinel_machine();
  MT_ERR(exec_atomic(c, dag(Op::dag_load_imm, Dag::b, 0, 0x5020u), __LINE__), Error::ok);
  MT_ERR(exec_atomic(c, dag(Op::dag_load_imm, Dag::l, 0, 4u), __LINE__), Error::ok);
  MT_ERR(exec_atomic(c, dag(Op::dag_load_imm, Dag::m, 0, 1u), __LINE__), Error::ok);
  MT_CHECK(c.i[0] == 0x5020u && c.b[0] == 0x5020u && c.l[0] == 4u);
  for (unsigned k = 0; k < 9; ++k) {
    MT_CHECK(c.i[0] == 0x5020u + (k % 4u));
    MT_ERR(exec_atomic(c, t3(Op::dm_store_post, 0, 0, 0), __LINE__), Error::ok);
  }
  // writing I does not change B
  MT_ERR(exec_atomic(c, dag(Op::dag_load_imm, Dag::i, 0, 0x5099u), __LINE__), Error::ok);
  MT_CHECK(c.b[0] == 0x5020u && c.i[0] == 0x5099u);
  // now I is outside the buffer: circular postmodify is out of domain
  REJECT(c, t3(Op::dm_store_post, 0, 0, 0), Error::unsupported_state);
}

}  // namespace

int main() {
  type3_linear();
  type4();
  type15();
  circular();
  i7_and_order();
  dag_loads();
  return finish("machine.v9.dag");
}
