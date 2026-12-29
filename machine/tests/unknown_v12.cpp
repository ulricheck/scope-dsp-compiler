// machine.v12.unknown: DOMAIN_V12 §1. Unknown flags produced by the lifted
// cases and absorbed by later known writes; sticky flags (known 1 stays known,
// an unknown contribution makes a 0 unknown, a known 0 contribution changes
// nothing); conditions EQ NE LT GE LE GT with each of az, an, af, av unknown,
// for both "same outcome" and "indeterminate -> unsupported_state", their
// position in the error order (DOMAIN_V8 §5), conditional computes and branches,
// step() / run(); the canonical-form rule (A12-1) and an unknown AC read by the
// carry ops (A12-2).
#include "check_v12.hpp"
#include "stub11.hpp"

using namespace mt12;

namespace {

// ---- conditions: hand-derived truth table ----------------------------------------------
// Expected outcome per condition: 'T' taken, 'F' skipped, 'U' unsupported_state.
struct CondCase {
  const char* what;
  Status known;   // values of the known flags (unknown ones false)
  Status unk;     // unknown flags
  const char* eq_ne_lt_ge_le_gt;
};
Status st(bool az, bool an, bool af, bool av) {
  Status s{};
  s.az = az; s.an = an; s.af = af; s.av = av;
  return s;
}
const CondCase cond_cases[] = {
    // an unknown
    {"an? az=0 af=1", st(0, 0, 1, 0), st(0, 1, 0, 0), "FTUUUU"},
    {"an? az=1 af=1", st(1, 0, 1, 0), st(0, 1, 0, 0), "TFUUUU"},  // an = 1 gives az&an
    {"an? az=0 af=0 av=0", st(0, 0, 0, 0), st(0, 1, 0, 0), "FTUUUU"},
    // az unknown
    {"az? an=0 af=1", st(0, 0, 1, 0), st(1, 0, 0, 0), "UUFTUU"},  // LT = an, GE = !an: same
    {"az? an=1 af=1", st(0, 1, 1, 0), st(1, 0, 0, 0), "UUUUUU"},  // az = 1 gives az&an
    // av unknown
    {"av? af=1 an=1", st(0, 1, 1, 0), st(0, 0, 0, 1), "FTTFTF"},  // af = 1: av is not read
    {"av? af=1 az=1", st(1, 0, 1, 0), st(0, 0, 0, 1), "TFFTTF"},
    {"av? af=0", st(0, 0, 0, 0), st(0, 0, 0, 1), "FTUUUU"},       // av = 1 gives !af&av
    // af unknown
    {"af? av=0 an=0", st(0, 0, 0, 0), st(0, 0, 1, 0), "FTFTFT"},  // av = 0: af is not read
    {"af? av=1 an=1", st(0, 1, 0, 1), st(0, 0, 1, 0), "FTUUUU"},  // af = 0 gives !af&av
    {"af? az=1 av=0", st(1, 0, 0, 0), st(0, 0, 1, 0), "TFFTTF"},
    // several unknown
    {"af? av? az=0 an=0", st(0, 0, 0, 0), st(0, 0, 1, 1), "FTUUUU"},
    {"an? av? af=1 az=0 (FIX +2^31)", st(0, 0, 1, 0), st(0, 1, 0, 1), "FTUUUU"},
    {"az? an?", st(0, 0, 1, 0), st(1, 1, 0, 0), "UUUUUU"},
    {"all four", st(0, 0, 0, 0), st(1, 1, 1, 1), "UUUUUU"},
    // none of the four unknown (other flags unknown): the v0.11 rule
    {"known", st(0, 1, 1, 0), st(0, 0, 0, 0), "FTTFTF"},
};
const Cond conds[6] = {Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};

void conditions() {
  for (const CondCase& c : cond_cases)
    for (unsigned k = 0; k < 6; ++k)
      for (unsigned form = 0; form < 3; ++form) {
        Machine m = machine();
        m.status = c.known;
        m.unknown = c.unk;
        m.unknown.sv = m.unknown.mn = m.unknown.avs = true;  // never read by a condition
        m.r[1] = 0x10u; m.r[2] = 0x20u;
        m.pc = 0x300;
        const Machine before = m;
        Instruction i;
        if (form == 0) {
          i = op3(Op::add_i32, 3, 1, 2, conds[k]);   // conditional compute
        } else if (form == 1) {
          i.op = Op::jump; i.imm = 0x400; i.cond = conds[k];  // conditional branch
        } else {
          i.op = Op::jump_pc6; i.imm = 2; i.cond = conds[k];  // ELSE compute
          i.cop = Op::add_i32; i.else_compute = true; i.rn = 3; i.rx = 1; i.ry = 2;
        }
        const Error e = EXEC(m, i);
        const char want = c.eq_ne_lt_ge_le_gt[k];
        bool ok = true;
        if (want == 'U') {
          ok = e == Error::unsupported_state && m == before;
        } else {
          const bool taken = want == 'T';
          if (e != Error::ok) ok = false;
          else if (form == 0) ok = taken ? (m.r[3] == 0x30u && !m.unknown.az && !m.unknown.an && !m.unknown.av &&
                                            !m.unknown.af && m.unknown.sv)
                                         : m == before;
          else if (form == 1) ok = m.pc == (taken ? 0x400u : 0x300u) && m.status == before.status &&
                                   m.unknown == before.unknown;
          else ok = taken ? (m.pc == 0x302u && m.r[3] == before.r[3]) : (m.pc == 0x300u && m.r[3] == 0x30u);
        }
        if (!ok) {
          std::fprintf(stderr, "FAIL cond %s cond#%u form %u: want %c got %s\n", c.what, k, form, want, name(e));
          ++failures;
        }
        // TRUE reads no flag.
        Machine t = before;
        Instruction a = op3(Op::add_i32, 3, 1, 2);
        MT12_ERR(EXEC(t, a), Error::ok);
      }
}

// The §1 example: after a FIX that produced +2^31, EQ is false and LT is unsupported_state.
void fix_example() {
  Machine m = machine();
  m.r[1] = 0x4f000000u;
  MT12_ERR(EXEC(m, op3(Op::fix_f32, 2, 1, 0)), Error::ok);
  MT12_CHECK(m.r[2] == 0xffffffffu && m.unknown.an && m.unknown.av && m.unknown.avs);
  MT12_CHECK(m.unknown.ai && m.unknown.ais);  // ruling D12-1
  Machine a = m;
  MT12_ERR(EXEC(a, op3(Op::add_i32, 3, 1, 1, Cond::eq)), Error::ok);
  MT12_CHECK(a == m);  // EQ false: no change
  MT12_ERR(EXEC(a, op3(Op::add_i32, 3, 1, 1, Cond::ne)), Error::ok);
  MT12_CHECK(a.r[3] == 0x9e000000u);
  a = m;
  MT12_ERR(EXEC(a, op3(Op::add_i32, 3, 1, 1, Cond::lt)), Error::unsupported_state);
  // Absorbed: a known ALU write clears an and av; avs (sticky) stays unknown.
  MT12_ERR(EXEC(a, op3(Op::pass_i32, 3, 1, 0)), Error::ok);
  Status wu{};
  wu.avs = wu.ais = true;
  MT12_CHECK(a.unknown == wu);
  MT12_ERR(EXEC(a, op3(Op::add_i32, 3, 1, 1, Cond::lt)), Error::ok);  // now determinate
}

// ---- error order (DOMAIN_V8 §5: fields, bad_register, bad_sequence, unsupported_state,
// condition, unsupported_number) -------------------------------------------------------
void error_order() {
  Machine m = machine();
  m.unknown.an = true;  // LT indeterminate
  m.status.af = true;
  // 1 field checks first: a condition on a non-compute op.
  Instruction li; li.op = Op::load_imm; li.rn = 1; li.cond = Cond::lt;
  MT12_ERR(EXEC(m, li), Error::unsupported);
  // 2 bad_register before the condition.
  MT12_ERR(EXEC(m, op3(Op::add_i32, 16, 1, 2, Cond::lt)), Error::bad_register);
  // 3 bad_sequence before the condition (branch in a delay slot).
  {
    Machine d = m;
    d.pending_slots = 1; d.pending_target = 0x40;
    Instruction j; j.op = Op::jump; j.imm = 0x10; j.cond = Cond::lt;
    MT12_ERR(EXEC(d, j), Error::bad_sequence);
    // A loop active: unsupported_state for any branch (same code, before the condition).
    Machine l = m;
    l.loop_stack.push_back({0x20, 2}); l.pc_stack.push_back(0x5);
    j.cond = Cond::eq;  // determinate
    MT12_ERR(EXEC(l, j), Error::unsupported_state);
  }
  // The indeterminate condition comes before unsupported_number (a -0 operand).
  {
    Machine a = m;
    a.r[1] = 0x80000000u;
    MT12_ERR(EXEC(a, op3(Op::add_f32, 3, 1, 2, Cond::lt)), Error::unsupported_state);
    MT12_ERR(EXEC(a, op3(Op::add_f32, 3, 1, 2, Cond::eq)), Error::ok);   // EQ false (az = 0 known)
    MT12_ERR(EXEC(a, op3(Op::add_f32, 3, 1, 2, Cond::ne)), Error::unsupported_number);
  }
  // A taken-branch range error comes after the condition.
  {
    Machine a = m;
    a.pc = 0x8;
    Instruction j; j.op = Op::jump_pc6; j.imm = 0x30u; j.cond = Cond::lt;  // -16 -> target < 0
    MT12_ERR(EXEC(a, j), Error::unsupported_state);
    j.cond = Cond::ne;
    MT12_ERR(EXEC(a, j), Error::unsupported_state);  // the range check itself
    j.cond = Cond::eq;
    MT12_ERR(EXEC(a, j), Error::ok);  // not taken: no range check
  }
  // The DO loop takes no condition; DAG and memory ops neither: unknown flags pass through.
  {
    Machine a = m;
    a.regions.push_back({0x100u, 0x1ffu, true, true});
    Instruction s; s.op = Op::dm_store_abs; s.rn = 1; s.imm = 0x100;
    MT12_ERR(EXEC(a, s), Error::ok);
    MT12_CHECK(a.unknown == m.unknown && a.status == m.status);
  }
}

// ---- produced / absorbed / sticky ----------------------------------------------------------
void produce_absorb() {
  // sv from L1, absorbed by an in-domain shift (sv = n > 0 known).
  Machine m = machine();
  m.r[1] = 1u; m.r[2] = 32u; m.r[4] = 1u;
  MT12_ERR(EXEC(m, op3(Op::lshift_r, 3, 1, 2)), Error::ok);
  MT12_CHECK(m.unknown.sv && !m.status.sv);
  MT12_ERR(EXEC(m, op3(Op::lshift_r, 3, 1, 4)), Error::ok);
  MT12_CHECK(!m.unknown.sv && m.status.sv);
  // sv from L2 / L3, absorbed by btst (sv = p > 31) and by a V10 field op (sv = 0).
  m.r[2] = 0xffffffffu;
  MT12_ERR(EXEC(m, op3(Op::bset_r, 3, 1, 2)), Error::ok);
  MT12_CHECK(m.unknown.sv);
  m.r[2] = 40u;
  MT12_ERR(EXEC(m, op3(Op::btst_r, 0, 1, 2)), Error::ok);
  MT12_CHECK(!m.unknown.sv && m.status.sv && m.status.sz);
  m.r[2] = 0u;  // fdep len 0
  MT12_ERR(EXEC(m, op3(Op::fdep_r, 3, 1, 2)), Error::ok);
  MT12_CHECK(m.unknown.sv && m.r[3] == 0u && m.status.sz);
  m.r[2] = (1u << 6) | 0u;
  MT12_ERR(EXEC(m, op3(Op::fdep_r, 3, 1, 2)), Error::ok);
  MT12_CHECK(!m.unknown.sv && !m.status.sv && m.r[3] == 1u);
  // Non-shifter ops leave sv's unknown alone.
  m.r[2] = 33u;
  MT12_ERR(EXEC(m, op3(Op::rot_r, 3, 1, 2)), Error::ok);  // rot: sv = 0 known even for |n| >= 32
  MT12_CHECK(!m.unknown.sv && !m.status.sv && m.r[3] == 2u);
  m.r[2] = 0x80000000u;
  MT12_ERR(EXEC(m, op3(Op::ashift_r, 3, 1, 2)), Error::ok);
  MT12_CHECK(m.unknown.sv);
  MT12_ERR(EXEC(m, op3(Op::add_i32, 5, 1, 1)), Error::ok);
  m.r[6] = 0x40000000u;
  MT12_ERR(EXEC(m, op3(Op::mul_ssfr, 5, 6, 6)), Error::ok);
  MT12_CHECK(m.unknown.sv);

  // av / an from L4 absorbed by FLOAT; avs stays unknown (no in-scope op writes it known).
  Machine f = machine();
  f.r[1] = 0x4f000000u; f.r[2] = 7u;
  MT12_ERR(EXEC(f, op3(Op::trunc_f32, 3, 1, 0)), Error::ok);
  MT12_CHECK(f.unknown.an && f.unknown.av && f.unknown.avs);
  MT12_ERR(EXEC(f, op3(Op::float_i32, 4, 2, 0)), Error::ok);
  MT12_CHECK(!f.unknown.an && !f.unknown.av && f.unknown.avs && !f.status.avs);
  // A second FIX +2^31 with avs unknown: stays unknown (not already 1).
  MT12_ERR(EXEC(f, op3(Op::fix_f32, 3, 1, 0)), Error::ok);
  MT12_CHECK(f.unknown.avs && !f.status.avs);

  // Sticky with a known contribution (aos ∨= av of the fixed-point ops):
  // unknown aos (runner input) + av = 1 -> known 1; + av = 0 -> stays unknown.
  Machine s = machine();
  s.unknown.aos = true;
  s.r[1] = 0x7fffffffu; s.r[2] = 1u;
  Machine t = s;
  MT12_ERR(EXEC(t, op3(Op::add_i32, 3, 2, 2)), Error::ok);  // no overflow
  MT12_CHECK(t.unknown.aos && !t.status.aos);
  MT12_ERR(EXEC(t, op3(Op::add_i32, 3, 1, 2)), Error::ok);  // overflow
  MT12_CHECK(!t.unknown.aos && t.status.aos && t.status.av);
  t = s;
  MT12_ERR(EXEC(t, op3(Op::sub_i32, 3, 1, 2)), Error::ok);  // no overflow
  MT12_CHECK(t.unknown.aos);
  // Every ALU flag a fixed-point op writes is known afterwards, also if unknown before.
  t = s;
  t.unknown.az = t.unknown.an = t.unknown.av = t.unknown.ac = t.unknown.as = t.unknown.ai = t.unknown.af = true;
  MT12_ERR(EXEC(t, op3(Op::sub_i32, 3, 2, 2)), Error::ok);
  MT12_CHECK(!t.unknown.az && !t.unknown.an && !t.unknown.av && !t.unknown.ac && !t.unknown.as && !t.unknown.ai &&
             !t.unknown.af && t.status.az && t.status.ac);
  // comp_f32 / comp_i32 also write known ALU flags.
  t = s;
  t.unknown.az = t.unknown.an = true;
  MT12_ERR(EXEC(t, op3(Op::comp_i32, 0, 1, 2)), Error::ok);
  MT12_CHECK(!t.unknown.az && !t.unknown.an && t.unknown.aos);

  // MUL flags from L7 / L8 absorbed by mul_f32 / mul_ssfr; mvs / mus / mis stay unknown.
  Machine p = machine();
  p.r[0] = 0x7e967699u; p.r[4] = 0x7e967699u; p.r[8] = 0x3f800000u; p.r[12] = 0x3f800000u;
  p.status.mus = true;  // already 1: stays known 1
  MT12_ERR(EXEC(p, mf(Op::mf_mul_add, 8, 8, 0, 0, 4, 8, 12)), Error::ok);
  MT12_CHECK(p.unknown.mn && p.unknown.mv && p.unknown.mu && p.unknown.mi);
  MT12_CHECK(p.unknown.mvs && !p.unknown.mus && p.status.mus && p.unknown.mis && !p.unknown.mos);
  p.r[1] = 0x3f800000u;
  MT12_ERR(EXEC(p, op3(Op::mul_ssfr, 2, 1, 1)), Error::ok);
  MT12_CHECK(!p.unknown.mn && !p.unknown.mv && !p.unknown.mu && !p.unknown.mi && p.unknown.mvs && p.unknown.mis);
  // addsub_f32 has no multiplier: MUL unknowns untouched.
  p.unknown.mn = true; p.status.mn = false;
  MT12_ERR(EXEC(p, mf(Op::addsub_f32, 0, 2, 3, 0, 0, 8, 12)), Error::ok);
  MT12_CHECK(p.unknown.mn);
}

// ---- canonical form (A12-1) and an unknown AC (A12-2) -------------------------------------
void canonical_and_ac() {
  for (unsigned k = 0; k < 22; ++k) {
    Machine m = machine();
    m.status.*fields[k] = true;
    m.unknown.*fields[k] = true;
    MT12_ERR(EXEC(m, nop()), Error::unsupported_state);
    m.pm[0] = stub11::word(nop());
    MT12_ERR(lab::v12::step(m), Error::unsupported_state);
    const Machine before = m;
    const RunResult r = lab::v12::run(m, 0x10, 5);
    MT12_CHECK(r.error == Error::unsupported_state && r.steps == 0u && m == before);
    m.status.*fields[k] = false;  // canonical: fine
    MT12_ERR(EXEC(m, nop()), Error::ok);
  }
  {  // MODE1 first, canonical second; the canonical rule before the PM lookup in step().
    Machine m = machine(0x00000001u);
    m.status.az = m.unknown.az = true;
    MT12_ERR(EXEC(m, nop()), Error::unsupported_state);
    m.mode1 = rnd32_0;
    m.pc = 0x123456;  // no word there
    MT12_ERR(lab::v12::step(m), Error::unsupported_state);
    m.status.az = false;
    MT12_ERR(lab::v12::step(m), Error::bad_address);
  }
  // add_ci_i32 / sub_ci_i32 read AC: unknown AC -> unsupported_state, machine unchanged.
  for (const Op op : {Op::add_ci_i32, Op::sub_ci_i32}) {
    Machine m = machine();
    m.unknown.ac = true;
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2)), Error::unsupported_state);
    MT12_ERR(EXEC(m, op3(op, 16, 1, 2)), Error::bad_register);    // registers first
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2, Cond::eq)), Error::ok);     // false condition: not read
    MT12_CHECK(m.unknown.ac && m.r[3] == 0x1003u);
    // As a cop of a taken jump: rejected, the branch is not taken.
    m.pc = 0x50;
    Instruction j; j.op = Op::jump_pc6; j.imm = 2; j.cop = op; j.rn = 3; j.rx = 1; j.ry = 2;
    MT12_ERR(EXEC(m, j), Error::unsupported_state);
    // Known AC: as v0.11; afterwards AC is known.
    m.unknown.ac = false; m.status.ac = true;
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2)), Error::ok);
    MT12_CHECK(m.r[3] == (op == Op::add_ci_i32 ? 0x1001u + 0x1002u + 1u : 0x1001u - 0x1002u));
  }
  {  // sub_i32 does not read AC; it writes it known.
    Machine m = machine();
    m.unknown.ac = true;
    MT12_ERR(EXEC(m, op3(Op::sub_i32, 3, 1, 2)), Error::ok);
    MT12_CHECK(!m.unknown.ac && !m.status.ac);  // 0x1001 < 0x1002: borrow, AC = 0
  }
}

// ---- step / run: a program producing and absorbing unknowns, then branching on them ----------
void program() {
  Machine m = machine();
  m.r[1] = 0x4f000000u;  // 2^31
  m.r[2] = 0x3f800000u;  // 1.0
  Instruction j_lt; j_lt.op = Op::jump; j_lt.imm = 0x20; j_lt.cond = Cond::lt;
  Instruction j_eq; j_eq.op = Op::jump; j_eq.imm = 0x20; j_eq.cond = Cond::eq;
  m.pm[0x0] = stub11::word(op3(Op::fix_f32, 3, 1, 0));    // an, av, avs unknown
  m.pm[0x1] = stub11::word(j_eq);                          // EQ: az = 0 known -> falls through
  m.pm[0x2] = stub11::word(j_lt);                          // LT: indeterminate
  m.pm[0x3] = stub11::word(nop());
  RunResult r = lab::v12::run(m, 0x3, 10);
  MT12_CHECK(r.error == Error::unsupported_state && r.steps == 2u && r.pc == 0x2u);
  MT12_CHECK(m.r[3] == 0xffffffffu && m.unknown.an && m.unknown.av && m.unknown.avs);
  // Same program with an absorbing add_f32 between: runs to the end.
  Machine n = machine();
  n.r[1] = 0x4f000000u; n.r[2] = 0x3f800000u;
  n.pm[0x0] = stub11::word(op3(Op::fix_f32, 3, 1, 0));
  n.pm[0x1] = stub11::word(op3(Op::add_f32, 4, 2, 2));    // 2.0: an = 0, av = 0 known
  n.pm[0x2] = stub11::word(j_lt);                          // LT false
  n.pm[0x3] = stub11::word(nop());
  r = lab::v12::run(n, 0x4, 10);
  MT12_CHECK(r.error == Error::ok && r.steps == 4u && n.pc == 0x4u);
  Status wu{};
  wu.avs = wu.ais = true;
  MT12_CHECK(n.unknown == wu && n.r[4] == 0x40000000u);
  // step() of an indeterminate conditional compute leaves everything as it was.
  Machine q = m;
  q.pm[0x2] = stub11::word(op3(Op::add_i32, 5, 1, 1, Cond::ge));
  const Machine before = q;
  MT12_ERR(lab::v12::step(q), Error::unsupported_state);
  MT12_CHECK(q == before);
}


// ---- coordinator rulings (DOMAIN_V12 at coord/v12 7b30ffc) -------------------------------------
// O12-1: add_ci_i32 / sub_ci_i32 read ac; ac unknown when the op executes -> unsupported_state,
// nothing changed, at the condition's position. O12-2: sticky = old OR contribution on known values.
// Carried flags: an unknown flag an op neither reads nor writes stays unknown (false condition, error).
void o12_rulings() {
  for (const Op op : {Op::add_ci_i32, Op::sub_ci_i32}) {
    Machine m = machine();
    m.unknown.ac = true;
    m.unknown.sv = m.unknown.mn = m.unknown.avs = true;  // carried
    const Machine before = m;
    // Condition true (NE with az = 0 known) -> unsupported_state, unchanged.
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2, Cond::ne)), Error::unsupported_state);
    MT12_CHECK(m == before);
    // Condition indeterminate as well: unsupported_state (same position).
    m.unknown.az = true;
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2, Cond::eq)), Error::unsupported_state);
    m = before;
    // Condition false: ok, nothing read, every unknown carried.
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2, Cond::eq)), Error::ok);
    MT12_CHECK(m == before);
    // ELSE compute: not run when the branch condition is true; run (and rejected) when false.
    m.pc = 0x40;
    Instruction j; j.op = Op::jump_pc6; j.imm = 2; j.cop = op; j.else_compute = true; j.rn = 3; j.rx = 1; j.ry = 2;
    j.cond = Cond::ne;  // true: branch taken, cop skipped
    MT12_ERR(EXEC(m, j), Error::ok);
    MT12_CHECK(m.pc == 0x42u && m.unknown == before.unknown && m.r[3] == before.r[3]);
    m.pc = 0x40;
    j.cond = Cond::eq;  // false: the ELSE cop runs -> unsupported_state, branch state unchanged
    const Machine b2 = m;
    MT12_ERR(EXEC(m, j), Error::unsupported_state);
    MT12_CHECK(m == b2);
    // Through step(): unchanged machine, pc not advanced.
    m.pm[m.pc] = stub11::word(op3(op, 3, 1, 2));
    const Machine b3 = m;
    MT12_ERR(lab::v12::step(m), Error::unsupported_state);
    MT12_CHECK(m == b3);
  }
  // O12-2, known contribution (aos ∨= av of add_i32): old 0 / 1 / unknown x contribution 0 / 1.
  for (unsigned old = 0; old < 3; ++old)
    for (const bool ovf : {false, true}) {
      Machine m = machine();
      m.status.aos = old == 1u;
      m.unknown.aos = old == 2u;
      m.r[1] = ovf ? 0x7fffffffu : 1u; m.r[2] = 1u;
      MT12_ERR(EXEC(m, op3(Op::add_i32, 3, 1, 2)), Error::ok);
      const bool want_known1 = ovf || old == 1u, want_unknown = !ovf && old == 2u;
      MT12_CHECK(m.status.aos == want_known1 && m.unknown.aos == want_unknown);
    }
  // O12-2 (coordinator check): a known 1 contribution into an UNKNOWN sticky gives a known 1.
  // aos is the only sticky with a known-1 writer in scope (add_i32 / sub_i32 / add_ci / sub_ci overflow).
  for (const Op op : {Op::add_i32, Op::sub_i32, Op::add_ci_i32, Op::sub_ci_i32}) {
    Machine m = machine();
    m.unknown.aos = true;
    m.r[1] = 0x7fffffffu;
    m.r[2] = op == Op::sub_i32 || op == Op::sub_ci_i32 ? 0xffffffffu : 1u;  // overflow both ways
    m.status.ac = true;  // known carry in
    MT12_ERR(EXEC(m, op3(op, 3, 1, 2)), Error::ok);
    MT12_CHECK(m.status.av && m.status.aos && !m.unknown.aos);
  }
  // O12-2, unknown contribution (avs, ais from FIX +2^31; mvs mus mis from a discarded product).
  for (unsigned old = 0; old < 3; ++old) {
    Machine m = machine();
    m.status.avs = old == 1u; m.unknown.avs = old == 2u;
    m.r[1] = 0x4f000000u;
    MT12_ERR(EXEC(m, op3(Op::fix_f32, 3, 1, 0)), Error::ok);
    MT12_CHECK(old == 1u ? (m.status.avs && !m.unknown.avs) : (!m.status.avs && m.unknown.avs));
    Machine q = machine();
    q.status.ais = old == 1u; q.unknown.ais = old == 2u;
    q.r[1] = 0x4f000000u;
    MT12_ERR(EXEC(q, op3(Op::fix_f32, 3, 1, 0)), Error::ok);
    MT12_CHECK(old == 1u ? (q.status.ais && !q.unknown.ais) : (!q.status.ais && q.unknown.ais));
    Machine p = machine();
    for (bool Status::* f : {&Status::mvs, &Status::mus, &Status::mis}) {
      p.status.*f = old == 1u; p.unknown.*f = old == 2u;
    }
    p.status.mos = true;
    p.r[0] = p.r[4] = 0x7e967699u; p.r[8] = p.r[12] = 0x3f800000u;
    MT12_ERR(EXEC(p, mf(Op::mf_mul_add, 9, 9, 0, 0, 4, 8, 12)), Error::ok);
    for (bool Status::* f : {&Status::mvs, &Status::mus, &Status::mis})
      MT12_CHECK(old == 1u ? (p.status.*f && !(p.unknown.*f)) : (!(p.status.*f) && p.unknown.*f));
    MT12_CHECK(p.status.mos && !p.unknown.mos);
  }
  // O12-2: a known 1 contribution after an unknown one (FIX +2^31, then add_i32 overflow on aos;
  // avs has no known writer and stays unknown).
  {
    Machine m = machine();
    m.unknown.aos = true;
    m.r[1] = 0x4f000000u; m.r[4] = 0x7fffffffu; m.r[5] = 1u;
    MT12_ERR(EXEC(m, op3(Op::fix_f32, 3, 1, 0)), Error::ok);
    MT12_ERR(EXEC(m, op3(Op::add_i32, 6, 4, 5)), Error::ok);
    MT12_CHECK(m.status.aos && !m.unknown.aos && m.unknown.avs);
  }
  // Carried flags through an error (unsupported_number) and a false condition.
  {
    Machine m = machine();
    for (bool Status::* f : fields) m.unknown.*f = true;
    m.unknown.az = false;  // EQ determinate (az = 0)
    m.r[1] = 0x80000000u;  // -0
    const Machine before = m;
    MT12_ERR(EXEC(m, op3(Op::add_f32, 3, 1, 2, Cond::eq)), Error::ok);
    MT12_CHECK(m == before);
    m.unknown.az = true;
    m.unknown.an = m.unknown.af = m.unknown.av = false;
    const Machine b2 = m;
    MT12_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::unsupported_number);
    MT12_CHECK(m == b2);
  }
  // Modes: L4 / L5 also under RND32 = 1 and with the default MODE1 (carried bits).
  for (const std::uint32_t mode1 : {rnd32_1, lab::v12::mode1_pulsar2}) {
    Machine m = machine(mode1);
    m.r[1] = 0xcf000000u; m.r[2] = 0xbf000000u;
    MT12_ERR(EXEC(m, op3(Op::fix_f32, 3, 1, 0)), Error::ok);
    MT12_CHECK(m.r[3] == 0x80000000u && m.unknown.av);
    MT12_ERR(EXEC(m, op3(Op::trunc_f32, 4, 2, 0)), Error::ok);
    MT12_CHECK(m.r[4] == 0u && m.status.az);
  }
}

}  // namespace

int main() {
  conditions();
  fix_example();
  error_order();
  produce_absorb();
  canonical_and_ac();
  program();
  o12_rulings();
  return finish("machine.v12.unknown");
}
