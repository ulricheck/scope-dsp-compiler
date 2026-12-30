#pragma once
// SHARC Lab assembler lane: the probe-only extension of lab-asm (include/lab/PROBE-EXT.md, D-040).
// These forms are NOT contract forms. lab-asm accepts them only with --probe-ext, for hardware probe
// modules; the decoder, machine and oracle keep rejecting them. Every field is taken from the
// ADSP-21065L Technical Reference (TR rev 2.0); see the probe-ext section of assembler/ENCODING.md.
#include <cstdint>

#include "lab/contract_v11.hpp"
#include "lab_assembler/encode.hpp"

namespace lab::assembler {

enum class ProbeForm {
  ureg_store_abs,  // P1  DM(<addr32>) = S            Type 14 (TR p. A-63)
  ureg_store,      // P1  DM(<data32>, Ia) = S        Type 15 (TR pp. A-65/A-66)
  jump_pc6_cond,   // P2  IF c JUMP (PC, <reladdr6>), <compute>   Type 9 PC-relative (TR p. A-50)
  modify,          // P3  MODIFY (Ia, Mb)             Type 7 (TR p. A-42)
  dm_post_cond,    // P4  IF c Rn = DM(Ia, Mb) / IF c DM(Ia, Mb) = Rn   Type 3 (TR p. A-34)
  do_until,        // P5  DO <label> UNTIL c          Type 13 (TR p. A-60)
};

// P1 sources, with their universal register codes (TR Table A-9, p. A-26). IRPTL, IMASK and IMASKP
// since D-045; P1 only stores them (a probe never writes the interrupt registers).
enum class ProbeUreg {
  astat,     // 0x7C: bits 7-4 = 0111, bits 3-0 = 1100
  stky,      // 0x7E: 0111 1110
  curlcntr,  // 0x67: 0110 0111
  lcntr,     // 0x68: 0110 1000
  irptl,     // 0x79: 0111 1001 (D-045)
  imask,     // 0x7D: 0111 1101 (D-045)
  imaskp,    // 0x7F: 0111 1111 (D-045)
};

struct ProbeInstruction {
  ProbeForm form = ProbeForm::modify;
  // P2/P4: the condition (EQ NE LT GE LE GT; `always` is rejected). P5: the termination condition.
  // P1/P3: must be `always` (Types 14/15 have no COND field; P3 is written without IF).
  lab::v11::Cond cond = lab::v11::Cond::always;
  ProbeUreg ureg = ProbeUreg::astat;  // P1 only
  unsigned ireg = 0;                  // P1 Type 15, P3, P4: Ia, 0-7 (DAG1)
  unsigned mreg = 0;                  // P3, P4: Mb, 0-7 (DAG1)
  unsigned rn = 0;                    // P4: R0-R15
  bool store = false;                 // P4: true = DM(Ia, Mb) = Rn
  // P1: address (Type 14) or data32 modifier (Type 15). P2: raw 6-bit RELADDR (< 64). P5: raw 24-bit
  // RELADDR (< 2^24, end label - DO address, two's complement).
  std::uint32_t imm = 0;
  // P2: the parallel compute, as a lab::v11 compute instruction (op = an in-scope compute op, its
  // register fields, cond = always, every other field at its default). Ignored by the other forms.
  lab::v11::Instruction compute{};
};

// Encodes one probe instruction. Errors as encode(): bad_cond (cond outside the form's set),
// bad_register (ireg/mreg > 7, rn > 15), bad_range (imm outside the field), bad_cop (P2 compute not
// an in-scope compute op), bad_field (an unused field off its default), bad_op (form out of range).
Encoded encode_probe(const ProbeInstruction& p);

// The UREG code of a P1 source (TR Table A-9, p. A-26).
unsigned probe_ureg_code(ProbeUreg u);
const char* probe_ureg_name(ProbeUreg u);  // "ASTAT", "STKY", "CURLCNTR", "LCNTR", "IRPTL", "IMASK", "IMASKP"
const char* probe_form_name(ProbeForm f);  // "P1-abs", "P1-i", "P2", "P3", "P4", "P5"

}  // namespace lab::assembler
