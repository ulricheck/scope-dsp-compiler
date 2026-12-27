#pragma once
// SHARC Lab assembler lane (D-028): logical lab::v9::Instruction -> 48-bit ADSP-21065L word.
// Derived from the ADSP-21065L Technical Reference (TR) page renders only; see assembler/ENCODING.md.
// Independent of the decoder lane (no shared code or tables).
#include <cstdint>
#include <optional>
#include <string>

#include "lab/contract_v8.hpp"
#include "lab/contract_v9.hpp"

namespace lab::assembler {

enum class EncodeError {
  ok,
  bad_op,        // op value outside lab::v9::Op (or outside lab::v8::Op for the v0.8 overload)
  bad_register,  // a used register field > 15, or ireg > 7
  bad_bank,      // multifunction operand outside its four-register bank (TR p. B-101, Table B-9)
  bad_cond,      // condition not allowed on this op (memory, DO) or Cond value out of range
  bad_range,     // imm / count outside the field width
  bad_overlap,   // two ALU results to one register (DOMAIN_V4/V5)
  bad_field,     // an unused field is not at its default (0 / false / always / nop)
  bad_cop,       // cop is not an in-scope compute op, or cop on a non-branch op
  bad_else,      // ELSE / parallel-compute rule of DOMAIN_V6 s.2 violated
};

const char* to_string(EncodeError e);

struct Encoded {
  std::optional<std::uint64_t> word;  // set iff error == ok
  EncodeError error = EncodeError::ok;
  std::string reason;                 // human-readable, empty on success
};

// Encodes every contract v0.3-v0.9 form. Any Instruction the lab decoder could never
// produce (outside the contract domain or with a non-default unused field) is rejected.
// v0.9 forms (DOMAIN_V9 s.1): Type 3 dm_*_post/pre, Type 4 dm_*_post6/pre6 (imm = raw 6-bit
// field), Type 17 dag_load_imm and Type 14 dag_load_abs/dag_store_abs (dag = I/M/L/B, ireg 0-7).
// Note: jump_pc6 / call_pc6 with cop = nop are encodable (Type 9, COMPUTE = 0), although the
// text assembler never selects Type 9 for a branch without a compute (asm21k picks Type 8).
Encoded encode(const lab::v9::Instruction& ins);

// v0.8 compatibility (integration.asm.roundtrip and older callers): the v0.8 Instruction is
// copied field for field into a v9 one (mreg = 0, dag = none). An op value outside lab::v8::Op is
// bad_op, so the result is byte-identical to the v0.8 encoder.
Encoded encode(const lab::v8::Instruction& ins);

// True for the ops that may appear as a branch compute (cop) or as a Type 2 compute.
bool is_compute_op(lab::v9::Op op);

// The 23-bit COMPUTE field of a compute op (fields as in Instruction). Same checks as encode().
Encoded encode_compute(const lab::v9::Instruction& compute);

const char* op_name(lab::v9::Op op);                  // runner spelling, e.g. "mf_mul_add"
std::optional<lab::v9::Op> op_from_name(const std::string& name);
const char* cond_name(lab::v9::Cond c);               // "always", "eq", ...
std::optional<lab::v9::Cond> cond_from_name(const std::string& name);
const char* dag_name(lab::v9::Dag d);                 // "none", "i", "m", "l", "b"
std::optional<lab::v9::Dag> dag_from_name(const std::string& name);

}  // namespace lab::assembler
