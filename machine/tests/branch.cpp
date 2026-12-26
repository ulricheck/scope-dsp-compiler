// machine.v2.branch: step/run and JUMP (DB), driven by the TEST-ONLY stub decoder.
#include "check_v2.hpp"
#include "stub_words.hpp"

using namespace mt2;

namespace {

Error step_atomic(Machine& m, unsigned line) {
  const Machine before = m;
  const Error e = lab::v2::step(m);
  if (e != Error::ok && !same(m, before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on step error %s\n", line, name(e));
    ++failures;
  }
  return e;
}

// 0x10 JUMP 0x40 (DB); 0x11 DM(0,I0)=R1; 0x12 R2=DM(0,I0)
Machine program() {
  Machine m = sentinel_machine();
  m.pm.clear();
  m.pm[0x10] = stub::jump(0x40);
  m.pm[0x11] = stub::store(1, 0, 0);
  m.pm[0x12] = stub::load(2, 0, 0);
  m.i[0] = 0x5010u;
  m.pc = 0x10;
  return m;
}

}  // namespace

int main() {
  // Delay slots execute in order (slot 2 sees slot 1's store), exact pc sequence.
  {
    Machine m = program();
    const Machine start = m;
    MT_ERR(step_atomic(m, __LINE__), Error::ok);
    MT_CHECK(m.pc == 0x11 && m.pending_slots == 2 && m.pending_target == 0x40);
    MT_ERR(step_atomic(m, __LINE__), Error::ok);
    MT_CHECK(m.pc == 0x12 && m.pending_slots == 1 && m.dm.at(0x5010u) == start.r[1]);
    MT_ERR(step_atomic(m, __LINE__), Error::ok);
    MT_CHECK(m.pc == 0x40 && m.pending_slots == 0 && m.r[2] == start.r[1]);
    Machine ex = start;
    ex.pc = 0x40;
    ex.pending_target = 0x40;
    ex.dm[0x5010u] = start.r[1];
    ex.r[2] = start.r[1];
    MT_CHECK(same(m, ex));
  }
  // run: stop detection, step count, step_limit with exact partial state.
  {
    Machine m = program();
    lab::v2::RunResult r = lab::v2::run(m, 0x40, 3);
    MT_ERR(r.error, Error::ok);
    MT_CHECK(r.steps == 3 && r.pc == 0x40 && m.pc == 0x40);
    Machine a = program();
    r = lab::v2::run(a, 0x40, 2);
    MT_ERR(r.error, Error::step_limit);
    MT_CHECK(r.steps == 2 && r.pc == 0x12 && a.pc == 0x12 && a.pending_slots == 1);
    Machine z = program();
    const Machine z0 = z;
    r = lab::v2::run(z, 0x40, 0);
    MT_ERR(r.error, Error::step_limit);
    MT_CHECK(r.steps == 0 && same(z, z0));
    // already at stop with nothing pending: ok, 0 steps, even with max_steps 0
    r = lab::v2::run(z, 0x10, 0);
    MT_ERR(r.error, Error::ok);
    MT_CHECK(r.steps == 0 && r.pc == 0x10 && same(z, z0));
    // stop_pc reached inside the delay slots is not a stop: run continues past it,
    // reaches 0x40 (no word) and fails there with the state before that fetch.
    Machine s = program();
    r = lab::v2::run(s, 0x11, 100);
    MT_ERR(r.error, Error::bad_address);
    MT_CHECK(r.steps == 3 && r.pc == 0x40 && s.pc == 0x40 && s.pending_slots == 0);
  }
  // Missing PM word, and pc outside 24 bits.
  {
    Machine m = program();
    m.pc = 0x13;
    MT_ERR(step_atomic(m, __LINE__), Error::bad_address);
    m.pc = 0x01000010u;  // >= 2^24, even with a word present there
    m.pm[0x01000010u] = stub::store(1, 0, 0);
    MT_ERR(step_atomic(m, __LINE__), Error::bad_address);
    // sequential pc would leave the 24-bit space
    m.pc = 0xffffffu;
    m.pm[0xffffffu] = stub::store(1, 0, 0);
    MT_ERR(step_atomic(m, __LINE__), Error::bad_address);
    // ...but the last delay slot at 0xFFFFFF goes to the target: ok
    m.pending_slots = 1;
    m.pending_target = 0x20;
    MT_ERR(step_atomic(m, __LINE__), Error::ok);
    MT_CHECK(m.pc == 0x20 && m.pending_slots == 0);
  }
  // Jump in either delay slot -> bad_sequence, state before that step.
  for (unsigned slot = 1; slot <= 2; ++slot) {
    Machine m = program();
    m.pm[0x10 + slot] = stub::jump(0x80);
    const lab::v2::RunResult r = lab::v2::run(m, 0x40, 10);
    MT_ERR(r.error, Error::bad_sequence);
    MT_CHECK(r.steps == slot && m.pc == 0x10 + slot && m.pending_slots == 3 - slot &&
             m.pending_target == 0x40);
  }
  // Decoder results pass through; an ok-without-instruction reply is rejected.
  {
    Machine m = program();
    m.pc = 0x30;
    m.pm[0x30] = 0x0001000000000000ULL;  // bit 48 set -> stub says bad_word
    MT_ERR(step_atomic(m, __LINE__), Error::bad_word);
    m.pm[0x30] = stub::err_unsupported();
    MT_ERR(step_atomic(m, __LINE__), Error::unsupported);
    m.pm[0x30] = stub::err_bad_word();
    MT_ERR(step_atomic(m, __LINE__), Error::bad_word);
    m.pm[0x30] = stub::ok_empty();
    MT_ERR(step_atomic(m, __LINE__), Error::unsupported);
    m.pm[0x30] = stub::bad_index();  // execute errors propagate through step
    MT_ERR(step_atomic(m, __LINE__), Error::bad_register);
    m.pm[0x30] = 0x123456789abcULL;  // not a stub word
    MT_ERR(step_atomic(m, __LINE__), Error::unsupported);
  }
  // execute(jump) only arms; pc unchanged. Forms.
  {
    Machine m = sentinel_machine();
    const Machine b = m;
    MT_ERR(exec_atomic(m, jump(0xffffffu), __LINE__), Error::ok);
    Machine ex = b;
    ex.pending_slots = 2;
    ex.pending_target = 0xffffffu;
    MT_CHECK(same(m, ex));
    MT_ERR(exec_atomic(m, jump(0x10), __LINE__), Error::bad_sequence);
    Machine n = sentinel_machine();
    MT_ERR(exec_atomic(n, jump(0x01000000u), __LINE__), Error::unsupported);
    Instruction nd = jump(0x10);
    nd.delayed = false;
    MT_ERR(exec_atomic(n, nd, __LINE__), Error::unsupported);
    n.pending_slots = 1;  // unsupported beats bad_sequence
    MT_ERR(exec_atomic(n, jump(0x01000000u), __LINE__), Error::unsupported);
  }
  // A jump to the very next address: slots at 0x21, 0x22, then pc = 0x21.
  {
    Machine m = sentinel_machine();
    m.pm.clear();
    m.pm[0x20] = stub::jump(0x21);
    m.pm[0x21] = stub::load(3, 0, 0);
    m.pm[0x22] = stub::load(4, 0, 0);
    m.i[0] = 0x5000u;
    m.pc = 0x20;
    for (int k = 0; k < 3; ++k) MT_ERR(step_atomic(m, __LINE__), Error::ok);
    MT_CHECK(m.pc == 0x21 && m.pending_slots == 0);
  }
  return finish("machine.v2.branch");
}
