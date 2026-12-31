#pragma once
// SHARC Lab assembler lane (D-028): logical lab::v10::Instruction -> 48-bit ADSP-21065L word.
// Derived from the ADSP-21065L Technical Reference (TR) page renders only; see assembler/ENCODING.md.
// Independent of the decoder lane (no shared code or tables).
#include <cstdint>
#include <optional>
#include <string>

#include "lab/contract_v8.hpp"
#include "lab/contract_v9.hpp"
#include "lab/contract_v10.hpp"
#include "lab/contract_v11.hpp"
#include "lab/contract_v13.hpp"
#include "lab/contract_v16.hpp"
#include "lab/contract_v17.hpp"

namespace lab::assembler {

enum class EncodeError {
  ok,
  bad_op,        // op value outside lab::v10::Op (or outside lab::v8/v9::Op for the older overloads)
  bad_register,  // a used register field > 15, or ireg > 7
  bad_bank,      // multifunction operand outside its four-register bank (TR p. B-101, Table B-9)
  bad_cond,      // condition not allowed on this op (memory, DO) or Cond value out of range
  bad_range,     // imm / count outside the field width (or Type 6 DATAEX != sext(DATA[7]))
  bad_overlap,   // two ALU results to one register (DOMAIN_V4/V5)
  bad_field,     // an unused field is not at its default (0 / false / always / nop)
  bad_cop,       // cop is not an in-scope compute op (Type 6 *_i ops never are), or cop on a non-branch op
  bad_else,      // ELSE / parallel-compute rule of DOMAIN_V6 s.2 violated
};

const char* to_string(EncodeError e);

struct Encoded {
  std::optional<std::uint64_t> word;  // set iff error == ok
  EncodeError error = EncodeError::ok;
  std::string reason;                 // human-readable, empty on success
};

// Encodes every contract v0.3-v0.10 form (the v0.11 overload below adds the MODE1 stores). Any Instruction the lab decoder could never
// produce (outside the contract domain or with a non-default unused field) is rejected.
// v0.9 forms (DOMAIN_V9 s.1): Type 3 dm_*_post/pre, Type 4 dm_*_post6/pre6 (imm = raw 6-bit
// field), Type 17 dag_load_imm and Type 14 dag_load_abs/dag_store_abs (dag = I/M/L/B, ireg 0-7).
// v0.10 forms (DOMAIN_V10 s.1): the shifter *_r ops as Type 2 compute (CU = 10) and as a cop of
// rts/jump_pc6/call_pc6; the *_i ops as Type 6 without data access (imm = raw 12-bit {DATAEX, DATA};
// for the data8 ops DATAEX must be the sign extension of DATA[7], otherwise bad_range).
// Note: jump_pc6 / call_pc6 with cop = nop are encodable (Type 9, COMPUTE = 0), although the
// text assembler never selects Type 9 for a branch without a compute (asm21k picks Type 8).
Encoded encode(const lab::v10::Instruction& ins);

// Contract v0.11 (DOMAIN_V11 s.1): the two MODE1 stores, plus every v0.10 form unchanged.
//   mode1_store_abs  DM(<addr32>) = MODE1      Type 14 (TR p. A-63): 000 100, G = 0, D = 1, UREG = 0x7B
//   mode1_store      DM(<data32>, Ia) = MODE1  Type 15 (TR p. A-66): 101, G = 0, I, D = 1, UREG = 0x7B
// UREG MODE1 = 0x7B (TR Table A-9 p. A-26: column 0111, row 1011). Fields: imm (both), ireg 0-7
// (mode1_store only); cond = always, cop = nop and every other field at its default. A v0.10 op is
// encoded exactly as encode(lab::v10::Instruction); a mode1 op as a cop is bad_cop.
Encoded encode(const lab::v11::Instruction& ins);

// Contract v0.13 (DOMAIN_V13 s.2, contract_v13.hpp; encodings of include/lab/PROBE-EXT.md P2-P5): every v0.11
// form unchanged (the v0.11 op values are the same), plus
//   B1 jump_pc6 with cond in {eq ne lt ge le gt}, cop != nop, else_compute = false, delayed = false:
//      the Type 9 word of the TRUE form with COND 37-33 = cond (TR p. A-50);
//   B2 modify: ireg, mreg 0-7, cond = always, every other field default: Type 7 (TR p. A-42), G = 0,
//      COND = TRUE, compute field 0;
//   B3 dm_load_post / dm_store_post with cond in the six: the Type 3 word with COND = cond (TR p. A-34);
//   B4 do_until: imm = raw 24-bit RELADDR, cond = the termination in the six: Type 13 (TR p. A-60).
// Still rejected: call_pc6 / rts / delayed jump_pc6 with a condition and a cop without ELSE (bad_else),
// dm_load_pre / dm_store_pre and the Type 4 ops with a condition (bad_cond), do_until with cond = always
// (bad_cond), modify / do_until as a cop (bad_cop). The body-length rule of B4 (e >= P + 3) is not a field
// rule: the text assembler checks it, the machine reports bad_sequence.
Encoded encode(const lab::v13::Instruction& ins);
const char* op_name(lab::v13::Op op);                                   // v0.11 names, "modify", "do_until"
std::optional<lab::v13::Op> op_from_name_v13(const std::string& name);

// Contract v0.16 (DOMAIN_V16 s.2, D-051): every v0.13 form unchanged (cond always..gt as lab::v13), plus
// cond = sz (COND 8) / not_sz (COND 24, UM Table 3-4 pp. 3-13..3-15) wherever encode(v13) accepts eq: the
// eq word with COND 37-33 replaced. do_until with sz / not_sz is bad_cond (the termination keeps eq..gt).
Encoded encode(const lab::v16::Instruction& ins);
const char* cond_name(lab::v16::Cond c);                                // v0.11 names, "sz", "not_sz"
std::optional<lab::v16::Cond> cond_from_name_v16(const std::string& name);

// Contract v0.17 (DOMAIN_V17 s.1, D-053): every v0.16 form unchanged (the v0.13 op values and lab::v16::Cond), plus
//   mode1_load_abs  MODE1 = DM(<addr32>)    Type 14 (TR p. A-63): 000 100, G = 0 (DM), D = 0 (read), UREG 0x7B, ADDR = imm
//   bit_set_mode1   BIT SET MODE1 <data32>  Type 18 (TR p. A-72): 000 10100, BOP 39-37 = 000, bit 36 = 0, SREG 35-32
//   bit_clr_mode1   BIT CLR MODE1 <data32>    = 1011 (MODE1, TR Table A-9 p. A-26 row 1011 of column 0111), DATA = imm;
//                                            BIT CLR: BOP = 001 (TR p. A-19)
// Fields: imm only; cond != always is bad_cond, cop != nop bad_cop, any other non-default field bad_field; a v0.17 op
// as a cop is bad_cop. Every 32-bit mask is encodable: the DOMAIN_V17 s.2 rule (mask == 0x00010000) is checked by
// the machine (unsupported_state) and, for text, by lab-asm --contract 17 (refused there, ENCODING.md).
Encoded encode(const lab::v17::Instruction& ins);
const char* op_name(lab::v17::Op op);                                   // v0.13 names, "mode1_load_abs", "bit_set_mode1", "bit_clr_mode1"
std::optional<lab::v17::Op> op_from_name_v17(const std::string& name);

// v0.9 compatibility (integration/v9probe.cpp and older callers): the v0.9 Instruction is copied
// field for field into a v10 one. An op value outside lab::v9::Op is bad_op, and a cop value outside
// lab::v9::Op is treated as an invalid cop, so the result is byte-identical to the v0.9 encoder.
Encoded encode(const lab::v9::Instruction& ins);

// v0.8 compatibility (integration.asm.roundtrip): copied into a v9 Instruction (mreg = 0,
// dag = none); an op value outside lab::v8::Op is bad_op. Byte-identical to the v0.8 encoder.
Encoded encode(const lab::v8::Instruction& ins);

// True for the ops that may appear as a branch compute (cop) or as a Type 2 compute
// (v0.10: includes the shifter *_r ops; the Type 6 *_i ops are not compute ops).
bool is_compute_op(lab::v10::Op op);
bool is_compute_op(lab::v9::Op op);  // v0.9 range only

// The 23-bit COMPUTE field of a compute op (fields as in Instruction). Same checks as encode().
Encoded encode_compute(const lab::v10::Instruction& compute);
Encoded encode_compute(const lab::v9::Instruction& compute);  // v0.9 range only

// Names. The v9-typed functions keep their v0.9 range (op_from_name("lshift_r") is nullopt);
// the *_v10 / v10-typed ones cover contract v0.10.
const char* op_name(lab::v10::Op op);                  // runner spelling, e.g. "mf_mul_add", "fdep_se_i"
const char* op_name(lab::v9::Op op);
std::optional<lab::v10::Op> op_from_name_v10(const std::string& name);
std::optional<lab::v9::Op> op_from_name(const std::string& name);
const char* cond_name(lab::v10::Cond c);               // "always", "eq", ...
const char* cond_name(lab::v9::Cond c);
std::optional<lab::v10::Cond> cond_from_name_v10(const std::string& name);
std::optional<lab::v9::Cond> cond_from_name(const std::string& name);
const char* dag_name(lab::v10::Dag d);                 // "none", "i", "m", "l", "b"
const char* dag_name(lab::v9::Dag d);
std::optional<lab::v10::Dag> dag_from_name_v10(const std::string& name);
std::optional<lab::v9::Dag> dag_from_name(const std::string& name);
// Contract v0.11 names: the v0.10 names plus "mode1_store_abs" and "mode1_store".
const char* op_name(lab::v11::Op op);
const char* cond_name(lab::v11::Cond c);
const char* dag_name(lab::v11::Dag d);
std::optional<lab::v11::Op> op_from_name_v11(const std::string& name);
std::optional<lab::v11::Cond> cond_from_name_v11(const std::string& name);
std::optional<lab::v11::Dag> dag_from_name_v11(const std::string& name);

}  // namespace lab::assembler
