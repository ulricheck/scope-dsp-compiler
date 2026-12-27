// assembler.unit: hand cases for the lab encoder and lab-asm, each cited to a TR page render
// (ADSP-21065L SHARC DSP Technical Reference; UM = User's Manual). Expected words were worked out
// from the TR bit fields; most also occur in the asm21k corpora.
#include <cstdio>
#include <optional>
#include <string>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"

namespace la = lab::assembler;
using lab::v9::Cond;
using lab::v9::Dag;
using lab::v9::Instruction;
using lab::v9::Op;

static int failures = 0, checks = 0;

static void expect_word(const char* what, const Instruction& i, std::uint64_t want) {
  ++checks;
  const la::Encoded e = la::encode(i);
  if (e.error != la::EncodeError::ok || *e.word != want) {
    ++failures;
    std::printf("FAIL encode %s: got %s %s (%s), want %012llx\n", what, la::to_string(e.error),
                e.word ? la::hex12(*e.word).c_str() : "-", e.reason.c_str(), static_cast<unsigned long long>(want));
  }
}

static void expect_error(const char* what, const Instruction& i, la::EncodeError want) {
  ++checks;
  const la::Encoded e = la::encode(i);
  if (e.error != want || e.word) {
    ++failures;
    std::printf("FAIL encode-reject %s: got %s, want %s\n", what, la::to_string(e.error), la::to_string(want));
  }
}

static void expect_text(const char* text, std::uint64_t want, std::uint32_t addr = 0x9000) {
  ++checks;
  const la::Item it = la::assemble_statement(text, addr, {{"neg_end", addr + 1}, {"back2", addr - 2}});
  if (!it.ok || it.word != want) {
    ++failures;
    std::printf("FAIL asm '%s': got %s %s, want %012llx\n", text, it.ok ? la::hex12(it.word).c_str() : "-", it.error.c_str(),
                static_cast<unsigned long long>(want));
  }
}

static void expect_text_error(const char* text, const char* substring) {
  ++checks;
  const la::Item it = la::assemble_statement(text, 0x9000, {{"neg_end", 0x9001}});
  if (it.ok || it.error.find(substring) == std::string::npos) {
    ++failures;
    std::printf("FAIL asm-reject '%s': got %s '%s', want an error containing '%s'\n", text,
                it.ok ? la::hex12(it.word).c_str() : "rejected", it.error.c_str(), substring);
  }
}

static Instruction T3(Op op, unsigned rn, unsigned ireg, unsigned mreg) {
  Instruction i{};
  i.op = op; i.rn = rn; i.ireg = ireg; i.mreg = mreg;
  return i;
}
static Instruction T4(Op op, unsigned rn, unsigned ireg, std::uint32_t imm) {
  Instruction i{};
  i.op = op; i.rn = rn; i.ireg = ireg; i.imm = imm;
  return i;
}
static Instruction DG(Op op, Dag d, unsigned k, std::uint32_t imm) {
  Instruction i{};
  i.op = op; i.dag = d; i.ireg = k; i.imm = imm;
  return i;
}

static Instruction I(Op op) {
  Instruction i{};
  i.op = op;
  return i;
}
static Instruction R3(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i = I(op);
  i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}

// Contract v0.9 (DOMAIN_V9 s.1). Words worked out from the TR bit fields; the ones marked
// "corpus" are also asm21k words in research/g21k/fixtures/asm21k_words.tsv (f05_memory.asm,
// f01_moves.asm), which the v0.8 assembler rejected.
static void v9_encoder_cases() {
  // Type 3 (TR p. A-34): 010 U(44) I(43-41) M(40-38) COND(37-33) G(32) D(31) UREG(30-23) COMPUTE.
  // U: 1 = postmodify with update, 0 = premodify (TR Table A-5 p. A-22). D: 1 = write (p. A-20).
  expect_word("R5 = DM(I0, M0) (A-34 U = 1; corpus)", T3(Op::dm_load_post, 5, 0, 0), 0x503e02800000);
  expect_word("DM(I1, M2) = R3 (A-34 D = 1; corpus)", T3(Op::dm_store_post, 3, 1, 2), 0x52be81800000);
  expect_word("R4 = DM(M3, I4) (A-34 U = 0; corpus)", T3(Op::dm_load_pre, 4, 4, 3), 0x48fe02000000);
  expect_word("DM(M5, I6) = R6 (A-34; corpus)", T3(Op::dm_store_pre, 6, 6, 5), 0x4d7e83000000);
  expect_word("R15 = DM(I7, M7) (A-34 all-ones fields)", T3(Op::dm_load_post, 15, 7, 7), 0x5ffe07800000);
  // Type 4 (TR p. A-36): 011 0 I(43-41) G(40) D(39) U(38) COND(37-33) DATA(32-27) DREG(26-23) COMPUTE.
  expect_word("R6 = DM(I5, 3) (A-36 U = 1; corpus)", T4(Op::dm_load_post6, 6, 5, 3), 0x6a7e1b000000);
  expect_word("DM(I6, -1) = R7 (A-36 DATA = 111111; corpus)", T4(Op::dm_store_post6, 7, 6, 0x3F), 0x6cfffb800000);
  expect_word("R4 = DM(2, I5) as Type 4 (A-36 U = 0)", T4(Op::dm_load_pre6, 4, 5, 2), 0x6a3e12000000);
  expect_word("DM(-32, I7) = R15 as Type 4 (A-36 DATA = 100000)", T4(Op::dm_store_pre6, 15, 7, 0x20), 0x6ebf07800000);
  // Type 17 (p. A-69) and Type 14 (p. A-63) with DAG1 uregs (Table A-9 p. A-26: I 0x1k, M 0x2k,
  // L 0x3k, B 0x4k).
  expect_word("L7 = 0 (A-69, ureg 0x37; corpus)", DG(Op::dag_load_imm, Dag::l, 7, 0), 0x0f3700000000);
  expect_word("I0 = 0x9000 (A-69, ureg 0x10; corpus)", DG(Op::dag_load_imm, Dag::i, 0, 0x9000), 0x0f1000009000);
  expect_word("M3 = 0xFFFFFFFF (A-69, ureg 0x23)", DG(Op::dag_load_imm, Dag::m, 3, 0xFFFFFFFF), 0x0f23ffffffff);
  expect_word("B0 = 0xC220 (A-69, ureg 0x40)", DG(Op::dag_load_imm, Dag::b, 0, 0xC220), 0x0f400000c220);
  expect_word("I0 = DM(0xC210) (A-63 D = 0, ureg 0x10)", DG(Op::dag_load_abs, Dag::i, 0, 0xC210), 0x10100000c210);
  expect_word("DM(0xC214) = L4 (A-63 D = 1, ureg 0x34)", DG(Op::dag_store_abs, Dag::l, 4, 0xC214), 0x11340000c214);
  expect_word("DM(0xC215) = M3 (A-63, ureg 0x23)", DG(Op::dag_store_abs, Dag::m, 3, 0xC215), 0x11230000c215);
  expect_word("B7 = DM(0xFFFFFFFF) (A-63, ureg 0x47)", DG(Op::dag_load_abs, Dag::b, 7, 0xFFFFFFFF), 0x1047ffffffff);

  // Rejections (DOMAIN_V9 s.1: COND = TRUE, G = 0, COMPUTE = 0, DAG1, R0-R15, defaults elsewhere).
  Instruction bad = T3(Op::dm_load_post, 1, 1, 1);
  bad.cond = Cond::eq;
  expect_error("Type 3 with COND != TRUE (A9-6)", bad, la::EncodeError::bad_cond);
  bad = T4(Op::dm_store_pre6, 1, 1, 1); bad.cond = Cond::ne;
  expect_error("Type 4 with COND != TRUE (A9-6)", bad, la::EncodeError::bad_cond);
  expect_error("Type 3 mreg 8 (DAG2)", T3(Op::dm_load_pre, 1, 1, 8), la::EncodeError::bad_register);
  expect_error("Type 3 ireg 8 (DAG2)", T3(Op::dm_store_post, 1, 8, 1), la::EncodeError::bad_register);
  expect_error("Type 3 rn 16", T3(Op::dm_store_post, 16, 1, 1), la::EncodeError::bad_register);
  expect_error("Type 4 imm 64", T4(Op::dm_load_post6, 1, 1, 64), la::EncodeError::bad_range);
  expect_error("Type 4 ireg 8", T4(Op::dm_load_post6, 1, 8, 1), la::EncodeError::bad_register);
  bad = T3(Op::dm_load_post, 1, 1, 1); bad.imm = 1;
  expect_error("Type 3 with imm", bad, la::EncodeError::bad_field);
  bad = T4(Op::dm_load_pre6, 1, 1, 1); bad.mreg = 1;
  expect_error("Type 4 with mreg", bad, la::EncodeError::bad_field);
  bad = T3(Op::dm_load_post, 1, 1, 1); bad.cop = Op::add_f32;
  expect_error("Type 3 with a compute (COMPUTE = 0)", bad, la::EncodeError::bad_cop);
  bad = T3(Op::dm_load_post, 1, 1, 1); bad.dag = Dag::i;
  expect_error("Type 3 with dag", bad, la::EncodeError::bad_field);
  expect_error("dag_load_imm with dag none", DG(Op::dag_load_imm, Dag::none, 0, 1), la::EncodeError::bad_field);
  expect_error("dag_load_abs ireg 8 (DAG2)", DG(Op::dag_load_abs, Dag::i, 8, 1), la::EncodeError::bad_register);
  expect_error("dag_store_abs dag out of range", DG(Op::dag_store_abs, static_cast<Dag>(5), 0, 1), la::EncodeError::bad_field);
  bad = DG(Op::dag_load_imm, Dag::m, 1, 1); bad.rn = 2;
  expect_error("dag_load_imm with rn", bad, la::EncodeError::bad_field);
  bad = DG(Op::dag_load_imm, Dag::m, 1, 1); bad.cond = Cond::gt;
  expect_error("dag_load_imm with a condition", bad, la::EncodeError::bad_cond);
  bad = I(Op::dm_load); bad.mreg = 1;
  expect_error("v0.8 dm_load with mreg", bad, la::EncodeError::bad_field);
  bad = I(Op::load_imm); bad.dag = Dag::i;
  expect_error("v0.8 load_imm with dag", bad, la::EncodeError::bad_field);

  // v0.8 overload: field-for-field copy, byte-identical; v0.9-only op values are bad_op.
  lab::v8::Instruction v8{};
  v8.op = lab::v8::Op::dm_load; v8.rn = 1; v8.ireg = 7; v8.imm = 0xC102;
  ++checks;
  if (la::encode(v8).word != std::optional<std::uint64_t>(0xae010000c102)) { ++failures; std::printf("FAIL v8 overload dm_load\n"); }
  v8 = {}; v8.op = static_cast<lab::v8::Op>(static_cast<int>(Op::dm_load_post));
  ++checks;
  if (la::encode(v8).error != la::EncodeError::bad_op) { ++failures; std::printf("FAIL v8 overload accepts a v0.9 op value\n"); }
  v8 = {}; v8.op = lab::v8::Op::rts; v8.cop = static_cast<lab::v8::Op>(static_cast<int>(Op::dm_load_post));
  ++checks;
  if (la::encode(v8).error != la::EncodeError::bad_cop) { ++failures; std::printf("FAIL v8 overload cop out of range\n"); }
}

static void v9_text_cases() {
  // Accepted spellings (DOMAIN_V9 s.6, V9-KERNELS.md) and the asm21k corpus rows.
  expect_text("R5 = DM(I0, M0);", 0x503e02800000);
  expect_text("dm(i1,m2)=r3;", 0x52be81800000);
  expect_text("R4 = DM(M3, I4);", 0x48fe02000000);
  expect_text("DM(M5, I6) = R6;", 0x4d7e83000000);
  expect_text("F0 = DM(I0, M0);", 0x503e00000000);
  expect_text("IF TRUE R5 = DM(I0, M0);", 0x503e02800000);
  expect_text("R6 = DM(I5, 3);", 0x6a7e1b000000);
  expect_text("DM(I6, -1) = R7;", 0x6cfffb800000);
  expect_text("R2 = DM(I1, 1);", 0x627e09000000);
  expect_text("R0 = DM(I0, 31);", 0x607ef8000000);
  expect_text("R0 = DM(I0, -32);", 0x607f00000000);
  // Type 4 / Type 15 overlap: DM(<n>, Ia) is Type 15, as asm21k does for a standalone move
  // (asm21k_words.tsv f05_memory.asm:15 F0 = DM(0x4, I5) -> aa0000000004; cc/kernels_words.tsv
  // r5=dm(-2,i6) -> ac05fffffffe).
  expect_text("R4 = DM(2, I5);", 0xaa0400000002);
  expect_text("r5=dm(-2,i6);", 0xac05fffffffe);
  expect_text("DM(0, I3) = R8;", 0xa70800000000);
  // IF TRUE DM(<n>, Ia) is Type 4 premodify, as asm21k does (asm21k_words_v9.tsv f16_v9.asm:460-587;
  // TR p. A-35 lists IF COND for Type 4, p. A-65 none for Type 15).
  expect_text("IF TRUE R4 = DM(2, I5);", 0x6a3e12000000);
  expect_text("IF TRUE R0 = DM(-32, I3);", 0x663f00000000);
  expect_text("IF TRUE DM(-32, I0) = R7;", 0x60bf03800000);
  expect_text("if true dm(31, i7) = r6;", 0x6ebefb000000);
  expect_text("L7 = 0;", 0x0f3700000000);
  expect_text("I0 = 0x9000;", 0x0f1000009000);
  expect_text("M3 = 0xFFFFFFFF;", 0x0f23ffffffff);
  expect_text("M3 = -1;", 0x0f23ffffffff);
  expect_text("b0 = 0xc220;", 0x0f400000c220);
  expect_text("I0 = DM(0xC210);", 0x10100000c210);
  expect_text("DM(0xC214) = L4;", 0x11340000c214);
  expect_text("DM(0xC215) = M3;", 0x11230000c215);

  // DOMAIN_V9 exclusions, each with a diagnostic.
  expect_text_error("IF EQ R0 = DM(I0, M0);", "COND != TRUE");
  expect_text_error("IF NE DM(M1, I0) = R0;", "COND != TRUE");
  expect_text_error("IF EQ DM(I0, 1) = R0;", "COND != TRUE");
  expect_text_error("IF EQ I0 = 1;", "no condition field");
  expect_text_error("IF EQ I0 = DM(0xC210);", "no condition field");
  expect_text_error("R0 = PM(I8, M8);", "PM data accesses");
  expect_text_error("PM(I9, M9) = R1;", "PM data accesses");
  expect_text_error("R0 = DM(I8, M0);", "DAG2");
  expect_text_error("R0 = DM(I0, M8);", "DAG2");
  expect_text_error("R0 = DM(M9, I0);", "DAG2");
  expect_text_error("R0 = DM(I0, 32);", "-32..31");
  expect_text_error("R0 = DM(I0, -33);", "-32..31");
  expect_text_error("R0 = DM(I0, 0x3F);", "-32..31");
  expect_text_error("R0 = DM(M0, M1);", "expected an I register");
  expect_text_error("R0 = DM(I0, I1);", "expected an M register");
  expect_text_error("R0 = DM(L0, M0);", "L or B register");
  expect_text_error("R0 = DM(3, M1);", "needs an I register");
  expect_text_error("MODIFY (I0, M1);", "MODIFY");
  expect_text_error("MODIFY (I2, 5);", "MODIFY");
  expect_text_error("R0 = R1 + R2, DM(I1, M1) = R3;", "parallel data move");
  expect_text_error("F0 = F1 * F2, F3 = DM(I0, M0);", "parallel data move");
  expect_text_error("R0 = DM(I0, M0), R1 = PM(I8, M8);", "parallel data move");
  expect_text_error("I0 = DM(I1, M1);", "Type 3 move of I0");
  expect_text_error("DM(I0, M0) = M1;", "Type 3 move of M1");
  expect_text_error("L0 = DM(I0, 1);", "Type 4 move of L0");
  expect_text_error("I0 = DM(0x1, I1);", "Type 15 move of I0");
  expect_text_error("DM(0x3, I4) = B2;", "Type 15 move of B2");
  expect_text_error("ASTAT = DM(I0, M0);", "not in the contract");
  expect_text_error("MODE1 = DM(0x2);", "not in the contract");
  expect_text_error("DM(I0, M0) = 0x55AA;", "Type 16");
  expect_text_error("I8 = 0;", "DAG2");
  expect_text_error("B9 = DM(0x10);", "DAG2");
  expect_text_error("DM(0x10) = M12;", "DAG2");
  expect_text_error("I0 = 1.5;", "float literal");
  expect_text_error("I0 = 0x100000000;", "32 bits");
  expect_text_error("I0 = M1;", "not in the contract");
  expect_text_error("USTAT1 = 0x1;", "DAG1 I/M/L/B0-7 only");
  expect_text_error("R0 = DM(I0);", "expected ','");
  // g21k lane asm21k_reject_v9.tsv behaviours (asm21k accepts, wraps or clamps; lab-asm rejects).
  expect_text_error("R4 = DM(I5, +2);", "unary '+'");
  expect_text_error("R4 = DM(+2, I5);", "unary '+'");
  expect_text_error("DM(+0xC100) = R0;", "unary '+'");
  expect_text_error("R4 = DM(I5, 32);", "-32..31");
  expect_text_error("R4 = DM(I5, 63);", "-32..31");
  expect_text_error("DM(I5, 40) = R4;", "-32..31");
  expect_text_error("IF TRUE R4 = DM(32, I5);", "-32..31");
  expect_text_error("IF TRUE R0 = DM(0xC100, I7);", "-32..31");
  expect_text_error("R4 = DM(0x100000000, I5);", "32 bits");
  expect_text_error("R4 = DM(-0x80000001, I5);", "32 bits");
  expect_text_error("I0 = DM(0x100000000);", "outside 0..0xFFFFFFFF");
  expect_text_error("L0 = 0x100000000;", "32 bits");
  expect_text_error("M0 = -0x80000001;", "32 bits");
  // Same-DAG transfers (TR p. A-33: the ureg may not be from the same DAG as Ia/Mb; p. A-65).
  expect_text_error("I1 = DM(M0, I0);", "Type 3 move of I1");
  expect_text_error("B1 = DM(M3, I2);", "Type 3 move of B1");
  expect_text_error("I1 = DM(2, I0);", "Type 15 move of I1");
  expect_text_error("L7 = DM(0, I7);", "Type 15 move of L7");
  expect_text_error("IF TRUE I0 = DM(0xC210);", "no condition field");
}

static void encoder_cases() {
  // Type 2 (TR p. A-32): 000 00001, COND 37-33 (UM Table 3-4: TRUE 31), COMPUTE 22-0.
  // Single-function compute (TR p. B-2): CU 21-20, OPCODE 19-12, RN 11-8, RX 7-4, RY 3-0.
  expect_word("F2 = F0 * F1 (B-51 0011 0000)", R3(Op::mul_f32, 2, 0, 1), 0x013e00130201);
  expect_word("R2 = R0 * R1 (SSFR) (B-50 01yx f00r, B-52 SSFR)", R3(Op::mul_ssfr, 2, 0, 1), 0x013e00179201);
  expect_word("F0 = F0 + F2 (B-4 1000 0001)", R3(Op::add_f32, 0, 0, 2), 0x013e00081002);
  expect_word("IF GT F0 = F1 - F2 (UM 3-14 GT = 18)", R3(Op::sub_f32, 0, 1, 2, Cond::gt), 0x012400082012);
  expect_word("F4 = PASS F5 (B-4 1010 0001, RY = 0)", R3(Op::pass_f32, 4, 5, 0), 0x013e000a1450);
  expect_word("COMP(F1, F2) (B-4 1000 1010, RN = 0)", R3(Op::comp_f32, 0, 1, 2), 0x013e0008a012);
  expect_word("IF EQ R0 = R1 + R2 (B-3 0000 0001, EQ = 0)", R3(Op::add_i32, 0, 1, 2, Cond::eq), 0x010000001012);
  expect_word("IF LT (UM 3-13 LT = 1)", R3(Op::add_i32, 0, 1, 2, Cond::lt), 0x010200001012);
  expect_word("IF LE (UM 3-13 LE = 2)", R3(Op::add_i32, 0, 1, 2, Cond::le), 0x010400001012);
  expect_word("IF NE (UM 3-14 NE = 16)", R3(Op::add_i32, 0, 1, 2, Cond::ne), 0x012000001012);
  expect_word("IF GE (UM 3-14 GE = 17)", R3(Op::add_i32, 0, 1, 2, Cond::ge), 0x012200001012);
  // v0.8 ALU ops: TR Table B-1 (pp. B-3/B-4) and Table B-2 (pp. B-4/B-5).
  expect_word("R0 = R5 - R11 (0000 0010)", R3(Op::sub_i32, 0, 5, 11), 0x013e0000205b);
  expect_word("R6 = R7 + R8 + CI (0000 0101)", R3(Op::add_ci_i32, 6, 7, 8), 0x013e00005678);
  expect_word("R9 = R10 - R11 + CI - 1 (0000 0110)", R3(Op::sub_ci_i32, 9, 10, 11), 0x013e000069ab);
  expect_word("COMP(R3, R4) (0000 1010)", R3(Op::comp_i32, 0, 3, 4), 0x013e0000a034);
  expect_word("R0 = PASS R1 (0010 0001)", R3(Op::pass_i32, 0, 1, 0), 0x013e00021010);
  expect_word("R0 = R1 AND R2 (0100 0000)", R3(Op::and_i32, 0, 1, 2), 0x013e00040012);
  expect_word("R0 = R1 OR R2 (0100 0001)", R3(Op::or_i32, 0, 1, 2), 0x013e00041012);
  expect_word("R0 = R1 XOR R2 (0100 0010)", R3(Op::xor_i32, 0, 1, 2), 0x013e00042012);
  expect_word("R0 = NOT R1 (0100 0011)", R3(Op::not_i32, 0, 1, 0), 0x013e00043010);
  expect_word("R0 = MIN(R1, R2) (0110 0001)", R3(Op::min_i32, 0, 1, 2), 0x013e00061012);
  expect_word("R0 = MAX(R1, R2) (0110 0010)", R3(Op::max_i32, 0, 1, 2), 0x013e00062012);
  expect_word("R0 = CLIP R1 BY R2 (0110 0011)", R3(Op::clip_i32, 0, 1, 2), 0x013e00063012);
  expect_word("F9 = ABS F10 (1011 0000)", R3(Op::abs_f32, 9, 10, 0), 0x013e000b09a0);
  expect_word("F11 = -F12 (1010 0010)", R3(Op::neg_f32, 11, 12, 0), 0x013e000a2bc0);
  expect_word("F3 = MIN(F4, F5) (1110 0001)", R3(Op::min_f32, 3, 4, 5), 0x013e000e1345);
  expect_word("F0 = MAX(F1, F2) (1110 0010)", R3(Op::max_f32, 0, 1, 2), 0x013e000e2012);
  expect_word("R2 = FIX F3 (1100 1001)", R3(Op::fix_f32, 2, 3, 0), 0x013e000c9230);
  expect_word("R2 = FIX F3 BY R4 (1101 1001)", R3(Op::fix_by_f32, 2, 3, 4), 0x013e000d9234);
  expect_word("R2 = TRUNC F3 (1100 1101)", R3(Op::trunc_f32, 2, 3, 0), 0x013e000cd230);
  expect_word("R2 = TRUNC F3 BY R4 (1101 1101)", R3(Op::trunc_by_f32, 2, 3, 4), 0x013e000dd234);
  expect_word("F0 = FLOAT R1 (1100 1010)", R3(Op::float_i32, 0, 1, 0), 0x013e000ca010);
  expect_word("F0 = FLOAT R1 BY R2 (1101 1010)", R3(Op::float_by_i32, 0, 1, 2), 0x013e000da012);

  // Multifunction (TR pp. B-98, B-101, B-103 Table B-10, B-104).
  Instruction mf = I(Op::mf_mul_add);
  mf.rn = 0; mf.rx = 3; mf.ry = 7; mf.ra = 8; mf.rxa = 11; mf.rya = 15;
  expect_word("F0 = F3 * F7, F8 = F11 + F15 (011000)", mf, 0x013e005808ff);
  mf.op = Op::mf_mul_sub; mf.rn = 1; mf.rx = 2; mf.ry = 5; mf.ra = 10; mf.rxa = 9; mf.rya = 13;
  expect_word("F1 = F2 * F5, F10 = F9 - F13 (011001)", mf, 0x013e00591a95);
  Instruction same = mf;
  same.rn = same.ra;
  expect_word("rn == ra allowed (DOMAIN_V5 s.2)", same, 0x013e0059aa95);
  Instruction as = I(Op::addsub_f32);
  as.ra = 0; as.rs = 3; as.rxa = 1; as.rya = 2;
  expect_word("F0 = F1 + F2, F3 = F1 - F2 (B-98 00 1111)", as, 0x013e000f3012);
  Instruction mas = I(Op::mf_mul_addsub);
  mas.rn = 1; mas.rx = 0; mas.ry = 4; mas.ra = 2; mas.rs = 3; mas.rxa = 8; mas.rya = 12; mas.cond = Cond::lt;
  expect_word("IF LT F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12 (B-104 1 11)", mas, 0x010200731200);

  // Memory and immediates.
  Instruction m = I(Op::dm_load);
  m.rn = 1; m.ireg = 7; m.imm = 0xC102;
  expect_word("R1 = DM(0xC102, I7) (A-66 Type 15)", m, 0xae010000c102);
  m.op = Op::dm_store; m.rn = 2; m.imm = 0xC104;
  expect_word("DM(0xC104, I7) = R2 (A-66 D = 1)", m, 0xaf020000c104);
  m.ireg = 0; m.op = Op::dm_load_abs; m.rn = 1; m.imm = 0xC300;
  expect_word("R1 = DM(0xC300) (A-63 Type 14)", m, 0x10010000c300);
  m.op = Op::dm_store_abs; m.rn = 0; m.imm = 0x1234;
  expect_word("DM(0x1234) = R0 (A-63 D = 1)", m, 0x110000001234);
  m.op = Op::load_imm; m.rn = 2; m.imm = 0xFFFFFFE1;
  expect_word("R2 = 0xFFFFFFE1 (A-69 Type 17)", m, 0x0f02ffffffe1);
  expect_word("NOP (A-77 Type 21)", I(Op::nop), 0);

  // Branches (TR pp. A-46/A-47 Type 8, A-50 Type 9, A-56 Type 11).
  Instruction j = I(Op::jump);
  j.imm = 0x8192; j.delayed = true;
  expect_word("JUMP 0x8192 (DB) (A-46 J = bit 26)", j, 0x063e04008192);
  j.delayed = false; j.cond = Cond::ne;
  expect_word("IF NE JUMP 0x8192", j, 0x062000008192);
  j.op = Op::call; j.cond = Cond::always; j.imm = 0x9000;
  expect_word("CALL 0x9000 (A-46 B = bit 39)", j, 0x06be00009000);
  j.op = Op::jump_pc; j.cond = Cond::lt; j.imm = 0xFFFFFF;
  expect_word("IF LT JUMP (PC, -1) (A-47 00111)", j, 0x070200ffffff);
  j.op = Op::call_pc; j.cond = Cond::always; j.imm = 0xFFFFFB; j.delayed = true;
  expect_word("CALL (PC, -5) (DB)", j, 0x07be04fffffb);
  Instruction r = I(Op::rts);
  expect_word("RTS (A-56 01010)", r, 0x0a3e00000000);
  r.cond = Cond::eq; r.else_compute = true; r.cop = Op::mul_f32; r.rn = 0; r.rx = 1; r.ry = 2;
  expect_word("IF EQ RTS, ELSE F0 = F1 * F2 (A-56 E = bit 25)", r, 0x0a0002130012);
  Instruction p6 = R3(Op::jump_pc6, 6, 7, 8);
  p6.cop = Op::sub_f32; p6.imm = 0x3F;
  expect_word("JUMP (PC, -1), F6 = F7 - F8 (A-50 RELADDR 32-27)", p6, 0x093ff8082678);
  p6 = R3(Op::call_pc6, 0, 0, 1, Cond::ne);
  p6.cop = Op::mul_f32; p6.imm = 0x20; p6.else_compute = true;
  expect_word("IF NE CALL (PC, -32), ELSE F0 = F0 * F1", p6, 0x09a102130001);
  p6 = I(Op::jump_pc6);
  p6.imm = 5;
  expect_word("jump_pc6 without compute (Type 9, COMPUTE = 0)", p6, 0x093e28000000);

  // DO UNTIL LCE (TR pp. A-58/A-59).
  Instruction d = I(Op::do_lce);
  d.count = 0xFFFF; d.imm = 0xFFFFFF;
  expect_word("LCNTR = 0xFFFF, DO (PC, -1) UNTIL LCE (A-58 DATA 39-24)", d, 0x0cffffffffff);
  d.count = 0; d.imm = 2;
  expect_word("count 0 is encodable (DOMAIN_V7 field check is count < 2^16)", d, 0x0c0000000002);
  Instruction dr = I(Op::do_lce_r);
  dr.rx = 15; dr.imm = 16;
  expect_word("LCNTR = R15, DO (PC, 16) UNTIL LCE (A-59 UREG 39-32)", dr, 0x0d0f00000010);

  // Rejections.
  expect_error("rn = 16", R3(Op::add_f32, 16, 0, 0), la::EncodeError::bad_register);
  Instruction bad = mf;
  bad.rx = 4;
  expect_error("multiplier x in F4-F7", bad, la::EncodeError::bad_bank);
  bad = mf; bad.rya = 11;
  expect_error("ALU y in F8-F11", bad, la::EncodeError::bad_bank);
  bad = as; bad.rs = bad.ra;
  expect_error("addsub ra == rs", bad, la::EncodeError::bad_overlap);
  bad = mas; bad.rs = bad.ra;
  expect_error("mf_mul_addsub ra == rs", bad, la::EncodeError::bad_overlap);
  bad = mas; bad.rn = bad.rs;
  expect_word("mf_mul_addsub rn == rs allowed", bad, 0x010200733200);
  bad = I(Op::dm_load); bad.cond = Cond::eq;
  expect_error("dm_load with a condition", bad, la::EncodeError::bad_cond);
  bad = I(Op::dm_load); bad.ireg = 8;
  expect_error("dm_load ireg 8", bad, la::EncodeError::bad_register);
  expect_error("pass_f32 with ry != 0", R3(Op::pass_f32, 1, 2, 3), la::EncodeError::bad_field);
  expect_error("comp_f32 with rn != 0", R3(Op::comp_f32, 1, 2, 3), la::EncodeError::bad_field);
  bad = I(Op::jump); bad.imm = 1u << 24;
  expect_error("jump imm 2^24", bad, la::EncodeError::bad_range);
  bad = I(Op::jump_pc6); bad.imm = 64;
  expect_error("jump_pc6 imm 64", bad, la::EncodeError::bad_range);
  bad = I(Op::rts); bad.imm = 1;
  expect_error("rts imm 1", bad, la::EncodeError::bad_field);
  bad = R3(Op::add_f32, 1, 2, 3); bad.cop = Op::add_f32;
  expect_error("cop on a Type 2 op", bad, la::EncodeError::bad_cop);
  bad = I(Op::rts); bad.cop = Op::dm_load;
  expect_error("cop = dm_load", bad, la::EncodeError::bad_cop);
  bad = R3(Op::rts, 1, 2, 3); bad.cop = Op::add_f32; bad.else_compute = true;
  expect_error("ELSE with TRUE (TR A-55)", bad, la::EncodeError::bad_else);
  bad = I(Op::rts); bad.cond = Cond::eq; bad.else_compute = true;
  expect_error("ELSE without compute", bad, la::EncodeError::bad_else);
  bad = R3(Op::jump_pc6, 1, 2, 3, Cond::eq); bad.cop = Op::add_f32;
  expect_error("conditional + parallel compute (HV-par)", bad, la::EncodeError::bad_else);
  bad = I(Op::rts); bad.rn = 1;
  expect_error("rts without cop but rn != 0", bad, la::EncodeError::bad_field);
  bad = I(Op::do_lce); bad.cond = Cond::eq;
  expect_error("DO with a condition", bad, la::EncodeError::bad_cond);
  bad = I(Op::do_lce); bad.count = 0x10000;
  expect_error("DO count 2^16", bad, la::EncodeError::bad_range);
  bad = I(Op::do_lce); bad.rx = 1;
  expect_error("do_lce with rx", bad, la::EncodeError::bad_field);
  bad = I(Op::do_lce_r); bad.count = 1;
  expect_error("do_lce_r with count", bad, la::EncodeError::bad_field);
  bad = I(Op::do_lce_r); bad.rx = 16;
  expect_error("do_lce_r rx 16", bad, la::EncodeError::bad_register);
  bad = I(Op::do_lce); bad.delayed = true;
  expect_error("DO delayed", bad, la::EncodeError::bad_field);
  bad = I(Op::nop); bad.rn = 1;
  expect_error("nop rn", bad, la::EncodeError::bad_field);
  bad = I(Op::load_imm); bad.delayed = true;
  expect_error("load_imm delayed", bad, la::EncodeError::bad_field);
  bad = I(Op::jump); bad.count = 1;
  expect_error("jump with count", bad, la::EncodeError::bad_field);
  bad = I(static_cast<Op>(99));
  expect_error("op out of range", bad, la::EncodeError::bad_op);
  bad = I(Op::nop); bad.cond = static_cast<Cond>(9);
  expect_error("cond out of range", bad, la::EncodeError::bad_cond);
  bad = mf; bad.rxa = 12;
  expect_error("ALU x in F12-F15", bad, la::EncodeError::bad_bank);
  bad = mf; bad.rxa = 7;
  expect_error("ALU x in F4-F7", bad, la::EncodeError::bad_bank);
  bad = mf; bad.ry = 8;
  expect_error("multiplier y in F8-F11", bad, la::EncodeError::bad_bank);
  bad = mf; bad.ry = 3;
  expect_error("multiplier y in F0-F3", bad, la::EncodeError::bad_bank);
  bad = I(Op::dm_load); bad.rn = 16;
  expect_error("dm_load rn 16", bad, la::EncodeError::bad_register);
  bad = I(Op::dm_load_abs); bad.rn = 16;
  expect_error("dm_load_abs rn 16", bad, la::EncodeError::bad_register);
  bad = I(Op::load_imm); bad.rn = 16;
  expect_error("load_imm rn 16", bad, la::EncodeError::bad_register);
  bad = I(Op::do_lce); bad.imm = 1u << 24;
  expect_error("do_lce imm 2^24", bad, la::EncodeError::bad_range);
  bad = I(Op::do_lce_r); bad.imm = 1u << 24;
  expect_error("do_lce_r imm 2^24", bad, la::EncodeError::bad_range);
  bad = I(Op::call_pc); bad.imm = 1u << 24;
  expect_error("call_pc imm 2^24", bad, la::EncodeError::bad_range);
  bad = I(Op::call_pc6); bad.imm = 64;
  expect_error("call_pc6 imm 64", bad, la::EncodeError::bad_range);
  bad = I(Op::rts); bad.cop = static_cast<Op>(77);
  expect_error("cop out of range", bad, la::EncodeError::bad_cop);
  expect_error("rx = 16", R3(Op::add_f32, 1, 16, 0), la::EncodeError::bad_register);
  expect_error("ry = 16", R3(Op::add_f32, 1, 0, 16), la::EncodeError::bad_register);
  bad = as; bad.ra = 16;
  expect_error("addsub ra 16", bad, la::EncodeError::bad_register);
  bad = as; bad.rs = 16;
  expect_error("addsub rs 16", bad, la::EncodeError::bad_register);
  bad = as; bad.rxa = 16;
  expect_error("addsub rxa 16", bad, la::EncodeError::bad_register);
  bad = as; bad.rya = 16;
  expect_error("addsub rya 16", bad, la::EncodeError::bad_register);
  bad = R3(Op::add_f32, 1, 2, 3); bad.rxa = 1;
  expect_error("add_f32 with rxa", bad, la::EncodeError::bad_field);
  bad = R3(Op::add_f32, 1, 2, 3); bad.rya = 1;
  expect_error("add_f32 with rya", bad, la::EncodeError::bad_field);
  bad = I(Op::jump); bad.cond = static_cast<Cond>(7);
  expect_error("jump cond 7 (one past GT)", bad, la::EncodeError::bad_cond);
  expect_error("op 59 (one past dag_store_abs)", I(static_cast<Op>(59)), la::EncodeError::bad_op);
  ++checks;
  if (la::op_from_name("bogus") || la::cond_from_name("bogus") || la::op_from_name("float_by_i32") != Op::float_by_i32 ||
      la::cond_from_name(la::cond_name(Cond::gt)) != Cond::gt || std::string(la::op_name(static_cast<Op>(59))) != "?" ||
      la::op_from_name("dag_store_abs") != Op::dag_store_abs || la::op_from_name("dm_load_pre6") != Op::dm_load_pre6 ||
      la::dag_from_name("b") != Dag::b || la::dag_from_name(la::dag_name(Dag::l)) != Dag::l || la::dag_from_name("x") ||
      std::string(la::dag_name(static_cast<Dag>(5))) != "?") {
    ++failures;
    std::printf("FAIL op/cond name lookup\n");
  }
  // encode_compute is public: it must reject non-compute ops and bad conditions on its own.
  ++checks;
  if (la::encode_compute(I(Op::jump)).error != la::EncodeError::bad_op) { ++failures; std::printf("FAIL encode_compute(jump)\n"); }
  bad = R3(Op::add_f32, 1, 2, 3); bad.cond = static_cast<Cond>(9);
  ++checks;
  if (la::encode_compute(bad).error != la::EncodeError::bad_cond) { ++failures; std::printf("FAIL encode_compute(bad cond)\n"); }
  ++checks;
  if (const auto c = la::encode_compute(R3(Op::mul_f32, 2, 0, 1)); !c.word || *c.word != 0x00130201) {
    ++failures;
    std::printf("FAIL encode_compute(mul_f32)\n");
  }
}

static void text_cases() {
  // Spellings (case-insensitive, optional spaces, IF TRUE, Rn = -31, float literal).
  expect_text("r3=min(r1,r2)", 0x013e00061312);
  expect_text("F3 = - F2;", 0x013e000a2320);
  expect_text("R3 = R1 - R2 + CI -1;", 0x013e00006312);
  expect_text("IF TRUE R1 = R2 - R3;", 0x013e00002123);
  expect_text("R2 = -31;", 0x0f02ffffffe1);
  expect_text("F1 = 1.5;", 0x0f013fc00000);           // TR p. A-69, IEEE binary32 1.5 = 0x3FC00000
  expect_text("F1 = -0.5;", 0x0f01bf000000);
  expect_text("F0 = DM(0x4, I5);", 0xaa0000000004);   // F prefix: same ureg code as R0 (TR Table A-3)
  expect_text("JUMP (PC, -0x800000) (DB);", 0x073e04800000);
  expect_text("LCNTR = 5, DO neg_end UNTIL LCE;", 0x0c0005000001);
  expect_text("LCNTR = 5, DO (PC, neg_end) UNTIL LCE;", 0x0c0005000001);
  expect_text("JUMP (PC, back2), F0 = F1 + F2;", 0x093ff0081012);
  expect_text("JUMP ret_sync (DB);", 0x063e04008192);
  expect_text("JUMP (PC, ret_sync) (DB);", 0x073e04fff192);  // 0x8192 - 0x9000 = -0xE6E
  expect_text("IF GT RTS, ELSE F0 = PASS F3;", 0x0a24020a1030);
  expect_text("F0 = F1 + F2, F3 = F1 - F2;", 0x013e000f3012);

  // asm21k quirks (STATUS G3f/G3g) and contract exclusions: each must be rejected.
  expect_text_error("LCNTR = 5, DO 0x9005 UNTIL LCE;", "numeric absolute DO end");
  expect_text_error("LCNTR = 5, DO (PC, 2) UNTIL NOT LCE;", "UNTIL NOT LCE");
  expect_text_error("LCNTR = 0, DO (PC, 2) UNTIL LCE;", "loop count 0");
  expect_text_error("LCNTR = 0x10000, DO (PC, 2) UNTIL LCE;", "outside 1..0xFFFF");
  expect_text_error("LCNTR = -1, DO (PC, 2) UNTIL LCE;", "outside 1..0xFFFF");
  expect_text_error("LCNTR = 0xFFFFFFFF, DO (PC, 2) UNTIL LCE;", "outside 1..0xFFFF");
  expect_text_error("LCNTR = R16, DO (PC, 2) UNTIL LCE;", "no register R16");
  expect_text_error("LCNTR = I0, DO (PC, 2) UNTIL LCE;", "other than R0-R15");
  expect_text_error("LCNTR = 5, DO (PC, 2);", "missing UNTIL");
  expect_text_error("LCNTR = 5, DO (PC, 2) UNTIL EQ;", "LCE only");
  expect_text_error("LCNTR = 5, DO (PC, 0x800000) UNTIL LCE;", "would wrap");
  expect_text_error("LCNTR = 5, DO (PC, -0x800001) UNTIL LCE;", "would wrap");
  expect_text_error("LCNTR = 5, DO (PC, 2) UNTIL LCE (DB);", "no modifiers");
  expect_text_error("IF EQ LCNTR = 5, DO (PC, 2) UNTIL LCE;", "no condition field");
  expect_text_error("DO (PC, 2) UNTIL LCE;", "Type 13");
  expect_text_error("JUMP (PC, 3), ELSE F0 = F1 + F2;", "ELSE requires a condition");
  expect_text_error("IF TRUE RTS, ELSE F0 = F1 + F2;", "ELSE requires a condition");
  expect_text_error("JUMP (PC, 32), F0 = F1 + F2;", "outside -32..31");
  expect_text_error("CALL (PC, -33) (DB), F0 = F1 + F2;", "outside -32..31");
  expect_text_error("JUMP (PC, 0x800000);", "would wrap");
  expect_text_error("JUMP (PC, 0xFFFFFF);", "would wrap");
  expect_text_error("JUMP 0x1000000;", "outside 0..0xFFFFFF");
  expect_text_error("R3 = R1 - R2 + CI;", "without '- 1'");
  expect_text_error("R3 = R1 + R2 + CI - 1;", "not a TR form");
  expect_text_error("F3 = PASS R2;", "F/R prefix mixture");
  expect_text_error("R3 = MIN(F1, F2);", "F/R prefix mixture");
  expect_text_error("F3 = FLOAT R2 BY F4;", "F/R prefix mixture");
  expect_text_error("R5 = FIX R3;", "F/R prefix mixture");
  expect_text_error("COMP(R1, F2);", "F/R prefix mixture");
  expect_text_error("R3 = -R2;", "fixed-point negation");
  expect_text_error("R3 = ABS R2;", "fixed-point ABS");
  expect_text_error("IF EQ JUMP (PC, 2), R1 = R1 + R2;", "HV-par");
  expect_text_error("IF FOREVER RTS;", "FOREVER");
  expect_text_error("IF NOT LCE R0 = R1 + R2;", "outside the contract");
  expect_text_error("IF NOT EQ R1 = R2 - R3;", "not a SHARC condition");
  expect_text_error("RTS (LR);", "(LR)");
  expect_text_error("JUMP 0x9000 (LA);", "(LA)");
  expect_text_error("CALL 0x9000 (CI);", "(CI)");
  expect_text_error("RTS (DB) (DB);", "more than one modifier group");
  expect_text_error("F2 = F0 + F1, F2 = F0 - F1;", "ra = rs");
  expect_text_error("F0 = F4 * F0, F8 = F8 + F12;", "F0-F3");
  expect_text_error("R0 = R3 * R7 (SSFR), R8 = R11 + R15;", "fixed-point multifunction");
  expect_text_error("R0 = R1 * R2;", "(SSFR)");
  expect_text_error("F1 = 0.1;", "not exactly representable");
  expect_text_error("R1 = 1.5;", "float literal loaded into R1");
  expect_text_error("F1 = 3;", "ambiguous");
  expect_text_error("R1 = 0x100000000;", "32 bits");
  expect_text_error("IF EQ R0 = DM(0xC100, I7);", "no condition field");
  expect_text_error("R0 = DM(0xC100, I8);", "I0-I7");
  expect_text_error("JUMP (M8, I8);", "indirect");
  expect_text_error("JUMP (PC, 2), NOP;", "NOP is not a compute");
  expect_text_error("JUMP fmax;", "undefined label");
  expect_text_error("R0 = R1;", "Type 5");
}

static void program_cases() {
  const char* src =
      ".SEGMENT /PM seg_sync;\n"
      ".EXTERN ret_sync;\n"
      "k:  R0 = DM(0xC100, I7);   ! comment\n"
      "    LCNTR = 2, DO e UNTIL LCE; /* block\n comment */\n"
      "    F0 = F0 * F1;\n"
      "e:  F0 = F0 + F2;          { TR comment }\n"
      "    DM(0xC104, I7) = R0;\n"
      "    JUMP (PC, ret_sync) (DB);\n"
      "    NOP;\n"
      "    JUMP ret_sync (DB);\n"
      ".ENDSEG;\n";
  la::Program p = la::assemble(src);
  ++checks;
  if (!p.ok() || p.items.size() != 8 || p.items[1].word != 0x0c0002000002 || p.items[5].word != 0x073e04fff18d ||
      p.items[7].word != 0x063e04008192 || p.items[2].line != 6 || p.relocs.size() != 3 || !p.relocs[1].external ||
      p.relocs[1].kind != la::RelocKind::pcrel24 || p.relocs[2].kind != la::RelocKind::abs24 || p.labels.at("e") != 0x9003) {
    ++failures;
    std::printf("FAIL program (linked)\n%s", la::listing(p).c_str());
  }
  la::Options o;
  o.frame.object_style = true;
  la::Program q = la::assemble(src, o);
  ++checks;  // asm21k object convention: raw symbol values, externals 0 (cf. asm21k_relocs_v7.tsv)
  if (!q.ok() || q.items[1].word != 0x0c0002000003 || q.items[5].word != 0x073e04000000 || q.items[7].word != 0x063e04000000) {
    ++failures;
    std::printf("FAIL program (object)\n%s", la::listing(q).c_str());
  }
  la::Options b;
  b.frame.base = 0xA000;
  b.frame.externs["ret_sync"] = 0x8000;
  la::Program r2 = la::assemble(src, b);
  ++checks;
  if (!r2.ok() || r2.items[7].word != 0x063e04008000 || r2.items[5].word != 0x073e04ffdffb) {
    ++failures;
    std::printf("FAIL program (frame)\n%s", la::listing(r2).c_str());
  }
  // keep_going: rejected statements keep their slot.
  la::Options k;
  k.keep_going = true;
  la::Program g = la::assemble("R0 = R1;\nl: NOP;\nJUMP l;\n", k);
  ++checks;
  if (g.ok() || g.items.size() != 3 || g.items[0].ok || g.items[2].word != 0x063e00009001) {
    ++failures;
    std::printf("FAIL keep_going\n%s", la::listing(g).c_str());
  }
  la::Program strict = la::assemble("R0 = R1;\nNOP;\n");
  ++checks;
  if (strict.ok() || !strict.items.empty() || strict.errors.size() != 1 || strict.errors[0].line != 1) {
    ++failures;
    std::printf("FAIL strict mode should produce no words\n");
  }
  struct Bad { const char* src; const char* msg; };
  const Bad bads[] = {
      {"a: NOP;\na: NOP;\n", "defined twice"},
      {"R1: NOP;\n", "cannot be a label"},
      {"NOP\n", "missing ';'"},
      {".SEGMENT /DM data;\n.ENDSEG;\n", "only /PM"},
      {".VAR x;\n", "unsupported directive"},
      {".EXTERN foo;\nJUMP foo;\n", "no address in this frame"},
      {"JUMP (PC, ret_sync), F0 = F1 + F2;\n", "external symbol"},
      {"l: NOP;\n"
       "NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;NOP;\n"
       "JUMP (PC, l), F0 = F1 + F2;\n",
       "outside -32..31"},
      {"/* open\n", "unterminated"},
  };
  for (const auto& bd : bads) {
    la::Program x = la::assemble(bd.src);
    ++checks;
    bool found = false;
    for (const auto& e : x.errors) found = found || e.message.find(bd.msg) != std::string::npos;
    if (x.ok() || !found) {
      ++failures;
      std::printf("FAIL program error '%s': %s\n", bd.msg, x.errors.empty() ? "(none)" : x.errors[0].message.c_str());
    }
  }
}

int main() {
  encoder_cases();
  text_cases();
  v9_encoder_cases();
  v9_text_cases();
  program_cases();
  std::printf("assembler.unit: %d checks, %d failures\n", checks, failures);
  return failures ? 1 : 0;
}
