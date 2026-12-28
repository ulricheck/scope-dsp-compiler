// machine.v11.random: seeded random float computes (the 19 DOMAIN_V11 §3
// float ops: mul/add/sub, pass/abs/neg/min/max/comp, FIX/TRUNC (BY), FLOAT
// (BY), the four multifunction forms) on random 40-bit registers under
// MODE1 RND32 = 0 and RND32 = 1 (with random carried bits), checked as whole
// machines against the independent exact reference ref_v11.hpp. Operands are
// aimed at the §3 edges: x != 0, equal r with different x, ties at the 24- and
// 32-bit boundaries, exponents 0 / 1 / 254 / 255, -0, near-cancellation,
// exponent differences 30..35 (the alignment boundary of the implementation),
// FIX near halves and at 2^31, FLOAT of wide integers. A coverage guard
// requires ok and unsupported_number for every op in both modes (FLOAT
// without BY: ok only), x != 0
// results under RND32 = 0, and rows where the two modes give different results.
// argv: seed count.
#include "gen_v7.hpp"
#include "ref_v11.hpp"

#include <string>

using namespace mt11;
using gen7::pick;
using gen7::u32;

namespace {

const Op ops[] = {Op::mul_f32, Op::add_f32, Op::sub_f32, Op::pass_f32, Op::comp_f32, Op::abs_f32, Op::neg_f32,
                  Op::min_f32, Op::max_f32, Op::fix_f32, Op::trunc_f32, Op::fix_by_f32, Op::trunc_by_f32,
                  Op::float_i32, Op::float_by_i32, Op::mf_mul_add, Op::mf_mul_sub, Op::addsub_f32,
                  Op::mf_mul_addsub};
constexpr unsigned n_ops = sizeof(ops) / sizeof(ops[0]);

std::uint64_t mk(unsigned sign, unsigned e, std::uint32_t frac31) {
  return (std::uint64_t{sign} << 39) | (std::uint64_t{e & 0xffu} << 31) | (frac31 & 0x7fffffffu);
}
std::uint32_t frac() {
  switch (pick(6)) {
    case 0: return 0u;
    case 1: return 0x7fffffffu;
    case 2: return pick(256);                      // only x bits
    case 3: return (u32() & 0x7fffff00u) | 0x80u;  // x = 80: a 24-bit half
    case 4: return 0x7fffff00u | pick(256);
    default: return u32();
  }
}
unsigned expo() {
  switch (pick(8)) {
    case 0: return pick(2) ? 1u : 254u;
    case 1: return pick(2) ? 0u : 255u;
    case 2: return 2u + pick(3);
    case 3: return 250u + pick(4);
    default: return 100u + pick(56);
  }
}
std::uint64_t any() {
  if (pick(16) == 0) return pick(4) == 0 ? (std::uint64_t{1} << 39) : 0u;  // -0 / +0
  return mk(pick(2), expo(), frac());
}
// An operand related to a (same r different x, near a, a tie partner, or a
// distance-d partner across the implementation's alignment boundary).
std::uint64_t related(std::uint64_t a) {
  const unsigned e = static_cast<unsigned>((a >> 31) & 0xffu);
  switch (pick(7)) {
    case 0: return (a & ~std::uint64_t{0xff}) | pick(256);                 // equal r
    case 1: return (a + pick(5) - 2u) & ((std::uint64_t{1} << 40) - 1u);   // neighbours
    case 2: return a ^ (std::uint64_t{1} << 39);                           // -a
    case 3: {  // half an ulp_32 or ulp_24 of a, or a bit more / less
      const int d = pick(2) ? 32 : 24;
      const unsigned eb = e > static_cast<unsigned>(d) ? e - static_cast<unsigned>(d) : 1u;
      const std::uint32_t f = pick(3) == 0 ? 0u : pick(2) ? 1u : 0x7fffffffu;
      return mk(pick(2), eb, f);
    }
    case 4: {
      const unsigned d = 28u + pick(10);
      return mk(pick(2), e > d ? e - d : 1u, frac());
    }
    default: return any();
  }
}
// FIX operands: magnitudes near k + 1/2, near 1, near 2^31, with scale.
std::uint64_t fixop() {
  switch (pick(4)) {
    case 0: return mk(pick(2), 126u + pick(33), pick(2) ? 0x40000000u ^ (pick(5) - 2u) : frac());  // near halves
    case 1: return mk(pick(2), 156u + pick(3), 0x7fffff00u | pick(256));
    case 2: return mk(pick(2), 126u + pick(2), frac());
    default: return any();
  }
}
std::uint32_t wide_int() {
  switch (pick(5)) {
    case 0: return 0x7fffffffu - pick(4);
    case 1: return 0x80000000u + pick(4);
    case 2: return (u32() | 0x01000000u) >> pick(8);
    case 3: return pick(3);
    default: return u32();
  }
}

void put(Machine& m, unsigned k, std::uint64_t w) {
  m.r[k] = static_cast<std::uint32_t>(w >> 8);
  m.x[k] = static_cast<std::uint8_t>(w & 0xffu);
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t ok[n_ops][2] = {}, unum[n_ops][2] = {}, xnz[n_ops] = {}, differ[n_ops] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    const unsigned k = pick(n_ops);
    const Op op = ops[k];
    Machine m;
    for (unsigned j = 0; j < 16; ++j) put(m, j, any());
    const bool rnd = pick(2) == 0;
    m.mode1 = rnd ? lab::v11::mode1_rnd32 : 0u;
    if (pick(2) == 0) m.mode1 |= u32() & ~(lab::v11::mode1_required_zero | lab::v11::mode1_rnd32);
    m.status = from10(mt10::status_of(u32() & 0x3fffffu));
    Instruction ins;
    ins.op = op;
    const bool mf = op == Op::mf_mul_add || op == Op::mf_mul_sub || op == Op::mf_mul_addsub;
    if (mf) {
      ins.rx = pick(4); ins.ry = 4u + pick(4); ins.rxa = 8u + pick(4); ins.rya = 12u + pick(4);
      ins.rn = pick(16); ins.ra = pick(16); ins.rs = pick(16);
      if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) ins.rs = (ins.ra + 1u) % 16u;
      const std::uint64_t a = any();
      put(m, ins.rx, a);
      put(m, ins.ry, pick(2) ? related(a) : any());
      const std::uint64_t b = any();
      put(m, ins.rxa, b);
      put(m, ins.rya, related(b));
    } else if (op == Op::addsub_f32) {
      ins.ra = pick(16); ins.rs = (ins.ra + 1u + pick(15)) % 16u; ins.rxa = pick(16); ins.rya = pick(16);
      const std::uint64_t b = any();
      put(m, ins.rxa, b);
      if (ins.rya != ins.rxa) put(m, ins.rya, related(b));
    } else {
      ins.rn = pick(16); ins.rx = pick(16); ins.ry = pick(16);
      const std::uint64_t a = (op == Op::fix_f32 || op == Op::trunc_f32 || op == Op::fix_by_f32 ||
                               op == Op::trunc_by_f32) ? fixop() : any();
      put(m, ins.rx, a);
      if (ins.ry != ins.rx) put(m, ins.ry, related(a));
      if (op == Op::float_i32 || op == Op::float_by_i32) m.r[ins.rx] = wide_int();
      if ((op == Op::fix_by_f32 || op == Op::trunc_by_f32 || op == Op::float_by_i32) && ins.ry != ins.rx)
        m.r[ins.ry] = pick(8) == 0 ? u32() : static_cast<std::uint32_t>(static_cast<int>(pick(80)) - 40);
    }
    if (op == Op::comp_f32) ins.rn = 0;
    if (op == Op::addsub_f32) { ins.rx = ins.ry = ins.rn = 0; }
    Machine want = m;
    const Error we = ref11::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v11::execute(got, ins);
    const unsigned mi = rnd ? 1u : 0u;
    if (ge == Error::ok) ++ok[k][mi];
    if (ge == Error::unsupported_number) ++unum[k][mi];
    if (ge == Error::ok && !rnd && !all_x_zero(got) && !(got.x == m.x)) ++xnz[k];
    if (ge != we || !(got == want) || (ge != Error::ok && !(got == m))) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u mode1=%08x rn%u rx%u ry%u: got %s want %s "
                   "x=%08x:%02x y=%08x:%02x -> got %08x:%02x want %08x:%02x\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(op), m.mode1, ins.rn, ins.rx, ins.ry, name(ge), name(we),
                   m.r[ins.rx & 15u], m.x[ins.rx & 15u], m.r[ins.ry & 15u], m.x[ins.ry & 15u],
                   got.r[ins.rn & 15u], got.x[ins.rn & 15u], want.r[ins.rn & 15u], want.x[ins.rn & 15u]);
      ++failures;
    }
    // The other mode on the same machine: count rows where the modes give different r.
    Machine o = m;
    o.mode1 ^= lab::v11::mode1_rnd32;
    Machine ow = o;
    const Error oe = lab::v11::execute(o, ins);
    const Error owe = ref11::exec(ow, ins);
    if (oe != owe || !(o == ow)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu (other mode) op%u\n", static_cast<unsigned long long>(seed),
                   static_cast<unsigned long long>(n), static_cast<unsigned>(op));
      ++failures;
    }
    if (ge == Error::ok && oe == Error::ok && (!(got.r == o.r) || !(got.x == o.x) || !(got.status == o.status)))
      ++differ[k];
  }
  std::printf("op: ok(rnd32=0) ok(rnd32=1) unum(0) unum(1) x!=0 modes-differ\n");
  for (unsigned k = 0; k < n_ops; ++k)
    std::printf("  op%-2u %llu %llu %llu %llu %llu %llu\n", static_cast<unsigned>(ops[k]),
                static_cast<unsigned long long>(ok[k][0]), static_cast<unsigned long long>(ok[k][1]),
                static_cast<unsigned long long>(unum[k][0]), static_cast<unsigned long long>(unum[k][1]),
                static_cast<unsigned long long>(xnz[k]), static_cast<unsigned long long>(differ[k]));
  if (count >= 100000u) {
    for (unsigned k = 0; k < n_ops; ++k) {
      const Op o = ops[k];
      const bool float_conv = o == Op::float_i32 || o == Op::float_by_i32;
      const bool to_int = o == Op::fix_f32 || o == Op::trunc_f32 || o == Op::fix_by_f32 || o == Op::trunc_by_f32;
      const bool no_result = o == Op::comp_f32;
      const bool never_out = o == Op::float_i32;  // every int32 is in the FLOAT domain without a scale
      if (ok[k][0] < 300 || ok[k][1] < 300 || (!never_out && (unum[k][0] < 50 || unum[k][1] < 50)) ||
          (!no_result && !to_int && xnz[k] < 50) || (!float_conv && differ[k] < 20)) {
        std::fprintf(stderr, "FAIL coverage op%u\n", static_cast<unsigned>(o));
        ++failures;
      }
    }
  }
  return finish("machine.v11.random");
}
