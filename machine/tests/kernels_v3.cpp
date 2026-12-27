// machine.v3.kernels: the 11 V3-KERNELS.md kernels as STUB-ENCODED listings
// (made-up words via stub3.hpp; register allocation is this test's own, word
// counts match V3-KERNELS.md). Each kernel runs with I7 = 0 and 1, initial
// status 00000 and 7ffff, guard words around every slot, hand-chosen and
// seeded random vectors. Expected values come from the dataflow column of
// V3-KERNELS.md evaluated with ref_v3.hpp, never from the listing itself.
// argv: seed vectors-per-kernel.
#include "check_v3.hpp"
#include "ref_v3.hpp"
#include "stub3.hpp"

#include <functional>
#include <random>
#include <string>
#include <vector>

using namespace mt3;

namespace {

constexpr std::uint32_t ONE = 0x3f800000u;

// ---- listing builders
Instruction L(unsigned rn, std::uint32_t base) { return mem(Op::dm_load, rn, base, 7); }
Instruction S(unsigned rn, std::uint32_t base) { return mem(Op::dm_store, rn, base, 7); }
Instruction LA(unsigned rn, std::uint32_t a) { return mem(Op::dm_load_abs, rn, a); }
Instruction SA(unsigned rn, std::uint32_t a) { return mem(Op::dm_store_abs, rn, a); }
Instruction IMM(unsigned rn, std::uint32_t v) { return mem(Op::load_imm, rn, v); }
Instruction J() { return jump(0x8192); }
Instruction F(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) { return ins3(op, rn, rx, ry, c); }

// ---- expected results
struct Exp {
  bool ok = true;
  std::uint32_t out = 0;
  std::uint32_t status = 0;
  bool has_state = false;
  std::uint32_t state = 0;
};
struct Ctx {  // status tracker on the 19-bit mask
  std::uint32_t s;
  bool ok = true;
  void alu_float(std::uint32_t r) { s = (s & ~0x7fu) | ((r >> 31) ? 4u : 0u) | 0x40u; }
  void mul(std::uint32_t r) { s = (s & ~0x780u) | ((r >> 31) ? 0x80u : 0u); }
  std::uint32_t fmul(std::uint32_t a, std::uint32_t b) { const auto r = ref3::mul(a, b); if (r.cls != ref3::Cls::ok) ok = false; mul(r.bits); return r.bits; }
  std::uint32_t fadd(std::uint32_t a, std::uint32_t b) { const auto r = ref3::add(a, b); if (r.cls != ref3::Cls::ok) ok = false; alu_float(r.bits); return r.bits; }
  std::uint32_t fsub(std::uint32_t a, std::uint32_t b) { const auto r = ref3::sub(a, b); if (r.cls != ref3::Cls::ok) ok = false; alu_float(r.bits); return r.bits; }
  std::uint32_t q31(std::uint32_t a, std::uint32_t b) { const auto r = ref3::ssfr(a, b); if (!r.ok) ok = false; mul(r.r); return r.r; }
};

struct Kernel {
  const char* name;
  std::vector<Instruction> code;
  std::vector<std::uint32_t> sync_in;   // bases (read at base + I7)
  std::vector<std::uint32_t> params;    // absolute
  std::vector<std::uint32_t> state;     // absolute (read then written)
  std::uint32_t out;                    // sync out base
  unsigned words;
  bool float_inputs;                    // false: int32 / q31 inputs
  std::function<Exp(const std::vector<std::uint32_t>&, std::uint32_t)> expect;  // inputs: sync, params, state
  std::vector<unsigned> dests;          // destination registers in the listing
  std::vector<std::uint64_t> pmw{};     // stub words, registered once per kernel
};

std::vector<Kernel> kernels() {
  using O = Op;
  std::vector<Kernel> k;
  k.push_back({"gain_f32", {L(0, 0xC100), L(1, 0xC102), J(), F(O::mul_f32, 2, 0, 1), S(2, 0xC104)},
               {0xC100, 0xC102}, {}, {}, 0xC104, 5, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; e.out = c.fmul(v[0], v[1]); e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2}});
  k.push_back({"attenuverter", {L(4, 0xC100), L(5, 0xC102), J(), F(O::mul_f32, 6, 4, 5), S(6, 0xC104)},
               {0xC100, 0xC102}, {}, {}, 0xC104, 5, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; e.out = c.fmul(v[0], v[1]); e.ok = c.ok; e.status = c.s; return e; }, {4, 5, 6}});
  k.push_back({"gain_q31", {L(0, 0xC100), L(1, 0xC102), J(), F(O::mul_ssfr, 2, 0, 1), S(2, 0xC104)},
               {0xC100, 0xC102}, {}, {}, 0xC104, 5, false,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; e.out = c.q31(v[0], v[1]); e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2}});
  k.push_back({"mixer2", {L(0, 0xC100), L(1, 0xC102), LA(2, 0xC300), F(O::add_f32, 3, 0, 1), J(), F(O::mul_f32, 4, 3, 2), S(4, 0xC104)},
               {0xC100, 0xC102}, {0xC300}, {}, 0xC104, 7, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; const auto t = c.fadd(v[0], v[1]); e.out = c.fmul(t, v[2]); e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2, 3, 4}});
  k.push_back({"muladd", {L(0, 0xC100), L(1, 0xC102), L(2, 0xC104), F(O::mul_f32, 3, 0, 1), J(), F(O::add_f32, 4, 3, 2), S(4, 0xC106)},
               {0xC100, 0xC102, 0xC104}, {}, {}, 0xC106, 7, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; const auto p = c.fmul(v[0], v[1]); e.out = c.fadd(p, v[2]); e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2, 3, 4}});
  k.push_back({"onepole", {L(0, 0xC100), LA(1, 0xC300), LA(2, 0xC200), F(O::sub_f32, 3, 0, 2), F(O::mul_f32, 4, 1, 3), F(O::add_f32, 5, 2, 4), J(), SA(5, 0xC200), S(5, 0xC104)},
               {0xC100}, {0xC300}, {0xC200}, 0xC104, 9, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; const auto d = c.fsub(v[0], v[2]); const auto t = c.fmul(v[1], d); e.out = c.fadd(v[2], t); e.has_state = true; e.state = e.out; e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2, 3, 4, 5}});
  k.push_back({"phase_acc", {LA(2, 0xC200), LA(3, 0xC300), F(O::add_f32, 2, 2, 3), IMM(0, ONE), F(O::sub_f32, 1, 2, 0), F(O::comp_f32, 0, 2, 0), F(O::pass_f32, 1, 2, 0, Cond::lt), J(), SA(1, 0xC200), S(1, 0xC104)},
               {}, {0xC300}, {0xC200}, 0xC104, 10, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) {
                 // inputs: params {dp}, state {phase}
                 Ctx c{s}; Exp e;
                 const auto sm = c.fadd(v[1], v[0]);
                 const auto t = c.fsub(sm, ONE);
                 std::uint32_t r = t;
                 if (c.ok) {
                   const int cmpv = ref3::compare(sm, ONE);
                   c.s = (c.s & ~0x7fu) | (cmpv == 0 ? 1u : 0u) | (cmpv < 0 ? 4u : 0u) | 0x40u;  // COMP
                   if (cmpv < 0) { r = sm; c.s = (c.s & ~0x7fu) | ((sm >> 31) ? 4u : 0u) | (sm == 0u ? 1u : 0u) | 0x40u; }  // PASS
                 }
                 e.out = r; e.has_state = true; e.state = r; e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2, 3}});
  k.push_back({"phase_u32", {LA(0, 0xC300), LA(1, 0xC200), F(O::add_i32, 2, 0, 1), J(), SA(2, 0xC200), S(2, 0xC104)},
               {}, {0xC300}, {0xC200}, 0xC104, 6, false,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) {
                 Exp e; const std::uint32_t dp = v[0], ph = v[1];
                 const std::uint64_t us = std::uint64_t{dp} + ph;
                 const std::int64_t ss = std::int64_t{static_cast<std::int32_t>(dp)} + static_cast<std::int32_t>(ph);
                 const std::uint32_t r = static_cast<std::uint32_t>(us);
                 const bool av = ss != static_cast<std::int32_t>(r);
                 e.out = r; e.has_state = true; e.state = r;
                 e.status = (s & ~0x7fu) | (r == 0u ? 1u : 0u) | (av ? 2u : 0u) | ((r >> 31) ? 4u : 0u) | (us >> 32 ? 8u : 0u) | (av ? (1u << 13) : 0u);
                 return e; }, {0, 1, 2}});
  auto gam = [](const std::vector<std::uint32_t>& v, std::uint32_t s, std::uint32_t level) {
    Ctx c{s}; Exp e; const auto p1 = c.fmul(v[0], v[1]); const auto p2 = c.fmul(v[2], v[3]);
    const auto sm = c.fadd(p1, p2); e.out = c.fmul(sm, level); e.ok = c.ok; e.status = c.s; return e; };
  k.push_back({"graph_att_mix", {L(0, 0xC100), L(1, 0xC102), L(2, 0xC104), L(3, 0xC106), LA(8, 0xC300), F(O::mul_f32, 4, 0, 1), F(O::mul_f32, 5, 2, 3), F(O::add_f32, 6, 4, 5), J(), F(O::mul_f32, 7, 6, 8), S(7, 0xC108)},
               {0xC100, 0xC102, 0xC104, 0xC106}, {0xC300}, {}, 0xC108, 11, true,
               [gam](const std::vector<std::uint32_t>& v, std::uint32_t s) { return gam(v, s, v[4]); }, {0, 1, 2, 3, 4, 5, 6, 7, 8}});
  k.push_back({"graph_att_mix_const", {L(0, 0xC100), L(1, 0xC102), L(2, 0xC104), L(3, 0xC106), IMM(8, 0x3F000000u), F(O::mul_f32, 4, 0, 1), F(O::mul_f32, 5, 2, 3), F(O::add_f32, 6, 4, 5), J(), F(O::mul_f32, 7, 6, 8), S(7, 0xC108)},
               {0xC100, 0xC102, 0xC104, 0xC106}, {}, {}, 0xC108, 11, true,
               [gam](const std::vector<std::uint32_t>& v, std::uint32_t s) { return gam(v, s, 0x3F000000u); }, {0, 1, 2, 3, 4, 5, 6, 7, 8}});
  k.push_back({"graph_fb_comb", {L(0, 0xC100), LA(1, 0xC300), LA(2, 0xC200), F(O::mul_f32, 3, 2, 1), F(O::add_f32, 4, 0, 3), J(), SA(4, 0xC200), S(4, 0xC104)},
               {0xC100}, {0xC300}, {0xC200}, 0xC104, 8, true,
               [](const std::vector<std::uint32_t>& v, std::uint32_t s) { Ctx c{s}; Exp e; const auto p = c.fmul(v[2], v[1]); e.out = c.fadd(v[0], p); e.has_state = true; e.state = e.out; e.ok = c.ok; e.status = c.s; return e; }, {0, 1, 2, 3, 4}});
  return k;
}

Machine setup(const Kernel& k, unsigned i7, std::uint32_t init, const std::vector<std::uint32_t>& in) {
  Machine m = sentinel_machine();
  m.pm.clear();
  for (std::size_t n = 0; n < k.pmw.size(); ++n) m.pm[0x9000u + static_cast<std::uint32_t>(n)] = k.pmw[n];
  m.i[7] = i7;
  m.l[7] = 0;
  m.status = status_of(init);
  m.regions.push_back({0xC0F0u, 0xC11Fu, true, true});  // sync area incl. guards
  m.regions.push_back({0xC1F0u, 0xC20Fu, true, true});  // state
  m.regions.push_back({0xC2F0u, 0xC30Fu, true, false}); // params (read only)
  for (std::uint32_t a = 0xC0F0u; a <= 0xC11Fu; ++a) m.dm[a] = 0x6d000000u | a;  // guards everywhere
  for (std::uint32_t a = 0xC1F0u; a <= 0xC20Fu; ++a) m.dm[a] = 0x6e000000u | a;
  for (std::uint32_t a = 0xC2F0u; a <= 0xC30Fu; ++a) m.dm[a] = 0x6f000000u | a;
  std::size_t n = 0;
  for (std::uint32_t b : k.sync_in) m.dm[b + i7] = in[n++];
  for (std::uint32_t a : k.params) m.dm[a] = in[n++];
  for (std::uint32_t a : k.state) m.dm[a] = in[n++];
  m.pc = 0x9000;
  return m;
}

bool is_compute(Op op) {
  return op == Op::mul_f32 || op == Op::mul_ssfr || op == Op::add_f32 || op == Op::sub_f32 ||
         op == Op::pass_f32 || op == Op::comp_f32 || op == Op::add_i32;
}

std::uint64_t n_ok = 0, n_rej = 0;

void run_vector(const Kernel& k, const std::vector<std::uint32_t>& in, unsigned line) {
  for (unsigned i7 = 0; i7 < 2; ++i7)
    for (std::uint32_t init : {0x00000u, 0x7ffffu}) {
      Machine m = setup(k, i7, init, in);
      const Machine start = m;
      const Exp e = k.expect(in, init);
      const lab::v3::RunResult r = lab::v3::run(m, 0x8192, 64);
      if (e.ok) {
        ++n_ok;
        Machine ex = start;
        for (unsigned d : k.dests) ex.r[d] = m.r[d];  // destinations judged via slots
        ex.pc = 0x8192; ex.pending_slots = 0; ex.pending_target = 0x8192;
        ex.status = status_of(e.status);
        ex.dm[k.out + i7] = e.out;
        if (e.has_state) ex.dm[k.state[0]] = e.state;
        if (r.error != Error::ok || r.steps != k.words || r.pc != 0x8192 || !(m == ex)) {
          std::fprintf(stderr, "FAIL line %u %s I7=%u init=%05x: %s steps=%llu out=%08x want %08x "
                       "status=%05x want %05x\n", line, k.name, i7, init, name(r.error),
                       static_cast<unsigned long long>(r.steps), m.dm[k.out + i7], e.out,
                       mask(m.status), e.status);
          ++failures;
        }
      } else {
        ++n_rej;
        // rejected: unsupported_number on a compute op; identical to a bounded run
        Machine fresh = setup(k, i7, init, in);
        const lab::v3::RunResult b = lab::v3::run(fresh, 0x8192, r.steps);
        const std::size_t at = m.pc - 0x9000u;
        const bool on_compute = at < k.code.size() && is_compute(k.code[at].op);
        if (r.error != Error::unsupported_number || b.error != Error::step_limit || !(m == fresh) ||
            !on_compute) {
          std::fprintf(stderr, "FAIL line %u %s I7=%u init=%05x: rejection got %s steps=%llu pc=%x "
                       "bounded=%s same=%d compute=%d\n", line, k.name, i7, init, name(r.error),
                       static_cast<unsigned long long>(r.steps), m.pc, name(b.error),
                       static_cast<int>(m == fresh), static_cast<int>(on_compute));
          ++failures;
        }
      }
    }
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const unsigned per = argc > 2 ? static_cast<unsigned>(std::stoul(argv[2])) : 300u;
  std::mt19937_64 rng(seed);
  std::vector<Kernel> ks = kernels();
  for (Kernel& k : ks)
    for (const Instruction& i : k.code) k.pmw.push_back(stub3::word(i));
  for (const Kernel& k : ks) {
    if (k.code.size() != k.words) { std::fprintf(stderr, "FAIL %s word count\n", k.name); ++failures; }
    const std::size_t nin = k.sync_in.size() + k.params.size() + k.state.size();
    // hand vectors: all 0.5 / 1.0-ish, plus zero (usually rejected), plus q31/i32 edges
    std::vector<std::vector<std::uint32_t>> hand;
    if (k.float_inputs) {
      hand.push_back(std::vector<std::uint32_t>(nin, 0x3f000000u));
      hand.push_back(std::vector<std::uint32_t>(nin, 0xbf400000u));
      hand.push_back(std::vector<std::uint32_t>(nin, 0u));
      std::vector<std::uint32_t> h(nin, 0x3e800000u);
      h[0] = 0x7f800000u;  // inf operand
      hand.push_back(h);
    } else {
      hand.push_back(std::vector<std::uint32_t>(nin, 0x40000000u));
      hand.push_back(std::vector<std::uint32_t>(nin, 0x80000000u));
      hand.push_back(std::vector<std::uint32_t>(nin, 0x7fffffffu));
      hand.push_back(std::vector<std::uint32_t>(nin, 0u));
    }
    for (const auto& h : hand) run_vector(k, h, __LINE__);
    for (unsigned n = 0; n < per && failures < 10; ++n) {
      std::vector<std::uint32_t> v(nin);
      for (auto& x : v) {
        const std::uint32_t r = static_cast<std::uint32_t>(rng());
        if (k.float_inputs) {
          const unsigned e = 112u + static_cast<unsigned>(rng() % 20);  // ~2^-15 .. 2^4
          x = (r & 0x807fffffu) | (e << 23);
          if (rng() % 16 == 0) x = 0u;
          if (rng() % 16 == 0) x &= 0xfff00000u;  // short significands: exact sums, ties
        } else {
          x = rng() % 8 == 0 ? (r & 0x80000003u) : r;
        }
      }
      if (std::string(k.name) == "phase_acc") v[1] &= 0x7fffffffu;  // phase >= 0 mostly
      run_vector(k, v, __LINE__);
    }
  }
  // Flow negatives on gain_f32 (v0.2 rules carried over).
  {
    const Kernel& g = ks[0];
    const std::vector<std::uint32_t> in = {0x3f000000u, 0x3f000000u};
    Machine m = setup(g, 1, 0, in);
    m.l[7] = 2;
    lab::v3::RunResult r = lab::v3::run(m, 0x8192, 64);
    MT_ERR(r.error, Error::unsupported_state);
    MT_CHECK(r.steps == 0);
    m = setup(g, 1, 0, in);
    m.pm.erase(0x9004);
    r = lab::v3::run(m, 0x8192, 64);
    MT_ERR(r.error, Error::bad_address);
    MT_CHECK(r.steps == 4 && r.pc == 0x9004 && m.pending_slots == 1);
    m = setup(g, 1, 0, in);
    m.pm[0x9003] = stub3::word(J());
    r = lab::v3::run(m, 0x8192, 64);
    MT_ERR(r.error, Error::bad_sequence);
    MT_CHECK(r.steps == 3 && r.pc == 0x9003 && m.pending_slots == 2 && m.pending_target == 0x8192);
    m = setup(g, 1, 0, in);
    r = lab::v3::run(m, 0x8192, 4);
    MT_ERR(r.error, Error::step_limit);
    MT_CHECK(r.steps == 4 && r.pc == 0x9004);
    m = setup(g, 1, 0, in);
    m.pm[0x9001] = stub3::word_error(Error::bad_word);
    MT_ERR(lab::v3::run(m, 0x8192, 64).error, Error::bad_word);
    m = setup(g, 1, 0, in);
    m.pm[0x9001] = stub3::word_empty();
    MT_ERR(lab::v3::run(m, 0x8192, 64).error, Error::unsupported);
    m = setup(g, 1, 0, in);
    Instruction n;
    n.op = Op::nop;
    m.pm[0x9003] = stub3::word(n);  // NOP in a delay slot: counts as a step
    r = lab::v3::run(m, 0x8192, 64);
    MT_ERR(r.error, Error::ok);
    MT_CHECK(r.steps == 5 && m.dm.at(0xC105) == sentinel_machine().r[2]);  // R2 never computed: stored as is
  }
  std::printf("kernel runs: ok=%llu rejected=%llu\n", static_cast<unsigned long long>(n_ok),
              static_cast<unsigned long long>(n_rej));
  if (n_ok < 1000u || n_rej < 100u) { std::fprintf(stderr, "FAIL coverage\n"); ++failures; }
  return finish("machine.v3.kernels");
}
