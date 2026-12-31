// assembler.v16.*: contract v0.16 conditions SZ / NOT SZ (D-051, include/lab/DOMAIN_V16.md s.2, contract_v16.hpp) in
// the lab encoder and the text assembler (Options::contract = 16, lab-asm --contract 16).
//
//   assembler_v16_test words TSV          assembler/V16_SZ_WORDS.tsv: every accepted row equals the word built here
//                                         from the TR fields (COND 8 / 24), lab-asm's word, and encode(Item::ins16);
//                                         the negative rows are rejected with their diagnostics
//   assembler_v16_test roundtrip TSV [seed count]
//                                         every accepted row against its IF EQ..GT twins (contract 15 and 16): the
//                                         SZ word is the EQ word with COND 37-33 = 8 / 24, ins16 is the EQ ins13 with
//                                         cond = sz / not_sz; seeded encode(lab::v16) against encode(lab::v13)
//   assembler_v16_test refuse TSV         without contract 16 (default, 13, 14, 15) every SZ row is refused with the
//                                         v0.10 diagnostic; DO UNTIL SZ / NOT SZ refused (DOMAIN_V16 s.2); SV, TF, ...
//                                         unchanged; forms that refuse IF EQ refuse IF SZ; bad contract values
//   assembler_v16_test decode TSV         (built with the decoder lane's lab::v13::decode only, else SKIP 77): the EQ
//                                         twin decodes to the EQ item's ins13; the SZ word is not a v0.13 word
//
// Expected words (TR rev 2.0 page renders, written out again here; COND per UM Table 3-4 pp. 3-13..3-15:
// SZ = 8, NOT SZ = 24; EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18):
//   Type 2,  p. A-31: 000 00001 | COND 37-33 | COMPUTE 22-0
//   Type 3,  p. A-34: 010 | U 44 = 1 | I 43-41 | M 40-38 | COND 37-33 | G 32 = 0 | D 31 | UREG 30-23 | COMPUTE = 0
//   Type 6,  p. A-39: 000 00010 | COND 37-33 | DATAEX 30-27 | SHIFTOP 21-16 | DATA 15-8 | RN 7-4 | RX 3-0
//   Type 8,  p. A-46: 000 0011 PC | B 39 | A 38 = 0 | COND 37-33 | J 26 | ADDR/RELADDR 23-0
//   Type 9,  p. A-50: 000 01001 | B 39 | A 38 = 0 | COND 37-33 | RELADDR 32-27 | J 26 | E 25 | COMPUTE 22-0
//   Type 11, p. A-55: 000 01010 | COND 37-33 | J 26 | E 25 | COMPUTE 22-0
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <vector>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"

namespace la = lab::assembler;
using lab::v13::Op;
using C16 = lab::v16::Cond;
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
constexpr u64 kCondMask = u64{0x1F} << 33;
static u64 with_code(u64 w, unsigned code) { return (w & ~kCondMask) | (u64{code} << 33); }

struct Row { std::string id, form, text, word; };

static std::vector<Row> read_rows(const char* path) {
  std::vector<Row> out;
  std::ifstream in(path);
  if (!in) {
    std::printf("FAIL cannot open %s\n", path);
    ++failures;
    return out;
  }
  std::string line;
  std::getline(in, line);
  CHECK(line == "id\tform\ttext\tword", "TSV header: %s", line.c_str());
  while (std::getline(in, line)) {
    if (line.empty()) continue;
    std::vector<std::string> f;
    std::stringstream ss(line);
    std::string x;
    while (std::getline(ss, x, '\t')) f.push_back(x);
    CHECK(f.size() == 4, "TSV row with %zu fields: %s", f.size(), line.c_str());
    if (f.size() == 4) out.push_back({f[0], f[1], f[2], f[3]});
  }
  return out;
}

// ------------------------------------------------------------------ TR field builders
static u64 compute(Op op, unsigned rn, unsigned rx, unsigned ry) {
  lab::v10::Instruction c{};
  c.op = static_cast<lab::v10::Op>(static_cast<int>(op));
  c.rn = rn; c.rx = rx; c.ry = ry;
  const la::Encoded e = la::encode_compute(c);
  CHECK(e.word.has_value(), "encode_compute(%s)", la::op_name(op));
  return e.word.value_or(0);
}
static u64 t2(unsigned cond, u64 comp) { return (u64{0b00000001} << 40) | (u64{cond} << 33) | comp; }
static u64 t3(unsigned cond, unsigned i, unsigned m, bool store, unsigned rn) {
  return (u64{0b010} << 45) | (u64{1} << 44) | (u64{i} << 41) | (u64{m} << 38) | (u64{cond} << 33) | (u64{store} << 31) |
         (u64{rn} << 23);
}
static u64 t6(unsigned cond, unsigned dataex, unsigned shiftop, unsigned data, unsigned rn, unsigned rx) {
  return (u64{0b00000010} << 40) | (u64{cond} << 33) | (u64{dataex} << 27) | (u64{shiftop} << 16) | (u64{data} << 8) |
         (u64{rn} << 4) | rx;
}
static u64 t8(bool pc, bool call, unsigned cond, bool db, std::uint32_t addr) {
  return (u64{pc ? 0b00000111u : 0b00000110u} << 40) | (u64{call} << 39) | (u64{cond} << 33) | (u64{db} << 26) |
         (addr & 0xFFFFFFu);
}
static u64 t9(bool call, unsigned cond, int rel6, bool db, bool e, u64 comp) {
  return (u64{0b00001001} << 40) | (u64{call} << 39) | (u64{cond} << 33) | (u64{static_cast<unsigned>(rel6) & 0x3Fu} << 27) |
         (u64{db} << 26) | (u64{e} << 25) | comp;
}
static u64 t11(unsigned cond, bool db, bool e, u64 comp) {
  return (u64{0b00001010} << 40) | (u64{cond} << 33) | (u64{db} << 26) | (u64{e} << 25) | comp;
}

// The word of row `id` with COND = `c` (8 / 24 for the table; 0..18 for the twins).
static std::map<std::string, std::function<u64(unsigned)>> builders() {
  std::map<std::string, std::function<u64(unsigned)>> b;
  const u64 pass56 = compute(Op::pass_i32, 5, 6, 0), lsh567 = compute(Op::lshift_r, 5, 6, 7);
  const u64 lsh01f = compute(Op::lshift_r, 0, 1, 15), bset = compute(Op::bset_r, 12, 13, 14);
  const u64 add123 = compute(Op::add_i32, 1, 2, 3), sub123 = compute(Op::sub_i32, 1, 2, 3);
  b["t2_alu_sz"] = b["t2_alu_nsz"] = [=](unsigned c) { return t2(c, pass56); };
  b["t2_sh_sz"] = b["t2_sh_nsz"] = [=](unsigned c) { return t2(c, lsh567); };
  // LSHIFT BY 3: SHIFTOP 000000 (TR Table B-6, LSHIFT 0000 0000 >> 2), DATA 3, DATAEX 0.
  b["t6_sz"] = [](unsigned c) { return t6(c, 0, 0x00, 3, 5, 6); };
  // FEXT R1 BY 8:4 (TR p. A-39 example): SHIFTOP 010000 (FEXT 0100 0000 >> 2), {DATAEX, DATA} = len6:bit6 = 4:8.
  b["t6_nsz"] = [](unsigned c) { return t6(c, (4u << 6 | 8u) >> 8, 0x10, (4u << 6 | 8u) & 0xFFu, 3, 1); };
  b["t8_jump_sz"] = b["t8_jump_nsz"] = [](unsigned c) { return t8(false, false, c, false, 0x9010); };
  b["t8_call_sz"] = [](unsigned c) { return t8(false, true, c, true, 0x9100); };
  b["t8_call_nsz"] = [](unsigned c) { return t8(false, true, c, false, 0x9100); };
  b["t8pc_jump_sz"] = b["t8pc_jump_nsz"] = [](unsigned c) { return t8(true, false, c, false, 4); };
  b["t8pc_call_sz"] = [](unsigned c) { return t8(true, true, c, false, 0x10); };
  b["t8pc_call_nsz"] = [](unsigned c) { return t8(true, true, c, true, 0x10); };
  b["t11_rts_sz"] = [](unsigned c) { return t11(c, false, false, 0); };
  b["t11_rts_nsz"] = [](unsigned c) { return t11(c, true, false, 0); };
  b["t11_else_sz"] = [=](unsigned c) { return t11(c, false, true, lsh01f); };
  b["t11_else_nsz"] = [=](unsigned c) { return t11(c, false, true, pass56); };
  b["t9_b1_sz"] = [=](unsigned c) { return t9(false, c, 5, false, false, add123); };
  b["t9_b1_nsz"] = [=](unsigned c) { return t9(false, c, -3, false, false, lsh567); };
  b["t9_else_sz"] = [=](unsigned c) { return t9(false, c, 4, false, true, bset); };
  b["t9_else_nsz"] = [=](unsigned c) { return t9(true, c, 3, false, true, sub123); };
  b["t3_load_sz"] = b["t3_load_nsz"] = [](unsigned c) { return t3(c, 1, 2, false, 1); };
  b["t3_store_sz"] = [](unsigned c) { return t3(c, 1, 2, true, 3); };
  b["t3_store_nsz"] = [](unsigned c) { return t3(c, 7, 0, true, 15); };
  return b;
}

// The SZ / NOT SZ of a row's text, and the text with it replaced by `cond`.
static bool is_not_sz(const std::string& t) { return t.rfind("IF NOT SZ ", 0) == 0; }
static std::string with_cond_text(const std::string& t, const std::string& cond) {
  const std::size_t n = is_not_sz(t) ? 10 : 6;  // "IF NOT SZ " / "IF SZ "
  return "IF " + cond + " " + t.substr(n);
}

struct CondT { const char* text; unsigned code; lab::v13::Cond c; };
static const CondT kConds[] = {{"EQ", 0, lab::v13::Cond::eq},  {"NE", 16, lab::v13::Cond::ne}, {"LT", 1, lab::v13::Cond::lt},
                               {"GE", 17, lab::v13::Cond::ge}, {"LE", 2, lab::v13::Cond::le},  {"GT", 18, lab::v13::Cond::gt}};

static la::Item asm16(const std::string& text) { return la::assemble_statement(text, 0x9000, {}, {}, false, 16); }
static la::Item asm_at(const std::string& text, int contract) {
  return la::assemble_statement(text, 0x9000, {}, {}, false, contract);
}

static lab::v16::Instruction v16_of(const lab::v13::Instruction& i, C16 c) {
  lab::v16::Instruction r{};
  r.op = i.op; r.cond = c; r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya; r.cop = i.cop; r.else_compute = i.else_compute;
  r.count = i.count; r.mreg = i.mreg; r.dag = i.dag;
  return r;
}

// ------------------------------------------------------------------ words
static void words_mode(const std::vector<Row>& rows) {
  const auto b = builders();
  int pos = 0, neg = 0;
  for (const auto& r : rows) {
    if (r.word == "-") {
      ++neg;
      const la::Item it = asm16(r.text);
      CHECK(!it.ok, "%s: negative row accepted at contract 16 (%s)", r.id.c_str(), hex(it.word).c_str());
      if (r.id == "neg_do_until_sz")
        CHECK(it.error.find("DOMAIN_V16 s.2") != std::string::npos, "%s: diagnostic %s", r.id.c_str(), it.error.c_str());
      if (r.id == "neg_sv")
        CHECK(it.error == "condition SV is outside contract v0.10 (DOMAIN_V10: the SV/SZ conditions wait for the HV checks)",
              "%s: diagnostic %s", r.id.c_str(), it.error.c_str());
      continue;
    }
    ++pos;
    const auto f = b.find(r.id);
    CHECK(f != b.end(), "%s: no TR builder", r.id.c_str());
    if (f == b.end()) continue;
    const unsigned code = is_not_sz(r.text) ? 24 : 8;
    const u64 want = f->second(code);
    const u64 table = std::strtoull(r.word.c_str(), nullptr, 16);
    CHECK(r.word.size() == 12 && table == want, "%s: table %s, TR fields %s", r.id.c_str(), r.word.c_str(), hex(want).c_str());
    const la::Item it = asm16(r.text);
    CHECK(it.ok && it.word == want, "%s: lab-asm %s (%s), want %s", r.id.c_str(), hex(it.word).c_str(), it.error.c_str(),
          hex(want).c_str());
    CHECK(it.ins16.cond == (code == 8 ? C16::sz : C16::not_sz), "%s: ins16.cond %d", r.id.c_str(), static_cast<int>(it.ins16.cond));
    const la::Encoded e = la::encode(it.ins16);
    CHECK(e.word && *e.word == want, "%s: encode(ins16) %s %s", r.id.c_str(), e.word ? hex(*e.word).c_str() : "-", e.reason.c_str());
    CHECK(static_cast<int>(it.ins13.op) == 255 && static_cast<int>(it.ins11.op) == 255 && static_cast<int>(it.ins10.op) == 127 &&
              static_cast<int>(it.ins.op) == 63,
          "%s: older views are not sentinels", r.id.c_str());
    CHECK(!it.probe, "%s: probe form", r.id.c_str());
  }
  CHECK(pos >= 26 && neg == 2, "table rows: %d accepted, %d negative", pos, neg);
  // Names (lab-asm --encode).
  CHECK(std::string(la::cond_name(C16::sz)) == "sz" && std::string(la::cond_name(C16::not_sz)) == "not_sz" &&
            std::string(la::cond_name(C16::gt)) == "gt" && std::string(la::cond_name(C16::always)) == "always",
        "cond_name(v16)");
  for (int c = 0; c <= static_cast<int>(C16::not_sz); ++c) {
    const auto n = la::cond_from_name_v16(la::cond_name(static_cast<C16>(c)));
    CHECK(n && static_cast<int>(*n) == c, "cond_from_name_v16 round trip %d", c);
  }
  CHECK(!la::cond_from_name_v16("sv") && !la::cond_from_name_v16("not_sv") && !la::cond_from_name_v16("SZ"), "cond names");
  CHECK(!la::cond_from_name_v11("sz") && !la::cond_from_name_v11("not_sz"), "v0.11 names gained sz");
}

// ------------------------------------------------------------------ roundtrip
static void roundtrip_mode(const std::vector<Row>& rows, std::uint64_t seed, long count) {
  const auto b = builders();
  for (const auto& r : rows) {
    if (r.word == "-") continue;
    const unsigned code = is_not_sz(r.text) ? 24 : 8;
    const C16 c16 = code == 8 ? C16::sz : C16::not_sz;
    const la::Item sz = asm16(r.text);
    for (const auto& c : kConds) {
      const std::string t = with_cond_text(r.text, c.text);
      const la::Item q15 = asm_at(t, 15), q16 = asm16(t);
      const u64 want = b.at(r.id)(c.code);
      CHECK(q15.ok && q15.word == want, "%s [%s]: contract 15 %s (%s), TR %s", r.id.c_str(), t.c_str(), hex(q15.word).c_str(),
            q15.error.c_str(), hex(want).c_str());
      // Contract 16 is the same for every v0.13 form: word, every view, ins16 = ins13.
      CHECK(q16.ok && q16.word == q15.word && q16.ins13 == q15.ins13 && q16.ins11 == q15.ins11 && q16.ins10 == q15.ins10 &&
                q16.ins == q15.ins && q16.ins16 == v16_of(q15.ins13, static_cast<C16>(static_cast<int>(c.c))),
            "%s [%s]: contract 16 differs from 15", r.id.c_str(), t.c_str());
      CHECK(q15.ins13.cond == c.c, "%s [%s]: ins13.cond", r.id.c_str(), t.c_str());
      // Structure equal except COND.
      CHECK(with_code(q15.word, code) == sz.word && with_code(sz.word, c.code) == q15.word,
            "%s: %s %s vs SZ %s: differ outside COND", r.id.c_str(), c.text, hex(q15.word).c_str(), hex(sz.word).c_str());
      CHECK(sz.ins16 == v16_of(q15.ins13, c16), "%s: ins16 differs from the %s ins13 beyond cond", r.id.c_str(), c.text);
    }
  }
  // Seeded: encode(lab::v16) vs encode(lab::v13) over random instructions of every op.
  std::mt19937_64 rng(seed);
  auto pick = [&](unsigned n) { return static_cast<unsigned>(rng() % n); };
  const int kOps = static_cast<int>(Op::do_until) + 1;
  long ok_sz = 0, ok_same = 0;
  for (long n = 0; n < count; ++n) {
    lab::v13::Instruction i{};
    i.op = static_cast<Op>(pick(static_cast<unsigned>(kOps)));
    i.cond = kConds[pick(6)].c;
    i.rn = pick(16); i.rx = pick(16); i.ry = pick(16);
    if (pick(2)) { i.ireg = pick(8); i.mreg = pick(8); }
    if (pick(3) == 0) i.imm = pick(2) ? pick(64) : static_cast<std::uint32_t>(rng() & 0xFFFFFFu);
    if (pick(4) == 0) i.delayed = true;
    if (pick(3) == 0) { i.ra = pick(16); i.rs = pick(16); i.rxa = pick(16); i.rya = pick(16); }
    if (pick(2)) i.cop = static_cast<Op>(pick(static_cast<unsigned>(kOps)));
    if (pick(4) == 0) i.else_compute = true;
    if (pick(6) == 0) i.count = pick(64);
    if (pick(8) == 0) i.dag = static_cast<lab::v13::Dag>(pick(5));
    // Same condition: identical result.
    const la::Encoded a = la::encode(i), a16 = la::encode(v16_of(i, static_cast<C16>(static_cast<int>(i.cond))));
    CHECK(a.error == a16.error && a.word == a16.word && a.reason == a16.reason, "seed %llu #%ld: v16 differs from v13 (%s)",
          static_cast<unsigned long long>(seed), n, la::op_name(i.op));
    if (a.error == la::EncodeError::ok) ++ok_same;
    // SZ / NOT SZ: the EQ result with COND = 8 / 24, or the EQ error (do_until: bad_cond).
    lab::v13::Instruction e = i;
    e.cond = lab::v13::Cond::eq;
    const la::Encoded ae = la::encode(e);
    for (C16 c : {C16::sz, C16::not_sz}) {
      const la::Encoded s = la::encode(v16_of(i, c));
      if (i.op == Op::do_until) {
        CHECK(s.error == la::EncodeError::bad_cond && !s.word, "do_until with %s: %s", la::cond_name(c), la::to_string(s.error));
      } else if (ae.error == la::EncodeError::ok) {
        CHECK(s.word && *s.word == with_code(*ae.word, c == C16::sz ? 8 : 24), "seed #%ld %s %s: %s vs EQ %s", n,
              la::op_name(i.op), la::cond_name(c), s.word ? hex(*s.word).c_str() : "-", hex(*ae.word).c_str());
        ++ok_sz;
      } else {
        CHECK(s.error == ae.error && !s.word && s.reason == ae.reason, "seed #%ld %s %s: error %s vs EQ %s", n, la::op_name(i.op),
              la::cond_name(c), la::to_string(s.error), la::to_string(ae.error));
      }
    }
  }
  CHECK(count < 1000 || (ok_sz > count / 100 && ok_same > count / 100), "seeded: only %ld SZ / %ld same-cond encodable", ok_sz,
        ok_same);
  lab::v16::Instruction bad{};
  bad.op = Op::rts;
  bad.cond = static_cast<C16>(9);
  CHECK(la::encode(bad).error == la::EncodeError::bad_cond, "cond 9");
  bad.cond = static_cast<C16>(-1);
  CHECK(la::encode(bad).error == la::EncodeError::bad_cond, "cond -1");
  std::printf("roundtrip: seeded %ld (SZ encodable %ld, same cond %ld)\n", count, ok_sz, ok_same);
}

// ------------------------------------------------------------------ refuse
static void refuse_mode(const std::vector<Row>& rows) {
  for (const auto& r : rows) {
    if (r.word == "-") continue;
    const std::string want = std::string("condition ") + (is_not_sz(r.text) ? "NOT SZ" : "SZ") +
                             " is outside contract v0.10 (DOMAIN_V10: the SV/SZ conditions wait for the HV checks)";
    const la::Item d = la::assemble_statement(r.text, 0x9000);
    CHECK(!d.ok && d.error == want, "%s default: %s %s", r.id.c_str(), d.ok ? "accepted" : "", d.error.c_str());
    for (int c : {13, 14, 15}) {
      const la::Item it = asm_at(r.text, c);
      CHECK(!it.ok && it.error == want, "%s contract %d: %s", r.id.c_str(), c, it.error.c_str());
    }
    for (bool probe : {false, true}) {
      la::Options o;
      o.probe_ext = probe;
      const la::Program p = la::assemble(r.text + "\n", o);
      CHECK(!p.ok() && p.errors.size() == 1 && p.errors[0].message == want, "%s assemble (probe %d)", r.id.c_str(), probe);
      o.contract = 16;
      const la::Program q = la::assemble(r.text + "\n", o);
      CHECK(q.ok() && q.items.size() == 1 && hex(q.items[0].word) == r.word, "%s assemble --contract 16 (probe %d)", r.id.c_str(),
            probe);
    }
  }
  // DO UNTIL SZ / NOT SZ (DOMAIN_V16 s.2), with a body long enough for B4, with and without --probe-ext.
  for (const char* t : {"SZ", "NOT SZ"}) {
    const std::string src = std::string("DO e1 UNTIL ") + t + ";\nnop;\nnop;\nnop;\ne1: nop;\n";
    for (bool probe : {false, true}) {
      la::Options o;
      o.probe_ext = probe;
      o.contract = 16;
      const la::Program p = la::assemble(src, o);
      CHECK(!p.ok() && p.errors.size() == 1 && p.errors[0].line == 1 &&
                p.errors[0].message.find("DOMAIN_V16 s.2") != std::string::npos,
            "DO UNTIL %s (probe %d) at 16: %s", t, probe, p.errors.empty() ? "accepted" : p.errors[0].message.c_str());
      o.contract = 15;
      const la::Program q = la::assemble(src, o);
      CHECK(!q.ok() && q.errors.size() == 1 && q.errors[0].message.find("DOMAIN_V16") == std::string::npos &&
                q.errors[0].message.find("terminates on EQ NE LT GE LE GT only") != std::string::npos,
            "DO UNTIL %s (probe %d) at 15: %s", t, probe, q.errors.empty() ? "accepted" : q.errors[0].message.c_str());
    }
    const la::Item l = asm16(std::string("LCNTR = 4, DO e1 UNTIL ") + t + ";");
    CHECK(!l.ok && l.error.find("DOMAIN_V16 s.2") != std::string::npos, "LCNTR DO UNTIL %s: %s", t, l.error.c_str());
  }
  {
    // The EQ twin of the DO UNTIL is still accepted at 16, with the same word as at 15.
    la::Options o;
    o.contract = 16;
    const std::string src = "DO e1 UNTIL EQ;\nnop;\nnop;\nnop;\ne1: nop;\n";
    const la::Program p = la::assemble(src, o);
    o.contract = 15;
    const la::Program q = la::assemble(src, o);
    CHECK(p.ok() && q.ok() && p.items[0].word == q.items[0].word && p.items[0].ins16.op == Op::do_until &&
              p.items[0].ins16.cond == C16::eq,
          "DO UNTIL EQ at 16");
  }
  // Other conditions: the same diagnostic at 15 and 16.
  for (const char* c : {"SV", "NOT SV", "TF", "NOT TF", "AC", "NOT AC", "MV", "MS", "LCE", "NOT LCE", "FOREVER", "BM", "FLAG0_IN",
                        "NOT EQ", "NOT GT", "NOT NOT SZ", "XYZ"}) {
    const std::string t = std::string("IF ") + c + " R5 = PASS R6;";
    const la::Item a = asm_at(t, 15), b = asm16(t);
    CHECK(!a.ok && !b.ok && a.error == b.error, "IF %s: 15 '%s' vs 16 '%s'", c, a.error.c_str(), b.error.c_str());
  }
  // Forms that refuse IF EQ refuse IF SZ / IF NOT SZ (stand-in EQ), and never with the v0.10 SZ diagnostic.
  for (const char* t : {"DM(M2, I1) = R3;", "R5 = DM(0x10);", "MODIFY (I1, M2);", "NOP;", "JUMP (PC, 5) (DB), R1 = R2 + R3;",
                        "CALL (PC, 5), R1 = R2 + R3;", "RTS, R1 = R2 + R3;", "JUMP 0x9010, R1 = R2 + R3;", "R5 = DM(I1, 3);",
                        "LCNTR = 4, DO e1 UNTIL LCE;", "DM(0x10) = MODE1;", "R1 = R2 + R3, DM(I0, M1) = R4;",
                        "R5 = LSHIFT R6 BY 3, DM(I0, M1) = R4;", "I1 = 3;", "ELSE R1 = R2;"}) {
    const la::Item eq = asm_at(std::string("IF EQ ") + t, 15);
    for (const char* c : {"SZ", "NOT SZ"}) {
      const la::Item s = asm16(std::string("IF ") + c + " " + t);
      CHECK(!eq.ok && !s.ok && s.error.find("contract v0.10 (DOMAIN_V10: the SV/SZ") == std::string::npos,
            "IF %s %s: eq '%s', sz '%s'", c, t, eq.error.c_str(), s.ok ? "accepted" : s.error.c_str());
    }
  }
  // Contract values.
  for (int c : {0, 12, 18, 160}) {
    la::Options o;
    o.contract = c;
    const la::Program p = la::assemble("R5 = PASS R6;\n", o);
    CHECK(!p.ok() && p.items.empty(), "contract %d accepted", c);
    CHECK(!asm_at("R5 = PASS R6;", c).ok, "assemble_statement contract %d accepted", c);
  }
  // A TRUE / unconditional program is identical at 13..16 (Items and views).
  for (const char* t : {"R5 = PASS R6;", "IF TRUE JUMP (PC, 4);", "RTS;", "IF GT R1 = DM(I1, M2);"}) {
    const la::Item a = asm_at(t, 15);
    for (int c : {13, 14, 16}) {
      const la::Item x = asm_at(t, c);
      CHECK(x.ok && x.word == a.word && x.ins13 == a.ins13 && x.ins11 == a.ins11 && x.ins16 == a.ins16, "%s at %d", t, c);
    }
  }
  // A probe-only item (P1) has the ins16 sentinel.
  const la::Item p1 = la::assemble_statement("DM(0xC106) = ASTAT;", 0x9000, {}, {}, true, 16);
  CHECK(p1.ok && p1.probe && static_cast<int>(p1.ins16.op) == 255, "P1 ins16 sentinel");
}

// ------------------------------------------------------------------ decode
#ifdef LAB_ASM_V13_DECODE
static void decode_mode(const std::vector<Row>& rows) {
  for (const auto& r : rows) {
    if (r.word == "-") continue;
    const la::Item eq = asm_at(with_cond_text(r.text, "EQ"), 15), sz = asm16(r.text);
    const auto d = lab::v13::decode(eq.word);
    CHECK(d.error == lab::v13::Error::ok && d.instruction && *d.instruction == eq.ins13, "%s: EQ twin %s does not decode to ins13",
          r.id.c_str(), hex(eq.word).c_str());
    const auto ds = lab::v13::decode(sz.word);
    CHECK(ds.error != lab::v13::Error::ok && !ds.instruction, "%s: SZ word %s decodes in v0.13", r.id.c_str(), hex(sz.word).c_str());
  }
}
#endif

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "words";
  if (mode == "decode") {
#ifndef LAB_ASM_V13_DECODE
    std::printf("SKIP lab::v13::decode is not built on this branch\n");
    return 77;
#endif
  }
  if (argc < 3) {
    std::printf("usage: assembler_v16_test words|roundtrip|refuse|decode V16_SZ_WORDS.tsv [seed count]\n");
    return 2;
  }
  const std::vector<Row> rows = read_rows(argv[2]);
  const std::uint64_t seed = argc > 3 ? std::strtoull(argv[3], nullptr, 0) : 1616;
  const long count = argc > 4 ? std::strtol(argv[4], nullptr, 0) : 20000;
  if (mode == "words") {
    words_mode(rows);
  } else if (mode == "roundtrip") {
    roundtrip_mode(rows, seed, count);
  } else if (mode == "refuse") {
    refuse_mode(rows);
#ifdef LAB_ASM_V13_DECODE
  } else if (mode == "decode") {
    decode_mode(rows);
#endif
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
