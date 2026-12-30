// assembler.v13.*: contract v0.13 (D-042, include/lab/DOMAIN_V13.md s.2, contract_v13.hpp) in the lab encoder
// and the text assembler. The four forms B1-B4 are PROBE-EXT.md P2-P5 and now need no --probe-ext.
//
//   assembler_v13_test encode [seed count]  encode(lab::v13::Instruction): every B1-B4 field combination
//                                           against words built here from the TR fields and against
//                                           encode_probe (the --probe-ext path), every v0.13 rejection,
//                                           seeded differential: a v0.11-range instruction that is not
//                                           B1/B3 encodes exactly as encode(lab::v11::Instruction)
//                                           (word, error and reason), names
//   assembler_v13_test text [seed count]    lab::assembler::assemble without Options::probe_ext: P2-P5
//                                           accepted with Item::ins13 and the same word as with the
//                                           option; the narrower-than-hardware rejections (B1 with (DB),
//                                           CALL, RTS or an absolute target; Type 3 premodify / Type 4
//                                           with a condition; DO UNTIL outside EQ..GT; DO UNTIL body < 3
//                                           instructions) with their diagnostics; P1 still needs the
//                                           option; object frames; seeded text -> word
//
// Expected words (TR rev 2.0, written out again here):
//   Type 9 (PC), p. A-50: 000 01001 | B 39 = 0 | A 38 = 0 | COND 37-33 | RELADDR 32-27 | J 26 | E 25 | CI 24 | COMPUTE 22-0
//   Type 7, p. A-42:      000 00100 | 39 blank | G 38 = 0 | COND 37-33 = TRUE | I 32-30 | M 29-27 | COMPUTE 22-0 = 0
//   Type 3, p. A-34:      010 | U 44 = 1 | I 43-41 | M 40-38 | COND 37-33 | G 32 = 0 | D 31 | UREG 30-23 | COMPUTE = 0
//   Type 13, p. A-60:     000 01110 | TERM 37-33 | RELADDR 23-0
//   COND/TERM (UM Table 3-4): EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31.
#include <cstdio>
#include <cstdlib>
#include <random>
#include <string>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"
#include "lab_assembler/probe_ext.hpp"

namespace la = lab::assembler;
using lab::v13::Cond;
using lab::v13::Instruction;
using lab::v13::Op;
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

static std::string hex(u64 w) { return la::hex12(w); }

struct CondT { Cond c; const char* text; unsigned code; };
static const CondT kConds[] = {{Cond::eq, "EQ", 0},  {Cond::ne, "NE", 16}, {Cond::lt, "LT", 1},
                               {Cond::ge, "GE", 17}, {Cond::le, "LE", 2},  {Cond::gt, "GT", 18}};

static u64 t9(unsigned cond, unsigned rel6, u64 compute) {
  return (u64{0b00001001} << 40) | (u64{cond} << 33) | (u64{rel6 & 0x3Fu} << 27) | compute;
}
static u64 t7(unsigned i, unsigned m) { return (u64{0b00000100} << 40) | (u64{31} << 33) | (u64{i} << 30) | (u64{m} << 27); }
static u64 t3(unsigned cond, unsigned i, unsigned m, bool store, unsigned rn) {
  return (u64{0b010} << 45) | (u64{1} << 44) | (u64{i} << 41) | (u64{m} << 38) | (u64{cond} << 33) | (u64{store} << 31) |
         (u64{rn} << 23);
}
static u64 t13(unsigned term, std::uint32_t rel24) { return (u64{0b00001110} << 40) | (u64{term} << 33) | (rel24 & 0xFFFFFFu); }

// Branch computes: text, the cop fields (contract_v13.hpp field usage), the COMPUTE field (TR p. B-2,
// Tables B-1/B-2/B-3/B-6; multifunction p. B-101).
struct Comp { const char* text; Op op; unsigned rn, rx, ry, ra, rxa, rya; u64 field; };
static const Comp kComps[] = {
    {"R1 = R2 + R3", Op::add_i32, 1, 2, 3, 0, 0, 0, 0x01123},
    {"F0 = F1 * F4", Op::mul_f32, 0, 1, 4, 0, 0, 0, 0x130014},
    {"R6 = R6 - R1", Op::sub_i32, 6, 6, 1, 0, 0, 0, 0x02661},
    {"COMP(R1, R2)", Op::comp_i32, 0, 1, 2, 0, 0, 0, 0x0A012},
    {"F15 = PASS F14", Op::pass_f32, 15, 14, 0, 0, 0, 0, 0xA1FE0},
    {"R0 = LSHIFT R1 BY R2", Op::lshift_r, 0, 1, 2, 0, 0, 0, 0x200012},
    {"F0 = F1 * F4, F8 = F8 + F12", Op::mf_mul_add, 0, 1, 4, 8, 8, 12, 0x580840},
};

static Instruction b1(Cond c, std::uint32_t imm, const Comp& k) {
  Instruction i{};
  i.op = Op::jump_pc6;
  i.cond = c;
  i.imm = imm;
  i.cop = k.op;
  i.rn = k.rn; i.rx = k.rx; i.ry = k.ry; i.ra = k.ra; i.rxa = k.rxa; i.rya = k.rya;
  return i;
}
static Instruction mk(Op op) {
  Instruction i{};
  i.op = op;
  return i;
}

static void expect_word(const Instruction& i, u64 want, const std::string& what) {
  const la::Encoded e = la::encode(i);
  CHECK(e.error == la::EncodeError::ok && e.word && *e.word == want, "%s: got %s %s %s, want %s", what.c_str(),
        la::to_string(e.error), e.word ? hex(*e.word).c_str() : "-", e.reason.c_str(), hex(want).c_str());
}
static void expect_error(const Instruction& i, la::EncodeError want, const std::string& what) {
  const la::Encoded e = la::encode(i);
  CHECK(e.error == want && !e.word, "%s: got %s (%s), want %s", what.c_str(), la::to_string(e.error), e.reason.c_str(),
        la::to_string(want));
}
static void expect_probe_equal(const Instruction& i, const la::ProbeInstruction& p, const std::string& what) {
  const la::Encoded a = la::encode(i), b = la::encode_probe(p);
  CHECK(a.word && b.word && *a.word == *b.word, "%s: encode(v13) %s, encode_probe %s", what.c_str(),
        a.word ? hex(*a.word).c_str() : "-", b.word ? hex(*b.word).c_str() : "-");
}

// v0.13 -> v0.11 copy for the differential check (a cop beyond v0.11 maps outside lab::v11::Op).
static lab::v11::Instruction v11_of(const Instruction& v) {
  lab::v11::Instruction i{};
  i.op = static_cast<lab::v11::Op>(static_cast<int>(v.op));
  i.cond = v.cond;
  i.rn = v.rn; i.rx = v.rx; i.ry = v.ry; i.ireg = v.ireg; i.imm = v.imm; i.delayed = v.delayed;
  i.ra = v.ra; i.rs = v.rs; i.rxa = v.rxa; i.rya = v.rya;
  i.cop = static_cast<lab::v11::Op>(static_cast<int>(v.cop));
  i.else_compute = v.else_compute; i.count = v.count; i.mreg = v.mreg; i.dag = v.dag;
  return i;
}

// ------------------------------------------------------------------------------------------- encode
static void encode_mode(std::uint64_t seed, long count) {
  // B1: every condition x compute class x RELADDR extremes.
  for (const auto& c : kConds)
    for (const auto& k : kComps)
      for (int rel : {-32, -1, 0, 1, 31}) {
        const auto imm = static_cast<std::uint32_t>(rel) & 0x3Fu;
        const Instruction i = b1(c.c, imm, k);
        expect_word(i, t9(c.code, imm, k.field), std::string("B1 IF ") + c.text + " JUMP (PC, " + std::to_string(rel) + "), " + k.text);
        la::ProbeInstruction p;
        p.form = la::ProbeForm::jump_pc6_cond;
        p.cond = c.c;
        p.imm = imm;
        p.compute.op = static_cast<lab::v11::Op>(static_cast<int>(k.op));
        p.compute.rn = k.rn; p.compute.rx = k.rx; p.compute.ry = k.ry; p.compute.ra = k.ra; p.compute.rxa = k.rxa;
        p.compute.rya = k.rya;
        expect_probe_equal(i, p, std::string("B1 vs P2 ") + c.text + " " + k.text);
        // Only COND differs from the TRUE form (contract since v0.6).
        Instruction t = i;
        t.cond = Cond::always;
        const auto wt = la::encode(t), wc = la::encode(i);
        CHECK(wt.word && wc.word && (*wt.word ^ *wc.word) == (u64{31u ^ c.code} << 33), "B1 %s vs TRUE form", c.text);
      }
  // B2: every I x M.
  for (unsigned a = 0; a < 8; ++a)
    for (unsigned b = 0; b < 8; ++b) {
      Instruction i = mk(Op::modify);
      i.ireg = a;
      i.mreg = b;
      expect_word(i, t7(a, b), "B2 MODIFY (I" + std::to_string(a) + ", M" + std::to_string(b) + ")");
      la::ProbeInstruction p;
      p.form = la::ProbeForm::modify;
      p.ireg = a;
      p.mreg = b;
      expect_probe_equal(i, p, "B2 vs P3");
    }
  // B3: every condition x I x M x direction, Rn across 0-15.
  for (const auto& c : kConds)
    for (unsigned a = 0; a < 8; ++a)
      for (unsigned b = 0; b < 8; ++b)
        for (bool st : {false, true}) {
          const unsigned rn = (a * 3 + b * 5 + (st ? 7 : 0)) % 16;
          Instruction i = mk(st ? Op::dm_store_post : Op::dm_load_post);
          i.cond = c.c;
          i.rn = rn;
          i.ireg = a;
          i.mreg = b;
          expect_word(i, t3(c.code, a, b, st, rn), std::string("B3 ") + c.text);
          la::ProbeInstruction p;
          p.form = la::ProbeForm::dm_post_cond;
          p.cond = c.c;
          p.rn = rn; p.ireg = a; p.mreg = b; p.store = st;
          expect_probe_equal(i, p, std::string("B3 vs P4 ") + c.text);
        }
  // B4: every termination x RELADDR (the field encoder takes any 24-bit value; the body rule is the text
  // assembler's and the machine's).
  for (const auto& c : kConds)
    for (std::uint32_t imm : {0u, 2u, 3u, 4u, 40u, 0x7FFFFFu, 0x800000u, 0xFFFFFFu}) {
      Instruction i = mk(Op::do_until);
      i.cond = c.c;
      i.imm = imm;
      expect_word(i, t13(c.code, imm), std::string("B4 DO UNTIL ") + c.text);
      la::ProbeInstruction p;
      p.form = la::ProbeForm::do_until;
      p.cond = c.c;
      p.imm = imm;
      expect_probe_equal(i, p, "B4 vs P5");
    }

  // Rejections.
  using E = la::EncodeError;
  {
    Instruction i = mk(Op::modify);
    i.cond = Cond::eq;
    expect_error(i, E::bad_cond, "modify with a condition");
    i = mk(Op::modify); i.ireg = 8; expect_error(i, E::bad_register, "modify ireg 8");
    i = mk(Op::modify); i.mreg = 8; expect_error(i, E::bad_register, "modify mreg 8");
    i = mk(Op::modify); i.imm = 5; expect_error(i, E::bad_field, "modify imm (Type 19 is not v0.13)");
    i = mk(Op::modify); i.rn = 1; expect_error(i, E::bad_field, "modify rn");
    i = mk(Op::modify); i.dag = lab::v13::Dag::i; expect_error(i, E::bad_field, "modify dag");
    i = mk(Op::modify); i.cop = Op::add_i32; expect_error(i, E::bad_cop, "modify with a cop (Type 7 compute)");
    i = mk(Op::do_until); expect_error(i, E::bad_cond, "do_until always (FOREVER)");
    i = mk(Op::do_until); i.cond = Cond::eq; i.imm = 1u << 24; expect_error(i, E::bad_range, "do_until imm 2^24");
    i = mk(Op::do_until); i.cond = Cond::eq; i.count = 3; expect_error(i, E::bad_field, "do_until count");
    i = mk(Op::do_until); i.cond = Cond::eq; i.mreg = 1; expect_error(i, E::bad_field, "do_until mreg");
    i = mk(Op::do_until); i.cond = static_cast<Cond>(7); expect_error(i, E::bad_cond, "do_until cond out of range");
    // B1 not lifted: (DB), CALL, RTS; ELSE stays the v0.6 form.
    i = b1(Cond::eq, 3, kComps[0]); i.delayed = true; expect_error(i, E::bad_else, "B1 with (DB)");
    i = b1(Cond::eq, 3, kComps[0]); i.op = Op::call_pc6; expect_error(i, E::bad_else, "call_pc6 IF c + cop, no ELSE");
    i = b1(Cond::ne, 3, kComps[0]); i.op = Op::rts; expect_error(i, E::bad_field, "rts with imm");
    i.imm = 0; i.op = Op::rts; i.cond = Cond::ne; expect_error(i, E::bad_else, "rts IF c + cop, no ELSE");
    i = b1(Cond::eq, 3, kComps[0]); i.cop = Op::modify; expect_error(i, E::bad_cop, "B1 cop = modify");
    i = b1(Cond::eq, 3, kComps[0]); i.cop = Op::do_until; expect_error(i, E::bad_cop, "B1 cop = do_until");
    i = b1(Cond::eq, 3, kComps[0]); i.cop = Op::mode1_store; expect_error(i, E::bad_cop, "B1 cop = mode1_store");
    i = b1(Cond::eq, 3, kComps[0]); i.cop = Op::lshift_i; expect_error(i, E::bad_cop, "B1 cop = Type 6 op");
    i = b1(Cond::eq, 64, kComps[0]); expect_error(i, E::bad_range, "B1 imm 64");
    i = b1(Cond::eq, 3, kComps[0]); i.ireg = 1; expect_error(i, E::bad_field, "B1 ireg");
    i = b1(Cond::eq, 3, kComps[0]); i.else_compute = true;
    {
      const auto a = la::encode(i), b = la::encode(v11_of(i));
      CHECK(a.word && b.word && *a.word == *b.word, "ELSE form as v0.11");
    }
    // B3 not lifted: premodify and Type 4 with a condition.
    for (Op op : {Op::dm_load_pre, Op::dm_store_pre, Op::dm_load_post6, Op::dm_store_post6, Op::dm_load_pre6,
                  Op::dm_store_pre6, Op::dm_load, Op::dm_store, Op::dm_load_abs, Op::dm_store_abs, Op::dag_load_abs,
                  Op::mode1_store}) {
      i = mk(op);
      i.cond = Cond::eq;
      if (op == Op::dag_load_abs) i.dag = lab::v13::Dag::i;
      expect_error(i, E::bad_cond, std::string("conditional ") + la::op_name(op));
    }
    i = mk(Op::dm_load_post); i.cond = Cond::gt; i.rn = 16; expect_error(i, E::bad_register, "B3 rn 16");
    i = mk(Op::dm_load_post); i.cond = Cond::gt; i.ireg = 8; expect_error(i, E::bad_register, "B3 ireg 8");
    i = mk(Op::dm_store_post); i.cond = Cond::gt; i.mreg = 8; expect_error(i, E::bad_register, "B3 mreg 8");
    i = mk(Op::dm_store_post); i.cond = Cond::gt; i.imm = 1; expect_error(i, E::bad_field, "B3 imm");
    i = mk(Op::nop); i.op = static_cast<Op>(static_cast<int>(Op::do_until) + 1); expect_error(i, E::bad_op, "op out of range");
    i = mk(Op::nop); i.cond = static_cast<Cond>(9); expect_error(i, E::bad_cond, "cond out of range");
    i = mk(Op::add_i32); i.cop = Op::modify; expect_error(i, E::bad_cop, "compute with a cop");
  }

  // Names.
  CHECK(std::string(la::op_name(Op::modify)) == "modify" && std::string(la::op_name(Op::do_until)) == "do_until", "v13 names");
  for (int v = 0; v <= static_cast<int>(Op::do_until); ++v) {
    const auto o = static_cast<Op>(v);
    const auto back = la::op_from_name_v13(la::op_name(o));
    CHECK(back && *back == o, "op name round trip %d (%s)", v, la::op_name(o));
  }
  CHECK(!la::op_from_name_v13("modify_imm") && !la::op_from_name_v11("modify"), "v13-only names");

  // Seeded differential against the v0.11 encoder: every instruction in the v0.11 op range that is not a
  // B1/B3 case gives the same word, error and reason; B1/B3 cases give the v0.11 TRUE word with COND.
  std::mt19937_64 rng(seed);
  long same = 0, lifted = 0;
  const int n11 = static_cast<int>(Op::mode1_store) + 1;
  for (long n = 0; n < count; ++n) {
    Instruction i{};
    i.op = static_cast<Op>(static_cast<int>(rng() % static_cast<u64>(n11)));
    i.cond = static_cast<Cond>(static_cast<int>(rng() % 10 < 6 ? 0 : rng() % 7));
    auto small = [&](unsigned lim) { return static_cast<unsigned>(rng() % 3 == 0 ? rng() % (lim + 2) : 0); };
    i.rn = small(15); i.rx = small(15); i.ry = small(15); i.ireg = small(7); i.mreg = small(7);
    i.ra = small(15); i.rs = small(15); i.rxa = small(15); i.rya = small(15);
    i.imm = static_cast<std::uint32_t>(rng() % 4 == 0 ? rng() : rng() % 64);
    i.delayed = rng() % 5 == 0;
    i.else_compute = rng() % 5 == 0;
    i.cop = rng() % 2 ? Op::nop : static_cast<Op>(static_cast<int>(rng() % static_cast<u64>(n11 + 2)));
    i.count = static_cast<std::uint32_t>(rng() % 4 == 0 ? rng() % 0x20000 : 0);
    i.dag = static_cast<lab::v13::Dag>(static_cast<int>(rng() % 4 == 0 ? rng() % 5 : 0));
    const bool isb1 = i.op == Op::jump_pc6 && i.cond != Cond::always && i.cop != Op::nop && !i.else_compute && !i.delayed;
    const bool isb3 = (i.op == Op::dm_load_post || i.op == Op::dm_store_post) && i.cond != Cond::always;
    const la::Encoded a = la::encode(i);
    if (isb1 || isb3) {
      lab::v11::Instruction t = v11_of(i);
      t.cond = lab::v11::Cond::always;
      const la::Encoded b = la::encode(t);
      const unsigned code = kConds[static_cast<int>(i.cond) - 1].code;
      CHECK(a.error == b.error && (!b.word || (a.word && *a.word == ((*b.word & ~(u64{31} << 33)) | (u64{code} << 33)))),
            "seeded %ld lifted %s: %s vs TRUE %s", n, la::op_name(i.op), la::to_string(a.error), la::to_string(b.error));
      ++lifted;
    } else {
      const la::Encoded b = la::encode(v11_of(i));
      CHECK(a.error == b.error && a.word == b.word && a.reason == b.reason, "seeded %ld %s: v13 %s '%s', v11 %s '%s'", n,
            la::op_name(i.op), la::to_string(a.error), a.reason.c_str(), la::to_string(b.error), b.reason.c_str());
      ++same;
    }
  }
  std::printf("encode: seeded %ld (%ld as v0.11, %ld B1/B3)\n", count, same, lifted);
}

// --------------------------------------------------------------------------------------------- text
static la::Program asm_src(const std::string& src, bool probe = false, la::Frame frame = {}) {
  la::Options o;
  o.probe_ext = probe;
  o.frame = frame;
  return la::assemble(src, o);
}

// Without --probe-ext: item `index` has word `want` and ins13 `ins`, no probe; the same word with the option.
static void text_v13(const std::string& src, u64 want, const Instruction& ins, std::size_t index = 0) {
  const la::Program p = asm_src(src);
  const bool ok = p.ok() && p.items.size() > index;
  CHECK(ok && p.items[index].word == want && !p.items[index].probe && p.items[index].ins13 == ins &&
            static_cast<int>(p.items[index].ins11.op) == 255,
        "'%s': got %s, want %s%s%s", src.c_str(), ok ? hex(p.items[index].word).c_str() : "-", hex(want).c_str(),
        p.errors.empty() ? "" : " error: ", p.errors.empty() ? "" : p.errors[0].message.c_str());
  const la::Program q = asm_src(src, true);
  CHECK(q.ok() && q.items.size() > index && q.items[index].word == want && !q.items[index].probe &&
            q.items[index].ins13 == ins,
        "'%s' with --probe-ext differs", src.c_str());
}

static void text_reject(const std::string& src, const std::string& want_substr, bool also_probe = true) {
  for (bool probe : {false, true}) {
    if (probe && !also_probe) continue;
    const la::Program p = asm_src(src, probe);
    const bool found = !p.ok() && p.errors[0].message.find(want_substr) != std::string::npos;
    CHECK(found, "'%s' (probe %d) should be rejected with '%s', got %s", src.c_str(), probe ? 1 : 0, want_substr.c_str(),
          p.ok() ? "ok" : p.errors[0].message.c_str());
  }
}

static std::string nops(int n) {
  std::string s;
  for (int k = 0; k < n; ++k) s += "NOP;\n";
  return s;
}

static void text_mode(std::uint64_t seed, long count) {
  // B1 / P2.
  for (const auto& c : kConds)
    for (const auto& k : kComps)
      for (int rel : {-32, -5, 0, 3, 31}) {
        const auto imm = static_cast<std::uint32_t>(rel) & 0x3Fu;
        text_v13(std::string("IF ") + c.text + " JUMP (PC, " + std::to_string(rel) + "), " + k.text + ";",
                 t9(c.code, imm, k.field), b1(c.c, imm, k));
      }
  text_v13("IF EQ JUMP (PC, l), R1 = R2 + R3;\n" + nops(30) + "l: NOP;\n", t9(0, 31, 0x01123), b1(Cond::eq, 31, kComps[0]));
  text_v13("l: NOP;\n" + nops(31) + "IF GT JUMP (PC, l), F0 = F1 * F4;\n", t9(18, 0x20, 0x130014), b1(Cond::gt, 0x20, kComps[1]), 32);
  text_v13("if le jump (pc, 2), r1=r2+r3;", t9(2, 2, 0x01123), b1(Cond::le, 2, kComps[0]));
  // B1 not lifted (narrower than the hardware, DOMAIN_V13 B1).
  for (const auto& c : kConds) {
    const std::string ct = c.text;
    text_reject("IF " + ct + " JUMP (PC, 3) (DB), R1 = R2 + R3;", "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " CALL (PC, 3), R1 = R2 + R3;", "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " CALL (PC, 3) (DB), R1 = R2 + R3;", "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " RTS, R1 = R2 + R3;", "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " RTS (DB), R1 = R2 + R3;", "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " JUMP 0x9000, R1 = R2 + R3;", "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " JUMP (PC, 32), R1 = R2 + R3;", "outside -32..31");
    text_reject("IF " + ct + " JUMP (PC, 3), R1 = DM(I0, M0);", "parallel data move");
    text_reject("IF " + ct + " JUMP (PC, 3), R1 = LSHIFT R2 BY 4;", "immediate shifter operand");
  }
  text_reject("IF SV JUMP (PC, 3), R1 = R2 + R3;", "outside contract v0.10");
  text_reject("IF EQ JUMP (PC, ret_sync), R1 = R2 + R3;", "external symbol");

  // B2 / P3.
  for (unsigned a = 0; a < 8; ++a)
    for (unsigned b = 0; b < 8; ++b) {
      Instruction i = mk(Op::modify);
      i.ireg = a;
      i.mreg = b;
      text_v13("MODIFY (I" + std::to_string(a) + ", M" + std::to_string(b) + ");", t7(a, b), i);
    }
  {
    Instruction i = mk(Op::modify);
    i.ireg = 3;
    i.mreg = 1;
    text_v13("modify(i3,m1);", t7(3, 1), i);
  }
  text_reject("MODIFY (I8, M8);", "MODIFY (P3, DOMAIN_V13 B2)");
  text_reject("MODIFY (I1, 5);", "Type 19");
  text_reject("MODIFY (I1, _x);", "Type 19");
  text_reject("IF EQ MODIFY (I1, M1);", "without a condition");
  text_reject("MODIFY (I1, M1), R0 = R1 + R2;", "without a parallel compute");

  // B3 / P4.
  for (const auto& c : kConds)
    for (unsigned a = 0; a < 8; ++a)
      for (unsigned b = 0; b < 8; ++b)
        for (unsigned rn = (a + b) % 4; rn < 16; rn += 4) {
          const std::string I = "I" + std::to_string(a), M = "M" + std::to_string(b), R = "R" + std::to_string(rn);
          Instruction ld = mk(Op::dm_load_post);
          ld.cond = c.c; ld.rn = rn; ld.ireg = a; ld.mreg = b;
          Instruction st = ld;
          st.op = Op::dm_store_post;
          text_v13(std::string("IF ") + c.text + " " + R + " = DM(" + I + ", " + M + ");", t3(c.code, a, b, false, rn), ld);
          text_v13(std::string("IF ") + c.text + " DM(" + I + ", " + M + ") = " + R + ";", t3(c.code, a, b, true, rn), st);
        }
  for (const auto& c : kConds) {
    const std::string ct = c.text;
    // Narrower than the hardware: premodify and Type 4 with a condition (DOMAIN_V13 B3).
    text_reject("IF " + ct + " R1 = DM(M2, I1);", "conditional Type 3 premodify move");
    text_reject("IF " + ct + " DM(M2, I1) = R1;", "conditional Type 3 premodify move");
    text_reject("IF " + ct + " R1 = DM(I1, 2);", "conditional Type 4 move");
    text_reject("IF " + ct + " DM(-3, I1) = R1;", "Type 15 has no condition field");  // only IF TRUE selects Type 4
    text_reject("IF " + ct + " DM(I1, -3) = R1;", "conditional Type 4 move");
    text_reject("IF " + ct + " F1 = DM(I1, M1);", "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject("IF " + ct + " I2 = DM(I1, M1);", "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject("IF " + ct + " R1 = DM(I1, M8);", "DAG2");
    text_reject("IF " + ct + " R1 = DM(0x10);", "no condition field");
    text_reject("IF " + ct + " R1 = DM(I1, M1), R2 = R3 + R4;", "parallel data move");
  }
  {
    // IF TRUE Type 3 stays the v0.9 form; IF TRUE DM(<n>, Ia) stays Type 4.
    const la::Program a = asm_src("IF TRUE R1 = DM(I1, M1);"), b = asm_src("R1 = DM(I1, M1);");
    CHECK(a.ok() && b.ok() && a.items[0].word == b.items[0].word && a.items[0].ins13.op == Op::dm_load_post &&
              a.items[0].ins13.cond == Cond::always,
          "IF TRUE Type 3");
  }

  // B4 / P5: bodies of 3, 4 and 40 instructions; every termination.
  for (const auto& c : kConds) {
    const std::string ct = c.text;
    for (int body : {3, 4, 40}) {
      Instruction i = mk(Op::do_until);
      i.cond = c.c;
      i.imm = static_cast<std::uint32_t>(body);
      text_v13("DO e UNTIL " + ct + ";\n" + nops(body - 1) + "e: NOP;\n", t13(c.code, static_cast<std::uint32_t>(body)), i);
    }
    // Body shorter than 3 instructions (end < DO + 3), backward and self ends: rejected without the option,
    // probe-only with it.
    for (int body : {0, 1, 2, -1, -5}) {
      std::string src;
      if (body == 0) src = "e: DO e UNTIL " + ct + ";\n";
      else if (body > 0) src = "DO e UNTIL " + ct + ";\n" + nops(body - 1) + "e: NOP;\n";
      else src = "e: NOP;\n" + nops(-body - 1) + "DO e UNTIL " + ct + ";\n";
      const la::Program p = asm_src(src);
      const std::string want = "here end - DO = " + std::to_string(body);
      CHECK(!p.ok() && p.errors[0].message.find("at least 3 instructions") != std::string::npos &&
                p.errors[0].message.find("DOMAIN_V13 B4") != std::string::npos &&
                p.errors[0].message.find(want) != std::string::npos,
            "short DO body %d %s: %s", body, c.text, p.ok() ? "ok" : p.errors[0].message.c_str());
      const la::Program q = asm_src(src, true);
      const std::size_t at = body < 0 ? static_cast<std::size_t>(-body) : 0;
      CHECK(q.ok() && q.items.size() > at && q.items[at].probe && q.items[at].word == t13(c.code, static_cast<std::uint32_t>(body)),
            "short DO body %d %s with --probe-ext", body, c.text);
    }
  }
  for (const char* t : {"LCE", "FOREVER", "TRUE", "NOT EQ", "AC", "SV", "SZ", "MV", "TF", "NOT LCE", "BM", "NOT AC"})
    text_reject(std::string("DO e UNTIL ") + t + ";\nNOP;\nNOP;\ne: NOP;\n", "outside the contract");
  text_reject("DO e UNTIL LCE;\nNOP;\nNOP;\ne: NOP;\n", "without an LCNTR load");
  text_reject("DO (PC, 3) UNTIL EQ;", "DO UNTIL (P5, DOMAIN_V13 B4)");
  text_reject("DO 0x9003 UNTIL EQ;", "DO UNTIL (P5, DOMAIN_V13 B4)");
  text_reject("IF EQ DO e UNTIL EQ;\nNOP;\nNOP;\ne: NOP;\n", "IF is not allowed on a DO");
  text_reject("DO e UNTIL EQ, R1 = R2 + R3;\nNOP;\nNOP;\ne: NOP;\n", "DO UNTIL (P5, DOMAIN_V13 B4)");
  text_reject("DO nowhere UNTIL EQ;", "undefined label");
  {
    // --keep-going: a short DO keeps its slot; later labels stay aligned.
    la::Options o;
    o.keep_going = true;
    const la::Program p = la::assemble("DO e UNTIL EQ;\ne: NOP;\nDO f UNTIL NE;\nNOP;\nNOP;\nf: NOP;\n", o);
    CHECK(!p.ok() && p.errors.size() == 1 && p.items.size() == 6 && !p.items[0].ok && p.items[2].ok &&
              p.items[2].word == t13(16, 3),
          "keep-going short DO");
  }
  {
    // Object frames. lab.obj.v1: a 3-instruction DO body and a B1 label carry no relocation; --object keeps the
    // raw label value (asm21k object convention), and the body rule uses the label distance, not the field.
    la::Frame r;
    r.relocatable = true;
    const la::Program o = asm_src(".SEGMENT /PM seg_sync;\n.GLOBAL sync;\nsync: DO e UNTIL LT;\n"
                                  "IF LT JUMP (PC, e), R1 = R2 + R3;\nIF GE DM(I1, M1) = R1;\ne: MODIFY (I1, M1);\n.ENDSEG;\n",
                                  false, r);
    CHECK(o.ok() && o.items.size() == 4 && o.items[0].word == t13(1, 3) && o.items[1].word == t9(1, 2, 0x01123) &&
              o.items[2].word == t3(17, 1, 1, true, 1) && o.items[3].word == t7(1, 1) && la::object_relocs(o).empty(),
          "obj v0.13 forms: %s", o.ok() ? "words" : o.errors[0].message.c_str());
    const la::Program x = asm_src(".GLOBAL sync;\n.EXTERN far;\nsync: DO far UNTIL EQ;\n", false, r);
    CHECK(!x.ok() && x.errors[0].message.find("type 6 relocation") != std::string::npos, "obj DO to an extern");
    la::Frame ob;
    ob.object_style = true;
    const la::Program q = asm_src("NOP;\nDO e UNTIL LT;\nNOP;\nNOP;\ne: NOP;\n", false, ob);
    CHECK(q.ok() && q.items[1].word == t13(1, 4), "--object DO UNTIL holds the raw label value");
    const la::Program q2 = asm_src("NOP;\nNOP;\nNOP;\nNOP;\nDO e UNTIL LT;\nNOP;\ne: NOP;\n", false, ob);
    CHECK(!q2.ok() && q2.errors[0].message.find("here end - DO = 2") != std::string::npos, "--object short DO");
    // An absolute frame with an extern end resolves as for do_lce (distance >= 3).
    la::Frame f;
    f.externs["far"] = 0x9000 + 0x7FFFFF;
    const la::Program e = asm_src("DO far UNTIL GE;", false, f);
    CHECK(e.ok() && e.items[0].word == t13(17, 0x7FFFFF), "DO to an extern address");
  }

  // P1 stays probe-only.
  for (const char* s : {"ASTAT", "STKY", "CURLCNTR", "LCNTR", "IRPTL", "IMASK", "IMASKP"}) {  // the last three: D-045
    text_reject(std::string("DM(0xC106) = ") + s + ";", std::string("store of ") + s + " is not in the contract", false);
    text_reject(std::string("DM(1, I7) = ") + s + ";", std::string("store of ") + s + " is not in the contract", false);
    const la::Program p = asm_src(std::string("DM(1, I7) = ") + s + ";", true);
    CHECK(p.ok() && p.items[0].probe && static_cast<int>(p.items[0].ins13.op) == 255, "P1 %s with --probe-ext", s);
  }
  // Every older form keeps its ins13 = ins11 numbering.
  {
    const la::Program p = asm_src("R1 = R2 + R3;\nDM(0xC106) = MODE1;\nIF NE JUMP (PC, 3), ELSE R1 = R2 + R3;\nLCNTR = 5, DO e UNTIL LCE;\ne: NOP;\n");
    CHECK(p.ok() && p.items.size() == 5, "older forms");
    if (p.ok() && p.items.size() == 5)
      for (const auto& it : p.items)
        CHECK(static_cast<int>(it.ins13.op) == static_cast<int>(it.ins11.op) && it.ins13.imm == it.ins11.imm &&
                  static_cast<int>(it.ins13.cop) == static_cast<int>(it.ins11.cop) && la::encode(it.ins13).word == it.word,
              "ins13 of '%s'", it.text.c_str());
  }

  // Seeded text -> word over B1-B4 without the option (DO bodies 0..40: < 3 must be rejected).
  std::mt19937_64 rng(seed);
  for (long n = 0; n < count; ++n) {
    const auto& c = kConds[rng() % 6];
    const unsigned a = static_cast<unsigned>(rng() % 8), b = static_cast<unsigned>(rng() % 8), rn = static_cast<unsigned>(rng() % 16);
    std::string t;
    u64 want = 0;
    bool reject = false;
    switch (rng() % 4) {
      case 0: {
        const int rel = static_cast<int>(rng() % 64) - 32;
        const auto& k = kComps[rng() % (sizeof kComps / sizeof kComps[0])];
        t = std::string("IF ") + c.text + " JUMP (PC, " + std::to_string(rel) + "), " + k.text + ";";
        want = t9(c.code, static_cast<unsigned>(rel), k.field);
        break;
      }
      case 1: t = "MODIFY (I" + std::to_string(a) + ", M" + std::to_string(b) + ");"; want = t7(a, b); break;
      case 2: {
        const bool st = rng() % 2 != 0;
        const std::string d = "DM(I" + std::to_string(a) + ", M" + std::to_string(b) + ")", r = "R" + std::to_string(rn);
        t = std::string("IF ") + c.text + " " + (st ? d + " = " + r : r + " = " + d) + ";";
        want = t3(c.code, a, b, st, rn);
        break;
      }
      default: {
        const unsigned gap = static_cast<unsigned>(rng() % 41);
        t = gap ? std::string("DO e UNTIL ") + c.text + ";\n" + nops(static_cast<int>(gap) - 1) + "e: NOP;\n"
                : std::string("e: DO e UNTIL ") + c.text + ";\n";
        want = t13(c.code, gap);
        reject = gap < 3;
        break;
      }
    }
    const la::Program p = asm_src(t);
    if (reject)
      CHECK(!p.ok() && p.errors[0].message.find("at least 3 instructions") != std::string::npos, "seeded %ld '%s' accepted", n, t.c_str());
    else
      CHECK(p.ok() && p.items[0].word == want && !p.items[0].probe && la::encode(p.items[0].ins13).word == want,
            "seeded %ld '%s': got %s want %s", n, t.c_str(),
            p.ok() ? hex(p.items[0].word).c_str() : p.errors[0].message.c_str(), hex(want).c_str());
  }
}

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "encode";
  const std::uint64_t seed = argc > 2 ? std::strtoull(argv[2], nullptr, 0) : 1313;
  const long count = argc > 3 ? std::strtol(argv[3], nullptr, 0) : 20000;
  if (mode == "encode") {
    encode_mode(seed, count);
  } else if (mode == "text") {
    text_mode(seed, count);
  } else {
    std::printf("unknown mode %s\n", mode.c_str());
    return 2;
  }
  if (failures) {
    std::printf("%d failures of %ld checks (seed %llu)\n", failures, checks, static_cast<unsigned long long>(seed));
    return 1;
  }
  std::printf("PASS %ld checks\n", checks);
  return 0;
}
