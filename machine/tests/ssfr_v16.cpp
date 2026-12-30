// machine.v16.ssfr: DOMAIN_V16 §1 (S1). mul_ssfr with exclusions (b) and (c) lifted.
//  - the 22 T3 round 6 t6_ssfr rows (inputs: integration/studio_kit/t3r6/rows.tsv; card values:
//    HARDWARE-VALIDATION.md "T3 round 6" and the run's summary, results archive
//    sharc-lab-studio-results-20261230-205845, results/t3-20261230-205816/summary.txt, copied as data:
//    R and ASTAT MN / MV / MU; STKY 0x04000045 at entry and unchanged);
//  - an independent big-integer formula (floor division of the exact product by 2^31, round half to
//    even on the remainder; no M / T / F decomposition) over a dense grid of edge values and seeded
//    random pairs aimed at every DOMAIN_V2 region (in, a, b, c, b and c);
//  - flags: mn = R < 0, mv = mu = mi = 0 known, sticky and every other flag unchanged; atomicity;
//  - the same through a conditional compute, a branch compute and step() (stub13 word, v13 adapter).
// argv: seed count.
#include "check_v16.hpp"
#include "stub13.hpp"

#include <random>
#include <string>

using namespace mt16;

namespace {
std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

// ---- the independent reference ---------------------------------------------------------
struct Ref { bool ok; std::uint32_t r; };
Ref ref(std::uint32_t xb, std::uint32_t yb) {
  // The exact product of the two 1.31 values is p / 2^62; scaled to 1.31 it is p / 2^31 (|p| <= 2^62).
  const std::int64_t p = std::int64_t{static_cast<std::int32_t>(xb)} * std::int64_t{static_cast<std::int32_t>(yb)};
  const std::int64_t d = std::int64_t{1} << 31;
  std::int64_t q = p / d, rem = p % d;  // truncating; make it floor
  if (rem < 0) { rem += d; q -= 1; }
  const std::int64_t half = d / 2;
  if (rem > half || (rem == half && (q & 1) != 0)) q += 1;  // nearest, ties to even
  if (q > 0x7fffffffLL || q < -0x80000000LL) return {false, 0u};  // only -1 x -1
  return {true, static_cast<std::uint32_t>(static_cast<std::int32_t>(q))};
}
// DOMAIN_V2 regions (for coverage only): 0 in, 1 a, 2 b only, 3 c only, 4 b and c.
unsigned region(std::uint32_t xb, std::uint32_t yb) {
  if (xb == 0x80000000u && yb == 0x80000000u) return 1;
  const std::int64_t p = std::int64_t{static_cast<std::int32_t>(xb)} * static_cast<std::int32_t>(yb);
  const std::uint64_t m = static_cast<std::uint64_t>(p) * 2u;
  const std::uint32_t f = static_cast<std::uint32_t>(m), t = static_cast<std::uint32_t>(m >> 32);
  const bool b = f == 0x80000000u, c = (t == 0u || t == 0xffffffffu) && f != 0u;
  return b && c ? 4u : b ? 2u : c ? 3u : 0u;
}
std::uint64_t by_region[5] = {};

// The card's STKY at entry of every round 6 row: 0x04000045 = AUS, AOS, MOS (and a non-flag bit).
void card_sticky(Machine& m) {
  m.status.aus = true; m.status.aos = true; m.status.mos = true;
}

// One mul_ssfr through execute(): check the full result against the reference.
void check_one(std::uint32_t xv, std::uint32_t yv, bool random_state) {
  Machine m = machine(pick(2) ? mode1_pulsar2 : rnd32_0);
  Instruction ins = op3(Op::mul_ssfr, 2, 0, 1);
  if (random_state) {
    ins.rn = pick(16); ins.rx = pick(16); ins.ry = pick(16);
    for (bool Status::* f : fields) {
      const unsigned s = pick(3);
      m.status.*f = s == 1u;
      m.unknown.*f = s == 2u;
    }
    for (unsigned k = 0; k < 16; ++k) m.x[k] = static_cast<std::uint8_t>(pick(4) == 0 ? u32() : 0u);
  }
  if (ins.rx == ins.ry) yv = xv;
  m.r[ins.rx] = xv;
  m.r[ins.ry] = yv;
  ++by_region[region(xv, yv)];
  const Ref want = ref(xv, yv);
  const Machine before = m;
  const Error e = EXEC16(m, ins);
  if (!want.ok) {
    MT16_ERR(e, Error::unsupported_number);
    return;
  }
  Machine w = before;
  w.r[ins.rn] = want.r;
  w.x[ins.rn] = 0u;
  w.status.mn = (want.r & 0x80000000u) != 0u; w.unknown.mn = false;
  w.status.mv = false; w.unknown.mv = false;
  w.status.mu = false; w.unknown.mu = false;
  w.status.mi = false; w.unknown.mi = false;
  if (e != Error::ok || !(m == w)) {
    std::fprintf(stderr, "FAIL ssfr x %08x y %08x rn %u rx %u ry %u: %s r %08x want %08x\n", xv, yv, ins.rn, ins.rx,
                 ins.ry, name(e), m.r[ins.rn], want.r);
    ++failures;
  }
}

std::uint32_t edge() {
  switch (pick(9)) {
    case 0: return static_cast<std::uint32_t>(static_cast<int>(pick(601)) - 300);
    case 1: return 0x80000000u + pick(4);
    case 2: return 0x7fffffffu - pick(4);
    case 3: return (pick(2) ? 0u : 0x80000000u) ^ (1u << pick(31));
    case 4: return 0x40000000u + pick(9) - 4u;
    case 5: return 0xc0000000u + pick(9) - 4u;
    default: return u32();
  }
}
// A tie: x = 2^a u, y = 2^b v, u, v odd, a + b = 30 -> p = 2^30 * odd.
void tie_pair(std::uint32_t& x, std::uint32_t& y) {
  const unsigned a = pick(31), b = 30u - a;
  const std::uint32_t ulim = a == 0 ? 0x7fffffffu : (1u << (31u - a)) - 1u;
  const std::uint32_t vlim = b == 0 ? 0x7fffffffu : (1u << (31u - b)) - 1u;
  std::int64_t u = static_cast<std::int64_t>((u32() % ulim) | 1u), v = static_cast<std::int64_t>((u32() % vlim) | 1u);
  if (pick(4) == 0) u = v = 1;  // +-0.5 LSB: (b) and (c)
  if (pick(2)) u = -u;
  if (pick(2)) v = -v;
  x = static_cast<std::uint32_t>(static_cast<std::int32_t>(u * (std::int64_t{1} << a)));
  y = static_cast<std::uint32_t>(static_cast<std::int32_t>(v * (std::int64_t{1} << b)));
}
// Region (c): |x| < 2^a, |y| < 2^(31 - a), so |p| < 2^31 (T in {0, -1}).
void small_pair(std::uint32_t& x, std::uint32_t& y) {
  const unsigned a = 1u + pick(30);
  x = u32() >> (32u - a);
  y = u32() >> (a + 1u);
  if (pick(2)) x = 0u - x;
  if (pick(2)) y = 0u - y;
}

// ---- the 22 round 6 rows (t6_ssfr; t6_ssfrv has the same inputs and gave the same R) --------
struct Row { const char* label; std::uint32_t x, y; bool ok; std::uint32_t r; bool mn; };
constexpr Row card[22] = {
    {"ctl_zero", 0x00000000u, 0x12345678u, true, 0x00000000u, false},
    {"ctl_half", 0x40000000u, 0x40000000u, true, 0x20000000u, false},
    {"ctl_neg", 0xd0000000u, 0x40000000u, true, 0xe8000000u, true},
    {"ctl_rnd_up", 0xd0000000u, 0x00000003u, true, 0xffffffffu, true},
    {"ctl_rnd_dn", 0xd0000000u, 0x00000005u, true, 0xfffffffeu, true},
    {"c_neg_to0", 0xd0000000u, 0x00000001u, true, 0x00000000u, false},
    {"c_neg_to1", 0xd0000000u, 0x00000002u, true, 0xffffffffu, true},
    {"c_pos_to0", 0xd0000000u, 0xffffffffu, true, 0x00000000u, false},
    {"c_pos_to1", 0xd0000000u, 0xfffffffeu, true, 0x00000001u, false},
    {"c_tiny_pos", 0x00000001u, 0x00000001u, true, 0x00000000u, false},
    {"c_tiny_neg", 0x00000001u, 0xffffffffu, true, 0x00000000u, false},
    {"c_cv", 0x00010000u, 0x00007fffu, true, 0x00000001u, false},
    {"ctl_cv", 0x00010000u, 0x00008001u, true, 0x00000001u, false},
    {"b_p2_5", 0x40000000u, 0x00000005u, true, 0x00000002u, false},
    {"b_p3_5", 0x40000000u, 0x00000007u, true, 0x00000004u, false},
    {"b_m2_5", 0x40000000u, 0xfffffffbu, true, 0xfffffffeu, true},
    {"b_m3_5", 0x40000000u, 0xfffffff9u, true, 0xfffffffcu, true},
    {"bc_p0_5", 0x40000000u, 0x00000001u, true, 0x00000000u, false},
    {"bc_m0_5", 0x40000000u, 0xffffffffu, true, 0x00000000u, false},
    {"ctl_max", 0x80000000u, 0x80000001u, true, 0x7fffffffu, false},
    {"a_minmin", 0x80000000u, 0x80000000u, false, 0u, false},  // card: R = 0x80000000, MV = 1; (a) excluded
    {"ctl_half2", 0x40000000u, 0x40000000u, true, 0x20000000u, false},
};
constexpr unsigned card_region[22] = {0, 0, 0, 0, 0, 3, 3, 3, 3, 3, 3, 3, 0, 2, 2, 2, 2, 4, 4, 0, 1, 0};

void card_rows() {
  for (unsigned k = 0; k < 22; ++k) {
    const Row& c = card[k];
    MT16_CHECK(region(c.x, c.y) == card_region[k]);  // the rows.tsv label's region
    const Ref w = ref(c.x, c.y);
    MT16_CHECK(w.ok == c.ok && (!c.ok || w.r == c.r));  // the reference agrees with the card
    Machine m = machine(mode1_pulsar2);
    card_sticky(m);
    m.r[0] = c.x;
    m.r[1] = c.y;
    const Machine before = m;
    const Error e = EXEC16(m, op3(Op::mul_ssfr, 2, 0, 1));
    if (!c.ok) {
      MT16_ERR(e, Error::unsupported_number);
      MT16_CHECK(m == before);
      continue;
    }
    if (e != Error::ok || m.r[2] != c.r || m.x[2] != 0u || m.status.mn != c.mn || m.status.mv || m.status.mu ||
        m.status.mi || m.status.mus || m.status.mvs || !m.status.mos || !m.status.aus || !m.status.aos ||
        m.status.mis) {
      std::fprintf(stderr, "FAIL card row %s: %s r %08x want %08x mn %d\n", c.label, name(e), m.r[2], c.r,
                   m.status.mn ? 1 : 0);
      ++failures;
    }
    // The row as the second module (t6_ssfrv: an R1 = R0 * R1 form) gives the same R.
    Machine v = machine(mode1_pulsar2);
    v.r[0] = c.x; v.r[1] = c.y;
    MT16_ERR(EXEC16(v, op3(Op::mul_ssfr, 1, 0, 1)), Error::ok);
    MT16_CHECK(v.r[1] == c.r);
  }
}

// Conditional, branch compute and step() forms of a (b) / (c) product.
void forms() {
  const std::uint32_t xs[] = {0x40000000u, 0xd0000000u, 0x80000000u};
  const std::uint32_t ys[] = {0x00000005u, 0x00000002u, 0x80000000u};
  for (unsigned k = 0; k < 3; ++k) {
    const Ref w = ref(xs[k], ys[k]);
    // IF EQ (az known) and IF SZ / NOT SZ (sz known): true runs, false is a no-op.
    for (const Cond c : {Cond::eq, Cond::ne, Cond::sz, Cond::not_sz}) {
      Machine m = machine();
      m.r[0] = xs[k]; m.r[1] = ys[k];
      m.status.az = true; m.status.sz = true;
      const bool runs = c == Cond::eq || c == Cond::sz;
      const Machine before = m;
      const Error e = EXEC16(m, op3(Op::mul_ssfr, 2, 0, 1, c));
      if (!runs) { MT16_ERR(e, Error::ok); MT16_CHECK(m == before); continue; }
      MT16_ERR(e, w.ok ? Error::ok : Error::unsupported_number);
      MT16_CHECK(!w.ok || m.r[2] == w.r);
    }
    // jump_pc6 IF NOT SZ with the compute (B1), taken; and rts ELSE compute (cond false).
    {
      Machine m = machine();
      m.pc = 0x100u;
      m.r[0] = xs[k]; m.r[1] = ys[k];
      Instruction j;
      j.op = Op::jump_pc6; j.cond = Cond::not_sz; j.imm = 5u; j.cop = Op::mul_ssfr; j.rn = 2; j.rx = 0; j.ry = 1;
      const Error e = EXEC16(m, j);
      MT16_ERR(e, w.ok ? Error::ok : Error::unsupported_number);
      MT16_CHECK(!w.ok || (m.r[2] == w.r && m.pc == 0x105u));
    }
    {
      Machine m = machine();
      m.pc = 0x100u;
      m.pc_stack.push_back(0x300u);
      m.status.sz = true;
      m.r[0] = xs[k]; m.r[1] = ys[k];
      Instruction j;
      j.op = Op::rts; j.cond = Cond::not_sz; j.else_compute = true; j.cop = Op::mul_ssfr; j.rn = 3; j.rx = 0; j.ry = 1;
      const Error e = EXEC16(m, j);
      MT16_ERR(e, w.ok ? Error::ok : Error::unsupported_number);
      MT16_CHECK(!w.ok || (m.r[3] == w.r && m.pc == 0x100u && m.pc_stack.size() == 1u));
    }
    // step(): the v13 adapter (a stub13 word of the v0.13 instruction).
    {
      Machine m = machine();
      m.r[0] = xs[k]; m.r[1] = ys[k];
      lab::v13::Instruction i13;
      i13.op = Op::mul_ssfr; i13.rn = 4; i13.rx = 0; i13.ry = 1;
      m.pm[0] = stub13::word(i13);
      const Machine before = m;
      const Error e = lab::v16::step(m);
      MT16_ERR(e, w.ok ? Error::ok : Error::unsupported_number);
      if (w.ok) MT16_CHECK(m.r[4] == w.r && m.pc == 1u && m.status.mn == ((w.r >> 31) != 0u));
      else MT16_CHECK(m == before);
      Machine r = before;
      const RunResult rr = lab::v16::run(r, 1u, 10u);
      MT16_ERR(rr.error, w.ok ? Error::ok : Error::unsupported_number);
      MT16_CHECK(rr.steps == (w.ok ? 1u : 0u));
    }
  }
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 1000000u;
  rng.seed(seed);
  card_rows();
  forms();
  // The dense grid: every pair of a 741-value edge set (x, y in [-300, 300], +-2^k, +-(2^k +- 1), the 1.31
  // extremes and 0.5 / -0.5 neighbours).
  std::vector<std::uint32_t> grid;
  for (int v = -300; v <= 300; ++v) grid.push_back(static_cast<std::uint32_t>(v));
  for (unsigned k = 9; k < 31; ++k)
    for (const std::int64_t d : {-1, 0, 1}) {
      grid.push_back(static_cast<std::uint32_t>(static_cast<std::int32_t>((std::int64_t{1} << k) + d)));
      grid.push_back(static_cast<std::uint32_t>(static_cast<std::int32_t>(-(std::int64_t{1} << k) + d)));
    }
  for (unsigned d = 0; d < 4; ++d) {
    grid.push_back(0x80000000u + d);
    grid.push_back(0x7fffffffu - d);
  }
  for (std::uint32_t xv : grid)
    for (std::uint32_t yv : grid) {
      if (failures > 20) break;
      check_one(xv, yv, false);
    }
  // Seeded random pairs: uniform, edges, ties, region (c), random registers and flag states.
  for (std::uint64_t n = 0; n < count && failures <= 20; ++n) {
    std::uint32_t xv = 0, yv = 0;
    switch (pick(5)) {
      case 0: xv = u32(); yv = u32(); break;
      case 1: xv = edge(); yv = edge(); break;
      case 2: tie_pair(xv, yv); break;
      case 3: small_pair(xv, yv); break;
      default: xv = edge(); yv = u32(); break;
    }
    if (pick(2)) std::swap(xv, yv);
    check_one(xv, yv, true);
  }
  std::printf("seed %llu count %llu grid %zu: in %llu, a %llu, b %llu, c %llu, b and c %llu\n",
              static_cast<unsigned long long>(seed), static_cast<unsigned long long>(count), grid.size(),
              static_cast<unsigned long long>(by_region[0]), static_cast<unsigned long long>(by_region[1]),
              static_cast<unsigned long long>(by_region[2]), static_cast<unsigned long long>(by_region[3]),
              static_cast<unsigned long long>(by_region[4]));
  if (count >= 100000u && (by_region[1] < 2u || by_region[2] < count / 20 || by_region[3] < count / 20 ||
                           by_region[4] < count / 200)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v16.ssfr");
}
