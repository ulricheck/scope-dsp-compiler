// SHARC Lab assembler lane: encoder of the probe-only forms P1-P5 (include/lab/PROBE-EXT.md, D-040; P1 extended by D-045).
// Every bit position is cited to the TR rev 2.0 page render; assembler/ENCODING.md (section
// "Probe-only extension") has the full table. These words are outside every lab contract.
#include "lab_assembler/probe_ext.hpp"

#include <array>
#include <string>

namespace lab::assembler {
namespace {

using lab::v11::Cond;
using u64 = std::uint64_t;

Encoded fail(EncodeError e, std::string why) { return Encoded{std::nullopt, e, std::move(why)}; }
Encoded ok(u64 w) { return Encoded{w, EncodeError::ok, {}}; }

// Condition / termination codes, UM Table 3-4 "Condition and loop termination codes" (pp. 3-13..3-15):
// one numbering for IF conditions and DO UNTIL terminations. TR Table A-2 (pp. A-13/A-14) lists the
// names, TR Table A-5 (pp. A-20, A-22) gives COND and TERM as 5-bit codes 0-31.
// Index = lab::v11::Cond: always (TRUE, 31), eq 0, ne 16, lt 1, ge 17, le 2, gt 18.
constexpr std::array<unsigned, 7> kCode = {31, 0, 16, 1, 17, 2, 18};

// The six probe conditions (P2, P4, P5): anything but `always`, inside the enum range.
bool probe_cond(Cond c) {
  const int v = static_cast<int>(c);
  return v >= 1 && v < static_cast<int>(kCode.size());
}
u64 code(Cond c) { return kCode[static_cast<std::size_t>(c)]; }

Encoded bad_field(const char* f) { return fail(EncodeError::bad_field, std::string("unused field ") + f + " is not at its default"); }

// Fields a form does not use must hold their defaults.
enum Use : unsigned { P_COND = 1, P_UREG = 2, P_IREG = 4, P_MREG = 8, P_RN = 16, P_STORE = 32, P_IMM = 64, P_COMPUTE = 128 };

Encoded check_unused(const ProbeInstruction& p, unsigned use) {
  if (!(use & P_COND) && p.cond != Cond::always) return fail(EncodeError::bad_cond, "this probe form takes no condition");
  if (!(use & P_UREG) && p.ureg != ProbeUreg::astat) return bad_field("ureg");
  if (!(use & P_IREG) && p.ireg != 0) return bad_field("ireg");
  if (!(use & P_MREG) && p.mreg != 0) return bad_field("mreg");
  if (!(use & P_RN) && p.rn != 0) return bad_field("rn");
  if (!(use & P_STORE) && p.store) return bad_field("store");
  if (!(use & P_IMM) && p.imm != 0) return bad_field("imm");
  if (!(use & P_COMPUTE) && !(p.compute == lab::v11::Instruction{})) return bad_field("compute");
  return ok(0);
}

}  // namespace

unsigned probe_ureg_code(ProbeUreg u) {
  // TR Table A-9 (Map 1 universal register codes), p. A-26: bits 7-4 select the column, bits 3-0 the row.
  switch (u) {
    case ProbeUreg::astat: return 0x7C;     // column 0111, row 1100
    case ProbeUreg::stky: return 0x7E;      // column 0111, row 1110
    case ProbeUreg::curlcntr: return 0x67;  // column 0110, row 0111
    case ProbeUreg::lcntr: return 0x68;     // column 0110, row 1000
    case ProbeUreg::irptl: return 0x79;     // column 0111, row 1001 (D-045)
    case ProbeUreg::imask: return 0x7D;     // column 0111, row 1101 (D-045)
    case ProbeUreg::imaskp: return 0x7F;    // column 0111, row 1111 (D-045)
  }
  return 0x100;  // out of range: never a valid UREG
}

const char* probe_ureg_name(ProbeUreg u) {
  switch (u) {
    case ProbeUreg::astat: return "ASTAT";
    case ProbeUreg::stky: return "STKY";
    case ProbeUreg::curlcntr: return "CURLCNTR";
    case ProbeUreg::lcntr: return "LCNTR";
    case ProbeUreg::irptl: return "IRPTL";
    case ProbeUreg::imask: return "IMASK";
    case ProbeUreg::imaskp: return "IMASKP";
  }
  return "?";
}

const char* probe_form_name(ProbeForm f) {
  switch (f) {
    case ProbeForm::ureg_store_abs: return "P1-abs";
    case ProbeForm::ureg_store: return "P1-i";
    case ProbeForm::jump_pc6_cond: return "P2";
    case ProbeForm::modify: return "P3";
    case ProbeForm::dm_post_cond: return "P4";
    case ProbeForm::do_until: return "P5";
  }
  return "?";
}

Encoded encode_probe(const ProbeInstruction& p) {
  switch (p.form) {
    case ProbeForm::ureg_store_abs:
    case ProbeForm::ureg_store: {
      const bool abs = p.form == ProbeForm::ureg_store_abs;
      if (auto r = check_unused(p, P_UREG | P_IMM | (abs ? 0u : P_IREG)); r.error != EncodeError::ok) return r;
      const unsigned ureg = probe_ureg_code(p.ureg);
      if (ureg > 0xFF) return fail(EncodeError::bad_register, "ureg value out of range");
      if (abs) {
        // Type 14, TR p. A-63: 47-45 = 000, 44-42 = 100, G 41 = 0 (DM; TR Table A-5 p. A-21),
        // D 40 = 1 (write; Table A-5 DMD p. A-20), UREG 39-32, ADDR 31-0.
        return ok((u64{0x4} << 42) | (u64{1} << 40) | (u64{ureg} << 32) | u64{p.imm});
      }
      // Type 15, TR p. A-66 (syntax p. A-65): 47-45 = 101, G 44 = 0 (DM), I 43-41, D 40 = 1 (write),
      // UREG 39-32, DATA 31-0.
      if (p.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DM uses DAG1 I0-I7)");
      return ok((u64{0x5} << 45) | (u64{p.ireg} << 41) | (u64{1} << 40) | (u64{ureg} << 32) | u64{p.imm});
    }

    case ProbeForm::jump_pc6_cond: {
      // Type 9 PC-relative, TR p. A-50: 47-40 = 000 01001, B 39 = 0 (jump; Table A-5 p. A-19),
      // A 38 = 0, COND 37-33, RELADDR 32-27 (6-bit two's complement, p. A-51), J 26 = 0 (no (DB)),
      // E 25 = 0 (no ELSE), CI 24 = 0, 23 blank, COMPUTE 22-0. The TR states that a compute without
      // ELSE runs in parallel with a conditional jump (p. A-48); its semantics are HV-par.
      if (auto r = check_unused(p, P_COND | P_IMM | P_COMPUTE); r.error != EncodeError::ok) return r;
      if (!probe_cond(p.cond)) return fail(EncodeError::bad_cond, "P2 needs a condition EQ NE LT GE LE GT");
      if (p.imm >= 64) return fail(EncodeError::bad_range, "imm >= 64 (6-bit RELADDR)");
      if (!is_compute_op(static_cast<lab::v10::Op>(static_cast<int>(p.compute.op))))
        return fail(EncodeError::bad_cop, "P2 compute is not an in-scope compute op");
      lab::v10::Instruction c{};
      c.op = static_cast<lab::v10::Op>(static_cast<int>(p.compute.op));
      c.cond = static_cast<lab::v10::Cond>(static_cast<int>(p.compute.cond));
      c.rn = p.compute.rn; c.rx = p.compute.rx; c.ry = p.compute.ry; c.ireg = p.compute.ireg; c.imm = p.compute.imm;
      c.delayed = p.compute.delayed; c.ra = p.compute.ra; c.rs = p.compute.rs; c.rxa = p.compute.rxa;
      c.rya = p.compute.rya; c.else_compute = p.compute.else_compute; c.count = p.compute.count;
      c.mreg = p.compute.mreg;
      c.dag = static_cast<lab::v10::Dag>(static_cast<int>(p.compute.dag));
      c.cop = static_cast<lab::v10::Op>(static_cast<int>(p.compute.cop));
      if (c.cond != lab::v10::Cond::always) return fail(EncodeError::bad_cond, "P2 compute carries its own condition");
      // COMPUTE 22-0: the same field as Types 2/9/11 (TR p. B-2 and Appendix B), from the lab encoder.
      const Encoded cf = encode_compute(c);
      if (cf.error != EncodeError::ok) return cf;
      return ok((u64{0x09} << 40) | (code(p.cond) << 33) | (u64{p.imm} << 27) | *cf.word);
    }

    case ProbeForm::modify: {
      // Type 7, TR p. A-42 (fields p. A-43): 47-45 = 000, 44-40 = 00100, 39 blank, G 38 = 0 (DAG1;
      // Table A-5 p. A-21), COND 37-33 = TRUE (31: no condition, p. A-43; UM Table 3-4), I 32-30,
      // M 29-27, 26-23 blank, COMPUTE 22-0 = 0 (no compute).
      if (auto r = check_unused(p, P_IREG | P_MREG); r.error != EncodeError::ok) return r;
      if (p.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DAG1 I0-I7)");
      if (p.mreg > 7) return fail(EncodeError::bad_register, "mreg > 7 (DAG1 M0-M7)");
      return ok((u64{0x04} << 40) | (code(Cond::always) << 33) | (u64{p.ireg} << 30) | (u64{p.mreg} << 27));
    }

    case ProbeForm::dm_post_cond: {
      // Type 3, TR p. A-34 (syntax p. A-33): 47-45 = 010, U 44 = 1 (postmodify with update; Table A-5
      // p. A-22), I 43-41, M 40-38, COND 37-33, G 32 = 0 (DM), D 31 (0 read, 1 write), UREG 30-23
      // (R0-R15 = 0x00-0x0F, Table A-9 p. A-26), COMPUTE 22-0 = 0.
      if (auto r = check_unused(p, P_COND | P_IREG | P_MREG | P_RN | P_STORE); r.error != EncodeError::ok) return r;
      if (!probe_cond(p.cond)) return fail(EncodeError::bad_cond, "P4 needs a condition EQ NE LT GE LE GT");
      if (p.rn > 15) return fail(EncodeError::bad_register, "rn > 15");
      if (p.ireg > 7) return fail(EncodeError::bad_register, "ireg > 7 (DM uses DAG1 I0-I7)");
      if (p.mreg > 7) return fail(EncodeError::bad_register, "mreg > 7 (DM uses DAG1 M0-M7)");
      return ok((u64{0x2} << 45) | (u64{1} << 44) | (u64{p.ireg} << 41) | (u64{p.mreg} << 38) | (code(p.cond) << 33) |
                (u64{p.store} << 31) | (u64{p.rn} << 23));
    }

    case ProbeForm::do_until: {
      // Type 13 (relative addressing), TR p. A-60 (fields p. A-61): 47-45 = 000, 44-40 = 01110,
      // 39-38 blank, TERM 37-33, 32-24 blank, RELADDR 23-0 (end address relative to the DO address).
      if (auto r = check_unused(p, P_COND | P_IMM); r.error != EncodeError::ok) return r;
      if (!probe_cond(p.cond)) return fail(EncodeError::bad_cond, "P5 needs a termination EQ NE LT GE LE GT");
      if (p.imm >= (1u << 24)) return fail(EncodeError::bad_range, "imm >= 2^24 (24-bit RELADDR)");
      return ok((u64{0x0E} << 40) | (code(p.cond) << 33) | u64{p.imm});
    }
  }
  return fail(EncodeError::bad_op, "probe form out of range");
}

}  // namespace lab::assembler
