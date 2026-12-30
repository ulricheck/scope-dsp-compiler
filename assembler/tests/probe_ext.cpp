// assembler.probeext.*: the probe-only lab-asm extension (include/lab/PROBE-EXT.md, D-040), forms P1-P5.
//
//   assembler_probeext_test encode [seed count]  encode_probe: every form x register index x cond x S
//                                                against words built here from the TR fields, field
//                                                extremes, cross-checks against the contract encoder,
//                                                rejections of out-of-range fields
//   assembler_probeext_test text [seed count]    lab::assembler::assemble with Options::probe_ext: every
//                                                form x register x cond x S, symbolic operands, reladdr
//                                                bounds, out-of-range operands. Contract v0.13 (D-042):
//                                                P2-P5 give the same word without the option (P1 and a DO
//                                                UNTIL body under 3 instructions are rejected without
//                                                it), the contract views of a probe item, seeded text ->
//                                                word
//   assembler_probeext_test decode [seed count]  every probe word is still rejected by lab::v11::decode
//                                                (= lab::v12::decode), and every P1 word by lab::v13::decode
//                                                (= lab::v14::decode) when it is built; exits 77 (SKIP)
//                                                without a decoder
//
// Expected words are built from the TR rev 2.0 field layouts (written out again here, independent of
// probe_ext.cpp):
//   Type 14, p. A-63:   47-42 = 000 100, G 41 = 0, D 40 = 1, UREG 39-32, ADDR 31-0
//   Type 15, p. A-66:   47-45 = 101, G 44 = 0, I 43-41, D 40 = 1, UREG 39-32, DATA 31-0
//   Type 9 (PC), p. A-50: 47-40 = 000 01001, B 39 = 0, A 38 = 0, COND 37-33, RELADDR 32-27, J 26 = 0,
//                       E 25 = 0, CI 24 = 0, COMPUTE 22-0
//   Type 7, p. A-42:    47-40 = 000 00100, 39 blank, G 38 = 0, COND 37-33, I 32-30, M 29-27, COMPUTE 22-0
//   Type 3, p. A-34:    47-45 = 010, U 44 = 1, I 43-41, M 40-38, COND 37-33, G 32 = 0, D 31, UREG 30-23
//   Type 13, p. A-60:   47-40 = 000 01110, TERM 37-33, RELADDR 23-0
//   UREG (Table A-9, p. A-26): ASTAT 0x7C, STKY 0x7E, CURLCNTR 0x67, LCNTR 0x68, IRPTL 0x79, IMASK 0x7D,
//                       IMASKP 0x7F (the last three since D-045); R0-R15 0x00-0x0F.
//   COND/TERM (UM Table 3-4, pp. 3-13..3-15): EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31.
#include <cstdio>
#include <cstdlib>
#include <map>
#include <optional>
#include <random>
#include <string>
#include <vector>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"
#include "lab_assembler/probe_ext.hpp"

namespace la = lab::assembler;
using la::ProbeForm;
using la::ProbeInstruction;
using la::ProbeUreg;
using lab::v11::Cond;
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

static std::string hex(u64 w) { return la::hex12(w); }

struct CondT { Cond c; const char* text; unsigned code; };
static const CondT kConds[] = {{Cond::eq, "EQ", 0},  {Cond::ne, "NE", 16}, {Cond::lt, "LT", 1},
                               {Cond::ge, "GE", 17}, {Cond::le, "LE", 2},  {Cond::gt, "GT", 18}};
struct UregT { ProbeUreg u; const char* text; unsigned code; };
static const UregT kUregs[] = {{ProbeUreg::astat, "ASTAT", 0x7C},
                               {ProbeUreg::stky, "STKY", 0x7E},
                               {ProbeUreg::curlcntr, "CURLCNTR", 0x67},
                               {ProbeUreg::lcntr, "LCNTR", 0x68},
                               {ProbeUreg::irptl, "IRPTL", 0x79},  // D-045
                               {ProbeUreg::imask, "IMASK", 0x7D},
                               {ProbeUreg::imaskp, "IMASKP", 0x7F}};
static constexpr std::size_t kNUregs = sizeof kUregs / sizeof kUregs[0];

// ---- TR words (fields above)
static u64 t14(unsigned ureg, std::uint32_t addr) { return (u64{0b000100} << 42) | (u64{1} << 40) | (u64{ureg} << 32) | addr; }
static u64 t15(unsigned ureg, unsigned i, std::uint32_t data) {
  return (u64{0b101} << 45) | (u64{i} << 41) | (u64{1} << 40) | (u64{ureg} << 32) | data;
}
static u64 t9(unsigned cond, unsigned rel6, u64 compute) {
  return (u64{0b00001001} << 40) | (u64{cond} << 33) | (u64{rel6 & 0x3Fu} << 27) | compute;
}
static u64 t7(unsigned i, unsigned m) { return (u64{0b00000100} << 40) | (u64{31} << 33) | (u64{i} << 30) | (u64{m} << 27); }
static u64 t3(unsigned cond, unsigned i, unsigned m, bool store, unsigned rn) {
  return (u64{0b010} << 45) | (u64{1} << 44) | (u64{i} << 41) | (u64{m} << 38) | (u64{cond} << 33) | (u64{store} << 31) |
         (u64{rn} << 23);
}
static u64 t13(unsigned term, std::uint32_t rel24) { return (u64{0b00001110} << 40) | (u64{term} << 33) | (rel24 & 0xFFFFFFu); }

// COMPUTE fields for P2 (single function, TR p. B-2; opcodes TR Tables B-1/B-2/B-3/B-6; multifunction p. B-101).
struct Comp { const char* text; u64 field; };
static const Comp kComps[] = {
    {"R1 = R2 + R3", 0x01123},                       // CU 00, OPCODE 0x01
    {"F0 = F1 * F4", 0x130014},                      // CU 01, OPCODE 0x30
    {"R6 = R6 - R1", 0x02661},                       // CU 00, OPCODE 0x02
    {"COMP(R1, R2)", 0x0A012},                       // CU 00, OPCODE 0x0A, RN 0
    {"F15 = PASS F14", 0xA1FE0},                     // CU 00, OPCODE 0xA1
    {"R0 = LSHIFT R1 BY R2", 0x200012},              // CU 10, OPCODE 0x00
    {"F0 = F1 * F4, F8 = F8 + F12", 0x580840},       // bit 22, OPCODE 011000, FM 0, FA 8, FXM 1, FYM 0, FXA 0, FYA 0
};

// ------------------------------------------------------------------------------------------- encode
static ProbeInstruction P(ProbeForm f) {
  ProbeInstruction p;
  p.form = f;
  return p;
}

static void expect_word(const ProbeInstruction& p, u64 want, const std::string& what) {
  const la::Encoded e = la::encode_probe(p);
  CHECK(e.error == la::EncodeError::ok && e.word && *e.word == want, "%s: got %s %s, want %s", what.c_str(),
        la::to_string(e.error), e.word ? hex(*e.word).c_str() : "-", hex(want).c_str());
}
static void expect_error(const ProbeInstruction& p, la::EncodeError want, const std::string& what) {
  const la::Encoded e = la::encode_probe(p);
  CHECK(e.error == want && !e.word, "%s: got %s, want %s", what.c_str(), la::to_string(e.error), la::to_string(want));
}

static void encode_mode(std::uint64_t seed, long count) {
  // UREG codes (Table A-9).
  for (const auto& u : kUregs) CHECK(la::probe_ureg_code(u.u) == u.code, "UREG %s", u.text);

  // P1: every S, every I, address/data extremes. Cross-check: the MODE1 store of the contract encoder
  // differs only in the UREG field.
  const std::uint32_t vals[] = {0, 1, 0xC106, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF};
  for (const auto& u : kUregs) {
    for (std::uint32_t v : vals) {
      ProbeInstruction p = P(ProbeForm::ureg_store_abs);
      p.ureg = u.u;
      p.imm = v;
      expect_word(p, t14(u.code, v), std::string("P1 DM(addr) = ") + u.text);
      Instruction m{};
      m.op = Op::mode1_store_abs;
      m.imm = v;
      const auto me = la::encode(m);
      CHECK(me.word && (*me.word ^ t14(u.code, v)) == (u64{0x7Bu ^ u.code} << 32), "P1 abs vs MODE1 %s %08x", u.text, v);
      for (unsigned i = 0; i < 8; ++i) {
        ProbeInstruction q = P(ProbeForm::ureg_store);
        q.ureg = u.u;
        q.ireg = i;
        q.imm = v;
        expect_word(q, t15(u.code, i, v), std::string("P1 DM(data, I") + std::to_string(i) + ") = " + u.text);
        Instruction n{};
        n.op = Op::mode1_store;
        n.ireg = i;
        n.imm = v;
        const auto ne = la::encode(n);
        CHECK(ne.word && (*ne.word ^ t15(u.code, i, v)) == (u64{0x7Bu ^ u.code} << 32), "P1 I%u vs MODE1 %s", i, u.text);
      }
    }
  }
  // D-045: the interrupt registers, words written out by hand from the TR fields above (Type 14 top byte
  // 000 100 0 1 = 0x11, Type 15 with I7: 101 0 111 1 = 0xAF).
  {
    struct W { ProbeUreg u; ProbeForm f; unsigned i; std::uint32_t v; u64 want; const char* what; };
    const W ws[] = {{ProbeUreg::irptl, ProbeForm::ureg_store_abs, 0, 0xC106, 0x11790000C106, "DM(0xC106) = IRPTL"},
                    {ProbeUreg::imask, ProbeForm::ureg_store_abs, 0, 0xC106, 0x117D0000C106, "DM(0xC106) = IMASK"},
                    {ProbeUreg::imaskp, ProbeForm::ureg_store_abs, 0, 0xC106, 0x117F0000C106, "DM(0xC106) = IMASKP"},
                    {ProbeUreg::irptl, ProbeForm::ureg_store, 7, 0x1, 0xAF7900000001, "DM(0x1, I7) = IRPTL"},
                    {ProbeUreg::imask, ProbeForm::ureg_store, 7, 0x1, 0xAF7D00000001, "DM(0x1, I7) = IMASK"},
                    {ProbeUreg::imaskp, ProbeForm::ureg_store, 7, 0x1, 0xAF7F00000001, "DM(0x1, I7) = IMASKP"}};
    for (const auto& w : ws) {
      ProbeInstruction p = P(w.f);
      p.ureg = w.u;
      p.ireg = w.i;
      p.imm = w.v;
      expect_word(p, w.want, std::string("D-045 ") + w.what);
    }
    CHECK(std::string(la::probe_ureg_name(ProbeUreg::irptl)) == "IRPTL" &&
              std::string(la::probe_ureg_name(ProbeUreg::imask)) == "IMASK" &&
              std::string(la::probe_ureg_name(ProbeUreg::imaskp)) == "IMASKP",
          "D-045 names");
  }
  {
    ProbeInstruction p = P(ProbeForm::ureg_store);
    p.ireg = 8;
    expect_error(p, la::EncodeError::bad_register, "P1 I8");
    p = P(ProbeForm::ureg_store_abs);
    p.ireg = 1;
    expect_error(p, la::EncodeError::bad_field, "P1 abs with ireg");
    p = P(ProbeForm::ureg_store_abs);
    p.cond = Cond::eq;
    expect_error(p, la::EncodeError::bad_cond, "P1 with cond");
    p = P(ProbeForm::ureg_store_abs);
    p.ureg = static_cast<ProbeUreg>(kNUregs);
    expect_error(p, la::EncodeError::bad_register, "P1 ureg out of range");
  }

  // P2: every cond, reladdr bounds, every compute class. Cross-check: with COND = TRUE the word is the
  // contract jump_pc6 + cop word (encode()).
  for (const auto& c : kConds) {
    for (int rel : {-32, -1, 0, 1, 31}) {
      for (std::size_t k = 0; k < sizeof kComps / sizeof kComps[0]; ++k) {
        const la::Item ci = la::assemble_statement(kComps[k].text, 0x9000);
        CHECK(ci.ok, "compute %s", kComps[k].text);
        if (!ci.ok) continue;
        ProbeInstruction p = P(ProbeForm::jump_pc6_cond);
        p.cond = c.c;
        p.imm = static_cast<std::uint32_t>(rel) & 0x3Fu;
        p.compute = ci.ins11;
        expect_word(p, t9(c.code, p.imm, kComps[k].field), std::string("P2 IF ") + c.text + " (PC, " + std::to_string(rel) + "), " + kComps[k].text);
        Instruction j = ci.ins11;
        j.op = Op::jump_pc6;
        j.cop = ci.ins11.op;
        j.imm = p.imm;
        const auto je = la::encode(j);
        CHECK(je.word && (*je.word ^ t9(c.code, p.imm, kComps[k].field)) == (u64{31u ^ c.code} << 33), "P2 vs jump_pc6 %s %s",
              c.text, kComps[k].text);
      }
    }
  }
  {
    const la::Item ci = la::assemble_statement("R1 = R2 + R3", 0x9000);
    ProbeInstruction p = P(ProbeForm::jump_pc6_cond);
    p.cond = Cond::eq;
    p.compute = ci.ins11;
    p.imm = 64;
    expect_error(p, la::EncodeError::bad_range, "P2 imm 64");
    p.imm = 0;
    p.cond = Cond::always;
    expect_error(p, la::EncodeError::bad_cond, "P2 TRUE");
    p.cond = Cond::eq;
    p.compute.op = Op::jump;
    expect_error(p, la::EncodeError::bad_cop, "P2 compute jump");
    p.compute.op = Op::mode1_store;
    expect_error(p, la::EncodeError::bad_cop, "P2 compute mode1_store");
    p.compute = ci.ins11;
    p.compute.cond = Cond::ne;
    expect_error(p, la::EncodeError::bad_cond, "P2 compute with cond");
    p.compute = ci.ins11;
    p.compute.rn = 16;
    expect_error(p, la::EncodeError::bad_register, "P2 compute rn 16");
    p.compute = ci.ins11;
    p.ireg = 1;
    expect_error(p, la::EncodeError::bad_field, "P2 with ireg");
    const la::Item sh = la::assemble_statement("R0 = LSHIFT R1 BY 3", 0x9000);
    p = P(ProbeForm::jump_pc6_cond);
    p.cond = Cond::eq;
    p.compute = sh.ins11;
    expect_error(p, la::EncodeError::bad_cop, "P2 Type 6 compute");
  }

  // P3: every I, M.
  for (unsigned i = 0; i < 8; ++i)
    for (unsigned m = 0; m < 8; ++m) {
      ProbeInstruction p = P(ProbeForm::modify);
      p.ireg = i;
      p.mreg = m;
      expect_word(p, t7(i, m), "P3 MODIFY (I" + std::to_string(i) + ", M" + std::to_string(m) + ")");
    }
  {
    ProbeInstruction p = P(ProbeForm::modify);
    p.ireg = 8;
    expect_error(p, la::EncodeError::bad_register, "P3 I8");
    p = P(ProbeForm::modify);
    p.mreg = 8;
    expect_error(p, la::EncodeError::bad_register, "P3 M8");
    p = P(ProbeForm::modify);
    p.cond = Cond::eq;
    expect_error(p, la::EncodeError::bad_cond, "P3 with cond");
    p = P(ProbeForm::modify);
    p.imm = 1;
    expect_error(p, la::EncodeError::bad_field, "P3 with imm");
  }

  // P4: every cond, I, M, Rn, direction. Cross-check: with COND = TRUE it is dm_load_post/dm_store_post.
  for (const auto& c : kConds)
    for (unsigned i = 0; i < 8; ++i)
      for (unsigned m = 0; m < 8; ++m)
        for (unsigned rn = 0; rn < 16; ++rn)
          for (bool st : {false, true}) {
            ProbeInstruction p = P(ProbeForm::dm_post_cond);
            p.cond = c.c;
            p.ireg = i;
            p.mreg = m;
            p.rn = rn;
            p.store = st;
            const u64 w = t3(c.code, i, m, st, rn);
            expect_word(p, w, std::string("P4 IF ") + c.text);
            Instruction d{};
            d.op = st ? Op::dm_store_post : Op::dm_load_post;
            d.rn = rn;
            d.ireg = i;
            d.mreg = m;
            const auto de = la::encode(d);
            CHECK(de.word && (*de.word ^ w) == (u64{31u ^ c.code} << 33), "P4 vs dm_*_post %s I%u M%u R%u", c.text, i, m, rn);
          }
  {
    ProbeInstruction p = P(ProbeForm::dm_post_cond);
    p.cond = Cond::eq;
    p.rn = 16;
    expect_error(p, la::EncodeError::bad_register, "P4 R16");
    p.rn = 0;
    p.ireg = 8;
    expect_error(p, la::EncodeError::bad_register, "P4 I8");
    p.ireg = 0;
    p.mreg = 8;
    expect_error(p, la::EncodeError::bad_register, "P4 M8");
    p.mreg = 0;
    p.cond = Cond::always;
    expect_error(p, la::EncodeError::bad_cond, "P4 TRUE");
    p.cond = static_cast<Cond>(7);
    expect_error(p, la::EncodeError::bad_cond, "P4 cond 7");
    p.cond = Cond::eq;
    p.imm = 4;
    expect_error(p, la::EncodeError::bad_field, "P4 imm");
  }

  // P5: every termination, RELADDR extremes.
  for (const auto& c : kConds)
    for (std::uint32_t rel : {0u, 1u, 2u, 0x7FFFFFu, 0x800000u, 0xFFFFFFu}) {
      ProbeInstruction p = P(ProbeForm::do_until);
      p.cond = c.c;
      p.imm = rel;
      expect_word(p, t13(c.code, rel), std::string("P5 UNTIL ") + c.text);
    }
  {
    ProbeInstruction p = P(ProbeForm::do_until);
    p.cond = Cond::eq;
    p.imm = 1u << 24;
    expect_error(p, la::EncodeError::bad_range, "P5 imm 2^24");
    p.imm = 0;
    p.cond = Cond::always;
    expect_error(p, la::EncodeError::bad_cond, "P5 FOREVER/TRUE");
    p.cond = Cond::eq;
    p.rn = 1;
    expect_error(p, la::EncodeError::bad_field, "P5 rn");
  }
  {
    ProbeInstruction p;
    p.form = static_cast<ProbeForm>(17);
    expect_error(p, la::EncodeError::bad_op, "form out of range");
  }

  // Seeded property: random fields, the word re-extracted with the TR masks.
  std::mt19937_64 rng(seed);
  for (long n = 0; n < count; ++n) {
    const unsigned form = static_cast<unsigned>(rng() % 5);
    const auto& c = kConds[rng() % 6];
    const unsigned i = static_cast<unsigned>(rng() % 8), m = static_cast<unsigned>(rng() % 8), rn = static_cast<unsigned>(rng() % 16);
    const auto v = static_cast<std::uint32_t>(rng());
    ProbeInstruction p;
    u64 want = 0;
    switch (form) {
      case 0: {
        const auto& u = kUregs[rng() % kNUregs];
        p = P(ProbeForm::ureg_store);
        p.ureg = u.u; p.ireg = i; p.imm = v;
        want = t15(u.code, i, v);
        break;
      }
      case 1: p = P(ProbeForm::modify); p.ireg = i; p.mreg = m; want = t7(i, m); break;
      case 2:
        p = P(ProbeForm::dm_post_cond); p.cond = c.c; p.ireg = i; p.mreg = m; p.rn = rn; p.store = (v & 1) != 0;
        want = t3(c.code, i, m, p.store, rn);
        break;
      case 3: p = P(ProbeForm::do_until); p.cond = c.c; p.imm = v & 0xFFFFFFu; want = t13(c.code, v); break;
      default: {
        const auto& u = kUregs[rng() % kNUregs];
        p = P(ProbeForm::ureg_store_abs); p.ureg = u.u; p.imm = v; want = t14(u.code, v);
        break;
      }
    }
    const auto e = la::encode_probe(p);
    CHECK(e.word && *e.word == want, "seeded %ld form %u: got %s want %s", n, form, e.word ? hex(*e.word).c_str() : "-", hex(want).c_str());
  }
}

// --------------------------------------------------------------------------------------------- text
static la::Program asm_src(const std::string& src, bool probe, la::Frame frame = {}) {
  la::Options o;
  o.probe_ext = probe;
  o.frame = frame;
  return la::assemble(src, o);
}

// What a text is under contract v0.13 (D-042): a contract form (P2-P5, the same word without --probe-ext),
// P1 (probe-only), or a DO UNTIL whose body is shorter than 3 instructions (probe-only; DOMAIN_V13 B4).
enum class Kind { contract, p1, short_do };

// One statement at 0x9000 (default frame) with --probe-ext: the word, or a failure. Without the option:
// the same word and no probe item for a contract form, else a rejection with the expected diagnostic.
static void text_word(const std::string& src, u64 want, std::size_t index = 0, Kind kind = Kind::contract) {
  const la::Program p = asm_src(src, true);
  const bool probe_only = kind != Kind::contract;
  CHECK(p.ok() && p.items.size() > index && p.items[index].word == want && p.items[index].probe.has_value() == probe_only,
        "'%s': got %s, want %s%s%s", src.c_str(), (p.ok() && p.items.size() > index) ? hex(p.items[index].word).c_str() : "-",
        hex(want).c_str(), p.errors.empty() ? "" : " error: ", p.errors.empty() ? "" : p.errors[0].message.c_str());
  const la::Program q = asm_src(src, false);
  if (kind == Kind::contract) {
    CHECK(q.ok() && q.items.size() > index && q.items[index].word == want && !q.items[index].probe &&
              static_cast<int>(q.items[index].ins13.op) != 255,
          "'%s' without --probe-ext: got %s, want %s", src.c_str(),
          (q.ok() && q.items.size() > index) ? hex(q.items[index].word).c_str() : (q.errors.empty() ? "-" : q.errors[0].message.c_str()),
          hex(want).c_str());
  } else {
    const char* diag = kind == Kind::p1 ? "is not in the contract" : "at least 3 instructions";
    CHECK(!q.ok() && q.errors[0].message.find(diag) != std::string::npos, "'%s' without --probe-ext: want '%s', got %s",
          src.c_str(), diag, q.ok() ? "ok" : q.errors[0].message.c_str());
  }
}

static void text_reject(const std::string& src, bool probe, const std::string& want_substr) {
  const la::Program p = asm_src(src, probe);
  const bool found = !p.ok() && p.errors[0].message.find(want_substr) != std::string::npos;
  CHECK(found, "'%s' (probe %d) should be rejected with '%s', got %s", src.c_str(), probe ? 1 : 0, want_substr.c_str(),
        p.ok() ? "ok" : p.errors[0].message.c_str());
}

static std::string nops(int n) {
  std::string s;
  for (int k = 0; k < n; ++k) s += "NOP;\n";
  return s;
}

static void text_mode(std::uint64_t seed, long count) {
  // P1: every S x I, both forms, extremes and signed data.
  for (const auto& u : kUregs) {
    const std::string s = u.text;
    text_word("DM(0xC106) = " + s + ";", t14(u.code, 0xC106), 0, Kind::p1);
    text_word("DM(0) = " + s + ";", t14(u.code, 0), 0, Kind::p1);
    text_word("DM(0xFFFFFFFF) = " + s + ";", t14(u.code, 0xFFFFFFFF), 0, Kind::p1);
    text_word("dm(0x2a)=" + s + ";", t14(u.code, 0x2A), 0, Kind::p1);
    for (unsigned i = 0; i < 8; ++i) {
      const std::string I = "I" + std::to_string(i);
      text_word("DM(0x10, " + I + ") = " + s + ";", t15(u.code, i, 0x10), 0, Kind::p1);
      text_word("DM(-1, " + I + ") = " + s + ";", t15(u.code, i, 0xFFFFFFFF), 0, Kind::p1);
      text_word("DM(-0x80000000, " + I + ") = " + s + ";", t15(u.code, i, 0x80000000), 0, Kind::p1);
      text_word("DM(0xFFFFFFFF, " + I + ") = " + s + ";", t15(u.code, i, 0xFFFFFFFF), 0, Kind::p1);
    }
    // Out of range / not a probe form.
    text_reject("DM(0x100000000) = " + s + ";", true, "outside 0..0xFFFFFFFF");
    text_reject("DM(-1) = " + s + ";", true, "outside 0..0xFFFFFFFF");
    text_reject("DM(0x100000000, I0) = " + s + ";", true, "does not fit in 32 bits");
    text_reject("DM(-0x80000001, I0) = " + s + ";", true, "does not fit in 32 bits");
    text_reject("DM(1, I8) = " + s + ";", true, "DAG1 I0-I7");
    text_reject("DM(I1, M1) = " + s + ";", true, "--probe-ext P1");
    text_reject("DM(M1, I1) = " + s + ";", true, "--probe-ext P1");
    text_reject("DM(I1, 2) = " + s + ";", true, "--probe-ext P1");
    text_reject("IF TRUE DM(2, I1) = " + s + ";", true, "--probe-ext P1");
    text_reject("IF EQ DM(0x10) = " + s + ";", true, "no condition field");
    text_reject("IF EQ DM(I1, M1) = " + s + ";", true, "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject(s + " = DM(0x10);", true, "the contract");
    text_reject("PM(0x10) = " + s + ";", true, "PM data accesses");
    text_reject("DM(0x10) = " + s + ", R0 = R1 + R2;", true, "parallel data move");
    // Without --probe-ext: the pre-D-040 diagnostic.
    text_reject("DM(0xC106) = " + s + ";", false, "store of " + s + " is not in the contract");
    text_reject("DM(1, I7) = " + s + ";", false, "store of " + s + " is not in the contract");
  }
  // Other system registers stay rejected with --probe-ext (IRPTL, IMASK, IMASKP are P1 since D-045).
  for (const char* other : {"MODE2", "USTAT1", "USTAT2", "PX", "PX1", "PX2", "PC", "PCSTK", "PCSTKP", "LADDR", "FADDR",
                            "DADDR"}) {
    text_reject(std::string("DM(0x10) = ") + other + ";", true, "is not in the contract");
    text_reject(std::string("DM(0x1, I7) = ") + other + ";", true, "is not in the contract");
  }
  // D-045: the interrupt registers are stored only. Every load or write of them stays rejected with and
  // without --probe-ext (UM p. 3-44: a write of the IRPTL reset bit is an illegal state).
  for (const char* s : {"IRPTL", "IMASK", "IMASKP"}) {
    const std::string S = s;
    for (bool probe : {false, true}) {
      text_reject(S + " = DM(0x10);", probe, "the contract");
      text_reject(S + " = DM(0x1, I7);", probe, "the contract");
      text_reject(S + " = DM(I1, M1);", probe, "the contract");
      text_reject("R0 = " + S + ";", probe, "the contract");
      text_reject(S + " = R0;", probe, "");
      text_reject(S + " = 0x1;", probe, "");
      text_reject(S + " = MODE1;", probe, "");
      text_reject("BIT SET " + S + " 0x1;", probe, "");
      text_reject("BIT CLR " + S + " 0x1;", probe, "");
      text_reject("PM(0x10) = " + S + ";", probe, "PM data accesses");
    }
  }
  // D-045 words in text (literal, from the TR fields; see encode mode).
  text_word("DM(0xC106) = IRPTL;", 0x11790000C106, 0, Kind::p1);
  text_word("DM(0xC106) = IMASK;", 0x117D0000C106, 0, Kind::p1);
  text_word("DM(0xC106) = IMASKP;", 0x117F0000C106, 0, Kind::p1);
  text_word("DM(0x1, I7) = IRPTL;", 0xAF7900000001, 0, Kind::p1);
  text_word("DM(0x1, I7) = IMASK;", 0xAF7D00000001, 0, Kind::p1);
  text_word("DM(0x1, I7) = IMASKP;", 0xAF7F00000001, 0, Kind::p1);
  // MODE1 is unchanged by the option.
  for (bool probe : {false, true}) {
    const la::Program p = asm_src("DM(0xC106) = MODE1;", probe);
    CHECK(p.ok() && p.items[0].word == 0x117b0000c106 && !p.items[0].probe, "MODE1 store with probe %d", probe ? 1 : 0);
  }

  // P1 symbolic operands: abs32 fixups, external value in --format words, type 3 relocation in obj.
  {
    la::Frame f;
    f.externs["_out"] = 0x00C100;
    const la::Program p = asm_src(".EXTERN _out;\nDM(_out) = ASTAT;\nDM(_out + 4, I3) = STKY;\nDM(_out - 1) = LCNTR;\n", true, f);
    CHECK(p.ok() && p.items.size() == 3, "P1 symbolic: %s", p.ok() ? "count" : p.errors[0].message.c_str());
    if (p.ok() && p.items.size() == 3) {
      CHECK(p.items[0].word == t14(0x7C, 0xC100), "P1 sym abs");
      CHECK(p.items[1].word == t15(0x7E, 3, 0xC104), "P1 sym t15");
      CHECK(p.items[2].word == t14(0x68, 0xC0FF), "P1 sym abs - 1");
      CHECK(p.relocs.size() == 3 && p.relocs[0].kind == la::RelocKind::abs32 && p.relocs[0].external, "P1 sym relocs");
    }
    la::Frame r;
    r.relocatable = true;
    const la::Program o = asm_src(".SEGMENT /PM seg_sync;\n.GLOBAL sync;\n.EXTERN _out;\nsync: DM(_out) = ASTAT;\n"
                                  "DM(_out + 4, I3) = STKY;\nDM(_out - 1) = CURLCNTR;\n.ENDSEG;\n", true, r);
    CHECK(o.ok() && o.items.size() == 3, "P1 obj: %s", o.ok() ? "count" : o.errors[0].message.c_str());
    if (o.ok() && o.items.size() == 3) {
      CHECK(o.items[0].word == t14(0x7C, 0), "P1 obj word 0");
      CHECK(o.items[1].word == t15(0x7E, 3, 4), "P1 obj word 1");
      CHECK(o.items[2].word == t14(0x67, 0xFFFFFFFF), "P1 obj word 2 (addend -1)");
      const auto rs = la::object_relocs(o);
      CHECK(rs.size() == 3 && rs[0].type == 3 && rs[0].symbol == "_out" && rs[0].addend == 0 && rs[1].addend == 4 &&
                rs[2].addend == -1,
            "P1 obj relocs");
    }
    // D-045: the interrupt registers relocate exactly as the other P1 sources (type 3, lab.obj.v1).
    const la::Program d = asm_src(".SEGMENT /PM seg_sync;\n.GLOBAL sync;\n.EXTERN _out0;\nsync: DM(_out0, I7) = IMASKP;\n"
                                  "DM(_out0 + 2) = IRPTL;\nDM(_out0 - 3, I0) = IMASK;\n.ENDSEG;\n", true, r);
    CHECK(d.ok() && d.items.size() == 3, "D-045 obj: %s", d.ok() ? "count" : d.errors[0].message.c_str());
    if (d.ok() && d.items.size() == 3) {
      CHECK(d.items[0].word == 0xAF7F00000000 && d.items[1].word == t14(0x79, 2) && d.items[2].word == t15(0x7D, 0, 0xFFFFFFFD),
            "D-045 obj words %s %s %s", hex(d.items[0].word).c_str(), hex(d.items[1].word).c_str(), hex(d.items[2].word).c_str());
      const auto rs = la::object_relocs(d);
      CHECK(rs.size() == 3 && rs[0].type == 3 && rs[0].symbol == "_out0" && rs[0].addend == 0 && rs[0].word == 0 &&
                rs[1].type == 3 && rs[1].addend == 2 && rs[1].word == 1 && rs[2].type == 3 && rs[2].addend == -3 &&
                rs[2].word == 2,
            "D-045 obj relocs");
    }
    la::Frame f0;
    f0.externs["_out0"] = 0x00C010;
    const la::Program e = asm_src(".EXTERN _out0;\nDM(_out0, I7) = IMASKP;\nDM(_out0) = IRPTL;\n", true, f0);
    CHECK(e.ok() && e.items.size() == 2 && e.items[0].word == t15(0x7F, 7, 0xC010) && e.items[1].word == t14(0x79, 0xC010) &&
              e.relocs.size() == 2 && e.relocs[0].kind == la::RelocKind::abs32 && e.relocs[0].external,
          "D-045 symbolic with an extern address: %s", e.ok() ? "words" : e.errors[0].message.c_str());
    // A label in a DM field stays rejected; so does an undeclared symbol.
    text_reject("x: DM(x) = ASTAT;", true, "only .EXTERN symbols are relocated");
    text_reject("DM(_nowhere) = ASTAT;", true, "undefined label");
  }

  // P2: every cond x compute class, reladdr bounds, labels.
  for (const auto& c : kConds) {
    for (std::size_t k = 0; k < sizeof kComps / sizeof kComps[0]; ++k) {
      for (int rel : {-32, -7, 0, 5, 31}) {
        const std::string t = std::string("IF ") + c.text + " JUMP (PC, " + std::to_string(rel) + "), " + kComps[k].text + ";";
        text_word(t, t9(c.code, static_cast<unsigned>(rel), kComps[k].field));
      }
    }
    const std::string ct = c.text;
    text_reject("IF " + ct + " JUMP (PC, 32), R1 = R2 + R3;", true, "outside -32..31");
    text_reject("IF " + ct + " JUMP (PC, -33), R1 = R2 + R3;", true, "outside -32..31");
    text_reject("IF " + ct + " CALL (PC, 3), R1 = R2 + R3;", true, "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " RTS, R1 = R2 + R3;", true, "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " JUMP (PC, 3) (DB), R1 = R2 + R3;", true, "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " JUMP 0x9000, R1 = R2 + R3;", true, "is P2 (DOMAIN_V13 B1)");
    text_reject("IF " + ct + " JUMP (PC, 3), R1 = LSHIFT R2 BY 4;", true, "immediate shifter operand");
    text_reject("IF " + ct + " JUMP (PC, 3), R1 = DM(I0, M0);", true, "parallel data move");
    // ELSE forms stay the contract forms (unchanged words).
    const la::Program e = asm_src("IF " + ct + " JUMP (PC, 3), ELSE R1 = R2 + R3;", true);
    const la::Program e0 = asm_src("IF " + ct + " JUMP (PC, 3), ELSE R1 = R2 + R3;", false);
    CHECK(e.ok() && e0.ok() && e.items[0].word == e0.items[0].word && !e.items[0].probe, "ELSE unchanged %s", c.text);
  }
  text_reject("IF SV JUMP (PC, 3), R1 = R2 + R3;", true, "outside contract v0.10");
  text_reject("IF NOT EQ JUMP (PC, 3), R1 = R2 + R3;", true, "not a SHARC condition");
  text_reject("IF AC JUMP (PC, 3), R1 = R2 + R3;", true, "outside the contract");
  {
    // Labels: forward and backward 6-bit distances, bounds.
    text_word("IF EQ JUMP (PC, l), R1 = R2 + R3;\n" + nops(30) + "l: NOP;\n", t9(0, 31, 0x01123));
    text_reject("IF EQ JUMP (PC, l), R1 = R2 + R3;\n" + nops(31) + "l: NOP;\n", true, "outside -32..31");
    text_word("l: NOP;\n" + nops(31) + "IF GT JUMP (PC, l), F0 = F1 * F4;\n", t9(18, static_cast<unsigned>(-32), 0x130014), 32);
    text_reject("l: NOP;\n" + nops(32) + "IF GT JUMP (PC, l), F0 = F1 * F4;\n", true, "outside -32..31");
    text_word("l: IF NE JUMP (PC, l), R1 = R2 + R3;\n", t9(16, 0, 0x01123));
    text_reject("IF EQ JUMP (PC, ret_sync), R1 = R2 + R3;", true, "external symbol");
    text_reject("IF EQ JUMP (PC, nowhere), R1 = R2 + R3;", true, "undefined label");
  }

  // P3: every I x M; spellings; rejections.
  for (unsigned i = 0; i < 8; ++i)
    for (unsigned m = 0; m < 8; ++m) {
      const std::string t = "MODIFY (I" + std::to_string(i) + ", M" + std::to_string(m) + ");";
      text_word(t, t7(i, m));
    }
  text_word("modify(i3,m1);", t7(3, 1));
  text_reject("MODIFY (I8, M8);", true, "MODIFY (P3, DOMAIN_V13 B2)");
  text_reject("MODIFY (I0, M8);", true, "MODIFY (P3, DOMAIN_V13 B2)");
  text_reject("MODIFY (I15, M0);", true, "MODIFY (P3, DOMAIN_V13 B2)");
  text_reject("MODIFY (M1, I1);", true, "MODIFY (P3, DOMAIN_V13 B2)");
  text_reject("MODIFY (I1, 5);", true, "Type 19");
  text_reject("MODIFY (I1, -5);", true, "Type 19");
  text_reject("MODIFY (I1, _sym);", true, "Type 19");
  text_reject("IF EQ MODIFY (I1, M1);", true, "without a condition");
  text_reject("IF TRUE MODIFY (I1, M1);", true, "without a condition");
  text_reject("MODIFY (I1, M1), R0 = R1 + R2;", true, "without a parallel compute");
  text_reject("R0 = R1 + R2, MODIFY (I1, M1);", true, "");
  text_reject("MODIFY (I1, M1, M2);", true, "')'");
  text_reject("MODIFY I1;", true, "'('");
  text_reject("BITREV (I1, 3);", true, "BITREV is outside the contract");

  // P4: every cond x I x M x Rn x direction.
  for (const auto& c : kConds)
    for (unsigned i = 0; i < 8; ++i)
      for (unsigned m = 0; m < 8; ++m)
        for (unsigned rn = 0; rn < 16; rn += (i == m ? 1 : 5)) {
          const std::string I = "I" + std::to_string(i), M = "M" + std::to_string(m), R = "R" + std::to_string(rn);
          const std::string ld = std::string("IF ") + c.text + " " + R + " = DM(" + I + ", " + M + ");";
          const std::string st = std::string("IF ") + c.text + " DM(" + I + ", " + M + ") = " + R + ";";
          text_word(ld, t3(c.code, i, m, false, rn));
          text_word(st, t3(c.code, i, m, true, rn));
        }
  for (const auto& c : kConds) {
    const std::string ct = c.text;
    text_reject("IF " + ct + " F1 = DM(I1, M1);", true, "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject("IF " + ct + " DM(I1, M1) = F1;", true, "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject("IF " + ct + " R1 = DM(M1, I1);", true, "conditional Type 3 premodify move");
    text_reject("IF " + ct + " DM(M1, I1) = R1;", true, "conditional Type 3 premodify move");
    text_reject("IF " + ct + " R1 = DM(M1, I1);", false, "conditional Type 3 premodify move");
    text_reject("IF " + ct + " R1 = DM(I1, 2);", true, "conditional Type 4 move");
    text_reject("IF " + ct + " R1 = DM(I8, M8);", true, "DAG2");
    text_reject("IF " + ct + " R1 = DM(I1, M8);", true, "DAG2");
    text_reject("IF " + ct + " R16 = DM(I1, M1);", true, "no register R16");
    text_reject("IF " + ct + " I2 = DM(I1, M1);", true, "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject("IF " + ct + " DM(I1, M1) = MODE1;", true, "(P4, DOMAIN_V13 B3) moves R0-R15 only");
    text_reject("IF " + ct + " R1 = DM(I1, M1), R2 = R3 + R4;", true, "parallel data move");
    text_reject("IF " + ct + " R1 = PM(I8, M8);", true, "PM data accesses");
    text_reject("IF " + ct + " R1 = DM(0x10);", true, "no condition field");
    text_reject("IF " + ct + " R1 = DM(0x10, I1);", true, "no condition field");
  }
  {
    // IF TRUE Type 3 is the contract form, unchanged.
    const la::Program a = asm_src("IF TRUE R1 = DM(I1, M1);", true), b = asm_src("IF TRUE R1 = DM(I1, M1);", false);
    CHECK(a.ok() && b.ok() && a.items[0].word == b.items[0].word && !a.items[0].probe, "IF TRUE Type 3 unchanged");
  }

  // P5: every termination, label distances (forward, self, backward, 24-bit bounds through --base).
  for (const auto& c : kConds) {
    const std::string ct = c.text;
    text_word("DO e UNTIL " + ct + ";\nNOP;\ne: NOP;\n", t13(c.code, 2), 0, Kind::short_do);
    text_word("DO e UNTIL " + ct + ";\nNOP;\nNOP;\ne: NOP;\n", t13(c.code, 3));
    text_word("e: DO e UNTIL " + ct + ";\n", t13(c.code, 0), 0, Kind::short_do);
    text_word("e: NOP;\nNOP;\nDO e UNTIL " + ct + ";\n", t13(c.code, 0xFFFFFE), 2, Kind::short_do);
    text_reject("DO e UNTIL " + ct + ";\ne: NOP;\n", false, "at least 3 instructions");
    text_reject("DO (PC, 2) UNTIL " + ct + ";", true, "DO UNTIL (P5, DOMAIN_V13 B4)");
    text_reject("DO 0x9002 UNTIL " + ct + ";", true, "DO UNTIL (P5, DOMAIN_V13 B4)");
    text_reject("IF EQ DO e UNTIL " + ct + ";\ne: NOP;\n", true, "IF is not allowed on a DO");
    text_reject("DO e UNTIL " + ct + ", R1 = R2 + R3;\ne: NOP;\n", true, "DO UNTIL (P5, DOMAIN_V13 B4)");
    text_reject("DO e UNTIL " + ct + " (DB);\ne: NOP;\n", true, "no modifiers");
    text_reject("DO nowhere UNTIL " + ct + ";", true, "undefined label");
  }
  for (const char* t : {"LCE", "FOREVER", "TRUE", "NOT EQ", "AC", "SV", "SZ", "TF", "NOT LCE", "BM"})
    for (bool probe : {true, false}) text_reject(std::string("DO e UNTIL ") + t + ";\ne: NOP;\n", probe, "outside the contract");
  text_reject("DO e UNTIL;\ne: NOP;\n", true, "missing termination");
  text_reject("DO e;\ne: NOP;\n", true, "missing UNTIL");
  text_reject("LCNTR = 5, DO e UNTIL EQ;\ne: NOP;\n", true, "Type 12 terminates on LCE only");
  {
    // 24-bit RELADDR bounds. The end symbol resolves as for do_lce: a label, or (absolute frames only) an
    // external with an address; the distance must fit -0x800000..0x7FFFFF.
    la::Frame f;
    f.externs["far"] = 0x9000 + 0x7FFFFF;
    la::Program p = asm_src("DO far UNTIL EQ;", true, f);
    CHECK(p.ok() && p.items[0].word == t13(0, 0x7FFFFF), "P5 RELADDR +0x7FFFFF");
    f.externs["far"] = 0x9000 + 0x800000;
    p = asm_src("DO far UNTIL EQ;", true, f);
    CHECK(!p.ok() && p.errors[0].message.find("outside the 24-bit range") != std::string::npos, "P5 RELADDR +0x800000");
    f.base = 0x800000;
    f.externs["far"] = 0;
    p = asm_src("DO far UNTIL GT;", true, f);
    CHECK(p.ok() && p.items[0].word == t13(18, 0x800000), "P5 RELADDR -0x800000");
    f.base = 0x800001;
    p = asm_src("DO far UNTIL GT;", true, f);
    CHECK(!p.ok() && p.errors[0].message.find("outside the 24-bit range") != std::string::npos, "P5 RELADDR -0x800001");
    la::Frame r;
    r.relocatable = true;
    p = asm_src(".GLOBAL sync;\n.EXTERN far;\nsync: DO far UNTIL EQ;\n", true, r);
    CHECK(!p.ok() && p.errors[0].message.find("type 6 relocation") != std::string::npos, "P5 to an extern in lab.obj.v1");
  }
  // Object frames: P5/P2 labels carry no relocation in lab.obj.v1; --object keeps the raw label value as for
  // do_lce (asm21k object convention, Frame::object_style).
  {
    la::Frame r;
    r.relocatable = true;
    const la::Program o = asm_src(".SEGMENT /PM seg_sync;\n.GLOBAL sync;\nsync: DO e UNTIL LT;\n"
                                  "IF LT JUMP (PC, e), R1 = R2 + R3;\ne: MODIFY (I1, M1);\n"
                                  "IF GE DM(I1, M1) = R1;\n.ENDSEG;\n", true, r);
    CHECK(o.ok() && o.items.size() == 4, "obj P5/P2: %s", o.ok() ? "count" : o.errors[0].message.c_str());
    if (o.ok() && o.items.size() == 4) {
      CHECK(o.items[0].word == t13(1, 2) && o.items[1].word == t9(1, 1, 0x01123) && o.items[2].word == t7(1, 1) &&
                o.items[3].word == t3(17, 1, 1, true, 1),
            "obj words");
      CHECK(la::object_relocs(o).empty(), "obj P2/P5 carry no relocation");
    }
    la::Frame ob;
    ob.object_style = true;
    const la::Program q = asm_src("NOP;\nDO e UNTIL LT;\nNOP;\ne: NOP;\n", true, ob);
    CHECK(q.ok() && q.items[1].word == t13(1, 3), "--object P5 holds the raw label value as do_lce");
  }

  // Contract views of a probe item: op values that name no enumerator.
  {
    const la::Item it = la::assemble_statement("DM(0x10) = ASTAT;", 0x9000, {}, {}, true);
    CHECK(it.ok && it.probe && static_cast<int>(it.ins13.op) == 255 && static_cast<int>(it.ins11.op) == 255 &&
              static_cast<int>(it.ins10.op) == 127 && static_cast<int>(it.ins.op) == 63 && it.word == t14(0x7C, 0x10),
          "probe item views");
    const la::Item no = la::assemble_statement("DM(0x10) = ASTAT;", 0x9000);
    CHECK(!no.ok && no.error.find("store of ASTAT is not in the contract") == 0, "assemble_statement without probe_ext: %s",
          no.error.c_str());
    // A v0.13 form (P3) is a contract item with or without the option: ins13 = modify, ins11/10/9 no enumerator.
    for (bool probe : {true, false}) {
      const la::Item m = la::assemble_statement("MODIFY (I1, M1);", 0x9000, {}, {}, probe);
      CHECK(m.ok && !m.probe && m.ins13.op == lab::v13::Op::modify && m.ins13.ireg == 1 && m.ins13.mreg == 1 &&
                static_cast<int>(m.ins11.op) == 255 && static_cast<int>(m.ins10.op) == 127 &&
                static_cast<int>(m.ins.op) == 63 && m.word == t7(1, 1),
            "v0.13 item views (probe %d)", probe ? 1 : 0);
    }
  }

  // Seeded text -> word property over all forms.
  std::mt19937_64 rng(seed);
  for (long n = 0; n < count; ++n) {
    const auto& c = kConds[rng() % 6];
    const unsigned i = static_cast<unsigned>(rng() % 8), m = static_cast<unsigned>(rng() % 8), rn = static_cast<unsigned>(rng() % 16);
    const auto v = static_cast<std::uint32_t>(rng());
    char buf[32];
    std::snprintf(buf, sizeof buf, "0x%X", v);
    std::string t;
    u64 want = 0;
    Kind kind = Kind::contract;
    const unsigned form = static_cast<unsigned>(rng() % 6);
    if (form < 2) kind = Kind::p1;
    switch (form) {
      case 0: {
        const auto& u = kUregs[rng() % kNUregs];
        t = std::string("DM(") + buf + ") = " + u.text + ";";
        want = t14(u.code, v);
        break;
      }
      case 1: {
        const auto& u = kUregs[rng() % kNUregs];
        t = std::string("DM(") + buf + ", I" + std::to_string(i) + ") = " + u.text + ";";
        want = t15(u.code, i, v);
        break;
      }
      case 2: {
        const int rel = static_cast<int>(rng() % 64) - 32;
        const auto& k = kComps[rng() % (sizeof kComps / sizeof kComps[0])];
        t = std::string("IF ") + c.text + " JUMP (PC, " + std::to_string(rel) + "), " + k.text + ";";
        want = t9(c.code, static_cast<unsigned>(rel), k.field);
        break;
      }
      case 3: t = "MODIFY (I" + std::to_string(i) + ", M" + std::to_string(m) + ");"; want = t7(i, m); break;
      case 4: {
        const bool st = (v & 1) != 0;
        const std::string a = "DM(I" + std::to_string(i) + ", M" + std::to_string(m) + ")", r = "R" + std::to_string(rn);
        t = std::string("IF ") + c.text + " " + (st ? a + " = " + r : r + " = " + a) + ";";
        want = t3(c.code, i, m, st, rn);
        break;
      }
      default: {
        const unsigned gap = v % 40;
        t = std::string("DO e UNTIL ") + c.text + ";\n";
        for (unsigned k = 0; k + 1 < gap; ++k) t += "NOP;\n";
        t += gap ? "e: NOP;\n" : "";
        if (!gap) t = std::string("e: DO e UNTIL ") + c.text + ";\n";
        want = t13(c.code, gap);
        if (gap < 3) kind = Kind::short_do;
        break;
      }
    }
    const la::Program p = asm_src(t, true);
    CHECK(p.ok() && !p.items.empty() && p.items[0].word == want, "seeded %ld '%s': got %s want %s", n, t.c_str(),
          (p.ok() && !p.items.empty()) ? hex(p.items[0].word).c_str() : (p.errors.empty() ? "-" : p.errors[0].message.c_str()),
          hex(want).c_str());
    const la::Program q = asm_src(t, false);
    if (kind == Kind::contract)
      CHECK(q.ok() && q.items[0].word == want && !q.items[0].probe, "seeded %ld '%s' without --probe-ext", n, t.c_str());
    else
      CHECK(!q.ok(), "seeded %ld '%s' (probe-only) accepted without --probe-ext", n, t.c_str());
  }
}

#ifdef LAB_ASM_V11_DECODE
// --------------------------------------------------------------------------------------------- decode
static void decode_one(u64 w, const char* what) {
  const auto d = lab::v11::decode(w);
  CHECK(d.error != lab::v11::Error::ok && !d.instruction, "%s %s decodes (contract unchanged: must be rejected)", what,
        hex(w).c_str());
}

static void decode_mode(std::uint64_t seed, long count) {
  std::mt19937_64 rng(seed);
  for (const auto& u : kUregs) {
    decode_one(t14(u.code, 0xC106), "P1 abs");
    for (unsigned i = 0; i < 8; ++i) decode_one(t15(u.code, i, 0x10), "P1 t15");
#ifdef LAB_ASM_V13_DECODE
    // Contract v0.13/v0.14: P1 (every S, including the D-045 interrupt registers) is not a contract form.
    for (std::uint32_t v : {0u, 0xC106u, 0xFFFFFFFFu}) {
      const auto d14 = lab::v13::decode(t14(u.code, v));
      CHECK(d14.error != lab::v13::Error::ok && !d14.instruction, "P1 abs %s decodes in v13", u.text);
      for (unsigned i = 0; i < 8; ++i) {
        const auto d15 = lab::v13::decode(t15(u.code, i, v));
        CHECK(d15.error != lab::v13::Error::ok && !d15.instruction, "P1 I%u %s decodes in v13", i, u.text);
      }
    }
#endif
  }
  for (const auto& c : kConds) {
    for (const auto& k : kComps) decode_one(t9(c.code, 3, k.field), "P2");
    decode_one(t13(c.code, 2), "P5");
    for (unsigned i = 0; i < 8; ++i)
      for (unsigned m = 0; m < 8; ++m) {
        decode_one(t3(c.code, i, m, false, (i + m) % 16), "P4 load");
        decode_one(t3(c.code, i, m, true, (i * m) % 16), "P4 store");
      }
  }
  for (unsigned i = 0; i < 8; ++i)
    for (unsigned m = 0; m < 8; ++m) decode_one(t7(i, m), "P3");
  for (long n = 0; n < count; ++n) {
    const auto& c = kConds[rng() % 6];
    decode_one(t3(c.code, static_cast<unsigned>(rng() % 8), static_cast<unsigned>(rng() % 8), (rng() & 1) != 0,
                  static_cast<unsigned>(rng() % 16)),
               "P4 seeded");
    decode_one(t13(c.code, static_cast<std::uint32_t>(rng())), "P5 seeded");
  }
}
#endif

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "encode";
  const std::uint64_t seed = argc > 2 ? std::strtoull(argv[2], nullptr, 0) : 4040;
  const long count = argc > 3 ? std::strtol(argv[3], nullptr, 0) : 5000;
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
