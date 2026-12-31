// machine.v17.mode1: the three v0.17 MODE1 writes through execute() (DOMAIN_V17 §1, §2).
//  - BIT SET / BIT CLR MODE1 0x00010000 from several MODE1 values (set, clear, idempotent), flag set;
//  - every mask other than RND32 refused (0, the 31 other single bits, RND32 | each other bit, all bits,
//    seeded random masks): unsupported_state, Machine bit-identical;
//  - MODE1 = DM(a): a word equal to MODE1 or differing only in RND32 is loaded; a word changing any other bit
//    (each of the 31, alone and with RND32, the required-zero bits, seeded random words) is refused;
//    the access rule of dm_load (unreadable region, uninitialised word, write-only region): bad_address;
//  - the v0.11 MODE1 store after the settling instruction reads the new value;
//  - RND32 = 1 float semantics after the switch are exactly lab::v16's (the v0.11 RND32 = 1 semantics) and
//    RND32 = 0 before it / after BIT CLR: seeded float ops on random operands against lab::v16::execute on a
//    v16 Machine with the same MODE1.
// argv: seed count.
#include "check_v17.hpp"

#include <random>
#include <string>

using namespace mt17;

namespace {
std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

// Every allowed MODE1 (required-zero bits clear), as the v0.11 domain.
std::uint32_t any_mode1() {
  switch (pick(4)) {
    case 0: return pulsar2;
    case 1: return pulsar2 | rnd32;
    case 2: return 0u;
    default: return u32() & ~required_zero;
  }
}

void bit_forms() {
  for (const std::uint32_t base : {pulsar2, pulsar2 | rnd32, 0u, rnd32, 0xFFFFFFFFu & ~required_zero}) {
    for (const bool set : {true, false}) {
      Machine m = machine(base);
      Machine want = m;
      want.mode1 = set ? (base | rnd32) : (base & ~rnd32);
      want.mode1_settling = true;
      MT17_ERR(EXEC17(m, set ? bit_set() : bit_clr()), Error::ok);
      MT17_CHECK(m == want);  // only MODE1 bit 16 and the flag; pc not moved by execute()
    }
  }
}

void refuse_mask(std::uint32_t mask) {
  for (const bool set : {true, false}) {
    Machine m = machine(pick(2) ? pulsar2 : (pulsar2 | rnd32));
    const Machine before = m;
    MT17_ERR(EXEC17(m, set ? bit_set(mask) : bit_clr(mask)), Error::unsupported_state);
    MT17_CHECK(m == before);
  }
}

void bit_masks(unsigned count) {
  refuse_mask(0u);
  refuse_mask(0xFFFFFFFFu);
  refuse_mask(~rnd32);
  for (unsigned k = 0; k < 32; ++k) {
    if (k == 16u) continue;
    refuse_mask(1u << k);
    refuse_mask(rnd32 | (1u << k));
  }
  for (unsigned t = 0; t < count; ++t) {
    const std::uint32_t mask = u32();
    if (mask == rnd32) continue;
    refuse_mask(mask);
  }
}

void load_word(std::uint32_t base, std::uint32_t w, Error want_e) {
  Machine m = machine(base);
  m.dm[0x2010u] = w;
  const Machine before = m;
  const Error e = EXEC17(m, mode1_load(0x2010u));
  MT17_ERR(e, want_e);
  if (want_e == Error::ok) {
    Machine want = before;
    want.mode1 = w;
    want.mode1_settling = true;
    MT17_CHECK(m == want);
  } else {
    MT17_CHECK(m == before);
  }
}

void load_forms(unsigned count) {
  for (const std::uint32_t base : {pulsar2, pulsar2 | rnd32, 0u, rnd32}) {
    load_word(base, base, Error::ok);
    load_word(base, base ^ rnd32, Error::ok);
    for (unsigned k = 0; k < 32; ++k) {
      if (k == 16u) continue;
      load_word(base, base ^ (1u << k), Error::unsupported_state);
      load_word(base, base ^ rnd32 ^ (1u << k), Error::unsupported_state);
    }
    load_word(base, base | required_zero, Error::unsupported_state);
  }
  for (unsigned t = 0; t < count; ++t) {
    const std::uint32_t base = any_mode1();
    const std::uint32_t w = pick(3) == 0 ? (base ^ (pick(2) ? rnd32 : 0u)) : u32();
    load_word(base, w, ((w ^ base) & ~rnd32) == 0u ? Error::ok : Error::unsupported_state);
  }
  // The dm_load access rule: no region, uninitialised word, write-only region.
  {
    Machine m = machine();
    MT17_ERR(EXEC17(m, mode1_load(0x3000u)), Error::bad_address);
    MT17_ERR(EXEC17(m, mode1_load(0x2011u)), Error::bad_address);  // readable, never written
    m.regions.push_back({0x4000u, 0x40ffu, false, true});
    m.dm[0x4000u] = pulsar2 | rnd32;
    MT17_ERR(EXEC17(m, mode1_load(0x4000u)), Error::bad_address);
    m.regions.push_back({0x5000u, 0x50ffu, true, false});  // read-only is enough
    m.dm[0x5000u] = pulsar2 | rnd32;
    MT17_ERR(EXEC17(m, mode1_load(0x5000u)), Error::ok);
    MT17_CHECK(m.mode1 == (pulsar2 | rnd32) && m.mode1_settling);
  }
}

// DM(a) = MODE1 after BIT SET + NOP stores the new MODE1; after MODE1 = DM(save) + NOP the old one.
void store_after() {
  Machine m = machine();
  MT17_ERR(EXEC17(m, mode1_save(0x2000u)), Error::ok);
  MT17_ERR(EXEC17(m, bit_set()), Error::ok);
  MT17_ERR(EXEC17(m, nop()), Error::ok);
  MT17_CHECK(!m.mode1_settling);
  MT17_ERR(EXEC17(m, mode1_save(0x2001u)), Error::ok);
  MT17_ERR(EXEC17(m, mode1_load(0x2000u)), Error::ok);
  MT17_ERR(EXEC17(m, nop()), Error::ok);
  MT17_ERR(EXEC17(m, mode1_save(0x2002u)), Error::ok);
  MT17_CHECK(m.dm[0x2000u] == pulsar2 && m.dm[0x2001u] == (pulsar2 | rnd32) && m.dm[0x2002u] == pulsar2);
  MT17_CHECK(m.mode1 == pulsar2 && !m.mode1_settling);
}

lab::v16::Machine to16(const Machine& a) {
  lab::v16::Machine b;
  b.r = a.r; b.x = a.x; b.mode1 = a.mode1; b.i = a.i; b.l = a.l; b.m = a.m; b.b = a.b;
  b.status = a.status; b.unknown = a.unknown; b.pc = a.pc; b.pending_slots = a.pending_slots;
  b.pending_target = a.pending_target; b.pm = a.pm; b.dm = a.dm; b.regions = a.regions;
  b.pc_stack = a.pc_stack; b.loop_stack = a.loop_stack;
  return b;
}
lab::v16::Instruction to16(const Instruction& a) {
  lab::v16::Instruction b;
  b.op = static_cast<lab::v16::Op>(static_cast<int>(a.op)); b.cond = a.cond; b.rn = a.rn; b.rx = a.rx;
  b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed; b.ra = a.ra; b.rs = a.rs;
  b.rxa = a.rxa; b.rya = a.rya; b.cop = static_cast<lab::v16::Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute; b.count = a.count; b.mreg = a.mreg; b.dag = a.dag;
  return b;
}

std::uint32_t fval() {
  switch (pick(8)) {
    case 0: return 0u;
    case 1: return pick(2) ? 0x3f800000u : 0xbf800000u;
    case 2: return (u32() & 0x80000000u) | 0x7f7fffffu;
    default: return (u32() & 0x80000000u) | ((100u + pick(56)) << 23) | (u32() & 0x7fffffu);
  }
}

struct Counts { std::uint64_t ok = 0, err = 0, x_differs = 0; };

// One float op after the switch (set = true: BIT SET; false: BIT CLR) and a NOP, against lab::v16 with
// the same MODE1 (and the same op before the switch, against lab::v16 with the old MODE1).
void float_equiv(Counts& c) {
  Machine m = machine(pick(2) ? pulsar2 : (pulsar2 | rnd32));
  for (unsigned k = 0; k < 16; ++k) {
    m.r[k] = fval();
    m.x[k] = pick(2) ? static_cast<std::uint8_t>(u32()) : std::uint8_t{0};
  }
  static const Op ops[] = {Op::mul_f32, Op::add_f32,  Op::sub_f32,      Op::pass_f32,     Op::comp_f32,
                           Op::abs_f32, Op::neg_f32,  Op::min_f32,      Op::max_f32,      Op::fix_f32,
                           Op::trunc_f32, Op::float_i32, Op::mf_mul_add, Op::mf_mul_sub, Op::addsub_f32,
                           Op::mf_mul_addsub};
  Instruction f = op3(ops[pick(16)], pick(16), pick(16), pick(16));
  if (f.op == Op::mf_mul_add || f.op == Op::mf_mul_sub || f.op == Op::mf_mul_addsub || f.op == Op::addsub_f32) {
    f.rx = pick(4); f.ry = 4u + pick(4); f.rxa = 8u + pick(4); f.rya = 12u + pick(4);
    f.ra = pick(16); f.rs = (f.ra + 1u + pick(15)) % 16u;
  }
  const bool set = pick(2) != 0;
  // Before the switch: v17 == v16 with the current MODE1.
  {
    Machine a = m;
    lab::v16::Machine b = to16(m);
    const Error ea = EXEC17(a, f);
    const Error eb = lab::v16::execute(b, to16(f));
    MT17_CHECK(ea == eb && to16(a) == b && !a.mode1_settling);
  }
  Machine a = m;
  MT17_ERR(EXEC17(a, set ? bit_set() : bit_clr()), Error::ok);
  MT17_ERR(EXEC17(a, nop()), Error::ok);
  lab::v16::Machine b = to16(a);  // MODE1 already switched: the v16 semantics for that MODE1
  const Error ea = EXEC17(a, f);
  const Error eb = lab::v16::execute(b, to16(f));
  if (ea != eb || !(to16(a) == b) || a.mode1_settling) {
    std::fprintf(stderr, "FAIL float op %u set %d mode1 %08x\n", static_cast<unsigned>(f.op), set ? 1 : 0, a.mode1);
    ++failures;
  }
  MT17_CHECK(a.mode1 == (set ? (m.mode1 | rnd32) : (m.mode1 & ~rnd32)));
  (ea == Error::ok ? c.ok : c.err)++;
  // The same op under the other RND32 gives a different 40-bit result on these operands at times.
  lab::v16::Machine o = to16(m);
  o.mode1 = set ? (m.mode1 & ~rnd32) : (m.mode1 | rnd32);
  if (lab::v16::execute(o, to16(f)) == Error::ok && ea == Error::ok && !(o.r == b.r && o.x == b.x)) ++c.x_differs;
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const unsigned count = argc > 2 ? static_cast<unsigned>(std::stoul(argv[2])) : 200000u;
  rng.seed(seed);
  bit_forms();
  bit_masks(count / 10u);
  load_forms(count / 10u);
  store_after();
  Counts c;
  for (unsigned t = 0; t < count; ++t) float_equiv(c);
  std::printf("seed %llu count %u: float ok %llu, error %llu, RND32 changed the result %llu\n",
              static_cast<unsigned long long>(seed), count, static_cast<unsigned long long>(c.ok),
              static_cast<unsigned long long>(c.err), static_cast<unsigned long long>(c.x_differs));
  if (count >= 10000u && (c.ok < count / 4u || c.err < count / 100u || c.x_differs < count / 20u)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v17.mode1");
}
