// assembler.v17.*: contract v0.17 MODE1 writes (D-053, include/lab/DOMAIN_V17.md s.1-2, contract_v17.hpp) in the lab
// encoder (encode(lab::v17::Instruction)) and the text assembler (Options::contract = 17, lab-asm --contract 17).
//
//   assembler_v17_test words TSV           assembler/V17_MODE1_WORDS.tsv: every accepted row equals the word built here
//                                          from the TR fields, lab-asm's word and encode(Item::ins17); every negative
//                                          row is refused at 17 with its diagnostic; masks other than RND32 encode
//   assembler_v17_test refuse TSV          without 17 (default, 13..16, --probe-ext) every row is refused with the
//                                          unchanged pre-v0.17 diagnostic; at 17: DOMAIN_V17 s.2 masks, TGL/TST/XOR,
//                                          other SREGs, other MODE1 loads; delay slots and DO loop ends; encoder
//                                          field errors; contract values
//   assembler_v17_test roundtrip TSV [seed count]
//                                          seeded addresses / masks: text -> word -> TR fields -> Instruction ->
//                                          encode, all equal; every v0.16 statement gives the same word and views at
//                                          16 and 17 (ins17 = ins16); seeded encode(lab::v17) == encode(lab::v16)
//
// Expected words (TR rev 2.0 page renders, written out again here):
//   Type 14, p. A-63: 47-45 000 | 44-42 100 | G 41 (0 = DM) | D 40 (0 = read, 1 = write) | UREG 39-32 | ADDR 31-0
//   Type 18, p. A-72: 47-45 000 | 44-40 10100 | BOP 39-37 | 36 blank (0) | SREG 35-32 | DATA 31-0
//   BOP (p. A-19): 000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR.
//   UREG / SREG (pp. A-24..A-26, Table A-9): MODE1 = column 0111, row 1011: UREG 0x7B, SREG (4 bits) 0xB.
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <random>
#include <sstream>
#include <string>
#include <vector>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"

namespace la = lab::assembler;
using O17 = lab::v17::Op;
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

// ------------------------------------------------------------------ TR field builders
static u64 t14(bool pm, bool write, unsigned ureg, std::uint32_t addr) {
  return (u64{0b000} << 45) | (u64{0b100} << 42) | (u64{pm} << 41) | (u64{write} << 40) | (u64{ureg} << 32) | addr;
}
static u64 t18(unsigned bop, unsigned sreg, std::uint32_t data) {
  return (u64{0b000} << 45) | (u64{0b10100} << 40) | (u64{bop} << 37) | (u64{sreg} << 32) | data;
}
constexpr unsigned kUregMode1 = 0x7B, kSregMode1 = 0xB, kBopSet = 0, kBopClr = 1;

// Reads the TR fields back out of a v0.17 word (this lane's own reading of the two layouts; no decoder).
static bool fields_of(u64 w, lab::v17::Instruction& out) {
  out = lab::v17::Instruction{};
  if ((w >> 42) == 0b000100 && ((w >> 41) & 1) == 0 && ((w >> 40) & 1) == 0 && ((w >> 32) & 0xFF) == kUregMode1) {
    out.op = O17::mode1_load_abs;
    out.imm = static_cast<std::uint32_t>(w & 0xFFFFFFFFu);
    return true;
  }
  if ((w >> 40) == 0b00010100 && ((w >> 36) & 1) == 0 && ((w >> 32) & 0xF) == kSregMode1) {
    const unsigned bop = static_cast<unsigned>((w >> 37) & 7);
    if (bop != kBopSet && bop != kBopClr) return false;
    out.op = bop == kBopSet ? O17::bit_set_mode1 : O17::bit_clr_mode1;
    out.imm = static_cast<std::uint32_t>(w & 0xFFFFFFFFu);
    return true;
  }
  return false;
}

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

static la::Item asm_at(const std::string& text, int contract, bool probe = false) {
  return la::assemble_statement(text, 0x9000, {}, {}, probe, contract);
}
static la::Program prog17(const std::string& src, bool keep_going = true) {
  la::Options o;
  o.contract = 17;
  o.keep_going = keep_going;
  return la::assemble(src, o);
}

static lab::v17::Instruction ins(O17 op, std::uint32_t imm) {
  lab::v17::Instruction i{};
  i.op = op;
  i.imm = imm;
  return i;
}

// The expected word of a table row, from the TR fields.
static u64 tr_word(const Row& r, std::uint32_t value) {
  if (r.form == "mode1_load_abs") return t14(false, false, kUregMode1, value);
  return t18(r.form == "bit_set_mode1" ? kBopSet : kBopClr, kSregMode1, value);
}
static std::uint32_t row_value(const Row& r) {
  // The address / mask as written: the last number in the text.
  const std::size_t e = r.text.find_last_of("0123456789abcdefABCDEFxX");
  std::size_t b = e;
  while (b > 0 && std::isxdigit(static_cast<unsigned char>(r.text[b - 1])) != 0) --b;
  if (b >= 2 && (r.text[b - 1] == 'x' || r.text[b - 1] == 'X')) b -= 2;
  return static_cast<std::uint32_t>(std::strtoull(r.text.substr(b, e - b + 1).c_str(), nullptr, 0));
}

// ------------------------------------------------------------------ words
static void words_mode(const std::vector<Row>& rows) {
  int pos = 0, neg = 0;
  const std::map<std::string, std::string> diag = {
      {"neg_mask_1000", "the mask must be 0x10000 (DOMAIN_V17 s.2)"},
      {"neg_mask_0", "the mask must be 0x10000 (DOMAIN_V17 s.2)"},
      {"neg_mask_rnd_plus", "the mask must be 0x10000 (DOMAIN_V17 s.2)"},
      {"neg_tgl", "BIT TGL is outside contract v0.17"},
      {"neg_tst", "BIT TST is outside contract v0.17"},
      {"neg_xor", "BIT XOR is outside contract v0.17"},
      {"neg_mode2", "BIT SET MODE2 is outside contract v0.17"},
      {"neg_astat", "BIT CLR ASTAT is outside contract v0.17"},
      {"neg_if_bit", "BIT (Type 18) has no condition field"},
      {"neg_t15", "Type 15 load of MODE1 is outside contract v0.17"},
      {"neg_t3", "Type 3 load of MODE1 is outside contract v0.17"},
      {"neg_pm", "MODE1 = PM(...) is outside contract v0.17"},
      {"neg_if_load", "conditional MODE1 load is outside contract v0.17"},
      {"neg_t17", "MODE1 = 0x1234 ... is outside contract v0.17"},
      {"neg_reg", "MODE1 = R3 ... is outside contract v0.17"},
      {"neg_par", "MODE1 load with a parallel operation is outside contract v0.17"},
  };
  for (const auto& r : rows) {
    if (r.word == "-") {
      ++neg;
      const la::Item it = asm_at(r.text, 17);
      CHECK(!it.ok, "%s: negative row accepted at 17 (%s)", r.id.c_str(), hex(it.word).c_str());
      const auto d = diag.find(r.id);
      CHECK(d != diag.end(), "%s: no expected diagnostic", r.id.c_str());
      if (d != diag.end())
        CHECK(it.error.find(d->second) != std::string::npos, "%s: diagnostic '%s'", r.id.c_str(), it.error.c_str());
      // The mask rows are encodable: encode(v17) gives the TR word, only the text assembler refuses them.
      if (r.form != "-") {
        const std::uint32_t v = row_value(r);
        const O17 op = r.form == "bit_set_mode1" ? O17::bit_set_mode1 : O17::bit_clr_mode1;
        const la::Encoded e = la::encode(ins(op, v));
        CHECK(e.error == la::EncodeError::ok && *e.word == tr_word(r, v), "%s: encode(v17) %s", r.id.c_str(),
              e.word ? hex(*e.word).c_str() : e.reason.c_str());
      }
      continue;
    }
    ++pos;
    const std::uint32_t v = row_value(r);
    const u64 want = tr_word(r, v);
    const u64 table = std::strtoull(r.word.c_str(), nullptr, 16);
    CHECK(r.word.size() == 12 && table == want, "%s: table %s, TR fields %s", r.id.c_str(), r.word.c_str(), hex(want).c_str());
    const la::Item it = asm_at(r.text, 17);
    CHECK(it.ok && it.word == want, "%s: lab-asm %s (%s), want %s", r.id.c_str(), hex(it.word).c_str(), it.error.c_str(),
          hex(want).c_str());
    const O17 op = r.form == "mode1_load_abs" ? O17::mode1_load_abs
                   : r.form == "bit_set_mode1" ? O17::bit_set_mode1
                                               : O17::bit_clr_mode1;
    CHECK(it.ins17 == ins(op, v), "%s: ins17 op %s imm %x", r.id.c_str(), la::op_name(it.ins17.op), it.ins17.imm);
    const la::Encoded e = la::encode(it.ins17);
    CHECK(e.error == la::EncodeError::ok && *e.word == want, "%s: encode(ins17)", r.id.c_str());
    // Older views: op values that name no enumerator.
    CHECK(static_cast<int>(it.ins16.op) == 255 && static_cast<int>(it.ins13.op) == 255 &&
              static_cast<int>(it.ins11.op) == 255 && static_cast<int>(it.ins10.op) == 127 &&
              static_cast<int>(it.ins.op) == 63 && !it.probe,
          "%s: older views not sentinels", r.id.c_str());
  }
  CHECK(pos >= 8 && neg >= 16, "table: %d accepted, %d negative", pos, neg);
  // The three words the coordinator asked for, literally.
  CHECK(asm_at("MODE1 = DM(0xC000);", 17).word == 0x107b0000c000ull, "MODE1 = DM(0xC000)");
  CHECK(asm_at("BIT SET MODE1 0x00010000;", 17).word == 0x140b00010000ull, "BIT SET MODE1 RND32");
  CHECK(asm_at("BIT CLR MODE1 0x00010000;", 17).word == 0x142b00010000ull, "BIT CLR MODE1 RND32");
  // The v0.11 store of the same address differs only in D (bit 40).
  CHECK((asm_at("DM(0xC000) = MODE1;", 17).word ^ asm_at("MODE1 = DM(0xC000);", 17).word) == (u64{1} << 40), "load/store D bit");
  // Names.
  for (O17 op : {O17::mode1_load_abs, O17::bit_set_mode1, O17::bit_clr_mode1, O17::do_until, O17::mode1_store_abs, O17::nop}) {
    const auto back = la::op_from_name_v17(la::op_name(op));
    CHECK(back && *back == op, "name %s", la::op_name(op));
  }
  CHECK(std::string(la::op_name(O17::bit_clr_mode1)) == "bit_clr_mode1", "op_name");
  CHECK(!la::op_from_name_v13("bit_set_mode1") && !la::op_from_name_v17("bit_tgl_mode1"), "v13 names unchanged");
}

// ------------------------------------------------------------------ refuse
static void refuse_mode(const std::vector<Row>& rows) {
  // Below 17 the pre-v0.17 diagnostics, unchanged.
  const std::string load_diag =
      " = ... is not in the contract: loads into MODE1 (any type) are outside contract v0.11, which only stores MODE1 "
      "with DM(<addr32>) = MODE1 and DM(<data32>, Ia) = MODE1 (DOMAIN_V11 s.1)";
  for (const auto& r : rows) {
    const bool bit = r.text.rfind("BIT", 0) == 0 || r.text.rfind("bit", 0) == 0;
    const bool load = r.text.rfind("MODE1 =", 0) == 0;
    for (int c : {13, 14, 15, 16}) {
      for (bool probe : {false, true}) {
        const la::Item it = asm_at(r.text, c, probe);
        CHECK(!it.ok, "%s accepted at %d", r.id.c_str(), c);
        if (bit) CHECK(it.error == std::string(r.text.substr(0, 3)) + " is outside the contract", "%s at %d: '%s'", r.id.c_str(), c, it.error.c_str());
        if (load && r.id != "neg_par") CHECK(it.error == "MODE1" + load_diag, "%s at %d: '%s'", r.id.c_str(), c, it.error.c_str());
        // The v0.16 parse at 17 for a non-v0.17 statement is the same parse; at 16 the refusal equals the default's.
        const la::Item d = asm_at(r.text, 15, probe);
        CHECK(d.error == it.error, "%s: diagnostic at %d differs from default", r.id.c_str(), c);
      }
    }
  }
  // Seeded masks: every mask other than 0x10000 refused at 17 (text), encodable (encoder).
  std::mt19937 rng(1717);
  for (int k = 0; k < 2000; ++k) {
    std::uint32_t m = static_cast<std::uint32_t>(rng());
    if (k < 32) m = 1u << k;
    if (m == lab::v17::mode1_rnd32) continue;
    char t[64];
    std::snprintf(t, sizeof t, "BIT %s MODE1 0x%X;", (k & 1) ? "CLR" : "SET", m);
    const la::Item it = asm_at(t, 17);
    CHECK(!it.ok && it.error.find("DOMAIN_V17 s.2") != std::string::npos, "%s: %s", t, it.ok ? "accepted" : it.error.c_str());
    const la::Encoded e = la::encode(ins((k & 1) ? O17::bit_clr_mode1 : O17::bit_set_mode1, m));
    CHECK(e.error == la::EncodeError::ok && *e.word == t18((k & 1) ? kBopClr : kBopSet, kSregMode1, m), "encode mask %x", m);
  }
  // Other malformed BIT / MODE1 statements at 17.
  for (const char* t : {"BIT;", "BIT SET;", "BIT SET MODE1;", "BIT SET MODE1 _sym;", "BIT SET MODE1 -1;",
                        "BIT SET MODE1 0x100000000;", "BIT SET R0 0x10000;", "BIT SET MODE1 0x10000, R1 = R2 + R3;",
                        "BIT SET MODE1 0x10000 0x1;", "BIT FOO MODE1 0x10000;", "IF NOT SZ BIT SET MODE1 0x10000;",
                        "MODE1 =;", "MODE1 = DM(0x100000000);", "MODE1 = DM(-1);", "MODE1 = DM(0xC000) + 1;",
                        "MODE1 = DM(I0, 3);", "MODE1 = DM(M0, I0);", "IF SZ MODE1 = DM(0xC000);", "MODE1 = USTAT1;",
                        "MODE1 = DM(0xC000), DM(I0, M0) = R1;"}) {
    const la::Item it = asm_at(t, 17);
    CHECK(!it.ok && !it.error.empty(), "%s accepted at 17 (%s)", t, hex(it.word).c_str());
  }
  // Placement (DOMAIN_V17 s.1): delay slots of a (DB) branch and the end of a DO loop are refused where visible.
  struct P { const char* src; int bad_line; const char* why; };
  const P places[] = {
      {"JUMP (PC, 5) (DB);\nBIT SET MODE1 0x10000;\nNOP;\n", 2, "delay slot 1"},
      {"JUMP (PC, 5) (DB);\nNOP;\nBIT CLR MODE1 0x10000;\n", 3, "delay slot 2"},
      {"CALL (PC, 5) (DB);\nMODE1 = DM(0xC000);\nNOP;\n", 2, "delay slot 1"},
      {"RTS (DB);\nNOP;\nMODE1 = DM(0xC000);\n", 3, "delay slot 2"},
      {"IF EQ JUMP 0x9100 (DB);\nNOP;\nBIT SET MODE1 0x10000;\n", 3, "delay slot 2"},
      {"IF SZ RTS (DB);\nBIT SET MODE1 0x10000;\nNOP;\n", 2, "delay slot 1"},
      {"LCNTR = 4, DO e UNTIL LCE;\nNOP;\ne: BIT SET MODE1 0x10000;\n", 3, "last instruction of a DO loop"},
      {"LCNTR = R3, DO e UNTIL LCE;\nR1 = R1 + R2;\ne: MODE1 = DM(0xC000);\n", 3, "last instruction of a DO loop"},
      {"LCNTR = 4, DO (PC, 2) UNTIL LCE;\nNOP;\nBIT CLR MODE1 0x10000;\n", 3, "last instruction of a DO loop"},
      {"DO e UNTIL EQ;\nNOP;\nNOP;\ne: BIT CLR MODE1 0x10000;\n", 4, "last instruction of a DO loop"},
      {"LCNTR = 2, DO o UNTIL LCE;\nLCNTR = 2, DO i UNTIL LCE;\nNOP;\ni: NOP;\no: MODE1 = DM(0xC000);\n", 5, "last instruction"},
  };
  for (const auto& p : places) {
    const la::Program g = prog17(p.src);
    CHECK(g.errors.size() == 1 && g.errors[0].line == p.bad_line && g.errors[0].message.find(p.why) != std::string::npos,
          "placement %s: %zu errors%s%s", p.src, g.errors.size(), g.errors.empty() ? "" : " first: ",
          g.errors.empty() ? "" : g.errors[0].message.c_str());
    if (g.items.size() >= static_cast<std::size_t>(p.bad_line))
      CHECK(!g.items[static_cast<std::size_t>(p.bad_line) - 1].ok, "placement item still ok");
    CHECK(prog17(p.src, false).items.empty(), "placement without keep_going leaves items");
  }
  // Accepted placements: after the slots, before the loop end, after a non-delayed branch, outside the loop.
  for (const char* src : {"JUMP (PC, 5) (DB);\nNOP;\nNOP;\nBIT SET MODE1 0x10000;\n",
                          "JUMP (PC, 5);\nBIT SET MODE1 0x10000;\n",
                          "RTS;\nMODE1 = DM(0xC000);\n",
                          "LCNTR = 4, DO e UNTIL LCE;\nBIT SET MODE1 0x10000;\nNOP;\ne: NOP;\nBIT CLR MODE1 0x10000;\n",
                          "BIT SET MODE1 0x10000;\nLCNTR = 4, DO e UNTIL LCE;\nNOP;\ne: NOP;\nMODE1 = DM(0xC000);\n"}) {
    const la::Program g = prog17(src);
    CHECK(g.ok(), "placement accepted: %s: %s", src, g.errors.empty() ? "" : g.errors[0].message.c_str());
  }
  // assemble_statement sees one statement: no placement check (the machine refuses, DOMAIN_V17 s.1).
  CHECK(asm_at("BIT SET MODE1 0x10000;", 17).ok, "assemble_statement");
  // Encoder field errors.
  {
    lab::v17::Instruction i = ins(O17::bit_set_mode1, 0x10000);
    i.cond = lab::v17::Cond::eq;
    CHECK(la::encode(i).error == la::EncodeError::bad_cond, "cond eq");
    i.cond = lab::v17::Cond::sz;
    CHECK(la::encode(i).error == la::EncodeError::bad_cond, "cond sz");
    i = ins(O17::mode1_load_abs, 0xC000);
    i.cop = O17::add_i32;
    CHECK(la::encode(i).error == la::EncodeError::bad_cop, "cop");
    for (int f = 0; f < 12; ++f) {
      i = ins(f % 3 == 0 ? O17::mode1_load_abs : f % 3 == 1 ? O17::bit_set_mode1 : O17::bit_clr_mode1, 0x10000);
      switch (f) {
        case 0: i.rn = 1; break;
        case 1: i.rx = 2; break;
        case 2: i.ry = 3; break;
        case 3: i.ireg = 1; break;
        case 4: i.delayed = true; break;
        case 5: i.ra = 1; break;
        case 6: i.rs = 1; break;
        case 7: i.rxa = 1; break;
        case 8: i.else_compute = true; break;
        case 9: i.count = 1; break;
        case 10: i.mreg = 1; break;
        default: i.dag = lab::v17::Dag::i; break;
      }
      CHECK(la::encode(i).error == la::EncodeError::bad_field, "field %d", f);
    }
    lab::v17::Instruction r{};
    r.op = O17::rts;
    r.cop = O17::bit_set_mode1;
    CHECK(la::encode(r).error == la::EncodeError::bad_cop, "v17 op as a cop");
    r.cop = O17::mode1_load_abs;
    CHECK(la::encode(r).error == la::EncodeError::bad_cop, "v17 op as a cop");
    r = lab::v17::Instruction{};
    r.op = static_cast<O17>(static_cast<int>(O17::bit_clr_mode1) + 1);
    CHECK(la::encode(r).error == la::EncodeError::bad_op, "op out of range");
    r.op = static_cast<O17>(-1);
    CHECK(la::encode(r).error == la::EncodeError::bad_op, "op -1");
  }
  // Contract values.
  for (int c : {0, 12, 18, 160}) {
    la::Options o;
    o.contract = c;
    const la::Program p = la::assemble("R5 = PASS R6;\n", o);
    CHECK(!p.ok() && p.items.empty(), "contract %d accepted", c);
    CHECK(!asm_at("R5 = PASS R6;", c).ok, "assemble_statement contract %d accepted", c);
  }
  // A probe-only item (P1) has the ins17 sentinel; P1 works at 17.
  const la::Item p1 = asm_at("DM(0xC106) = ASTAT;", 17, true);
  CHECK(p1.ok && p1.probe && static_cast<int>(p1.ins17.op) == 255, "P1 at 17");
}

// ------------------------------------------------------------------ roundtrip
static lab::v17::Instruction v17_of(const lab::v16::Instruction& i) {
  lab::v17::Instruction r{};
  r.op = static_cast<O17>(static_cast<int>(i.op));
  r.cond = i.cond; r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya;
  r.cop = static_cast<O17>(static_cast<int>(i.cop));
  r.else_compute = i.else_compute; r.count = i.count; r.mreg = i.mreg; r.dag = i.dag;
  return r;
}

static void roundtrip_mode(const std::vector<Row>& rows, unsigned seed, long count) {
  std::mt19937 rng(seed);
  // Text -> word -> fields -> Instruction -> encode, for seeded addresses (and the two RND32 BIT forms).
  for (long k = 0; k < count; ++k) {
    std::uint32_t a = static_cast<std::uint32_t>(rng());
    if (k < 33) a = k == 32 ? 0xFFFFFFFFu : (1u << k);
    char t[64];
    std::snprintf(t, sizeof t, (k & 1) ? "MODE1 = DM(0x%X);" : "mode1 = dm(%u);", a);
    const la::Item it = asm_at(t, 17);
    CHECK(it.ok && it.word == t14(false, false, kUregMode1, a), "%s: %s", t, it.ok ? hex(it.word).c_str() : it.error.c_str());
    lab::v17::Instruction f;
    CHECK(fields_of(it.word, f) && f == it.ins17 && f == ins(O17::mode1_load_abs, a), "%s: fields", t);
    const la::Encoded e = la::encode(f);
    CHECK(e.error == la::EncodeError::ok && *e.word == it.word, "%s: re-encode", t);
    // Any mask through the encoder and back.
    const std::uint32_t m = static_cast<std::uint32_t>(rng());
    const O17 op = (k & 2) ? O17::bit_clr_mode1 : O17::bit_set_mode1;
    const la::Encoded b = la::encode(ins(op, m));
    lab::v17::Instruction g;
    CHECK(b.error == la::EncodeError::ok && fields_of(*b.word, g) && g == ins(op, m), "mask %x roundtrip", m);
  }
  for (const char* t : {"BIT SET MODE1 0x10000;", "BIT CLR MODE1 0x10000;"}) {
    const la::Item it = asm_at(t, 17);
    lab::v17::Instruction f;
    CHECK(it.ok && fields_of(it.word, f) && f == it.ins17, "%s: fields", t);
  }
  // Symbolic DM address: an abs32 fixup like the v0.11 store (link value and lab.obj.v1 type 3).
  {
    la::Frame fr;
    fr.externs["_save"] = 0xC010;
    const la::Item it = la::assemble_statement("MODE1 = DM(_save + 2);", 0x9000, {}, fr, false, 17);
    CHECK(it.ok && it.word == t14(false, false, kUregMode1, 0xC012) && it.ins17.imm == 0xC012, "symbolic load %s", it.error.c_str());
    la::Options o;
    o.contract = 17;
    o.frame.relocatable = true;
    const la::Program p = la::assemble(
        ".SEGMENT /PM seg_sync;\n.GLOBAL m_sync;\n.EXTERN _save;\nm_sync: DM(_save) = MODE1;\nBIT SET MODE1 0x10000;\nNOP;\n"
        "MODE1 = DM(_save - 1);\nRTS;\n.ENDSEG;\n",
        o);
    const auto rs = la::object_relocs(p);
    CHECK(p.ok() && rs.size() == 2 && rs[1].word == 3 && rs[1].type == 3 && rs[1].symbol == "_save" && rs[1].addend == -1 &&
              p.items[3].word == t14(false, false, kUregMode1, 0xFFFFFFFFu),
          "relocatable MODE1 load (%zu relocs)", rs.size());
  }
  // Every accepted v0.16 statement (the V16 SZ table texts and a spread of older forms) is the same at 16 and 17.
  std::vector<std::string> texts = {"R5 = PASS R6;", "IF TRUE JUMP (PC, 4);", "RTS;", "IF GT R1 = DM(I1, M2);",
                                    "IF SZ R5 = PASS R6;", "IF NOT SZ RTS (DB);", "DM(0xC000) = MODE1;",
                                    "DM(0x3, I2) = MODE1;", "R1 = DM(0xC000);", "I3 = DM(0xC001);", "MODIFY (I1, M2);",
                                    "F0 = F1 * F5, F12 = F9 + F13;", "R3 = FEXT R1 BY 8:4;", "NOP;", "R0 = 0x10000;",
                                    "JUMP (PC, 3) (DB);", "CALL 0x9100;", "DM(I0, M1) = R4;", "R2 = DM(-3, I4);"};
  (void)rows;
  int same = 0;
  for (const auto& t : texts) {
    const la::Item a = asm_at(t, 16), b = asm_at(t, 17);
    CHECK(a.ok && b.ok && a.word == b.word && a.ins16 == b.ins16 && a.ins13 == b.ins13 && a.ins11 == b.ins11 &&
              b.ins17 == v17_of(b.ins16),
          "%s: 16 vs 17", t.c_str());
    const la::Encoded e = la::encode(b.ins17);
    CHECK(e.error == la::EncodeError::ok && *e.word == b.word, "%s: encode(ins17)", t.c_str());
    ++same;
  }
  // Seeded encode(lab::v17) == encode(lab::v16) over random v0.16 instructions (valid and invalid).
  std::vector<lab::v16::Instruction> valid;
  for (const auto& t : texts) valid.push_back(asm_at(t, 16).ins16);
  long agree = 0;
  for (long k = 0; k < count; ++k) {
    auto R = [&](unsigned n) { return static_cast<unsigned>(rng() % n); };
    const unsigned n_ops = static_cast<unsigned>(O17::do_until) + 1;
    lab::v16::Instruction i{};
    i.op = static_cast<lab::v16::Op>(R(n_ops));
    i.cond = static_cast<lab::v16::Cond>(R(9));
    i.rn = R(17); i.rx = R(16); i.ry = R(16); i.ireg = R(9);
    i.imm = R(2) ? static_cast<std::uint32_t>(rng()) : R(64);
    i.delayed = R(4) == 0;
    i.ra = R(16); i.rs = R(16); i.rxa = R(4); i.rya = R(4);
    i.cop = R(3) ? lab::v16::Op::nop : static_cast<lab::v16::Op>(R(n_ops));
    i.else_compute = R(5) == 0;
    i.count = R(3) ? 0u : R(0x10000);
    i.mreg = R(9);
    i.dag = static_cast<lab::v16::Dag>(R(5));
    if (R(2)) {  // sparser variant: most fields default
      lab::v16::Instruction s{};
      s.op = i.op; s.cond = R(2) ? lab::v16::Cond::always : i.cond; s.rn = i.rn % 16; s.rx = i.rx; s.ry = i.ry;
      s.imm = i.imm; s.cop = i.cop;
      i = s;
    }
    if (R(3) == 0) {  // a valid v0.16 instruction with one field changed
      i = valid[R(static_cast<unsigned>(valid.size()))];
      switch (R(4)) {
        case 0: i.imm = static_cast<std::uint32_t>(rng()); break;
        case 1: i.rn = R(16); break;
        case 2: i.cond = static_cast<lab::v16::Cond>(R(9)); break;
        default: break;
      }
    }
    const la::Encoded a = la::encode(i), b = la::encode(v17_of(i));
    CHECK(a.error == b.error && a.word == b.word, "seed %u k %ld: v16 %s v17 %s", seed, k, la::to_string(a.error),
          la::to_string(b.error));
    agree += a.error == la::EncodeError::ok;
  }
  std::printf("roundtrip: %ld seeded MODE1 loads / masks, %d statements 16 == 17, %ld seeded v16 == v17 (%ld encodable)\n",
              count, same, count, agree);
}

int main(int argc, char** argv) {
  if (argc < 3) {
    std::printf("usage: assembler_v17_test words|refuse|roundtrip TSV [seed count]\n");
    return 2;
  }
  const std::string mode = argv[1];
  const auto rows = read_rows(argv[2]);
  if (mode == "words") {
    words_mode(rows);
  } else if (mode == "refuse") {
    refuse_mode(rows);
  } else if (mode == "roundtrip") {
    const unsigned seed = argc > 3 ? static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10)) : 1717u;
    const long count = argc > 4 ? std::strtol(argv[4], nullptr, 10) : 20000;
    roundtrip_mode(rows, seed, count);
  } else {
    std::printf("unknown mode %s\n", mode.c_str());
    return 2;
  }
  std::printf("%s: %ld checks, %d failures\n", mode.c_str(), checks, failures);
  return failures ? 1 : 0;
}
