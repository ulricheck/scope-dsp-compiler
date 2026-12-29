// machine.v13.until: DOMAIN_V13 B4 (DO <label> UNTIL cond) as programs through
// step() / run() (stub words): the round 3 kernels t3_dot (flag written at
// e - 2), t3_dote1 (e - 1) and t3_dot4 (e - 3, 4-instruction body) for every
// recorded input (OBS, integration/studio_kit/observed/t3r3-20261229-142157.tsv:
// passes k + 2, k + 1, k + 1), a flag written at e, every termination
// condition against an independent pass-count formula, nesting inside a
// counter loop and a counter loop inside a condition loop, e < P + 3
// (bad_sequence), an unknown flag at the test (unsupported_state, Machine
// unchanged), atomicity of the e - 2 instruction, the DO field / domain checks,
// and the address bound at e = 0xFFFFFF.
#include "check_v13.hpp"

using namespace mt13;

namespace {

Instruction li(unsigned rn, std::uint32_t v) {
  Instruction i;
  i.op = Op::load_imm; i.rn = rn; i.imm = v;
  return i;
}
Instruction dag_imm(Dag d, unsigned k, std::uint32_t v) {
  Instruction i;
  i.op = Op::dag_load_imm; i.dag = d; i.ireg = k; i.imm = v;
  return i;
}
Instruction until(std::int32_t rel, Cond c) {
  Instruction i;
  i.op = Op::do_until; i.cond = c; i.imm = static_cast<std::uint32_t>(rel) & 0xffffffu;
  return i;
}
Instruction do_lce(std::int32_t rel, std::uint32_t n) {
  Instruction i;
  i.op = Op::do_lce; i.count = n; i.imm = static_cast<std::uint32_t>(rel) & 0xffffffu;
  return i;
}
Instruction modify11() {
  Instruction i;
  i.op = Op::modify; i.ireg = 1; i.mreg = 1;
  return i;
}
Instruction pass_r2_r1() { return op3(Op::pass_i32, 2, 1, 0); }
Instruction halve_r1() { return op3(Op::lshift_r, 1, 1, 9); }  // R1 = LSHIFT R1 BY R9 (R9 = -1)

constexpr std::uint32_t B = 0x6000u;  // I1 counts passes (MODIFY, no access)

// The probe prelude of t3_dot / t3_dote1 / t3_dot4: R0 = input clamped to 1..3,
// R1 = 1 << (R0 - 1), R9 = -1, R2 = PASS R1 (AZ = 0), L1 = 0, B1 = B (sets I1), M1 = 1.
std::vector<Instruction> prelude() {
  return {li(12, 1), li(13, 3), op3(Op::max_i32, 0, 0, 12), op3(Op::min_i32, 0, 0, 13), li(4, 1),
          op3(Op::sub_i32, 0, 0, 4), op3(Op::lshift_r, 1, 4, 0), li(9, 0xffffffffu), pass_r2_r1(),
          dag_imm(Dag::l, 1, 0), dag_imm(Dag::b, 1, B), dag_imm(Dag::m, 1, 1)};
}

struct Kernel { const char* name; std::vector<Instruction> body; };
// Bodies after the DO (the DO's RELADDR is the body length).
const Kernel kernels[] = {
    {"t3_dot", {pass_r2_r1(), modify11(), halve_r1()}},                 // AZ at e - 2
    {"t3_dote1", {halve_r1(), pass_r2_r1(), modify11()}},               // AZ at e - 1
    {"t3_dot4", {pass_r2_r1(), modify11(), halve_r1(), nop()}},         // AZ at e - 3
    {"az_at_e", {halve_r1(), modify11(), pass_r2_r1()}},                // AZ at e (not recorded)
};

// Runs a kernel for input k; returns passes (I1 - B) and final R1.
struct Res { Error e; std::uint32_t passes, r1; std::uint64_t steps; Machine m; };
Res run_kernel(const Kernel& k, std::uint32_t input) {
  Machine m = machine(lab::v13::mode1_default);
  m.r[0] = input;
  std::vector<Instruction> prog = prelude();
  prog.push_back(until(static_cast<std::int32_t>(k.body.size()), Cond::eq));
  for (const Instruction& i : k.body) prog.push_back(i);
  prog.push_back(nop());
  const std::uint32_t at = 0x100u;
  load(m, at, prog);
  m.pc = at;
  const std::uint32_t stop = at + static_cast<std::uint32_t>(prog.size()) - 1u;
  const RunResult r = lab::v13::run(m, stop, 10000);
  return {r.error, m.i[1] - B, m.r[1], r.steps, m};
}

void kernels_obs() {
  struct Row { const char* kernel; std::uint32_t input, passes; };
  // OBS rows: t3_dot k1 k2 k3 k0_clamp kneg_clamp kmin_clamp; t3_dote1 / t3_dot4 k1 k2 k3. Final R1 = 0.
  const Row rows[] = {
      {"t3_dot", 1u, 3u}, {"t3_dot", 2u, 4u}, {"t3_dot", 3u, 5u}, {"t3_dot", 0u, 3u},
      {"t3_dot", 0xffffffffu, 3u}, {"t3_dot", 0x80000000u, 3u},
      {"t3_dote1", 1u, 2u}, {"t3_dote1", 2u, 3u}, {"t3_dote1", 3u, 4u},
      {"t3_dot4", 1u, 2u}, {"t3_dot4", 2u, 3u}, {"t3_dot4", 3u, 4u},
  };
  for (const Row& row : rows) {
    for (const Kernel& k : kernels) {
      if (std::string(k.name) != row.kernel) continue;
      const Res r = run_kernel(k, row.input);
      if (r.e != Error::ok || r.passes != row.passes || r.r1 != 0u || !r.m.loop_stack.empty() ||
          !r.m.pc_stack.empty()) {
        std::fprintf(stderr, "FAIL %s input %08x: %s passes %u (row %u) R1 %08x loops %zu\n", row.kernel, row.input,
                     name(r.e), r.passes, row.passes, r.r1, r.m.loop_stack.size());
        ++failures;
      }
    }
  }
  // The model's pass counts for k = 1..3: dot k + 2, dote1 / dot4 / az_at_e k + 1.
  for (std::uint32_t kk = 1; kk <= 3; ++kk) {
    const std::uint32_t want[] = {kk + 2u, kk + 1u, kk + 1u, kk + 1u};
    for (unsigned j = 0; j < 4; ++j) {
      const Res r = run_kernel(kernels[j], kk);
      if (r.e != Error::ok || r.passes != want[j]) {
        std::fprintf(stderr, "FAIL %s k=%u: %s passes %u want %u\n", kernels[j].name, kk, name(r.e), r.passes, want[j]);
        ++failures;
      }
      // Steps: 12 prelude + DO + passes * body.
      MT13_CHECK(r.steps == 13u + static_cast<std::uint64_t>(want[j]) * kernels[j].body.size());
    }
  }
}

// The Loop record through one t3_dot pass, step by step.
void loop_record() {
  const Kernel& k = kernels[0];
  Machine m = machine();
  m.r[1] = 1u; m.r[9] = 0xffffffffu;
  m.b[1] = B; m.i[1] = B; m.m[1] = 1u;
  load(m, 0x10, {until(3, Cond::eq), k.body[0], k.body[1], k.body[2], nop()});
  m.pc = 0x10;
  MT13_ERR(lab::v13::step(m), Error::ok);  // DO
  MT13_CHECK(m.loop_stack.size() == 1u && m.pc_stack.size() == 1u && m.pc_stack[0] == 0x11u);
  MT13_CHECK((m.loop_stack[0] == Loop{0x13u, 0u, Cond::eq, false}));
  // pass 1: az = 0 at the test
  MT13_ERR(lab::v13::step(m), Error::ok);  // e - 2: PASS R1 (R1 = 1, az = 0)
  MT13_CHECK(!m.loop_stack[0].ending && m.pc == 0x12u);
  MT13_ERR(lab::v13::step(m), Error::ok);  // e - 1
  MT13_ERR(lab::v13::step(m), Error::ok);  // e: R1 = 0, loop back
  MT13_CHECK(m.pc == 0x11u && m.r[1] == 0u && !m.loop_stack[0].ending);
  // pass 2: test sees az = 0 (pass 1's PASS), the PASS sets az = 1
  MT13_ERR(lab::v13::step(m), Error::ok);
  MT13_CHECK(!m.loop_stack[0].ending && m.status.az);
  MT13_ERR(lab::v13::step(m), Error::ok);
  MT13_ERR(lab::v13::step(m), Error::ok);
  MT13_CHECK(m.pc == 0x11u);
  // pass 3: test true -> ending recorded at e - 2, exit at e
  MT13_ERR(lab::v13::step(m), Error::ok);
  MT13_CHECK(m.loop_stack[0].ending);
  MT13_ERR(lab::v13::step(m), Error::ok);
  MT13_CHECK(m.loop_stack[0].ending && m.pc == 0x13u);
  MT13_ERR(lab::v13::step(m), Error::ok);
  MT13_CHECK(m.pc == 0x14u && m.loop_stack.empty() && m.pc_stack.empty() && m.i[1] == B + 3u);
  // At e with ending = false but the flag now true: still loops back (the test is at e - 2 only).
  Machine n = machine();
  load(n, 0x10, {until(3, Cond::eq), nop(), nop(), nop(), nop()});
  n.loop_stack.push_back({0x13u, 0u, Cond::eq, false});
  n.pc_stack.push_back(0x11u);
  n.pc = 0x13u; n.status.az = true;
  MT13_ERR(lab::v13::step(n), Error::ok);
  MT13_CHECK(n.pc == 0x11u && n.loop_stack.size() == 1u);
  // ...and with ending = true but the flag now false: exits.
  n.loop_stack[0].ending = true; n.pc = 0x13u; n.status.az = false;
  MT13_ERR(lab::v13::step(n), Error::ok);
  MT13_CHECK(n.pc == 0x14u && n.loop_stack.empty() && n.pc_stack.empty());
}

// Every condition: body (e - 2) R1 = R1 + R5, (e - 1) MODIFY, (e) NOP; R1 = s
// with flags from PASS R1 before the DO. The test at pass j sees the flags of
// v = s + d (j - 1); passes = the first j >= 1 with c(v).
bool holds(Cond c, std::int64_t v) {
  switch (c) {
    case Cond::eq: return v == 0;
    case Cond::ne: return v != 0;
    case Cond::lt: return v < 0;
    case Cond::ge: return v >= 0;
    case Cond::le: return v <= 0;
    default: return v > 0;  // gt
  }
}
void all_conditions() {
  const Cond cs[] = {Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};
  for (const Cond c : cs) {
    for (const std::int32_t s : {-3, -1, 0, 1, 4}) {
      for (const std::int32_t d : {-1, 1}) {
        std::int64_t want = 0;
        for (std::int64_t j = 1; j <= 20; ++j)
          if (holds(c, s + d * (j - 1))) { want = j; break; }
        Machine m = machine();
        m.r[1] = static_cast<std::uint32_t>(s); m.r[5] = static_cast<std::uint32_t>(d);
        m.b[1] = B; m.i[1] = B; m.m[1] = 1u;
        load(m, 0x10, {pass_r2_r1(), until(3, c), op3(Op::add_i32, 1, 1, 5), modify11(), nop(), nop()});
        m.pc = 0x10;
        const RunResult r = lab::v13::run(m, 0x15, 200);
        if (want == 0) {  // never true within 20 passes: runs to the step limit
          MT13_ERR(r.error, Error::step_limit);
          MT13_CHECK(m.loop_stack.size() == 1u);
          continue;
        }
        if (r.error != Error::ok || m.i[1] - B != static_cast<std::uint32_t>(want)) {
          std::fprintf(stderr, "FAIL cond %u s %d d %d: %s passes %u want %lld\n", static_cast<unsigned>(c), s, d,
                       name(r.error), m.i[1] - B, static_cast<long long>(want));
          ++failures;
        }
      }
    }
  }
}

// Nesting: a condition loop inside a counter loop (count 2), and a counter loop
// (count 3) inside a condition loop.
void nesting() {
  for (std::uint32_t kk = 1; kk <= 3; ++kk) {
    Machine m = machine();
    m.r[0] = kk - 1u; m.r[4] = 1u; m.r[9] = 0xffffffffu;
    m.b[1] = B; m.i[1] = B; m.m[1] = 1u;
    // 0x20 DO 0x29 (LCE, 2); 0x21 R1 = LSHIFT R4 BY R0; 0x22 R2 = PASS R1; 0x23 DO 0x26 UNTIL EQ;
    // 0x24..0x26 t3_dot body; 0x27..0x29 NOP (0x29 = outer e); 0x2a stop.
    load(m, 0x20, {do_lce(9, 2), op3(Op::lshift_r, 1, 4, 0), pass_r2_r1(), until(3, Cond::eq), pass_r2_r1(),
                   modify11(), halve_r1(), nop(), nop(), nop(), nop()});
    m.pc = 0x20;
    const RunResult r = lab::v13::run(m, 0x2a, 1000);
    MT13_ERR(r.error, Error::ok);
    MT13_CHECK(m.i[1] - B == 2u * (kk + 2u) && m.loop_stack.empty() && m.pc_stack.empty());
  }
  {
    // 0x2f R6 = PASS R6 (R6 = 0: az = 1); 0x30 DO 0x37 UNTIL NE;
    // 0x31 DO 0x32 (LCE, 3); 0x32 MODIFY (e of the inner counter loop);
    // 0x33 R7 = LSHIFT R7 BY R8 (R7 = 1, R8 = 1; no az); 0x34 NOP; 0x35 R6 = PASS R7 (outer e - 2:
    // the test runs before it); 0x36 NOP; 0x37 NOP (outer e). Pass 1 tests az = 1 (NE false),
    // pass 2 tests the PASS of pass 1 (az = 0, NE true): 2 passes, 6 MODIFYs, R7 = 4.
    Machine m = machine();
    m.r[6] = 0u; m.r[7] = 1u; m.r[8] = 1u;
    m.b[1] = B; m.i[1] = B; m.m[1] = 1u;
    load(m, 0x2f, {op3(Op::pass_i32, 6, 6, 0), until(7, Cond::ne), do_lce(1, 3), modify11(), op3(Op::lshift_r, 7, 7, 8),
                   nop(), op3(Op::pass_i32, 6, 7, 0), nop(), nop(), nop()});
    m.pc = 0x2f;
    const RunResult r = lab::v13::run(m, 0x38, 1000);
    MT13_ERR(r.error, Error::ok);
    MT13_CHECK(m.i[1] - B == 6u && m.r[7] == 4u && m.loop_stack.empty() && m.pc_stack.empty());
  }
  // Nesting rules as DOMAIN_V7: an inner DO UNTIL ending in the outer loop's last three -> unsupported_state.
  {
    Machine m = machine();
    load(m, 0x20, {do_lce(6, 2), until(4, Cond::eq), nop(), nop(), nop(), nop(), nop()});
    m.pc = 0x20;
    MT13_ERR(lab::v13::step(m), Error::ok);
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);  // e = 0x25 > e_out - 3 = 0x23
    MT13_CHECK(m == before);
  }
}

// Errors: e < P + 3, an unknown flag at the test, the e - 2 instruction failing,
// branches in the body, field checks, the domain checks, the address bound.
void errors() {
  // e < P + 3: bad_sequence (also for e <= P: NOTES_V13.md A13-3), Machine unchanged.
  for (const std::int32_t rel : {1, 2, 0, -1, -0x800000}) {
    Machine m = machine();
    load(m, 0x40, {until(rel, Cond::eq)});
    m.pc = 0x40;
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::bad_sequence);
    MT13_CHECK(m == before);
    Machine x = machine();
    x.pc = 0x40;
    MT13_ERR(EXEC(x, until(rel, Cond::eq)), Error::bad_sequence);
  }
  {
    Machine m = machine();
    m.pc = 0x40;
    MT13_ERR(EXEC(m, until(3, Cond::gt)), Error::ok);  // execute(): pushes, pc unchanged
    MT13_CHECK(m.pc == 0x40u && m.pc_stack == std::vector<std::uint32_t>{0x41u});
    MT13_CHECK((m.loop_stack == std::vector<Loop>{Loop{0x43u, 0u, Cond::gt, false}}));
  }
  // An unknown flag at the test: unsupported_state, Machine unchanged (at e - 2 only).
  for (const Cond c : {Cond::eq, Cond::lt}) {
    Machine m = machine();
    load(m, 0x10, {until(3, c), nop(), nop(), nop(), nop()});
    m.pc = 0x10;
    if (c == Cond::eq) m.unknown.az = true; else m.unknown.an = true;
    MT13_ERR(lab::v13::step(m), Error::ok);  // the DO does not read the condition
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);
    MT13_CHECK(m == before);
    // An unknown flag the condition does not depend on: fine (LT with az unknown, an = 0 known).
    if (c == Cond::lt) {
      m.unknown.an = false; m.unknown.az = true;
      MT13_ERR(lab::v13::step(m), Error::ok);
      MT13_CHECK(m.pc == 0x12u && !m.loop_stack[0].ending);
    }
  }
  {
    // Unknown flag elsewhere in the body (not at e - 2): no error.
    Machine m = machine();
    load(m, 0x10, {until(3, Cond::eq), nop(), nop(), nop(), nop()});
    m.pc = 0x10;
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_ERR(lab::v13::step(m), Error::ok);  // e - 2, az = 0 known
    m.unknown.az = true;
    MT13_ERR(lab::v13::step(m), Error::ok);  // e - 1
    MT13_ERR(lab::v13::step(m), Error::ok);  // e: loop back
    MT13_CHECK(m.pc == 0x11u);
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);  // next pass's test
    MT13_CHECK(m == before);
  }
  // The e - 2 instruction fails: nothing recorded, Machine unchanged.
  {
    Machine m = machine();
    m.r[1] = 0x80000000u; m.r[2] = 0x3f800000u;  // -0 * 1: outside N0
    load(m, 0x10, {until(3, Cond::eq), op3(Op::mul_f32, 3, 1, 2), nop(), nop(), nop()});
    m.pc = 0x10; m.status.az = true;
    MT13_ERR(lab::v13::step(m), Error::ok);
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::unsupported_number);
    MT13_CHECK(m == before && !m.loop_stack[0].ending);
  }
  // A13-4: the test comes after fetch / decode and before the e - 2 instruction's own checks.
  {
    Machine m = machine();
    load(m, 0x10, {until(3, Cond::eq), op3(Op::pass_i32, 16, 1, 0), nop(), nop(), nop()});
    m.pc = 0x10;
    MT13_ERR(lab::v13::step(m), Error::ok);
    m.unknown.az = true;
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);  // the test, not bad_register
    m.unknown.az = false;
    MT13_ERR(lab::v13::step(m), Error::bad_register);
    m.pm.erase(0x11u);
    m.unknown.az = true;
    MT13_ERR(lab::v13::step(m), Error::bad_address);  // fetch before the test
  }
  // A13-3: e < P + 3 is bad_sequence before the DOMAIN_V7 domain checks (6 loops active).
  {
    Machine m = machine();
    m.pc = 0x100;
    for (unsigned k = 0; k < 6; ++k) {
      m.loop_stack.push_back({0x200u - k * 4u, 2u});
      m.pc_stack.push_back(0x50u);
    }
    MT13_ERR(EXEC(m, until(1, Cond::eq)), Error::bad_sequence);
    MT13_ERR(EXEC(m, until(0, Cond::eq)), Error::bad_sequence);
  }
  // A13-5: a counter loop's `ending` is ignored (counter rule at e).
  {
    Machine m = machine();
    load(m, 0x10, {nop(), nop(), nop(), nop()});
    m.loop_stack.push_back({0x13u, 5u, Cond::always, true});
    m.pc_stack.push_back(0x11u);
    m.pc = 0x13u;
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_CHECK(m.pc == 0x11u && m.loop_stack[0].remaining == 4u && m.loop_stack[0].ending);
  }
  // A branch in the body: unsupported_state (V7).
  {
    Machine m = machine();
    Instruction j; j.op = Op::jump; j.imm = 0x50;
    load(m, 0x10, {until(3, Cond::eq), j, nop(), nop(), nop()});
    m.pc = 0x10;
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);
  }
  // Field checks (unsupported), before bad_sequence.
  {
    Machine m = machine();
    m.pc = 0x40;
    Instruction i = until(3, Cond::always);
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(3, static_cast<Cond>(99));
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(3, Cond::eq); i.count = 1;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(3, Cond::eq); i.rx = 1;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(3, Cond::eq); i.cop = Op::add_i32;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(3, Cond::eq); i.delayed = true;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(3, Cond::eq); i.imm = 0x1000000u;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = until(1, Cond::eq); i.count = 1;  // unsupported before bad_sequence
    MT13_ERR(EXEC(m, i), Error::unsupported);
    // In a delay slot: bad_sequence.
    m.pending_slots = 2; m.pending_target = 0x80;
    MT13_ERR(EXEC(m, until(3, Cond::eq)), Error::bad_sequence);
    // Unused register fields are ignored (O7-5).
    m = machine(); m.pc = 0x40;
    i = until(3, Cond::eq); i.rn = 40; i.ireg = 9; i.ra = 3;
    MT13_ERR(EXEC(m, i), Error::ok);
  }
  // Domain checks (unsupported_state): e >= 2^24, 6 loops, 28 PC stack entries.
  {
    Machine m = machine();
    m.pc = 0xfffffeu;
    MT13_ERR(EXEC(m, until(3, Cond::eq)), Error::unsupported_state);
    m = machine();
    m.pc = 0x100;
    for (unsigned k = 0; k < 6; ++k) {
      m.loop_stack.push_back({0x200u - k * 4u, 2u});
      m.pc_stack.push_back(0x50u);
    }
    MT13_ERR(EXEC(m, until(3, Cond::eq)), Error::unsupported_state);
    m = machine();
    m.pc = 0x100;
    m.pc_stack.assign(28, 0x5u);
    MT13_ERR(EXEC(m, until(3, Cond::eq)), Error::unsupported_state);
  }
  // Address bound: a condition loop with e = 0xFFFFFF loops back fine; its last pass is bad_address.
  {
    Machine m = machine();
    load(m, 0xfffffcu, {until(3, Cond::eq), nop(), nop(), nop()});
    m.pc = 0xfffffcu;
    MT13_ERR(lab::v13::step(m), Error::ok);
    m.status.az = false;
    for (int k = 0; k < 3; ++k) MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_CHECK(m.pc == 0xfffffdu);
    m.status.az = true;
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_CHECK(m.loop_stack[0].ending);
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::bad_address);
    MT13_CHECK(m == before);
  }
  // Counter loops are unchanged: {e, n, always, false}, ending never set.
  {
    Machine m = machine();
    m.status.az = true;
    load(m, 0x10, {do_lce(3, 2), nop(), nop(), nop(), nop()});
    m.pc = 0x10;
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_CHECK((m.loop_stack[0] == Loop{0x13u, 2u, Cond::always, false}));
    const RunResult r = lab::v13::run(m, 0x14, 100);
    MT13_ERR(r.error, Error::ok);
    MT13_CHECK(r.steps == 6u && m.loop_stack.empty());
  }
}

}  // namespace

int main() {
  kernels_obs();
  loop_record();
  all_conditions();
  nesting();
  errors();
  return finish("machine.v13.until");
}
