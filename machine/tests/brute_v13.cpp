// machine.v13.brute: an independent bit-by-bit check of the DOMAIN_V12 L1-L3
// values and the DOMAIN_V13 F1-F7 flags for every register-form shifter op
// (btst_r included), seeded random x / y / z with edge-biased operands (every
// s32(y), including |n| >= 32, p < 0, p > 127, len6 = 0, len6 > 32, bit6 >= 32,
// bit6 + len6 > 32 and y[31:12] != 0).
//
// Values as machine.v12.brute (each result bit from its definition). Flags:
// sz from the final Rn (btst: 1 unless 0 <= p <= 31 and x[p] = 1), ss = 0;
// sv: shifts n <= 0 -> 0; lshift n > 0 -> 1; ashift n > 0 -> 1 iff s32(x) * 2^n
// is outside [-2^31, 2^31) (64-bit arithmetic, n <= 31; n >= 32: x != 0);
// or_ashift n > 0 or n <= -32 -> unknown (ruling A13-1); rot 0; bit ops p < 0 or p > 31; field ops (not
// or_fdep_se) len6 >= 1 -> bit6 + len6 > 32, len6 = 0 -> 0 if bit6 <= 32 else
// unknown; or_fdep_se 0 inside the V10 domain, else unknown. argv: seed count.
#include "check_v13.hpp"

#include <random>
#include <string>

using namespace mt13;

namespace {

std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

unsigned bitv(std::uint32_t x, int i) { return (x >> static_cast<unsigned>(i)) & 1u; }

struct Ref { std::uint32_t v; bool sv; bool sv_unknown; bool write; bool sz; };

Ref reference(Op op, std::uint32_t x, std::uint32_t y, std::uint32_t z) {
  const std::int64_t n = static_cast<std::int32_t>(y);
  Ref r{0u, false, false, true, false};
  const bool orf = op == Op::or_lshift_r || op == Op::or_ashift_r || op == Op::or_fdep_r || op == Op::or_fdep_se_r;
  switch (op) {
    case Op::lshift_r: case Op::or_lshift_r: case Op::ashift_r: case Op::or_ashift_r: case Op::rot_r: {
      const bool arith = op == Op::ashift_r || op == Op::or_ashift_r;
      for (int i = 0; i < 32; ++i) {
        const std::int64_t s = i - n;
        unsigned b = 0;
        if (op == Op::rot_r) b = bitv(x, static_cast<int>(((s % 32) + 32) % 32));
        else if (s >= 0 && s < 32) b = bitv(x, static_cast<int>(s));
        else if (s >= 32 && arith) b = bitv(x, 31);
        r.v |= b << static_cast<unsigned>(i);
      }
      if (op == Op::or_ashift_r && n <= -32) r.sv_unknown = true;  // F2, ruling A13-1
      if (op != Op::rot_r && n > 0) {
        if (op == Op::or_ashift_r) {
          r.sv_unknown = true;
        } else if (!arith) {
          r.sv = true;
        } else if (n >= 32) {
          r.sv = x != 0u;
        } else {
          const std::int64_t p = static_cast<std::int64_t>(static_cast<std::int32_t>(x)) * (std::int64_t{1} << n);
          r.sv = p < -(std::int64_t{1} << 31) || p >= (std::int64_t{1} << 31);
        }
      }
      break;
    }
    case Op::bclr_r: case Op::bset_r: case Op::btgl_r: case Op::btst_r: {
      r.v = x;
      const bool in = n >= 0 && n <= 31;
      if (in) {
        const std::uint32_t m = std::uint32_t{1} << static_cast<unsigned>(n);
        r.v = op == Op::bclr_r ? (x & ~m) : op == Op::bset_r ? (x | m) : op == Op::btgl_r ? (x ^ m) : x;
      }
      r.sv = !in;
      if (op == Op::btst_r) {
        r.write = false;
        r.sz = !(in && bitv(x, static_cast<int>(n)) != 0u);
        return r;
      }
      break;
    }
    default: {  // field ops
      const unsigned bit = y & 63u, len6 = (y >> 6) & 63u;
      const unsigned w = len6 > 32u ? 32u : len6;
      const bool se = op == Op::fdep_se_r || op == Op::or_fdep_se_r || op == Op::fext_se_r;
      if (w != 0u && bit < 32u) {
        if (op == Op::fext_r || op == Op::fext_se_r) {
          const unsigned k = w < 32u - bit ? w : 32u - bit;
          for (unsigned j = 0; j < 32u; ++j) {
            unsigned b = 0;
            if (j < k) b = bitv(x, static_cast<int>(bit + j));
            else if (se && k == w && w < 32u) b = bitv(x, static_cast<int>(bit + w - 1u));
            r.v |= b << j;
          }
        } else {
          for (unsigned i = bit; i < 32u; ++i) {
            const unsigned j = i - bit;
            unsigned b = 0;
            if (j < w) b = bitv(x, static_cast<int>(j));
            else if (se) b = bitv(x, static_cast<int>(w - 1u));
            r.v |= b << i;
          }
        }
      }
      const bool inside = (y >> 12) == 0u && len6 >= 1u && bit + len6 <= 32u;
      if (op == Op::or_fdep_se_r) r.sv_unknown = !inside;
      else if (len6 >= 1u) r.sv = bit + len6 > 32u;
      else r.sv_unknown = bit > 32u;
      break;
    }
  }
  if (orf) r.v |= z;
  r.sz = r.v == 0u;
  return r;
}

std::uint32_t count_operand() {
  switch (pick(6)) {
    case 0: return u32();
    case 1: return static_cast<std::uint32_t>(static_cast<int>(pick(97)) - 48);            // -48..48
    case 2: return static_cast<std::uint32_t>(static_cast<int>(pick(300)) - 150);          // bit-op range
    case 3: return pick(2) ? 0x80000000u + pick(64) : 0x7fffffffu - pick(64);
    case 4: return (pick(64) << 6) | pick(64);                                             // field ops, y[31:12] = 0
    default: return (u32() & ~0xfffu) | (pick(64) << 6) | pick(64);                        // y[31:12] != 0
  }
}
std::uint32_t value() {
  switch (pick(4)) {
    case 0: return 0u;
    case 1: return pick(2) ? 0xffffffffu : 0x80000000u;
    default: return u32();
  }
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 300000u;
  rng.seed(seed);
  const Op ops[] = {Op::lshift_r, Op::ashift_r,   Op::rot_r,     Op::or_lshift_r,  Op::or_ashift_r,
                    Op::bclr_r,   Op::bset_r,     Op::btgl_r,    Op::fdep_r,       Op::fdep_se_r,
                    Op::or_fdep_r, Op::or_fdep_se_r, Op::fext_r, Op::fext_se_r, Op::btst_r};
  std::uint64_t unknown_sv = 0, known_sv = 0;
  for (std::uint64_t c = 0; c < count && failures < 10; ++c) {
    const Op op = ops[pick(15)];
    Machine m = machine(pick(2) ? rnd32_0 : rnd32_1);
    const std::uint32_t x = value(), y = count_operand(), z = value();
    // Random flag state (canonical), including unknown sz / sv / ss, which the op overwrites.
    for (bool Status::* f : fields) {
      const unsigned s = pick(3);
      m.status.*f = s == 1u;
      m.unknown.*f = s == 2u;
    }
    unsigned rn = 3, rx = 1, ry = 2;
    if (pick(8) == 0) rx = rn;  // the old Rn as the operand too
    m.r[1] = x; m.r[2] = y; m.r[3] = z;
    if (rx == rn) m.r[3] = x;
    const std::uint32_t zz = m.r[3];
    const Ref want = reference(op, m.r[rx], y, zz);
    const Machine before = m;
    const Error e = lab::v13::execute(m, op3(op, op == Op::btst_r ? 0u : rn, rx, ry));
    Machine expect = before;
    if (want.write) {
      expect.r[rn] = want.v;
      expect.x[rn] = 0u;
    }
    expect.status.sz = want.sz; expect.unknown.sz = false;
    expect.status.ss = false; expect.unknown.ss = false;
    expect.status.sv = want.sv_unknown ? false : want.sv;
    expect.unknown.sv = want.sv_unknown;
    (want.sv_unknown ? unknown_sv : known_sv)++;
    if (e != Error::ok || !(m == expect)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op %u x=%08x y=%08x z=%08x: got %s r=%08x sv=%d/%d sz=%d; "
                   "want %08x sv=%d/%d sz=%d\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(c),
                   static_cast<unsigned>(op), m.r[rx], y, zz, name(e), m.r[rn], m.status.sv, m.unknown.sv,
                   m.status.sz, want.v, want.sv, want.sv_unknown, want.sz);
      ++failures;
    }
  }
  std::printf("seed %llu count %llu: sv known %llu, sv unknown %llu\n", static_cast<unsigned long long>(seed),
              static_cast<unsigned long long>(count), static_cast<unsigned long long>(known_sv),
              static_cast<unsigned long long>(unknown_sv));
  if (count >= 100000u && (known_sv < count / 2 || unknown_sv < count / 50)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v13.brute");
}
