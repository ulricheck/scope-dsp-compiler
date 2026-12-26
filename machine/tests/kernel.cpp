// machine.v2.kernel: the GAIN.md kernel, STUB-ENCODED (made-up words from
// stub_words.hpp, not the real encodings in gain.tsv), run with I7 = 0 and 1.
// Logical listing (integration/kernels/GAIN.md):
//   0x9000 R0 = DM(0xC100, I7); 0x9001 R1 = DM(0xC102, I7); 0x9002 JUMP 0x8192 (DB)
//   0x9003 R2 = R0 * R1 (SSFR); 0x9004 DM(0xC104, I7) = R2; stop pc 0x8192
#include "check_v2.hpp"
#include "stub_words.hpp"

using namespace mt2;

namespace {

Machine kernel(unsigned i7, std::uint32_t in, std::uint32_t vol) {
  Machine m = sentinel_machine();
  m.pm.clear();
  m.pm[0x9000] = stub::load(0, 7, 0xC100);
  m.pm[0x9001] = stub::load(1, 7, 0xC102);
  m.pm[0x9002] = stub::jump(0x8192);
  m.pm[0x9003] = stub::ssfr(2, 0, 1);
  m.pm[0x9004] = stub::store(2, 7, 0xC104);
  m.i[7] = i7;
  m.l[7] = 0;
  m.regions.push_back({0xC100u, 0xC103u, true, false});  // sync inputs
  m.regions.push_back({0xC104u, 0xC105u, true, true});   // sync output pair
  for (std::uint32_t a = 0xC100u; a <= 0xC105u; ++a) m.dm[a] = 0xbad00000u + a;  // other half
  m.dm[0xC100u + i7] = in;
  m.dm[0xC102u + i7] = vol;
  m.pc = 0x9000;
  return m;
}

struct Vec { std::uint32_t in, vol, out; };

}  // namespace

int main() {
  const Vec good[] = {
      {0x40000000u, 0x40000000u, 0x20000000u}, {0x80000000u, 0x40000000u, 0xc0000000u},
      {0x7fffffffu, 0x7fffffffu, 0x7ffffffeu}, {0x80000000u, 0x80000001u, 0x7fffffffu},
      {0xfffffffbu, 0x20000000u, 0xffffffffu}, {0x00000000u, 0x7fffffffu, 0x00000000u},
      {0x12345678u, 0x40000000u, 0x091a2b3cu},
  };
  for (unsigned i7 = 0; i7 < 2; ++i7) {
    for (const Vec& v : good) {
      Machine m = kernel(i7, v.in, v.vol);
      const Machine start = m;
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::ok);
      MT_CHECK(r.steps == 5 && r.pc == 0x8192);
      Machine ex = start;
      ex.r[0] = v.in;
      ex.r[1] = v.vol;
      ex.r[2] = v.out;
      ex.status.mn = (v.out >> 31) != 0u;
      ex.status.mv = ex.status.mu = ex.status.mi = false;
      ex.dm[0xC104u + i7] = v.out;
      ex.pc = 0x8192;
      ex.pending_slots = 0;
      ex.pending_target = 0x8192;
      if (!same(m, ex)) {
        std::fprintf(stderr, "FAIL kernel I7=%u in=%08x vol=%08x out=%08x\n", i7, v.in, v.vol,
                     m.dm[0xC104u + i7]);
        ++failures;
      }
      // exactly 5: a bound of 5 suffices, 4 does not
      Machine b5 = kernel(i7, v.in, v.vol);
      MT_ERR(lab::v2::run(b5, 0x8192, 5).error, Error::ok);
      Machine b4 = kernel(i7, v.in, v.vol);
      const lab::v2::RunResult r4 = lab::v2::run(b4, 0x8192, 4);
      MT_ERR(r4.error, Error::step_limit);
      MT_CHECK(r4.steps == 4 && r4.pc == 0x9004 && b4.pending_slots == 1);
    }
    // Numeric rejection in delay slot 1 (DOMAIN_V2 run example).
    const std::uint32_t rej[][2] = {{0x80000000u, 0x80000000u},   // (a)
                                     {0x40000000u, 0x7fffffffu},   // (b) tie
                                     {0x00000001u, 0x00000001u}};  // (c)
    for (const auto& p : rej) {
      Machine m = kernel(i7, p[0], p[1]);
      const Machine start = m;
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::unsupported_number);
      MT_CHECK(r.steps == 3 && r.pc == 0x9003);
      Machine ex = start;
      ex.r[0] = p[0];
      ex.r[1] = p[1];
      ex.pc = 0x9003;
      ex.pending_slots = 2;
      ex.pending_target = 0x8192;
      MT_CHECK(same(m, ex));
    }
    // Negative cases (GAIN.md acceptance 4).
    {
      Machine m = kernel(i7, 0x40000000u, 0x40000000u);
      m.l[7] = 4;
      const Machine s0 = m;
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::unsupported_state);
      MT_CHECK(r.steps == 0 && same(m, s0));
    }
    {
      Machine m = kernel(i7, 0x40000000u, 0x40000000u);
      m.regions.pop_back();  // no writable output region
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::bad_address);
      MT_CHECK(r.steps == 4 && r.pc == 0x9004 && m.pending_slots == 1 && m.r[2] == 0x20000000u);
    }
    {
      Machine m = kernel(i7, 0x40000000u, 0x40000000u);
      m.dm.erase(0xC102u + i7);  // uninitialised Vol
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::bad_address);
      MT_CHECK(r.steps == 1 && r.pc == 0x9001);
    }
    {
      Machine m = kernel(i7, 0x40000000u, 0x40000000u);
      m.pm.erase(0x9004);
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::bad_address);
      MT_CHECK(r.steps == 4 && r.pc == 0x9004);
    }
    {
      Machine m = kernel(i7, 0x40000000u, 0x40000000u);
      m.pm[0x9003] = stub::jump(0x9000);  // jump in delay slot
      const lab::v2::RunResult r = lab::v2::run(m, 0x8192, 100);
      MT_ERR(r.error, Error::bad_sequence);
      MT_CHECK(r.steps == 3 && r.pc == 0x9003 && m.pending_slots == 2);
    }
  }
  return finish("machine.v2.kernel");
}
