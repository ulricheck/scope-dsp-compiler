// assembler.v11.*: contract v0.11 (D-033, DOMAIN_V11 s.1) MODE1 stores in the lab encoder and lab-asm.
//
//   assembler_v11_test encode [seed count]  encoder: hand words, field rejections, names, seeded field
//                                           property (fields re-extracted with the TR masks written out
//                                           here), and v10-op equivalence of the v11 overload
//   assembler_v11_test text [seed count]    lab-asm statements: forms, projections, rejections, seeded
//                                           text -> word property
//   assembler_v11_test decode [seed count]  round trip through lab::v11::decode (decoder lane); built
//                                           only when the decoder provides it, otherwise exits 77 (SKIP)
//
// Expected words come from the TR field layout (ADSP-21065L SHARC DSP Technical Reference rev 2.0):
//   Type 14, p. A-63: 47-45 = 000, 44-42 = 100, G 41, D 40, UREG 39-32, ADDR 31-0
//   Type 15, p. A-66: 47-45 = 101, G 44, I 43-41, D 40, UREG 39-32, DATA 31-0
//   UREG MODE1 = 0x7B (Table A-9, p. A-26: column 0111, row 1011); G = 0 (DM), D = 1 (write) (Table A-5).
// asm21k agrees (OBS): `DM(0xC100) = MODE1;` -> 117b0000c100 and `MODE1 = DM(0x2, I2);` -> a47b00000002
// (research/g21k/fixtures/asm21k_words_v9.tsv, asm21k_words.tsv).
#include <cstdio>
#include <cstdlib>
#include <map>
#include <optional>
#include <random>
#include <string>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"

namespace la = lab::assembler;
using lab::v11::Cond;
using lab::v11::Dag;
using lab::v11::Instruction;
using lab::v11::Op;
using u64 = std::uint64_t;

static int failures = 0;
static long checks = 0;

#define CHECK(cond, ...)                 \
  do {                                   \
    ++checks;                            \
    if (!(cond)) {                       \
      ++failures;                        \
      if (failures <= 40) {              \
        std::printf("FAIL ");            \
        std::printf(__VA_ARGS__);        \
        std::printf("\n");               \
      }                                  \
    }                                    \
  } while (0)

static Instruction M1(Op op, unsigned ireg, std::uint32_t imm) {
  Instruction i{};
  i.op = op;
  i.ireg = ireg;
  i.imm = imm;
  return i;
}

// The TR word, built from the fields above (independent of encode.cpp).
static u64 tr_word(bool abs, unsigned ireg, std::uint32_t imm) {
  if (abs) return (u64{0b000100} << 42) | (u64{0} << 41) | (u64{1} << 40) | (u64{0x7B} << 32) | imm;
  return (u64{0b101} << 45) | (u64{0} << 44) | (u64{ireg} << 41) | (u64{1} << 40) | (u64{0x7B} << 32) | imm;
}

static std::string hex(u64 w) { return la::hex12(w); }

// ------------------------------------------------------------------------------------------- encode
static void encode_mode(std::uint64_t seed, long count) {
  // Hand words (the two T2b lines, the asm21k row and the field extremes).
  struct Hand { Op op; unsigned ireg; std::uint32_t imm; u64 want; };
  const Hand hand[] = {
      {Op::mode1_store_abs, 0, 0xC106, 0x117b0000c106}, {Op::mode1_store, 7, 0xC106, 0xaf7b0000c106},
      {Op::mode1_store_abs, 0, 0xC100, 0x117b0000c100}, {Op::mode1_store_abs, 0, 0, 0x117b00000000},
      {Op::mode1_store_abs, 0, 0xFFFFFFFF, 0x117bffffffff}, {Op::mode1_store, 0, 0, 0xa17b00000000},
      {Op::mode1_store, 3, 0xFFFFFFFF, 0xa77bffffffff}, {Op::mode1_store, 5, 0x80000000, 0xab7b80000000},
  };
  for (const auto& h : hand) {
    const la::Encoded e = la::encode(M1(h.op, h.ireg, h.imm));
    CHECK(e.error == la::EncodeError::ok && e.word && *e.word == h.want, "encode %s I%u imm %08x: got %s %s, want %s",
          la::op_name(h.op), h.ireg, h.imm, la::to_string(e.error), e.word ? hex(*e.word).c_str() : "-", hex(h.want).c_str());
    CHECK(h.want == tr_word(h.op == Op::mode1_store_abs, h.ireg, h.imm), "hand word %s differs from the TR fields", hex(h.want).c_str());
  }

  // Field rejections: every field other than imm (and ireg for Type 15) must be at its default.
  auto reject = [&](const char* what, Instruction i, la::EncodeError want) {
    const la::Encoded e = la::encode(i);
    CHECK(e.error == want && !e.word, "%s %s: got %s, want %s", la::op_name(i.op), what, la::to_string(e.error), la::to_string(want));
  };
  for (Op op : {Op::mode1_store_abs, Op::mode1_store}) {
    Instruction b = M1(op, op == Op::mode1_store ? 2 : 0, 0x1234);
    Instruction i = b; i.rn = 1; reject("rn", i, la::EncodeError::bad_field);
    i = b; i.rx = 1; reject("rx", i, la::EncodeError::bad_field);
    i = b; i.ry = 1; reject("ry", i, la::EncodeError::bad_field);
    i = b; i.delayed = true; reject("delayed", i, la::EncodeError::bad_field);
    i = b; i.ra = 1; reject("ra", i, la::EncodeError::bad_field);
    i = b; i.rs = 1; reject("rs", i, la::EncodeError::bad_field);
    i = b; i.rxa = 1; reject("rxa", i, la::EncodeError::bad_field);
    i = b; i.rya = 1; reject("rya", i, la::EncodeError::bad_field);
    i = b; i.count = 1; reject("count", i, la::EncodeError::bad_field);
    i = b; i.mreg = 1; reject("mreg", i, la::EncodeError::bad_field);
    i = b; i.dag = Dag::i; reject("dag", i, la::EncodeError::bad_field);
    i = b; i.cond = Cond::eq; reject("cond eq", i, la::EncodeError::bad_cond);
    i = b; i.cond = static_cast<Cond>(9); reject("cond out of range", i, la::EncodeError::bad_cond);
    i = b; i.cop = Op::add_f32; reject("cop", i, la::EncodeError::bad_cop);
    i = b; i.else_compute = true; reject("else", i, la::EncodeError::bad_else);
  }
  { Instruction i = M1(Op::mode1_store_abs, 1, 0); reject("ireg (Type 14 has no I field)", i, la::EncodeError::bad_field); }
  { Instruction i = M1(Op::mode1_store, 8, 0); reject("ireg 8", i, la::EncodeError::bad_register); }
  { Instruction i = M1(static_cast<Op>(91), 0, 0); reject("op 91", i, la::EncodeError::bad_op); }
  { Instruction i = M1(static_cast<Op>(-1), 0, 0); reject("op -1", i, la::EncodeError::bad_op); }
  // A mode1 op is never a cop (contract_v11.hpp): rts / jump_pc6 / call_pc6 with it are bad_cop.
  for (Op br : {Op::rts, Op::jump_pc6, Op::call_pc6})
    for (Op cop : {Op::mode1_store_abs, Op::mode1_store}) {
      Instruction i{};
      i.op = br;
      i.cop = cop;
      reject("with a mode1 cop", i, la::EncodeError::bad_cop);
    }

  // Names.
  CHECK(std::string(la::op_name(Op::mode1_store_abs)) == "mode1_store_abs" && std::string(la::op_name(Op::mode1_store)) == "mode1_store",
        "op_name of the mode1 ops");
  CHECK(la::op_from_name_v11("mode1_store_abs") == Op::mode1_store_abs && la::op_from_name_v11("mode1_store") == Op::mode1_store &&
            la::op_from_name_v11("fext_se_i") == Op::fext_se_i && !la::op_from_name_v11("mode1_load") && !la::op_from_name_v10("mode1_store"),
        "op_from_name_v11");
  CHECK(std::string(la::op_name(static_cast<Op>(91))) == "?", "op_name out of range");
  for (int k = 0; k <= static_cast<int>(Op::mode1_store); ++k) {
    const Op o = static_cast<Op>(k);
    CHECK(la::op_from_name_v11(la::op_name(o)) == o, "op name round trip %d", k);
  }
  CHECK(la::cond_from_name_v11(la::cond_name(Cond::gt)) == Cond::gt && la::dag_from_name_v11(la::dag_name(Dag::b)) == Dag::b,
        "cond/dag names v11");

  // Seeded property: the fields of the word, read back with the TR masks.
  std::mt19937_64 rng(seed);
  const std::uint32_t edge[] = {0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0xC000, 0xC106};
  std::map<u64, std::pair<int, std::uint64_t>> seen;
  for (long n = 0; n < count; ++n) {
    const bool abs = rng() & 1;
    const unsigned ireg = abs ? 0 : static_cast<unsigned>(rng() % 8);
    const std::uint32_t imm = (rng() % 4 == 0) ? edge[rng() % 7] : static_cast<std::uint32_t>(rng());
    const la::Encoded e = la::encode(M1(abs ? Op::mode1_store_abs : Op::mode1_store, ireg, imm));
    if (!e.word) { CHECK(false, "seed %llu #%ld: rejected: %s", (unsigned long long)seed, n, e.reason.c_str()); continue; }
    const u64 w = *e.word;
    if (abs) {
      CHECK((w >> 45) == 0 && ((w >> 42) & 7) == 4 && ((w >> 41) & 1) == 0 && ((w >> 40) & 1) == 1 && ((w >> 32) & 0xFF) == 0x7B &&
                (w & 0xFFFFFFFF) == imm,
            "seed %llu #%ld: Type 14 fields of %s", (unsigned long long)seed, n, hex(w).c_str());
    } else {
      CHECK((w >> 45) == 5 && ((w >> 44) & 1) == 0 && ((w >> 41) & 7) == ireg && ((w >> 40) & 1) == 1 && ((w >> 32) & 0xFF) == 0x7B &&
                (w & 0xFFFFFFFF) == imm,
            "seed %llu #%ld: Type 15 fields of %s", (unsigned long long)seed, n, hex(w).c_str());
    }
    CHECK(w == tr_word(abs, ireg, imm), "seed %llu #%ld: %s != TR word", (unsigned long long)seed, n, hex(w).c_str());
    CHECK(w < (u64{1} << 48), "word wider than 48 bits");
    const std::uint64_t key = (u64{abs} << 40) | (u64{ireg} << 32) | imm;
    auto [it, fresh] = seen.emplace(w, std::make_pair(abs ? 1 : 0, key));
    CHECK(fresh || it->second.second == key, "seed %llu #%ld: two instructions share %s", (unsigned long long)seed, n, hex(w).c_str());
  }

  // The v11 overload equals the v10 overload on every v10 op, for random (mostly invalid) fields:
  // same error, word and reason.
  long same = 0;
  for (long n = 0; n < count; ++n) {
    lab::v10::Instruction a{};
    a.op = static_cast<lab::v10::Op>(rng() % 89);
    a.cond = static_cast<lab::v10::Cond>(rng() % 8 == 0 ? rng() % 7 : 0);
    auto small = [&](unsigned lim) { return rng() % 6 == 0 ? static_cast<unsigned>(rng() % lim) : 0u; };
    a.rn = small(17); a.rx = small(17); a.ry = small(17); a.ireg = small(9);
    a.imm = rng() % 2 ? static_cast<std::uint32_t>(rng() % 70) : static_cast<std::uint32_t>(rng());
    if (rng() % 3 == 0) a.imm = 0;
    a.delayed = rng() % 6 == 0; a.ra = small(16); a.rs = small(16); a.rxa = small(16); a.rya = small(16);
    a.cop = static_cast<lab::v10::Op>(rng() % 4 == 0 ? rng() % 89 : 13);
    a.else_compute = rng() % 12 == 0; a.count = small(70000); a.mreg = small(9);
    a.dag = static_cast<lab::v10::Dag>(rng() % 4 == 0 ? rng() % 5 : 0);
    Instruction b{};
    b.op = static_cast<Op>(static_cast<int>(a.op)); b.cond = static_cast<Cond>(static_cast<int>(a.cond));
    b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
    b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya; b.cop = static_cast<Op>(static_cast<int>(a.cop));
    b.else_compute = a.else_compute; b.count = a.count; b.mreg = a.mreg; b.dag = static_cast<Dag>(static_cast<int>(a.dag));
    const la::Encoded ea = la::encode(a), eb = la::encode(b);
    CHECK(ea.error == eb.error && ea.word == eb.word && ea.reason == eb.reason, "seed %llu #%ld: v11 overload differs on %s",
          (unsigned long long)seed, n, la::op_name(a.op));
    if (ea.word) ++same;
  }
  std::printf("encode: seed %llu, %ld mode1 words, %ld v10 field sets (%ld valid) equal under the v11 overload\n",
              (unsigned long long)seed, count, count, same);
}

// --------------------------------------------------------------------------------------------- text
static void text_mode(std::uint64_t seed, long count) {
  struct Form { const char* text; u64 want; Op op; unsigned ireg; std::uint32_t imm; };
  const Form forms[] = {
      {"DM(0xC106)=MODE1;", 0x117b0000c106, Op::mode1_store_abs, 0, 0xC106},
      {"DM(0xC106,I7)=MODE1;", 0xaf7b0000c106, Op::mode1_store, 7, 0xC106},
      {"DM(0xC100) = MODE1;", 0x117b0000c100, Op::mode1_store_abs, 0, 0xC100},
      {"dm(0xc106, i7) = mode1;", 0xaf7b0000c106, Op::mode1_store, 7, 0xC106},
      {"DM(0) = MODE1", 0x117b00000000, Op::mode1_store_abs, 0, 0},
      {"DM(4294967295) = MODE1;", 0x117bffffffff, Op::mode1_store_abs, 0, 0xFFFFFFFF},
      {"DM(-1, I0) = MODE1;", 0xa17bffffffff, Op::mode1_store, 0, 0xFFFFFFFF},
      {"DM(-0x80000000, I4) = MODE1;", 0xa97b80000000, Op::mode1_store, 4, 0x80000000},
      {"DM(0xFFFFFFFF, I3) = MODE1;", 0xa77bffffffff, Op::mode1_store, 3, 0xFFFFFFFF},
      {"DM(dst, I7) = MODE1;", 0xaf7b0000c210, Op::mode1_store, 7, 0xC210},
      {"DM(dst + 2) = MODE1;", 0x117b0000c212, Op::mode1_store_abs, 0, 0xC212},
      {"DM(dst - 0x10, I1) = MODE1;", 0xa37b0000c200, Op::mode1_store, 1, 0xC200},
  };
  la::Frame frame;
  frame.externs["dst"] = 0xC210;
  for (const auto& f : forms) {
    const la::Item it = la::assemble_statement(f.text, 0x9000, {}, frame);
    CHECK(it.ok && it.word == f.want, "'%s': got %s %s, want %s", f.text, it.ok ? hex(it.word).c_str() : "-", it.error.c_str(),
          hex(f.want).c_str());
    CHECK(f.want == tr_word(f.op == Op::mode1_store_abs, f.ireg, f.imm), "form word %s differs from the TR fields", hex(f.want).c_str());
    CHECK(it.ins11 == M1(f.op, f.ireg, f.imm), "'%s': ins11 is %s I%u %08x", f.text, la::op_name(it.ins11.op), it.ins11.ireg, it.ins11.imm);
    // The v0.10 and v0.9 projections hold an op value outside those contracts.
    CHECK(static_cast<int>(it.ins10.op) > static_cast<int>(lab::v10::Op::fext_se_i) &&
              static_cast<int>(it.ins.op) > static_cast<int>(lab::v9::Op::dag_store_abs),
          "'%s': v10/v9 projection names an in-contract op", f.text);
  }
  // A v0.10 statement keeps its projections (ins10 == ins11 field for field).
  {
    const la::Item it = la::assemble_statement("DM(0xC104, I7) = R2;", 0x9000);
    CHECK(it.ok && it.word == 0xaf020000c104 && static_cast<int>(it.ins10.op) == static_cast<int>(it.ins11.op) &&
              it.ins10.ireg == 7 && it.ins10.rn == 2 && it.ins10.imm == 0xC104,
          "v0.10 store projection");
  }

  struct Rej { const char* text; const char* sub; };
  const Rej rej[] = {
      // loads into MODE1, any type
      {"MODE1 = DM(0xC000);", "loads into MODE1"},
      {"MODE1 = DM(0x2, I2);", "loads into MODE1"},
      {"MODE1 = DM(I0, M0);", "loads into MODE1"},
      {"MODE1 = DM(I0, 1);", "loads into MODE1"},
      {"MODE1 = PM(0x10, I8);", "loads into MODE1"},
      {"MODE1 = R5;", "loads into MODE1"},
      {"MODE1 = 0x10000;", "loads into MODE1"},
      {"MODE1 = dst;", "loads into MODE1"},
      {"mode1 = dm(0xC000);", "loads into MODE1"},
      {"R4 = MODE1;", "register move from MODE1 is not in the contract"},
      {"LCNTR = MODE1, DO (PC, 2) UNTIL LCE;", "R0-R15"},
      {"BIT SET MODE1 0x1;", "BIT is outside the contract"},
      // PM
      {"PM(0x100) = MODE1;", "PM data accesses are outside the contract"},
      {"PM(0x10, I8) = MODE1;", "PM data accesses are outside the contract"},
      // Types 3 and 4
      {"DM(I0, M0) = MODE1;", "Type 3 store of MODE1 is not in the contract"},
      {"DM(M1, I2) = MODE1;", "Type 3 store of MODE1 is not in the contract"},
      {"DM(I0, 1) = MODE1;", "Type 4 store of MODE1 is not in the contract"},
      {"IF TRUE DM(1, I0) = MODE1;", "Type 4 store of MODE1 is not in the contract"},
      {"IF TRUE DM(dst, I0) = MODE1;", "Type 4"},
      // conditions, DAG2, parallel, malformed
      {"IF EQ DM(0xC000) = MODE1;", "has no condition field"},
      {"IF NE DM(0xC000, I1) = MODE1;", "has no condition field"},
      {"DM(0xC000, I8) = MODE1;", "DAG1 I0-I7"},
      {"DM(0xC000, M1) = MODE1;", "needs an I register"},
      {"DM(0xC000) = MODE1, R0 = R1 + R2;", "parallel data move"},
      {"R0 = R1 + R2, DM(0xC000) = MODE1;", "parallel data move"},
      {"DM(0xC000) = MODE1 + 1;", "unexpected"},
      {"DM(0x100000000) = MODE1;", "outside 0..0xFFFFFFFF"},
      {"DM(-1) = MODE1;", "outside 0..0xFFFFFFFF"},
      {"DM(0x100000000, I0) = MODE1;", "32 bits"},
      {"DM(undefined_sym) = MODE1;", "undefined label"},
      {"DM(here, I0) = MODE1;", "only .EXTERN symbols are relocated there"},
      // every other system register in a Type 14/15 transfer
      {"DM(0xC000) = MODE2;", "store of MODE2 is not in the contract"},
      {"DM(0xC000, I1) = ASTAT;", "store of ASTAT is not in the contract"},
      {"DM(0xC000) = IMASK;", "store of IMASK is not in the contract"},
      {"DM(0xC000) = STKY;", "store of STKY is not in the contract"},
      {"DM(0xC000) = USTAT1;", "store of USTAT1 is not in the contract"},
      {"DM(0xC000) = PX;", "store of PX is not in the contract"},
      {"DM(0xC000) = LCNTR;", "store of LCNTR is not in the contract"},
      {"DM(0xC000, I2) = IRPTL;", "store of IRPTL is not in the contract"},
      {"MODE2 = DM(0xC000);", "not in the contract"},
      {"ASTAT = DM(0xC000, I1);", "not in the contract"},
  };
  for (const auto& r : rej) {
    const la::Item it = la::assemble_statement(r.text, 0x9000, {{"here", 0x9001}}, frame);
    CHECK(!it.ok && it.error.find(r.sub) != std::string::npos, "reject '%s': got %s '%s', want an error containing '%s'", r.text,
          it.ok ? hex(it.word).c_str() : "rejected", it.error.c_str(), r.sub);
  }

  // Seeded text property: random spelling, case, spacing and literal base.
  std::mt19937_64 rng(seed);
  for (long n = 0; n < count; ++n) {
    const bool abs = rng() & 1;
    const unsigned ireg = static_cast<unsigned>(rng() % 8);
    std::uint32_t imm = static_cast<std::uint32_t>(rng());
    if (rng() % 4 == 0) imm = static_cast<std::uint32_t>(rng() % 64);
    std::string lit;
    char b[32];
    const int style = static_cast<int>(rng() % 3);
    if (!abs && style == 2 && imm >= 0x80000000u) {
      std::snprintf(b, sizeof b, "-0x%X", static_cast<unsigned>(0u - imm));  // two's-complement modifier
    } else if (style == 1) {
      std::snprintf(b, sizeof b, "%u", imm);
    } else {
      std::snprintf(b, sizeof b, rng() & 1 ? "0x%X" : "0x%x", imm);
    }
    lit = b;
    const char* sp = (rng() & 1) ? " " : "";
    std::string text = std::string(rng() & 1 ? "DM" : "dm") + "(" + sp + lit;
    if (!abs) text += std::string(",") + sp + (rng() & 1 ? "I" : "i") + std::to_string(ireg);
    text += std::string(")") + sp + "=" + sp + (rng() & 1 ? "MODE1" : "Mode1") + ";";
    const la::Item it = la::assemble_statement(text, 0x9000);
    const u64 want = tr_word(abs, abs ? 0 : ireg, imm);
    CHECK(it.ok && it.word == want, "seed %llu #%ld: '%s' -> %s %s, want %s", (unsigned long long)seed, n, text.c_str(),
          it.ok ? hex(it.word).c_str() : "-", it.error.c_str(), hex(want).c_str());
    const la::Encoded e = la::encode(it.ins11);
    CHECK(e.word && *e.word == it.word, "seed %llu #%ld: encode(ins11) != word", (unsigned long long)seed, n);
  }
  std::printf("text: %zu forms, %zu rejections, seed %llu, %ld random statements\n", sizeof forms / sizeof forms[0],
              sizeof rej / sizeof rej[0], (unsigned long long)seed, count);
}

// ------------------------------------------------------------------------------------------- decode
#ifdef LAB_ASM_V11_DECODE
static void decode_mode(std::uint64_t seed, long count) {
  std::mt19937_64 rng(seed);
  const char* texts[] = {"DM(0xC106)=MODE1;", "DM(0xC106,I7)=MODE1;", "DM(0xC100) = MODE1;", "DM(-1, I0) = MODE1;",
                         "DM(0xFFFFFFFF) = MODE1;", "DM(0, I3) = MODE1;"};
  for (const char* t : texts) {
    const la::Item it = la::assemble_statement(t, 0x9000);
    const lab::v11::Decoded d = lab::v11::decode(it.word);
    CHECK(it.ok && d.error == lab::v11::Error::ok && d.instruction && *d.instruction == it.ins11, "decode('%s' = %s) != ins11", t,
          hex(it.word).c_str());
  }
  long n_ok = 0;
  for (long n = 0; n < count; ++n) {
    const bool abs = rng() & 1;
    const Instruction i = M1(abs ? Op::mode1_store_abs : Op::mode1_store, abs ? 0 : static_cast<unsigned>(rng() % 8),
                             static_cast<std::uint32_t>(rng()));
    const la::Encoded e = la::encode(i);
    if (!e.word) { CHECK(false, "seed %llu #%ld: encode rejected", (unsigned long long)seed, n); continue; }
    const lab::v11::Decoded d = lab::v11::decode(*e.word);
    CHECK(d.error == lab::v11::Error::ok && d.instruction && *d.instruction == i, "seed %llu #%ld: decode(%s) != %s I%u %08x",
          (unsigned long long)seed, n, hex(*e.word).c_str(), la::op_name(i.op), i.ireg, i.imm);
    if (d.error == lab::v11::Error::ok) ++n_ok;
    // The same word with D = 0 is a load into MODE1, which v0.11 leaves unsupported (DOMAIN_V11 s.1).
    const lab::v11::Decoded l = lab::v11::decode(*e.word & ~(u64{1} << 40));
    CHECK(l.error != lab::v11::Error::ok, "seed %llu #%ld: the MODE1 load %s decodes as ok", (unsigned long long)seed, n,
          hex(*e.word & ~(u64{1} << 40)).c_str());
  }
  std::printf("decode: seed %llu, %ld random mode1 stores round-trip through lab::v11::decode (%ld ok)\n",
              (unsigned long long)seed, count, n_ok);
}
#endif

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "encode";
  const std::uint64_t seed = argc > 2 ? std::strtoull(argv[2], nullptr, 0) : 1133;
  const long count = argc > 3 ? std::strtol(argv[3], nullptr, 0) : 20000;
  if (mode == "encode") {
    encode_mode(seed, count);
  } else if (mode == "text") {
    text_mode(seed, count);
  } else if (mode == "decode") {
#ifdef LAB_ASM_V11_DECODE
    decode_mode(seed, count);
#else
    std::printf("SKIP decode: lab::v11::decode (decoder lane) is not in this tree\n");
    return 77;
#endif
  } else {
    std::printf("unknown mode %s\n", mode.c_str());
    return 2;
  }
  if (failures) {
    std::printf("%d failures of %ld checks (seed %llu)\n", failures, checks, (unsigned long long)seed);
    return 1;
  }
  std::printf("PASS %ld checks\n", checks);
  return 0;
}
