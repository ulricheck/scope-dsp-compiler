// SHARC Lab assembler lane (D-028): text assembler. Syntax from the TR instruction pages
// (Appendix A/B) restricted to contract v0.3-v0.10; spellings as used by the V-kernel listings,
// sharc-kc and the g21k corpora. Every rejection carries a diagnostic (assembler/ENCODING.md).
#include "lab_assembler/assemble.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>

#include "lab_assembler/encode.hpp"

namespace lab::assembler {
namespace {

// The parser works on contract v0.11 instructions (v0.10 plus the MODE1 stores, D-033); Item::ins10
// and Item::ins are projections.
using lab::v11::Cond;
using lab::v11::Dag;
using lab::v11::Instruction;
using lab::v11::Op;

bool is_shift_imm(Op op) {
  return static_cast<int>(op) >= static_cast<int>(Op::lshift_i) && static_cast<int>(op) <= static_cast<int>(Op::fext_se_i);
}

struct AsmError : std::runtime_error {
  using std::runtime_error::runtime_error;
};
[[noreturn]] void fail(const std::string& m) { throw AsmError(m); }

std::string upper(std::string_view s) {
  std::string r(s);
  for (auto& c : r) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
  return r;
}

// ---------------------------------------------------------------- lexer
struct Tok {
  enum Kind { ident, num, flt, punct, str } kind = punct;
  std::string up;    // upper-cased spelling (punct: the character)
  std::string raw;   // original spelling
  std::uint64_t val = 0;
  bool big = false;  // integer literal does not fit in 40 bits
  std::size_t begin = 0;
  int line = 0;
};

bool ident_start(char c) { return std::isalpha(static_cast<unsigned char>(c)) || c == '_'; }
bool ident_char(char c) { return std::isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '$'; }

std::vector<Tok> lex(std::string_view s, int line0) {
  std::vector<Tok> out;
  int line = line0;
  std::size_t i = 0;
  while (i < s.size()) {
    const char c = s[i];
    if (c == '\n') { ++line; ++i; continue; }
    if (std::isspace(static_cast<unsigned char>(c))) { ++i; continue; }
    Tok t;
    t.begin = i;
    t.line = line;
    if (ident_start(c) || (c == '.' && i + 1 < s.size() && ident_start(s[i + 1]))) {
      std::size_t j = i + 1;
      while (j < s.size() && ident_char(s[j])) ++j;
      t.kind = Tok::ident;
      t.raw = std::string(s.substr(i, j - i));
      t.up = upper(t.raw);
      i = j;
    } else if (std::isdigit(static_cast<unsigned char>(c))) {
      std::size_t j = i;
      bool hex = (c == '0' && i + 1 < s.size() && (s[i + 1] == 'x' || s[i + 1] == 'X'));
      if (hex) {
        j = i + 2;
        const std::size_t d0 = j;
        while (j < s.size() && std::isxdigit(static_cast<unsigned char>(s[j]))) ++j;
        if (j == d0) fail("malformed hex literal");
        t.kind = Tok::num;
        for (std::size_t k = d0; k < j; ++k) {
          const char h = s[k];
          const unsigned d = std::isdigit(static_cast<unsigned char>(h)) ? unsigned(h - '0') : unsigned(std::toupper(static_cast<unsigned char>(h)) - 'A' + 10);
          if (t.val >> 40) t.big = true; else t.val = t.val * 16 + d;
        }
      } else {
        while (j < s.size() && std::isdigit(static_cast<unsigned char>(s[j]))) ++j;
        bool is_float = false;
        if (j < s.size() && s[j] == '.') {
          is_float = true;
          ++j;
          while (j < s.size() && std::isdigit(static_cast<unsigned char>(s[j]))) ++j;
        }
        if (j < s.size() && (s[j] == 'e' || s[j] == 'E')) {
          std::size_t k = j + 1;
          if (k < s.size() && (s[k] == '+' || s[k] == '-')) ++k;
          if (k < s.size() && std::isdigit(static_cast<unsigned char>(s[k]))) {
            is_float = true;
            j = k;
            while (j < s.size() && std::isdigit(static_cast<unsigned char>(s[j]))) ++j;
          }
        }
        if (is_float) {
          t.kind = Tok::flt;
        } else {
          t.kind = Tok::num;
          for (std::size_t k = i; k < j; ++k) {
            if (t.val >> 40) t.big = true; else t.val = t.val * 10 + unsigned(s[k] - '0');
          }
        }
      }
      if (j < s.size() && ident_char(s[j])) fail("malformed number '" + std::string(s.substr(i, j + 1 - i)) + "'");
      t.raw = std::string(s.substr(i, j - i));
      t.up = upper(t.raw);
      i = j;
    } else if (c == '"') {
      std::size_t j = s.find('"', i + 1);
      if (j == std::string_view::npos) fail("unterminated string");
      t.kind = Tok::str;
      t.raw = std::string(s.substr(i, j + 1 - i));
      t.up = t.raw;
      i = j + 1;
    } else if (std::string_view("(),=+-*/:").find(c) != std::string_view::npos) {
      t.kind = Tok::punct;
      t.raw = t.up = std::string(1, c);
      ++i;
    } else {
      fail(std::string("unexpected character '") + c + "'");
    }
    out.push_back(std::move(t));
  }
  return out;
}

// ---------------------------------------------------------------- names
struct Reg { char p = 'R'; unsigned n = 0; };

const std::set<std::string>& other_uregs() {
  static const std::set<std::string> s = [] {
    std::set<std::string> r = {"PC", "PCSTK", "PCSTKP", "FADDR", "DADDR", "LADDR", "CURLCNTR", "LCNTR",
                               "MODE1", "MODE2", "IRPTL", "IMASK", "IMASKP", "ASTAT", "STKY", "USTAT1",
                               "USTAT2", "PX", "PX1", "PX2", "TPERIOD", "TCOUNT", "MR", "MRF", "MRB",
                               "MR0F", "MR1F", "MR2F", "MR0B", "MR1B", "MR2B"};
    for (const char* b : {"I", "M", "L", "B"})
      for (int k = 0; k < 16; ++k) r.insert(std::string(b) + std::to_string(k));
    return r;
  }();
  return s;
}

const std::set<std::string>& keywords() {
  static const std::set<std::string> s = {
      "IF", "ELSE", "JUMP", "CALL", "RTS", "RTI", "DO", "UNTIL", "LCE", "FOREVER", "TRUE", "NOT", "NOP",
      "DM", "PM", "COMP", "PASS", "ABS", "MIN", "MAX", "CLIP", "BY", "AND", "OR", "XOR", "FIX", "TRUNC",
      "FLOAT", "CI", "DB", "LA", "LR", "EQ", "NE", "LT", "GE", "LE", "GT", "AC", "AV", "MV", "MS", "SV",
      "SZ", "TF", "BM", "NBM", "IDLE", "IDLE16", "RFRAME", "CJUMP", "MODIFY", "BITREV", "PUSH", "POP",
      "BIT", "RND", "SCALB", "MANT", "LOGB", "RECIPS", "RSQRTS", "COPYSIGN", "LSHIFT", "ASHIFT", "ROT",
      "BSET", "BCLR", "BTGL", "BTST", "FEXT", "FDEP", "EXP", "LEFTZ", "LEFTO", "FPACK", "FUNPACK", "SAT",
      "EMUIDLE", "FLUSH", "CACHE", "SSFR"};
  return s;
}

// R0-R15 / F0-F15; std::nullopt if the token is not of the form [RF]<digits>.
std::optional<Reg> dreg_of(const Tok& t) {
  if (t.kind != Tok::ident || t.up.size() < 2 || (t.up[0] != 'R' && t.up[0] != 'F')) return std::nullopt;
  for (std::size_t k = 1; k < t.up.size(); ++k)
    if (!std::isdigit(static_cast<unsigned char>(t.up[k]))) return std::nullopt;
  if (t.up.size() > 3) fail("no register " + t.raw + " (TR Table A-9: R0-R15 / F0-F15)");
  const unsigned n = unsigned(std::stoul(t.up.substr(1)));
  if (n > 15) fail("no register " + t.raw + " (TR Table A-9: R0-R15 / F0-F15)");
  return Reg{t.up[0], n};
}

bool is_symbol(const Tok& t) {
  return t.kind == Tok::ident && t.up[0] != '.' && !dreg_of(t) && !other_uregs().count(t.up) && !keywords().count(t.up);
}

const std::set<std::string>& unsupported_compute_words() {
  static const std::set<std::string> s = {"RND", "SCALB", "MANT", "LOGB", "RECIPS", "RSQRTS", "LSHIFT", "ASHIFT",
                                          "ROT", "BSET", "BCLR", "BTGL", "BTST", "FEXT", "FDEP", "EXP", "LEFTZ",
                                          "LEFTO", "FPACK", "FUNPACK", "SAT"};
  return s;
}

// ---------------------------------------------------------------- parser helpers
struct Cursor {
  const std::vector<Tok>& t;
  std::size_t p = 0;
  explicit Cursor(const std::vector<Tok>& toks) : t(toks) {}
  bool end() const { return p >= t.size(); }
  const Tok& peek(std::size_t k = 0) const {
    static const Tok none{};
    return (p + k < t.size()) ? t[p + k] : none;
  }
  bool is(const char* up, std::size_t k = 0) const { return p + k < t.size() && t[p + k].up == up; }
  bool accept(const char* up) {
    if (is(up)) { ++p; return true; }
    return false;
  }
  void expect(const char* up, const char* what) {
    if (!accept(up)) fail(std::string("expected ") + what + (end() ? " at end of clause" : " before '" + peek().raw + "'"));
  }
  const Tok& next() {
    if (end()) fail("unexpected end of statement");
    return t[p++];
  }
  void expect_end(const char* ctx) {
    if (!end()) fail(std::string("unexpected '") + peek().raw + "' " + ctx);
  }
};

std::vector<std::vector<Tok>> split_clauses(const std::vector<Tok>& toks, std::size_t from) {
  std::vector<std::vector<Tok>> out(1);
  int depth = 0;
  for (std::size_t i = from; i < toks.size(); ++i) {
    const Tok& t = toks[i];
    if (t.up == "(") ++depth;
    if (t.up == ")") --depth;
    if (depth < 0) fail("unbalanced ')'");
    if (t.up == "," && depth == 0) { out.emplace_back(); continue; }
    out.back().push_back(t);
  }
  if (depth != 0) fail("unbalanced '('");
  for (const auto& c : out)
    if (c.empty()) fail("empty clause (stray ',')");
  return out;
}

// A data register operand; diagnoses immediates and other universal registers.
Reg operand(Cursor& c, const char* what) {
  const Tok& t = c.next();
  if (auto r = dreg_of(t)) return *r;
  if (t.kind == Tok::num || t.kind == Tok::flt || t.up == "-")
    fail(std::string("immediate ") + what + " is not supported (operands must be R0-R15/F0-F15)");
  if (other_uregs().count(t.up)) fail(std::string(what) + " " + t.raw + " is not in the contract (only R0-R15/F0-F15)");
  fail(std::string("expected a register for ") + what + ", got '" + t.raw + "'");
}

// Signed integer literal: [+|-] number. Returns nullopt if the cursor is not at a literal.
std::optional<std::int64_t> int_literal(Cursor& c) {
  std::size_t save = c.p;
  bool neg = false;
  if (c.is("-") || c.is("+")) { neg = c.peek().up == "-"; ++c.p; }
  if (c.peek().kind != Tok::num) { c.p = save; return std::nullopt; }
  const Tok& t = c.next();
  if (t.big) fail("integer literal " + t.raw + " is too large");
  const auto v = static_cast<std::int64_t>(t.val);
  return neg ? -v : v;
}

std::string hexs(std::int64_t v) {
  char b[32];
  std::snprintf(b, sizeof b, "%s0x%llX", v < 0 ? "-" : "", static_cast<unsigned long long>(v < 0 ? -v : v));
  return b;
}

// A relocatable operand `symbol`, `symbol + k` or `symbol - k` (k a non-negative integer literal;
// MODULE-PACKAGING.md s.3). A symbol difference, a second constant or `k + symbol` is rejected.
struct SymRef {
  std::string symbol;
  std::int64_t addend = 0;
};

std::optional<SymRef> sym_expr(Cursor& c) {
  if (!is_symbol(c.peek())) return std::nullopt;
  SymRef r{c.next().raw, 0};
  if (c.is("+") || c.is("-")) {
    const bool neg = c.next().up == "-";
    const Tok& k = c.peek();
    if (is_symbol(k))
      fail("symbol expression " + r.symbol + (neg ? " - " : " + ") + k.raw +
           " is not relocatable (only symbol + k / symbol - k with a constant k; MODULE-PACKAGING.md s.3)");
    if (k.kind != Tok::num) fail("expected a constant after " + r.symbol + (neg ? " -" : " +") + " (symbol + k / symbol - k)");
    c.next();
    if (k.big || k.val > 0xFFFFFFFFull) fail("constant " + k.raw + " after " + r.symbol + " does not fit in 32 bits");
    r.addend = neg ? -static_cast<std::int64_t>(k.val) : static_cast<std::int64_t>(k.val);
    if (c.is("+") || c.is("-")) fail("only one constant is allowed after a symbol (symbol + k / symbol - k)");
  }
  return r;
}

// ---------------------------------------------------------------- compute terms
enum class TK { mul, add, sub, add_ci, sub_ci, pass, not_, abs, neg, min, max, clip, and_, or_, xor_, fix, trunc, flt, comp,
                shift };

// Shifter term (contract v0.10, TR Table B-6). `sh` indexes the ops in lab::v10::Op order from
// lshift_r (0) to fext_se_r (14); the Type 6 op is the same index from lshift_i.
struct Shift {
  int sh = 0;
  bool imm = false;        // BY <data8> or BY <bit6>:<len6> (Type 6); otherwise BY Ry
  std::uint32_t field = 0; // raw 12-bit {DATAEX, DATA} for Type 6
  Reg z{};                 // the Rn on the right of an OR form
  bool orform = false;
};

struct Term {
  TK k = TK::add;
  Reg d{}, x{}, y{};
  bool has_d = true, has_y = false;
  std::string mod;  // multiplier modifier, upper case, without parentheses
  std::string name; // spelling for diagnostics
  Shift s{};
};

const std::set<std::string>& shifter_words() {
  static const std::set<std::string> s = {"LSHIFT", "ASHIFT", "ROT", "BCLR", "BSET", "BTGL", "BTST", "FDEP", "FEXT"};
  return s;
}
const std::set<std::string>& excluded_shifter_words() {
  static const std::set<std::string> s = {"EXP", "LEFTZ", "LEFTO", "FPACK", "FUNPACK"};
  return s;
}

// Parses "<W> Rx BY Ry|<data8>|<bit6>:<len6> [(SE)]" with the cursor at W (TR Table B-6, pp. B-63/B-64).
void parse_shift(Cursor& c, Term& t, bool orform) {
  const Tok& wt = c.next();
  const std::string w = wt.up;
  const bool field = (w == "FDEP" || w == "FEXT");
  t.k = TK::shift;
  t.name = (orform ? "OR " : "") + w;
  t.s.orform = orform;
  t.x = operand(c, "x operand");
  if (c.end()) fail(w + " needs 'BY Ry' or an immediate operand (TR Table B-6)");
  c.expect("BY", ("BY after " + w + " Rx").c_str());
  if (c.end()) fail("missing operand after BY");
  if (dreg_of(c.peek())) {
    t.y = *dreg_of(c.next());
    t.has_y = true;
  } else if (auto v = int_literal(c)) {
    t.s.imm = true;
    if (c.accept(":")) {
      auto len = int_literal(c);
      if (!len) fail("expected <len6> after ':' in BY <bit6>:<len6>");
      if (!field) fail(w + " takes BY Ry or BY <data8>; <bit6>:<len6> is the FDEP/FEXT operand (TR Table B-6)");
      if (*v < 0 || *v > 63 || *len < 0 || *len > 63)
        fail("BY " + std::to_string(*v) + ":" + std::to_string(*len) +
             ": bit6 and len6 must be in 0..63 (6-bit fields of the 12-bit immediate, TR p. A-40)");
      t.s.field = static_cast<std::uint32_t>(*v) | (static_cast<std::uint32_t>(*len) << 6);
    } else {
      if (field) fail(w + " takes BY Ry or BY <bit6>:<len6>, not a single immediate (TR Table B-6)");
      if (*v < -128 || *v > 127) fail("BY " + std::to_string(*v) + ": <data8> must be in -128..127 (TR p. B-65; 8-bit DATA, TR p. A-40)");
      // DATAEX (imm[11:8]) = sign extension of DATA[7] (DOMAIN_V10 s.1).
      t.s.field = (static_cast<std::uint32_t>(*v) & 0xFFu) | (*v < 0 ? 0xF00u : 0u);
    }
  } else {
    const Tok& b = c.peek();
    if (other_uregs().count(b.up)) fail("BY " + b.raw + ": the shifter y operand is R0-R15 or an immediate");
    fail("expected Ry or an immediate after BY, got '" + b.raw + "'");
  }
  bool se = false;
  if (c.is("(")) {
    c.next();
    const Tok& m = c.next();
    if (m.up == "SE") {
      if (!field) fail("(SE) applies to FDEP and FEXT only (TR Table B-6)");
      se = true;
    } else if (m.up == "EX") {
      fail("(EX) belongs to EXP, which is outside contract v0.10 (DOMAIN_V10 s.1)");
    } else {
      fail("unknown shifter modifier '(" + m.raw + ")'");
    }
    c.expect(")", "')' after (SE");
  }
  if (c.is(",")) fail("internal: clause not split");
  c.expect_end(("after " + w + " Rx BY ...").c_str());
  int sh = 0;
  if (w == "LSHIFT") sh = orform ? 3 : 0;
  else if (w == "ASHIFT") sh = orform ? 4 : 1;
  else if (w == "ROT") sh = 2;
  else if (w == "BCLR") sh = 5;
  else if (w == "BSET") sh = 6;
  else if (w == "BTGL") sh = 7;
  else if (w == "BTST") sh = 8;
  else if (w == "FDEP") sh = orform ? (se ? 12 : 11) : (se ? 10 : 9);
  else sh = se ? 14 : 13;  // FEXT
  t.s.sh = sh;
}

Term parse_term(const std::vector<Tok>& toks) {
  Cursor c(toks);
  Term t;
  if (c.is("COMP")) {
    c.next();
    c.expect("(", "'(' after COMP");
    t.x = operand(c, "x operand");
    c.expect(",", "',' in COMP(x, y)");
    t.y = operand(c, "y operand");
    if (c.is(",")) fail("COMP takes exactly two operands");
    c.expect(")", "')'");
    c.expect_end("after COMP(x, y)");
    t.k = TK::comp;
    t.has_d = false;
    t.has_y = true;
    t.name = "COMP";
    return t;
  }
  if (c.is("BTST")) {
    parse_shift(c, t, false);
    t.has_d = false;
    return t;
  }
  const Tok& dt = c.next();
  if (auto r = dreg_of(dt)) {
    t.d = *r;
  } else if (other_uregs().count(dt.up)) {
    fail("destination " + dt.raw + " is not in the contract (computes write R0-R15/F0-F15 only)");
  } else if (dt.up == "ELSE") {
    fail("ELSE is only allowed after a JUMP/CALL (PC, n) or RTS clause");
  } else if (keywords().count(dt.up) || unsupported_compute_words().count(dt.up)) {
    fail("'" + dt.raw + "' is not a supported instruction in contract v0.8");
  } else {
    fail("unrecognised statement starting with '" + dt.raw + "'");
  }
  c.expect("=", "'=' after the destination register");
  if (c.end()) fail("missing expression after '='");
  const Tok& k = c.peek();
  auto two = [&](TK kind, const char* nm) {
    c.next();
    c.expect("(", "'('");
    t.x = operand(c, "x operand");
    c.expect(",", "','");
    t.y = operand(c, "y operand");
    if (c.is(",")) fail(std::string(nm) + " takes exactly two operands");
    c.expect(")", "')'");
    c.expect_end("after the operands");
    t.k = kind;
    t.has_y = true;
    t.name = nm;
  };
  if (k.kind == Tok::ident && !dreg_of(k)) {
    const std::string w = k.up;
    if (w == "BTST") fail("BTST writes no register: write BTST Rx BY ... without a destination (TR Table B-6)");
    if (shifter_words().count(w)) {
      parse_shift(c, t, false);
      return t;
    }
    if (excluded_shifter_words().count(w)) fail(w + " is outside contract v0.10 (DOMAIN_V10 s.1, TR Table B-6)");
    if (w == "PASS" || w == "NOT" || w == "ABS") {
      c.next();
      if (w == "ABS" && c.is("(")) fail("ABS (Fx +/- Fy) is outside the contract (DOMAIN_V8 s.1)");
      t.x = operand(c, "operand");
      if (c.is("BY")) fail(w + " takes no BY operand");
      c.expect_end("after the operand");
      t.k = (w == "PASS") ? TK::pass : (w == "NOT") ? TK::not_ : TK::abs;
      t.name = w;
      return t;
    }
    if (w == "FIX" || w == "TRUNC" || w == "FLOAT") {
      c.next();
      t.x = operand(c, "operand");
      if (c.accept("BY")) {
        t.y = operand(c, "scale operand");
        t.has_y = true;
      }
      c.expect_end("after the operand");
      t.k = (w == "FIX") ? TK::fix : (w == "TRUNC") ? TK::trunc : TK::flt;
      t.name = w;
      return t;
    }
    if (w == "MIN") { two(TK::min, "MIN"); return t; }
    if (w == "MAX") { two(TK::max, "MAX"); return t; }
    if (w == "CLIP") {
      c.next();
      t.x = operand(c, "operand");
      c.expect("BY", "BY in CLIP x BY y");
      t.y = operand(c, "BY operand");
      c.expect_end("after CLIP x BY y");
      t.k = TK::clip;
      t.has_y = true;
      t.name = "CLIP";
      return t;
    }
    if (w == "COMP") fail("COMP writes no register: write COMP(x, y) without a destination");
    if (unsupported_compute_words().count(w)) fail(w + " is outside the contract (DOMAIN_V8 s.1)");
    if (w == "DM" || w == "PM") fail("internal: memory access parsed as compute");
    if (other_uregs().count(w))
      fail("register move from " + k.raw + " is not in the contract" +
           (w == "MODE1" ? std::string(" (v0.11 reads MODE1 only with DM(<addr32>) = MODE1 or DM(<data32>, Ia) = MODE1)") : std::string()));
    if (w == "CI") fail("expressions starting with CI are not a TR form (TR Table B-1)");
    fail("unrecognised expression '" + k.raw + "'");
  }
  if (k.up == "-") {
    c.next();
    t.x = operand(c, "operand");
    c.expect_end("after -x");
    t.k = TK::neg;
    t.name = "negation";
    return t;
  }
  if (k.up == "(") fail("(x + y)/2 average is outside the contract (DOMAIN_V8 s.1)");
  t.x = operand(c, "x operand");
  if (c.end()) fail("register move Rn = Rx (Type 5) is outside the contract");
  const Tok& op = c.next();
  if (op.up == "*") {
    t.y = operand(c, "y operand");
    t.has_y = true;
    if (c.accept("(")) {
      const Tok& m = c.next();
      if (m.kind != Tok::ident) fail("malformed multiplier modifier");
      t.mod = m.up;
      c.expect(")", "')' after the multiplier modifier");
    }
    c.expect_end("after the multiply");
    t.k = TK::mul;
    t.name = "multiply";
    return t;
  }
  if (op.up == "+") {
    if (c.is("CI")) fail("Rx + CI is outside the contract (DOMAIN_V8 s.1)");
    if (c.peek().kind == Tok::num) fail("Rx + <constant> is outside the contract (DOMAIN_V8 s.1)");
    t.y = operand(c, "y operand");
    t.has_y = true;
    if (c.end()) { t.k = TK::add; t.name = "+"; return t; }
    c.expect("+", "'+ CI' or end of the add");
    if (!c.accept("CI")) fail("only '+ CI' may follow Rx + Ry (TR Table B-1)");
    if (c.end()) { t.k = TK::add_ci; t.name = "+ CI"; return t; }
    if (c.is("-")) fail("Rx + Ry + CI - 1 is not a TR form (TR Table B-1 has Rx - Ry + CI - 1)");
    fail("unexpected '" + c.peek().raw + "' after Rx + Ry + CI");
  }
  if (op.up == "-") {
    if (c.peek().kind == Tok::num) fail("Rx - <constant> is outside the contract (DOMAIN_V8 s.1)");
    t.y = operand(c, "y operand");
    t.has_y = true;
    if (c.end()) { t.k = TK::sub; t.name = "-"; return t; }
    if (c.accept("+")) {
      if (!c.accept("CI")) fail("only '+ CI - 1' may follow Rx - Ry (TR Table B-1)");
      if (c.end())
        fail("Rx - Ry + CI without '- 1' is not a TR form (TR Table B-1: Rx - Ry + CI - 1; asm21k hangs on it)");
      c.expect("-", "'- 1' after Rx - Ry + CI");
      const Tok& one = c.next();
      if (one.kind != Tok::num || one.val != 1) fail("only '- 1' may follow Rx - Ry + CI (TR Table B-1)");
      c.expect_end("after Rx - Ry + CI - 1");
      t.k = TK::sub_ci;
      t.name = "+ CI - 1";
      return t;
    }
    if (c.is("-")) fail("Rx - Ry - <x> is not a TR form (TR Table B-1)");
    fail("unexpected '" + c.peek().raw + "' after Rx - Ry");
  }
  if (op.up == "OR" && shifter_words().count(c.peek().up)) {
    const std::string w = c.peek().up;
    if (w != "LSHIFT" && w != "ASHIFT" && w != "FDEP")
      fail("Rn = Rn OR " + w + " is not a TR form (Table B-6 has OR forms of LSHIFT, ASHIFT and FDEP only)");
    const Reg z = t.x;
    parse_shift(c, t, true);
    t.s.z = z;
    if (z.n != t.d.n || z.p != t.d.p)
      fail("the OR form must name the same register on both sides: Rn = Rn OR " + w + " ... (TR Table B-6)");
    return t;
  }
  if (op.up == "AND" || op.up == "OR" || op.up == "XOR") {
    t.y = operand(c, "y operand");
    t.has_y = true;
    c.expect_end("after the logic operation");
    t.k = (op.up == "AND") ? TK::and_ : (op.up == "OR") ? TK::or_ : TK::xor_;
    t.name = op.up;
    return t;
  }
  if (op.up == "COPYSIGN") fail("COPYSIGN is outside the contract (DOMAIN_V8 s.1)");
  if (op.up == "NAND" || op.up == "NOR") fail(op.up + " is not a SHARC operation (TR Table B-1)");
  fail("unrecognised operator '" + op.raw + "'");
}

std::string pfx(const Term& t) {
  std::string s;
  if (t.has_d) s += t.d.p;
  s += t.x.p;
  if (t.has_y) s += t.y.p;
  return s;
}

// Single-function compute term -> Instruction (op + register fields), with F/R prefix checks
// per TR Tables B-1/B-2/B-3.
Instruction single_instruction(const Term& t) {
  Instruction i{};
  const std::string p = pfx(t);
  auto mix = [&](const char* want) {
    fail("F/R prefix mixture: " + t.name + " here must be written " + want + " (TR Tables B-1/B-2)");
  };
  auto set3 = [&](Op op) { i.op = op; i.rn = t.d.n; i.rx = t.x.n; i.ry = t.y.n; };
  auto set2 = [&](Op op) { i.op = op; i.rn = t.d.n; i.rx = t.x.n; };
  switch (t.k) {
    case TK::mul:
      if (p == "FFF") {
        if (!t.mod.empty()) fail("float multiply takes no (" + t.mod + ") modifier (TR Table B-3)");
        set3(Op::mul_f32);
      } else if (p == "RRR") {
        if (t.mod != "SSFR") fail(t.mod.empty() ? "fixed multiply without (SSFR) is outside the contract (only Rn = Rx * Ry (SSFR))"
                                                : "fixed multiply (" + t.mod + ") is outside the contract (only (SSFR))");
        set3(Op::mul_ssfr);
      } else {
        mix("Fn = Fx * Fy or Rn = Rx * Ry (SSFR)");
      }
      break;
    case TK::add:
      if (p == "FFF") set3(Op::add_f32); else if (p == "RRR") set3(Op::add_i32); else mix("all F or all R");
      break;
    case TK::sub:
      if (p == "FFF") set3(Op::sub_f32); else if (p == "RRR") set3(Op::sub_i32); else mix("all F or all R");
      break;
    case TK::add_ci:
      if (p != "RRR") mix("Rn = Rx + Ry + CI");
      set3(Op::add_ci_i32);
      break;
    case TK::sub_ci:
      if (p != "RRR") mix("Rn = Rx - Ry + CI - 1");
      set3(Op::sub_ci_i32);
      break;
    case TK::pass:
      if (p == "FF") set2(Op::pass_f32); else if (p == "RR") set2(Op::pass_i32); else mix("Fn = PASS Fx or Rn = PASS Rx");
      break;
    case TK::not_:
      if (p != "RR") mix("Rn = NOT Rx");
      set2(Op::not_i32);
      break;
    case TK::abs:
      if (p == "RR") fail("fixed-point ABS is outside the contract (DOMAIN_V8 s.1: TR p. B-17 and UM p. 2-18 disagree on AC)");
      if (p != "FF") mix("Fn = ABS Fx");
      set2(Op::abs_f32);
      break;
    case TK::neg:
      if (p == "RR") fail("fixed-point negation Rn = -Rx is outside the contract (DOMAIN_V8 s.1: carry not stated)");
      if (p != "FF") mix("Fn = -Fx");
      set2(Op::neg_f32);
      break;
    case TK::min:
      if (p == "FFF") set3(Op::min_f32); else if (p == "RRR") set3(Op::min_i32); else mix("all F or all R");
      break;
    case TK::max:
      if (p == "FFF") set3(Op::max_f32); else if (p == "RRR") set3(Op::max_i32); else mix("all F or all R");
      break;
    case TK::clip:
      if (p == "FFF") fail("float CLIP is outside the contract (DOMAIN_V8 s.1)");
      if (p != "RRR") mix("Rn = CLIP Rx BY Ry");
      set3(Op::clip_i32);
      break;
    case TK::and_: case TK::or_: case TK::xor_:
      if (p != "RRR") mix("Rn = Rx AND/OR/XOR Ry");
      set3(t.k == TK::and_ ? Op::and_i32 : t.k == TK::or_ ? Op::or_i32 : Op::xor_i32);
      break;
    case TK::fix: case TK::trunc:
      if (p != (t.has_y ? "RFR" : "RF")) mix(t.has_y ? "Rn = FIX/TRUNC Fx BY Ry" : "Rn = FIX/TRUNC Fx");
      if (t.has_y) set3(t.k == TK::fix ? Op::fix_by_f32 : Op::trunc_by_f32);
      else set2(t.k == TK::fix ? Op::fix_f32 : Op::trunc_f32);
      break;
    case TK::flt:
      if (p != (t.has_y ? "FRR" : "FR")) mix(t.has_y ? "Fn = FLOAT Rx BY Ry" : "Fn = FLOAT Rx");
      if (t.has_y) set3(Op::float_by_i32); else set2(Op::float_i32);
      break;
    case TK::shift: {
      // The shifter works on the fixed-point field (TR p. B-63): every register is written R.
      if (p.find('F') != std::string::npos || (t.s.orform && t.s.z.p != 'R'))
        fail("F/R prefix mixture: shifter operands are fixed-point; write R registers (TR p. B-63, Table B-6)");
      const int base = static_cast<int>(t.s.imm ? Op::lshift_i : Op::lshift_r);
      i.op = static_cast<Op>(base + t.s.sh);
      i.rn = t.has_d ? t.d.n : 0;
      i.rx = t.x.n;
      if (t.s.imm) i.imm = t.s.field; else i.ry = t.y.n;
      break;
    }
    case TK::comp:
      if (p == "FF") i.op = Op::comp_f32; else if (p == "RR") i.op = Op::comp_i32; else mix("COMP(Fx, Fy) or COMP(Rx, Ry)");
      i.rx = t.x.n;
      i.ry = t.y.n;
      break;
  }
  return i;
}

bool is_float_mul(const Term& t) { return t.k == TK::mul && pfx(t) == "FFF" && t.mod.empty(); }
bool is_float_addsub(const Term& t, TK k) { return t.k == k && pfx(t) == "FFF"; }

void check_banks(const Term& m, const Term& a) {
  if (m.x.n > 3) fail("multifunction multiplier x operand must be F0-F3 (TR p. B-101, Table B-9)");
  if (m.y.n < 4 || m.y.n > 7) fail("multifunction multiplier y operand must be F4-F7 (TR p. B-101, Table B-9)");
  if (a.x.n < 8 || a.x.n > 11) fail("multifunction ALU x operand must be F8-F11 (TR p. B-101, Table B-9)");
  if (a.y.n < 12) fail("multifunction ALU y operand must be F12-F15 (TR p. B-101, Table B-9)");
}

// One compute (1-3 clauses) -> Instruction with op and register fields.
Instruction compute_instruction(const std::vector<std::vector<Tok>>& clauses, std::size_t from) {
  const std::size_t n = clauses.size() - from;
  std::vector<Term> t;
  bool any_shift = false;
  for (std::size_t k = from; k < clauses.size(); ++k)
    for (const auto& tk : clauses[k])
      if (shifter_words().count(tk.up)) any_shift = true;
  for (std::size_t k = from; k < clauses.size(); ++k) {
    const auto& cl = clauses[k];
    if (!cl.empty() && (cl[0].up == "DM" || cl[0].up == "PM" ||
                        (cl.size() >= 3 && cl[1].up == "=" && (cl[2].up == "DM" || cl[2].up == "PM")))) {
      if (any_shift)
        fail("shifter op with a parallel data access (Type 6 with data access, Types 3/4) is outside contract v0.10 "
             "(DOMAIN_V10 s.1)");
      fail("compute with a parallel data move (Types 1/3/4/10) is outside the contract (DOMAIN_V9 s.1: COMPUTE = 0)");
    }
    if (!cl.empty() && cl[0].up == "ELSE") fail("ELSE must come directly after the branch clause");
    if (!cl.empty() && cl[0].up == "NOP") fail("NOP is not a compute; omit the clause");
    t.push_back(parse_term(cl));
  }
  if (n == 1) return single_instruction(t[0]);
  for (const Term& x : t)
    if (x.k == TK::shift)
      fail("shifter operations are never multifunction (TR p. B-94 lists ALU/multiplier forms only; DOMAIN_V10 s.1)");
  if (n > 3) fail("too many parallel operations");
  Instruction i{};
  if (t[0].k == TK::mul) {
    const Term& m = t[0];
    if (pfx(m) == "RRR" || !m.mod.empty()) fail("fixed-point multifunction is outside the contract (DOMAIN_V4)");
    if (!is_float_mul(m)) fail("F/R prefix mixture in the multifunction multiply");
    const Term& a = t[1];
    const bool add = is_float_addsub(a, TK::add), sub = is_float_addsub(a, TK::sub);
    if (!add && !sub) {
      if ((a.k == TK::add || a.k == TK::sub) && pfx(a) == "RRR") fail("fixed-point multifunction ALU operation is outside the contract");
      fail("multifunction with an ALU " + a.name + " is outside the contract (only Fa = Fx + Fy / Fx - Fy)");
    }
    check_banks(m, a);
    i.rn = m.d.n; i.rx = m.x.n; i.ry = m.y.n; i.ra = a.d.n; i.rxa = a.x.n; i.rya = a.y.n;
    if (n == 2) {
      i.op = add ? Op::mf_mul_add : Op::mf_mul_sub;
      return i;
    }
    const Term& s = t[2];
    if (!add || !is_float_addsub(s, TK::sub)) fail("parallel multiply and dual add/subtract must be written Fm = Fx * Fy, Fa = Fx + Fy, Fs = Fx - Fy");
    if (s.x.n != a.x.n || s.y.n != a.y.n) fail("the dual add/subtract must use the same operands in both halves (TR p. B-104)");
    if (s.d.n == a.d.n) fail("two ALU results to the same register (ra = rs) is outside the contract (DOMAIN_V5 s.2)");
    i.op = Op::mf_mul_addsub;
    i.rs = s.d.n;
    return i;
  }
  if (n == 2 && t[0].k == TK::add && t[1].k == TK::sub) {
    if (pfx(t[0]) == "RRR" && pfx(t[1]) == "RRR") fail("fixed-point dual add/subtract is outside the contract");
    if (pfx(t[0]) != "FFF" || pfx(t[1]) != "FFF") fail("F/R prefix mixture in the dual add/subtract");
    if (t[0].x.n != t[1].x.n || t[0].y.n != t[1].y.n) fail("dual add/subtract must be Fa = Fx + Fy, Fs = Fx - Fy with the same Fx, Fy (TR p. B-98)");
    if (t[0].d.n == t[1].d.n) fail("two ALU results to the same register (ra = rs) is outside the contract (DOMAIN_V5 s.2)");
    i.op = Op::addsub_f32;
    i.ra = t[0].d.n; i.rs = t[1].d.n; i.rxa = t[0].x.n; i.rya = t[0].y.n;
    return i;
  }
  if (t[0].k == TK::sub && t[1].k == TK::add) fail("dual add/subtract must list the sum first (Fa = Fx + Fy, Fs = Fx - Fy)");
  if (t[1].k == TK::mul) fail("multifunction must list the multiply first");
  fail("unsupported combination of parallel operations");
}

// ---------------------------------------------------------------- statements
struct Fixup {
  RelocKind kind = RelocKind::abs24;
  std::string symbol;
  std::int64_t addend = 0;      // abs24 / abs32 only
  bool unsigned_field = false;  // abs32: Type 14 address 0..0xFFFFFFFF (else -2^31..2^32-1 as a literal)
};

struct Parsed {
  Instruction ins{};
  std::optional<Fixup> fix;
  // A PROBE-EXT.md form; `ins` is then unused. A fixup resolves into probe->imm instead of ins.imm.
  // P1 (only with Options::probe_ext) stays probe-only. P2-P5 are contract v0.13 forms (DOMAIN_V13 B1-B4):
  // finish() turns them into a lab::v13::Instruction, except a DO UNTIL body shorter than 3 instructions,
  // which is rejected (B4), or kept as a probe-only form with Options::probe_ext.
  std::optional<ProbeInstruction> probe;
  // Contract v0.16 (Options::contract = 16): the statement's condition is SZ / NOT SZ. The parse used the
  // stand-in EQ (same acceptance rules, DOMAIN_V16 s.2); finish() puts COND 8 / 24 into the word.
  std::optional<lab::v16::Cond> cond16;
  // Contract v0.17 (Options::contract = 17): MODE1 = DM(<addr32>) or BIT SET|CLR MODE1 <mask>; `ins` is then
  // unused. A fixup (symbolic DM address) resolves into v17->imm (Item::ins17.imm in finish()).
  std::optional<lab::v17::Instruction> v17;
};

Cond parse_cond(Cursor& c) {
  const Tok& t = c.next();
  const std::string& w = t.up;
  if (w == "TRUE") return Cond::always;
  if (w == "EQ") return Cond::eq;
  if (w == "NE") return Cond::ne;
  if (w == "LT") return Cond::lt;
  if (w == "GE") return Cond::ge;
  if (w == "LE") return Cond::le;
  if (w == "GT") return Cond::gt;
  static const std::set<std::string> known = {"AC", "AV", "MV", "MS", "SV", "SZ", "FLAG0_IN", "FLAG1_IN", "FLAG2_IN",
                                              "FLAG3_IN", "TF", "BM", "NBM", "LCE", "FOREVER"};
  if (w == "SV" || w == "SZ")
    fail("condition " + t.raw + " is outside contract v0.10 (DOMAIN_V10: the SV/SZ conditions wait for the HV checks)");
  if (w == "NOT") {
    const Tok& n = c.next();
    if (n.up == "EQ" || n.up == "NE" || n.up == "LT" || n.up == "GE" || n.up == "LE" || n.up == "GT")
      fail("IF NOT " + n.raw + " is not a SHARC condition (UM Table 3-4)");
    if (n.up == "SV" || n.up == "SZ")
      fail("condition NOT " + n.raw + " is outside contract v0.10 (DOMAIN_V10: the SV/SZ conditions wait for the HV checks)");
    fail("condition NOT " + n.raw + " is outside the contract (TRUE EQ NE LT GE LE GT)");
  }
  if (w == "FOREVER") fail("FOREVER is a DO UNTIL termination, not an IF condition (UM Table 3-4); outside the contract");
  if (w == "LCE") fail("IF LCE is not a SHARC condition (LCE is a DO UNTIL termination; UM Table 3-4)");
  if (known.count(w)) fail("condition " + t.raw + " is outside the contract (TRUE EQ NE LT GE LE GT)");
  fail("unknown condition '" + t.raw + "'");
}

// Branch target of JUMP/CALL: (PC, n|sym), or n|sym.
struct Target {
  bool pc = false;
  bool sym = false;
  std::string symbol;
  std::int64_t addend = 0;  // absolute targets only: symbol + k / symbol - k
  std::int64_t num = 0;
};

Target parse_target(Cursor& c) {
  Target tg;
  if (c.is("(")) {
    c.next();
    if (c.accept("PC")) {
      tg.pc = true;
      c.expect(",", "',' in (PC, offset)");
    } else {
      const Tok& t = c.peek();
      if (t.kind == Tok::ident && (t.up[0] == 'M' || t.up[0] == 'I') && other_uregs().count(t.up))
        fail("indirect branch (Md, Ic) is outside the contract (DOMAIN_V4/V6)");
      fail("expected (PC, offset) or an address");
    }
    if (auto v = int_literal(c)) {
      tg.num = *v;
    } else if (is_symbol(c.peek())) {
      tg.sym = true;
      tg.symbol = c.next().raw;
    } else {
      fail("expected a number or label in (PC, ...)");
    }
    if (c.is("+") || c.is("-")) fail("label arithmetic is not supported");
    c.expect(")", "')' after the PC-relative offset");
    return tg;
  }
  if (auto v = int_literal(c)) {
    tg.num = *v;
    if (c.is("+") || c.is("-")) fail("label arithmetic is not supported");
  } else if (auto sr = sym_expr(c)) {
    // Type 8 ADDR (24 bits): symbol + k is a relocation addend (MODULE-PACKAGING.md s.3).
    tg.sym = true;
    tg.symbol = sr->symbol;
    tg.addend = sr->addend;
  } else {
    if (c.end()) fail("missing branch target");
    fail("expected a branch target, got '" + c.peek().raw + "'");
  }
  return tg;
}

// Modifier group: (DB) only. `rts` selects the RTS diagnostics.
bool parse_modifiers(Cursor& c, bool call, bool rts) {
  bool db = false;
  int groups = 0;
  while (c.is("(")) {
    if (++groups > 1) fail("more than one modifier group");
    c.next();
    std::set<std::string> seen;
    for (;;) {
      const Tok& m = c.next();
      if (!seen.insert(m.up).second) fail("modifier " + m.raw + " given twice");
      if (m.up == "DB") db = true;
      else if (m.up == "LA") fail(call ? "(LA) is not allowed on CALL (TR p. A-45)" : rts ? "(LA) is not an RTS modifier (TR p. A-55)" : "(LA) loop abort is outside the contract (DOMAIN_V4)");
      else if (m.up == "CI") fail(call ? "(CI) on CALL is ignored by the processor (TR p. A-47) and outside the contract" : rts ? "(CI) is not an RTS modifier (TR p. A-55)" : "(CI) clear interrupt is outside the contract (DOMAIN_V4)");
      else if (m.up == "LR") fail(rts ? "RTS (LR) is outside the contract (DOMAIN_V6)" : "(LR) is an RTS modifier only (TR p. A-55)");
      else fail("unknown modifier '" + m.raw + "'");
      if (c.accept(")")) break;
      c.expect(",", "',' or ')' in the modifier list");
    }
  }
  return db;
}

Parsed parse_branch(const std::vector<std::vector<Tok>>& clauses, Cond cond, bool explicit_if) {
  Parsed r;
  Instruction& i = r.ins;
  Cursor c(clauses[0]);
  const std::string kw = c.next().up;
  const bool call = (kw == "CALL"), rts = (kw == "RTS");
  Target tg;
  if (!rts) tg = parse_target(c);
  const bool db = parse_modifiers(c, call, rts);
  c.expect_end(rts ? "after RTS" : "after the branch target and modifiers");

  bool has_else = false;
  bool has_compute = clauses.size() > 1;
  Instruction comp{};
  if (has_compute) {
    std::vector<std::vector<Tok>> rest(clauses.begin() + 1, clauses.end());
    if (rest[0][0].up == "ELSE") {
      has_else = true;
      rest[0].erase(rest[0].begin());
      if (rest[0].empty()) fail("ELSE without a compute");
    }
    comp = compute_instruction(rest, 0);
    if (is_shift_imm(comp.op))
      fail("an immediate shifter operand is Type 6 only and cannot be a branch compute; write BY Ry (TR p. B-63, "
           "DOMAIN_V10 s.1)");
  }
  if (has_else && (!explicit_if || cond == Cond::always))
    fail("ELSE requires a condition other than TRUE (TR pp. A-48, A-55)");
  if (has_compute && !has_else && cond != Cond::always) {
    // Contract v0.13 B1 (DOMAIN_V13 s.2, PROBE-EXT.md P2): IF c JUMP (PC, <reladdr6>|<label>), <compute>;
    // JUMP only, no (DB).
    if (rts || call || !tg.pc || db)
      fail("a conditional branch with a parallel compute and no ELSE is P2 (DOMAIN_V13 B1): IF c JUMP (PC, "
           "<reladdr6>), <compute> only (no CALL, RTS, absolute target or (DB)); any other such branch stays "
           "outside the contract (HV-par)");
    ProbeInstruction pr;
    pr.form = ProbeForm::jump_pc6_cond;
    pr.cond = cond;
    pr.compute = comp;
    pr.compute.cond = Cond::always;
    if (tg.sym) {
      r.fix = Fixup{RelocKind::pcrel6, tg.symbol};
    } else {
      if (tg.num < -32 || tg.num > 31) fail("6-bit PC-relative offset " + std::to_string(tg.num) + " outside -32..31 (TR p. A-51)");
      pr.imm = static_cast<std::uint32_t>(tg.num) & 0x3Fu;
    }
    r.probe = pr;
    return r;
  }

  if (has_compute) {
    if (!rts && !tg.pc) fail("a branch with a compute needs JUMP/CALL (PC, <reladdr6>) (Type 9); direct targets are Type 8 only");
    i = comp;
    i.cop = comp.op;
  }
  i.cond = cond;
  i.delayed = db;
  i.else_compute = has_else;
  if (rts) {
    i.op = Op::rts;
    return r;
  }
  if (has_compute) {
    i.op = call ? Op::call_pc6 : Op::jump_pc6;
    if (tg.sym) {
      r.fix = Fixup{RelocKind::pcrel6, tg.symbol};
    } else {
      if (tg.num < -32 || tg.num > 31) fail("6-bit PC-relative offset " + std::to_string(tg.num) + " outside -32..31 (TR p. A-51)");
      i.imm = static_cast<std::uint32_t>(tg.num) & 0x3Fu;
    }
    return r;
  }
  if (tg.pc) {
    i.op = call ? Op::call_pc : Op::jump_pc;
    if (tg.sym) {
      r.fix = Fixup{RelocKind::pcrel24, tg.symbol};
    } else {
      if (tg.num < -0x800000 || tg.num > 0x7FFFFF)
        fail("24-bit PC-relative offset " + hexs(tg.num) + " outside -0x800000..0x7FFFFF (TR p. A-47; would wrap)");
      i.imm = static_cast<std::uint32_t>(tg.num) & 0xFFFFFFu;
    }
    return r;
  }
  i.op = call ? Op::call : Op::jump;
  if (tg.sym) {
    r.fix = Fixup{RelocKind::abs24, tg.symbol, tg.addend, false};
  } else {
    if (tg.num < 0 || tg.num > 0xFFFFFF) fail("absolute branch address " + hexs(tg.num) + " outside 0..0xFFFFFF (TR p. A-46)");
    i.imm = static_cast<std::uint32_t>(tg.num);
  }
  return r;
}

Parsed parse_do(const std::vector<std::vector<Tok>>& clauses) {
  Parsed r;
  Instruction& i = r.ins;
  if (clauses.size() < 2) fail("LCNTR = <n> must be followed by ', DO <end> UNTIL LCE' (a plain LCNTR load is outside the contract)");
  if (clauses.size() > 2) fail("Type 12 has no compute field or extra clause (TR p. A-58)");
  Cursor a(clauses[0]);
  a.expect("LCNTR", "LCNTR");
  a.expect("=", "'=' after LCNTR");
  if (auto v = int_literal(a)) {
    a.expect_end("after the loop count");
    if (*v == 0)
      fail("loop count 0 means 2^32 passes (UM p. 3-35) and is always unsupported_state (DOMAIN_V7 s.2); rejected");
    if (*v < 1 || *v > 0xFFFF) fail("loop count " + hexs(*v) + " outside 1..0xFFFF (TR p. A-58: DATA is 16 bits)");
    i.op = Op::do_lce;
    i.count = static_cast<std::uint32_t>(*v);
  } else {
    const Tok& t = a.next();
    if (auto reg = dreg_of(t)) {
      if (reg->p != 'R') fail("write the loop count register as R" + std::to_string(reg->n) + " (contract text form LCNTR = Rk)");
      i.op = Op::do_lce_r;
      i.rx = reg->n;
    } else if (other_uregs().count(t.up)) {
      fail("LCNTR = " + t.raw + ": a count from a universal register other than R0-R15 is outside the contract (DOMAIN_V7 s.1)");
    } else if (t.kind == Tok::flt) {
      fail("loop count must be an integer");
    } else {
      fail("loop count must be an integer 1..0xFFFF or R0-R15, got '" + t.raw + "'");
    }
    a.expect_end("after the loop count register");
  }
  Cursor d(clauses[1]);
  d.expect("DO", "DO after the LCNTR load");
  Target tg;
  if (d.is("(")) {
    tg = parse_target(d);
    if (!tg.pc) fail("DO end must be a label or (PC, n)");
  } else if (auto v = int_literal(d)) {
    fail("numeric absolute DO end address " + hexs(*v) +
         " is ambiguous (TR p. A-59 converts it to RELADDR, asm21k stores it raw); write a label or (PC, n)");
  } else if (is_symbol(d.peek())) {
    tg.sym = true;
    tg.symbol = d.next().raw;
  } else {
    fail("expected a DO end label or (PC, n)");
  }
  if (d.end()) fail("missing UNTIL LCE (TR p. A-58)");
  d.expect("UNTIL", "UNTIL");
  if (d.is("NOT")) fail("UNTIL NOT LCE is not a Type 12 termination (TR p. A-58; asm21k silently encodes LCE)");
  if (!d.accept("LCE")) {
    if (d.end()) fail("missing termination after UNTIL");
    fail("Type 12 terminates on LCE only (TR p. A-58); UNTIL " + d.peek().raw + " is outside the contract");
  }
  if (d.is("(")) fail("Type 12 has no modifiers (no J bit, TR p. A-58)");
  d.expect_end("after UNTIL LCE");
  if (tg.sym) {
    r.fix = Fixup{RelocKind::pcrel24, tg.symbol};
  } else {
    if (tg.num < -0x800000 || tg.num > 0x7FFFFF)
      fail("24-bit DO RELADDR " + hexs(tg.num) + " outside -0x800000..0x7FFFFF (TR p. A-59; would wrap)");
    i.imm = static_cast<std::uint32_t>(tg.num) & 0xFFFFFFu;
  }
  return r;
}

// DAG register token I0-I15 / M0-M15 / L0-L15 / B0-B15 (TR Table A-9, p. A-26).
struct DagReg { char cls = 'I'; unsigned n = 0; };
std::optional<DagReg> dag_reg_of(const Tok& t) {
  if (t.kind != Tok::ident || t.up.size() < 2 || t.up.size() > 3 || !other_uregs().count(t.up)) return std::nullopt;
  const char c = t.up[0];
  if (c != 'I' && c != 'M' && c != 'L' && c != 'B') return std::nullopt;
  for (std::size_t k = 1; k < t.up.size(); ++k)
    if (!std::isdigit(static_cast<unsigned char>(t.up[k]))) return std::nullopt;
  return DagReg{c, unsigned(std::stoul(t.up.substr(1)))};
}

Dag dag_class(char c) {
  switch (c) {
    case 'I': return Dag::i;
    case 'M': return Dag::m;
    case 'L': return Dag::l;
    default: return Dag::b;
  }
}

// A DAG1 register (index 0-7) of class `cls` used in a DM address; DAG2 registers address PM.
unsigned dag1_index(const Tok& t, char cls, const char* page) {
  auto d = dag_reg_of(t);
  if (!d || d->cls != cls) fail(std::string("expected an ") + cls + " register, got '" + t.raw + "'");
  if (d->n > 7)
    fail("DM addressing uses DAG1 " + std::string(1, cls) + "0-" + std::string(1, cls) + "7 (TR p. " + page + "); " + t.raw +
         " is a DAG2 register (PM, outside contract v0.9)");
  return d->n;
}

// DM address forms (DOMAIN_V9 s.1):
//   abs    DM(<addr32>)          Type 14        t15    DM(<data32>, Ia)   Type 15
//   post_m DM(Ia, Mb)            Type 3, U = 1  pre_m  DM(Mb, Ia)         Type 3, U = 0
//   post6  DM(Ia, <data6>)       Type 4, U = 1
// DM(<n>, Ia) is always Type 15 (as asm21k does for a standalone move, see ENCODING.md), so the
// text assembler never selects Type 4 premodify (dm_*_pre6).
//   pre6   IF TRUE DM(<data6>, Ia)  Type 4, U = 0 (chosen by move_cond: asm21k picks Type 4 for the
//          IF TRUE spelling, asm21k_words_v9.tsv f16_v9.asm:460-587)
enum class DmKind { abs, t15, post_m, pre_m, post6, pre6 };
struct DmAddr {
  DmKind kind = DmKind::abs;
  unsigned ireg = 0;
  unsigned mreg = 0;
  std::uint32_t value = 0;
  std::int64_t literal = 0;  // the modifier or address as written
  std::optional<SymRef> sym;  // Type 14 address / Type 15 modifier given as symbol [+|- k]
};

// A DM modifier or address literal. A unary '+' is rejected, as asm21k does (asm21k_reject_v9.tsv
// `R4 = DM(I5, +2)`, `R4 = DM(+2, I5)`).
std::optional<std::int64_t> dm_literal(Cursor& c) {
  if (c.is("+")) fail("unary '+' on a DM modifier or address is not accepted (asm21k rejects it); write the value without '+'");
  return int_literal(c);
}

DmAddr parse_dm(Cursor& c) {
  DmAddr a;
  c.expect("(", "'(' after DM");
  const Tok& f = c.peek();
  if (auto d = dag_reg_of(f)) {
    if (d->cls == 'I') {
      a.ireg = dag1_index(c.next(), 'I', "A-33");
      c.expect(",", "',' after the I register (DM(Ia, Mb) or DM(Ia, <data6>))");
      if (auto m = dag_reg_of(c.peek()); m && m->cls == 'M') {
        a.mreg = dag1_index(c.next(), 'M', "A-33");
        a.kind = DmKind::post_m;
      } else if (is_symbol(c.peek())) {
        fail("symbol " + c.peek().raw + " in the Type 4 DATA6 modifier field is not relocatable (only Type 14/15/17 data "
             "fields and Type 8 addresses; MODULE-PACKAGING.md s.3)");
      } else if (auto v = dm_literal(c)) {
        // Type 4 DATA: 6-bit two's-complement modify value (TR p. A-36).
        if (*v < -32 || *v > 31)
          fail("DM(I" + std::to_string(a.ireg) + ", " + std::to_string(*v) +
               ") postmodify immediate outside -32..31 (Type 4, TR p. A-36); load an M register instead");
        a.kind = DmKind::post6;
        a.value = static_cast<std::uint32_t>(*v) & 0x3Fu;
      } else {
        fail("expected an M register or a 6-bit modifier after DM(I" + std::to_string(a.ireg) + ", ...");
      }
    } else if (d->cls == 'M') {
      a.mreg = dag1_index(c.next(), 'M', "A-33");
      c.expect(",", "',' after the M register (DM(Mb, Ia))");
      a.ireg = dag1_index(c.next(), 'I', "A-33");
      a.kind = DmKind::pre_m;
    } else {
      fail("DM(" + f.raw + ", ...): an L or B register is not an address operand (TR pp. A-33, A-65)");
    }
    c.expect(")", "')' after the DM address");
    return a;
  }
  std::optional<std::int64_t> v;
  if (auto sr = sym_expr(c)) {
    a.sym = sr;
    v = 0;
  } else {
    v = dm_literal(c);
  }
  if (!v) fail("expected a DM address or modifier");
  if (c.accept(",")) {
    const Tok& ir = c.next();
    auto d = dag_reg_of(ir);
    if (d && d->cls == 'M') fail("DM(<data>, " + ir.raw + "): the immediate premodify needs an I register (TR p. A-65)");
    if (!d || d->cls != 'I') fail("expected an I register after the DM modifier");
    if (d->n > 7) fail("Type 15 DM access uses DAG1 I0-I7 (TR p. A-65), got " + ir.raw);
    if (*v < -0x80000000LL || *v > 0xFFFFFFFFLL) fail("DM modifier " + hexs(*v) + " does not fit in 32 bits");
    a.kind = DmKind::t15;
    a.ireg = d->n;
    a.value = static_cast<std::uint32_t>(*v);
    a.literal = *v;
  } else {
    if (*v < 0 || *v > 0xFFFFFFFFLL) fail("DM address " + hexs(*v) + " outside 0..0xFFFFFFFF (TR p. A-63)");
    a.value = static_cast<std::uint32_t>(*v);
  }
  c.expect(")", "')' after the DM address");
  return a;
}

const char* dm_type_name(DmKind k) {
  switch (k) {
    case DmKind::abs: return "Type 14";
    case DmKind::t15: return "Type 15";
    case DmKind::post6:
    case DmKind::pre6: return "Type 4";
    default: return "Type 3";
  }
}

// Fills op/rn/ireg/mreg/imm for a DM access with an R0-R15 data register.
void set_dm(Instruction& i, const DmAddr& a, bool store, unsigned rn) {
  switch (a.kind) {
    case DmKind::abs: i.op = store ? Op::dm_store_abs : Op::dm_load_abs; break;
    case DmKind::t15: i.op = store ? Op::dm_store : Op::dm_load; break;
    case DmKind::post_m: i.op = store ? Op::dm_store_post : Op::dm_load_post; break;
    case DmKind::pre_m: i.op = store ? Op::dm_store_pre : Op::dm_load_pre; break;
    case DmKind::post6: i.op = store ? Op::dm_store_post6 : Op::dm_load_post6; break;
    case DmKind::pre6: i.op = store ? Op::dm_store_pre6 : Op::dm_load_pre6; break;
  }
  i.rn = rn;
  i.ireg = (a.kind == DmKind::abs) ? 0 : a.ireg;
  i.mreg = (a.kind == DmKind::post_m || a.kind == DmKind::pre_m) ? a.mreg : 0;
  i.imm = (a.kind == DmKind::post_m || a.kind == DmKind::pre_m) ? 0 : a.value;
}

// A DAG register as the ureg of a DM access: only DAG1 I/M/L/B0-7 with DM(<addr32>) (Type 14).
// Returns false if `t` is not a DAG register at all.
bool set_dag_dm(Instruction& i, const DmAddr& a, bool store, const Tok& t) {
  auto d = dag_reg_of(t);
  if (!d) return false;
  if (d->n > 7) fail(t.raw + " is a DAG2 register; contract v0.9 moves DAG1 I/M/L/B0-7 only (DOMAIN_V9 s.1)");
  if (a.kind != DmKind::abs)
    fail(std::string(dm_type_name(a.kind)) + " move of " + t.raw +
         " is outside contract v0.9 (DAG registers move only with DM(<addr32>), Type 14; DOMAIN_V9 s.1)");
  i.op = store ? Op::dag_store_abs : Op::dag_load_abs;
  i.dag = dag_class(d->cls);
  i.ireg = d->n;
  i.imm = a.value;
  return true;
}

// MODE1 as the source of a DM store (contract v0.11, DOMAIN_V11 s.1): Type 14 mode1_store_abs or
// Type 15 mode1_store only. Returns false if `t` is not MODE1.
bool set_mode1_dm(Instruction& i, const DmAddr& a, const Tok& t) {
  if (t.up != "MODE1") return false;
  if (a.kind != DmKind::abs && a.kind != DmKind::t15)
    fail(std::string(dm_type_name(a.kind)) + " store of MODE1 is not in the contract: v0.11 stores MODE1 only with "
         "DM(<addr32>) = MODE1 (Type 14) or DM(<data32>, Ia) = MODE1 (Type 15), DOMAIN_V11 s.1");
  i.op = (a.kind == DmKind::abs) ? Op::mode1_store_abs : Op::mode1_store;
  i.ireg = (a.kind == DmKind::abs) ? 0 : a.ireg;
  i.imm = a.value;
  return true;
}

const char* const kMode1LoadNote =
    "is not in the contract: loads into MODE1 (any type) are outside contract v0.11, which only stores MODE1 "
    "with DM(<addr32>) = MODE1 and DM(<data32>, Ia) = MODE1 (DOMAIN_V11 s.1)";

Reg data_register(const Tok& t, const char* role) {
  if (auto r = dreg_of(t)) return *r;
  if (other_uregs().count(t.up)) fail(std::string(role) + " " + t.raw + " is not in the contract (only R0-R15)");
  fail(std::string("expected R0-R15 as ") + role + ", got '" + t.raw + "'");
}

std::uint32_t float_bits(const std::string& raw, bool neg) {
  const std::string s = (neg ? "-" : "") + raw;
  char* end = nullptr;
  const double d = std::strtod(s.c_str(), &end);
  if (end == nullptr || *end != '\0' || !std::isfinite(d)) fail("malformed float literal " + s);
  const auto f = static_cast<float>(d);
  if (!std::isfinite(f) || static_cast<double>(f) != d)
    fail("float literal " + s + " is not exactly representable in binary32; write the bit pattern as Rn = 0x........");
  std::uint32_t b = 0;
  static_assert(sizeof b == sizeof f);
  std::memcpy(&b, &f, sizeof b);
  return b;
}

Parsed parse_move_or_compute(const std::vector<std::vector<Tok>>& clauses, Cond cond, bool explicit_if, bool probe) {
  Parsed r;
  Instruction& i = r.ins;
  const auto& c0 = clauses[0];
  auto no_cond = [&](const char* what) {
    if (explicit_if) fail(std::string(what) + " has no condition field; IF is not allowed");
  };
  // Types 3 and 4 have a COND field, but v0.9 requires COND = TRUE (DOMAIN_V9 s.1, A9-6).
  // `IF TRUE DM(<n>, Ia)` selects Type 4 premodify, as asm21k does (asm21k_words_v9.tsv
  // f16_v9.asm:460-587); without IF, or with n outside -32..31, there is no such choice.
  auto move_cond = [&](DmAddr& a) {
    const DmKind k = a.kind;
    if (k == DmKind::t15 && explicit_if && cond == Cond::always) {
      if (a.sym)
        fail("IF TRUE DM(" + a.sym->symbol + ", I" + std::to_string(a.ireg) +
             ") selects Type 4, whose DATA6 modifier field is not relocatable (MODULE-PACKAGING.md s.3)");
      if (a.literal < -32 || a.literal > 31)
        fail("IF TRUE DM(" + std::to_string(a.literal) + ", I" + std::to_string(a.ireg) +
             ") selects Type 4 (TR p. A-35), whose modifier must be in -32..31 (TR p. A-36)");
      a.kind = DmKind::pre6;
      a.value = static_cast<std::uint32_t>(a.literal) & 0x3Fu;
      return;
    }
    if (k == DmKind::abs || k == DmKind::t15) {
      no_cond(dm_type_name(k));
    } else if (k == DmKind::pre_m && cond != Cond::always) {
      fail("conditional Type 3 premodify move DM(Mb, Ia) (COND != TRUE) is outside the contract: v0.13 allows a "
           "condition on the postmodify DM(Ia, Mb) only (DOMAIN_V13 B3)");
    } else if (cond != Cond::always && k != DmKind::post_m) {
      fail(std::string("conditional ") + dm_type_name(k) +
           " move (COND != TRUE) is outside contract v0.9 (DOMAIN_V9 s.1, A9-6)");
    }
  };
  // Contract v0.13 B3 (PROBE-EXT.md P4): IF c Rn = DM(Ia, Mb) / IF c DM(Ia, Mb) = Rn, Type 3 with COND != TRUE.
  auto probe_p4 = [&](const DmAddr& a, const Tok& reg, bool store) {
    const auto d = dreg_of(reg);
    if (!d || d->p != 'R')
      fail("a conditional Type 3 move (P4, DOMAIN_V13 B3) moves R0-R15 only: IF c Rn = DM(Ia, Mb) / IF c DM(Ia, Mb) = Rn, got " + reg.raw);
    ProbeInstruction pr;
    pr.form = ProbeForm::dm_post_cond;
    pr.cond = cond;
    pr.ireg = a.ireg;
    pr.mreg = a.mreg;
    pr.rn = d->n;
    pr.store = store;
    r.probe = pr;
  };
  // A symbolic DM address or modifier becomes an abs32 fixup on the Type 14/15 data field.
  auto dm_fix = [&](const DmAddr& a) {
    if (a.sym) r.fix = Fixup{RelocKind::abs32, a.sym->symbol, a.sym->addend, a.kind == DmKind::abs};
  };
  if (clauses.size() == 1) {
    // DM(...) = Rn / DM(<addr32>) = Ia|Ma|La|Ba
    if (c0[0].up == "DM" || c0[0].up == "PM") {
      if (c0[0].up == "PM") fail("PM data accesses are outside the contract");
      Cursor c(c0);
      c.next();
      DmAddr a = parse_dm(c);
      c.expect("=", "'=' after DM(...)");
      if (c.end()) fail("missing source register");
      const Tok& s = c.peek();
      if (s.kind == Tok::num || s.up == "-") fail("immediate store DM(...) = <data> (Type 16) is outside the contract");
      const Tok& src = c.next();
      c.expect_end("after the store source register");
      move_cond(a);
      dm_fix(a);
      if (a.kind == DmKind::post_m && cond != Cond::always) {
        probe_p4(a, src, true);
        return r;
      }
      if (probe) {
        // --probe-ext P1 (PROBE-EXT.md): DM(<addr32>) = S (Type 14), DM(<data32>, Ia) = S (Type 15).
        std::optional<ProbeUreg> u;
        if (src.up == "ASTAT") u = ProbeUreg::astat;
        else if (src.up == "STKY") u = ProbeUreg::stky;
        else if (src.up == "CURLCNTR") u = ProbeUreg::curlcntr;
        else if (src.up == "LCNTR") u = ProbeUreg::lcntr;
        else if (src.up == "IRPTL") u = ProbeUreg::irptl;  // D-045: stores only, never a write
        else if (src.up == "IMASK") u = ProbeUreg::imask;
        else if (src.up == "IMASKP") u = ProbeUreg::imaskp;
        if (u) {
          if (a.kind != DmKind::abs && a.kind != DmKind::t15)
            fail(std::string("--probe-ext P1 stores ") + probe_ureg_name(*u) + " only with DM(<addr32>) = " +
                 probe_ureg_name(*u) + " (Type 14) or DM(<data32>, Ia) = " + probe_ureg_name(*u) + " (Type 15); " +
                 dm_type_name(a.kind) + " is not a probe form");
          ProbeInstruction pr;
          pr.form = (a.kind == DmKind::abs) ? ProbeForm::ureg_store_abs : ProbeForm::ureg_store;
          pr.ureg = *u;
          pr.ireg = (a.kind == DmKind::abs) ? 0 : a.ireg;
          pr.imm = a.value;
          r.probe = pr;
          return r;
        }
      }
      if (set_mode1_dm(i, a, src)) return r;
      if (set_dag_dm(i, a, true, src)) return r;
      if (other_uregs().count(src.up))
        fail("store of " + src.raw + " is not in the contract: a v0.11 DM store moves R0-R15, MODE1 (Type 14/15) or "
             "DAG1 I/M/L/B0-7 (Type 14); every other system register is unsupported (DOMAIN_V11 s.1)");
      Reg reg = data_register(src, "store source");
      set_dm(i, a, true, reg.n);
      return r;
    }
    // Rn = DM(...) / Rn = <literal>
    if (c0.size() >= 2 && c0[0].up == "MODE1" && c0[1].up == "=") fail(c0[0].raw + " = ... " + kMode1LoadNote);
    if (c0.size() >= 3 && c0[1].up == "=") {
      const Tok& rhs = c0[2];
      if (rhs.up == "DM" || rhs.up == "PM") {
        if (rhs.up == "PM") fail("PM data accesses are outside the contract");
        Cursor c(c0);
        c.p = 3;
        DmAddr a = parse_dm(c);
        c.expect_end("after DM(...)");
        move_cond(a);
        dm_fix(a);
        if (a.kind == DmKind::post_m && cond != Cond::always) {
          probe_p4(a, c0[0], false);
          return r;
        }
        if (set_dag_dm(i, a, false, c0[0])) return r;
        Reg reg = data_register(c0[0], "load destination");
        set_dm(i, a, false, reg.n);
        return r;
      }
      if (is_symbol(rhs)) {
        // Type 17 DATA given as symbol [+|- k] (an abs32 fixup); anything else falls through to the
        // compute parser as before.
        Cursor c(c0);
        c.p = 2;
        auto sr = sym_expr(c);
        if (c.end()) {
          if (auto d = dag_reg_of(c0[0])) {
            if (d->n > 7) fail(c0[0].raw + " is a DAG2 register; contract v0.9 loads DAG1 I/M/L/B0-7 only (DOMAIN_V9 s.1)");
            no_cond("Type 17");
            i.op = Op::dag_load_imm;
            i.dag = dag_class(d->cls);
            i.ireg = d->n;
          } else {
            if (other_uregs().count(c0[0].up))
              fail("immediate load of " + c0[0].raw + " is outside the contract (Type 17 writes R0-R15 and DAG1 I/M/L/B0-7 only)");
            Reg reg = data_register(c0[0], "load_imm destination");
            if (reg.p != 'R') fail("symbol loaded into F" + std::to_string(reg.n) + "; write R" + std::to_string(reg.n) + " = " + sr->symbol);
            no_cond("Type 17");
            i.op = Op::load_imm;
            i.rn = reg.n;
          }
          r.fix = Fixup{RelocKind::abs32, sr->symbol, sr->addend, false};
          return r;
        }
      }
      const bool neg = rhs.up == "-";
      const Tok* lit = neg ? (c0.size() >= 4 ? &c0[3] : nullptr) : &rhs;
      if (lit && (lit->kind == Tok::num || lit->kind == Tok::flt) && c0.size() == (neg ? 4u : 3u)) {
        if (auto d = dag_reg_of(c0[0])) {
          // Type 17 with a DAG1 ureg (TR p. A-69, Table A-9 p. A-26; DOMAIN_V9 s.1).
          if (d->n > 7) fail(c0[0].raw + " is a DAG2 register; contract v0.9 loads DAG1 I/M/L/B0-7 only (DOMAIN_V9 s.1)");
          if (lit->kind == Tok::flt) fail("float literal loaded into " + c0[0].raw + "; DAG registers take a 32-bit integer");
          no_cond("Type 17");
          if (lit->big) fail("immediate " + lit->raw + " does not fit in 32 bits");
          const std::int64_t v = neg ? -static_cast<std::int64_t>(lit->val) : static_cast<std::int64_t>(lit->val);
          if (v < -0x80000000LL || v > 0xFFFFFFFFLL) fail("immediate " + hexs(v) + " does not fit in 32 bits (TR p. A-69)");
          i.op = Op::dag_load_imm;
          i.dag = dag_class(d->cls);
          i.ireg = d->n;
          i.imm = static_cast<std::uint32_t>(v);
          return r;
        }
      }
      if (lit && (lit->kind == Tok::num || lit->kind == Tok::flt) && c0.size() == (neg ? 4u : 3u)) {
        if (other_uregs().count(c0[0].up))
          fail("immediate load of " + c0[0].raw + " is outside the contract (Type 17 writes R0-R15 and DAG1 I/M/L/B0-7 only)");
        Reg reg = data_register(c0[0], "load_imm destination");
        no_cond("Type 17");
        i.op = Op::load_imm;
        i.rn = reg.n;
        if (lit->kind == Tok::flt) {
          if (reg.p != 'F') fail("float literal loaded into R" + std::to_string(reg.n) + "; write F" + std::to_string(reg.n) + " = <float>");
          i.imm = float_bits(lit->raw, neg);
        } else {
          if (reg.p != 'R') fail("integer literal loaded into F" + std::to_string(reg.n) + " is ambiguous; write R" + std::to_string(reg.n) + " = <int> or a float literal");
          if (lit->big) fail("immediate " + lit->raw + " does not fit in 32 bits");
          const std::int64_t v = neg ? -static_cast<std::int64_t>(lit->val) : static_cast<std::int64_t>(lit->val);
          if (v < -0x80000000LL || v > 0xFFFFFFFFLL) fail("immediate " + hexs(v) + " does not fit in 32 bits (TR p. A-69)");
          i.imm = static_cast<std::uint32_t>(v);
        }
        return r;
      }
      if (other_uregs().count(c0[0].up) && (lit && (lit->kind == Tok::num || lit->kind == Tok::flt)))
        fail("immediate load of " + c0[0].raw + " is outside the contract (Type 17 writes R0-R15 and DAG1 I/M/L/B0-7 only)");
    }
  }
  Instruction comp = compute_instruction(clauses, 0);
  comp.cond = cond;
  i = comp;
  return r;
}

// Contract v0.13 B2 (PROBE-EXT.md P3): MODIFY (Ia, Mb); Type 7, DAG1, no condition, no compute.
Parsed parse_probe_modify(const std::vector<std::vector<Tok>>& clauses, bool explicit_if) {
  if (explicit_if) fail("MODIFY (P3, DOMAIN_V13 B2) is MODIFY (Ia, Mb) without a condition");
  if (clauses.size() != 1) fail("MODIFY (P3, DOMAIN_V13 B2) is MODIFY (Ia, Mb) without a parallel compute");
  Cursor c(clauses[0]);
  c.next();
  c.expect("(", "'(' after MODIFY");
  const Tok& it = c.next();
  if (auto d = dag_reg_of(it); !d || d->cls != 'I' || d->n > 7)
    fail("MODIFY (P3, DOMAIN_V13 B2) is MODIFY (Ia, Mb) with Ia = I0-I7 (DAG1), got '" + it.raw + "'");
  c.expect(",", "',' in MODIFY (Ia, Mb)");
  const Tok& mt = c.next();
  if (auto d = dag_reg_of(mt); !d || d->cls != 'M' || d->n > 7) {
    if (mt.kind == Tok::num || mt.up == "-" || mt.up == "+" || is_symbol(mt))
      fail("MODIFY (Ia, <data32>) is Type 19: MODIFY is outside the contract except MODIFY (Ia, Mb) (P3, DOMAIN_V13 B2 and s.4)");
    fail("MODIFY (P3, DOMAIN_V13 B2) is MODIFY (Ia, Mb) with Mb = M0-M7 (DAG1), got '" + mt.raw + "'");
  }
  c.expect(")", "')' after MODIFY (Ia, Mb");
  c.expect_end("after MODIFY (Ia, Mb)");
  Parsed r;
  ProbeInstruction pr;
  pr.form = ProbeForm::modify;
  pr.ireg = dag_reg_of(it)->n;
  pr.mreg = dag_reg_of(mt)->n;
  r.probe = pr;
  return r;
}

// Contract v0.13 B4 (PROBE-EXT.md P5): DO <label> UNTIL c; Type 13, RELADDR = label - DO address (as do_lce).
// The body-length rule (label >= DO address + 3) is checked in finish(), once the label is resolved.
Parsed parse_probe_do_until(const std::vector<std::vector<Tok>>& clauses, bool explicit_if) {
  if (explicit_if) fail("Type 13 has no condition field; IF is not allowed on a DO (TR p. A-60)");
  if (clauses.size() != 1) fail("DO UNTIL (P5, DOMAIN_V13 B4) is DO <label> UNTIL c; Type 13 has no compute field or extra clause (TR p. A-60)");
  Cursor d(clauses[0]);
  d.next();
  if (!is_symbol(d.peek()))
    fail("DO UNTIL (P5, DOMAIN_V13 B4) is DO <label> UNTIL c with a label as the loop end (no (PC, n) or numeric address)");
  const std::string label = d.next().raw;
  if (d.end()) fail("missing UNTIL <condition> (TR p. A-60)");
  d.expect("UNTIL", "UNTIL");
  if (d.end()) fail("missing termination after UNTIL");
  const Tok& t = d.peek();
  if (t.up != "EQ" && t.up != "NE" && t.up != "LT" && t.up != "GE" && t.up != "LE" && t.up != "GT")
    fail("DO <label> UNTIL (P5, DOMAIN_V13 B4) terminates on EQ NE LT GE LE GT only; UNTIL " + t.raw +
         " is outside the contract (LCE needs an LCNTR load, Type 12)");
  const Cond cond = parse_cond(d);
  if (d.is("(")) fail("Type 13 has no modifiers (TR p. A-60)");
  d.expect_end("after UNTIL <condition>");
  Parsed r;
  ProbeInstruction pr;
  pr.form = ProbeForm::do_until;
  pr.cond = cond;
  r.probe = pr;
  r.fix = Fixup{RelocKind::pcrel24, label};
  return r;
}

Parsed parse_instruction_v15(const std::vector<Tok>& toks, bool probe) {
  if (toks.empty()) fail("empty statement");
  Cursor c(toks);
  Cond cond = Cond::always;
  bool explicit_if = false;
  if (c.accept("IF")) {
    explicit_if = true;
    cond = parse_cond(c);
    if (c.end()) fail("missing instruction after the condition");
  }
  const auto clauses = split_clauses(toks, c.p);
  const std::string& w = clauses[0][0].up;
  if (w == "LCNTR" && clauses[0].size() >= 2 && clauses[0][1].up == "=") {
    if (explicit_if) fail("Type 12 has no condition field; IF is not allowed on a DO (TR p. A-58)");
    return parse_do(clauses);
  }
  if (w == "DO") {
    for (const auto& cl : clauses)
      for (const auto& t : cl)
        if (t.up == "LCNTR") fail("the LCNTR load must come first: LCNTR = <n>, DO <end> UNTIL LCE");
    for (std::size_t k = 0; k + 1 < clauses[0].size(); ++k)
      if (clauses[0][k].up == "UNTIL" && clauses[0][k + 1].up == "LCE")
        fail("DO ... UNTIL without an LCNTR load (Type 13) is outside the contract (DOMAIN_V7 s.1)");
    return parse_probe_do_until(clauses, explicit_if);
  }
  if (w == "JUMP" || w == "CALL" || w == "RTS") return parse_branch(clauses, cond, explicit_if);
  if (w == "RTI") fail("RTI is outside the contract (DOMAIN_V6)");
  if (w == "NOP") {
    if (clauses.size() != 1 || clauses[0].size() != 1) fail("NOP takes no operands or parallel operations");
    if (explicit_if) fail("NOP (Type 21) has no condition field");
    Parsed r;
    r.ins.op = Op::nop;
    return r;
  }
  if (w == "ELSE") fail("ELSE is only allowed after a JUMP/CALL (PC, n) or RTS clause");
  static const std::set<std::string> other = {"IDLE", "IDLE16", "EMUIDLE", "RFRAME", "CJUMP", "MODIFY", "BITREV",
                                              "PUSH", "POP", "BIT", "FLUSH", "UNTIL"};
  if (w == "MODIFY") return parse_probe_modify(clauses, explicit_if);
  if (other.count(w)) fail(clauses[0][0].raw + " is outside the contract");
  return parse_move_or_compute(clauses, cond, explicit_if, probe);
}

// System registers (TR Table A-7 p. A-25; the SREG codes of Type 18 are their rows in column 0111 of Table A-9).
const std::set<std::string>& system_registers() {
  static const std::set<std::string> s = {"MODE1", "MODE2", "IRPTL", "IMASK", "IMASKP", "ASTAT", "STKY", "USTAT1", "USTAT2"};
  return s;
}

// Contract v0.17 (DOMAIN_V17 s.1, D-053): `MODE1 = DM(<addr32>)` (Type 14 load) and `BIT SET|CLR MODE1 <data32>`
// (Type 18). Returns nullopt if the statement is neither a BIT statement nor a MODE1 = ... statement (then the v0.16
// parse applies); every other MODE1 load and every other BIT form is refused here with a v0.17 diagnostic.
std::optional<Parsed> parse_v17(const std::vector<Tok>& toks) {
  std::size_t h = 0;
  bool explicit_if = false;
  if (!toks.empty() && toks[0].up == "IF") {
    explicit_if = true;
    h = (toks.size() > 1 && toks[1].up == "NOT") ? 3 : 2;
  }
  if (h >= toks.size()) return std::nullopt;
  const bool bit = toks[h].up == "BIT";
  const bool load = toks[h].up == "MODE1" && h + 1 < toks.size() && toks[h + 1].up == "=";
  if (!bit && !load) return std::nullopt;
  const auto clauses = split_clauses(toks, h);
  Parsed r;
  lab::v17::Instruction i{};
  if (bit) {
    if (explicit_if) fail("BIT (Type 18) has no condition field; IF is not allowed (TR p. A-72)");
    if (clauses.size() != 1) fail("BIT (Type 18) has no compute field or parallel operation (TR p. A-72)");
    Cursor c(clauses[0]);
    c.next();
    if (c.end()) fail("missing bit operation after BIT (contract v0.17: SET or CLR)");
    const Tok& o = c.next();
    if (o.up == "TGL" || o.up == "TST" || o.up == "XOR")
      fail("BIT " + o.up + " is outside contract v0.17 (DOMAIN_V17 s.1: BIT SET MODE1 and BIT CLR MODE1 only)");
    if (o.up != "SET" && o.up != "CLR") fail("expected SET or CLR after BIT, got '" + o.raw + "' (TR p. A-71)");
    if (c.end()) fail("missing system register after BIT " + o.up);
    const Tok& sr = c.next();
    if (sr.up != "MODE1") {
      if (system_registers().count(sr.up))
        fail("BIT " + o.up + " " + sr.raw + " is outside contract v0.17 (DOMAIN_V17 s.1: BIT SET / CLR on MODE1 only)");
      fail("BIT " + o.up + ": expected a system register, got '" + sr.raw + "' (contract v0.17: MODE1 only)");
    }
    if (c.end()) fail("missing <data32> mask after BIT " + o.up + " MODE1");
    if (is_symbol(c.peek()))
      fail("symbol " + c.peek().raw + " as a BIT mask: the Type 18 DATA field is not relocatable (MODULE-PACKAGING.md "
           "s.3); write the mask as a number");
    const auto v = int_literal(c);
    if (!v) fail("expected a <data32> mask after BIT " + o.up + " MODE1, got '" + c.peek().raw + "'");
    c.expect_end("after the BIT mask");
    if (*v < 0 || *v > 0xFFFFFFFFLL) fail("BIT mask " + hexs(*v) + " outside 0..0xFFFFFFFF (32-bit DATA, TR p. A-72)");
    if (*v != static_cast<std::int64_t>(lab::v17::mode1_rnd32))
      fail("BIT " + o.up + " MODE1 " + hexs(*v) + ": contract v0.17 lets a MODE1 write change only RND32, so the mask "
           "must be 0x10000 (DOMAIN_V17 s.2); the word is encodable (lab-asm --contract 17 --encode) but not accepted "
           "as text");
    i.op = o.up == "SET" ? lab::v17::Op::bit_set_mode1 : lab::v17::Op::bit_clr_mode1;
    i.imm = static_cast<std::uint32_t>(*v);
    r.v17 = i;
    return r;
  }
  const char* const only = " is outside contract v0.17: MODE1 is loaded only with MODE1 = DM(<addr32>) (Type 14, DOMAIN_V17 s.1)";
  if (explicit_if) fail(std::string("conditional MODE1 load") + only + "; Type 14 has no condition field");
  if (clauses.size() != 1) fail(std::string("MODE1 load with a parallel operation") + only);
  Cursor c(clauses[0]);
  c.p = 2;
  if (c.end()) fail("missing source after MODE1 =");
  if (c.is("PM")) fail(std::string("MODE1 = PM(...)") + only);
  if (!c.is("DM")) fail("MODE1 = " + c.peek().raw + " ..." + only);
  c.next();
  const DmAddr a = parse_dm(c);
  c.expect_end("after MODE1 = DM(<addr32>)");
  if (a.kind != DmKind::abs) fail(std::string(dm_type_name(a.kind)) + " load of MODE1" + only);
  i.op = lab::v17::Op::mode1_load_abs;
  i.imm = a.value;
  if (a.sym) r.fix = Fixup{RelocKind::abs32, a.sym->symbol, a.sym->addend, true};
  r.v17 = i;
  return r;
}

// Contract v0.16 (DOMAIN_V16 s.2): with v16, `IF SZ` / `IF NOT SZ` parse as the stand-in `IF EQ` and set
// Parsed::cond16; a DO UNTIL termination SZ / NOT SZ is refused. Without v16 the v0.15 parse (and its
// diagnostics) is unchanged. With v17 (which implies v16) the v0.17 forms come first (parse_v17).
Parsed parse_instruction(const std::vector<Tok>& toks, bool probe = false, bool v16 = false, bool v17 = false) {
  if (v17)
    if (auto r = parse_v17(toks)) return *r;
  if (!v16) return parse_instruction_v15(toks, probe);
  for (std::size_t k = 0; k + 1 < toks.size(); ++k)
    if (toks[k].up == "UNTIL" &&
        (toks[k + 1].up == "SZ" || (toks[k + 1].up == "NOT" && k + 2 < toks.size() && toks[k + 2].up == "SZ")))
      fail("DO ... UNTIL " + std::string(toks[k + 1].up == "SZ" ? "SZ" : "NOT SZ") +
           ": the DO UNTIL termination does not take SZ or NOT SZ (DOMAIN_V16 s.2; EQ NE LT GE LE GT only)");
  std::optional<lab::v16::Cond> c16;
  std::vector<Tok> t = toks;
  if (t.size() >= 2 && t[0].up == "IF") {
    std::size_t n = 0;
    if (t[1].up == "SZ") {
      c16 = lab::v16::Cond::sz;
      n = 1;
    } else if (t[1].up == "NOT" && t.size() >= 3 && t[2].up == "SZ") {
      c16 = lab::v16::Cond::not_sz;
      n = 2;
    }
    if (c16) {
      Tok stand_in = t[1];
      stand_in.up = "EQ";
      stand_in.raw = n == 1 ? t[1].raw : t[1].raw + " " + t[2].raw;
      t.erase(t.begin() + 1, t.begin() + 1 + static_cast<std::ptrdiff_t>(n));
      t.insert(t.begin() + 1, stand_in);
    }
  }
  Parsed r = parse_instruction_v15(t, probe);
  r.cond16 = c16;
  return r;
}

// ---------------------------------------------------------------- source splitting
struct RawStatement {
  std::string text;  // comments blanked, newlines kept
  int line = 1;      // line of the first character of `text`
};

std::vector<RawStatement> split_statements(std::string_view src, std::string& trailing, int& trailing_line) {
  std::vector<RawStatement> out;
  std::string cur;
  int line = 1, cur_line = 1;
  std::size_t i = 0;
  auto blank = [&](char ch) { cur.push_back(ch == '\n' ? '\n' : ' '); if (ch == '\n') ++line; };
  while (i < src.size()) {
    const char ch = src[i];
    if (ch == '!') {  // asm21k comment to end of line
      while (i < src.size() && src[i] != '\n') { blank(src[i]); ++i; }
      continue;
    }
    if (ch == '/' && i + 1 < src.size() && src[i + 1] == '*') {
      const std::size_t e = src.find("*/", i + 2);
      if (e == std::string_view::npos) fail("unterminated /* comment");
      for (std::size_t k = i; k < e + 2; ++k) blank(src[k]);
      i = e + 2;
      continue;
    }
    if (ch == '{') {  // TR Table A-1 comment
      const std::size_t e = src.find('}', i + 1);
      if (e == std::string_view::npos) fail("unterminated { comment");
      for (std::size_t k = i; k <= e; ++k) blank(src[k]);
      i = e + 1;
      continue;
    }
    if (ch == '"') {
      const std::size_t e = src.find('"', i + 1);
      if (e == std::string_view::npos) fail("unterminated string");
      for (std::size_t k = i; k <= e; ++k) { cur.push_back(src[k]); if (src[k] == '\n') ++line; }
      i = e + 1;
      continue;
    }
    if (ch == ';') {
      out.push_back({cur, cur_line});
      cur.clear();
      cur_line = line;
      ++i;
      continue;
    }
    cur.push_back(ch);
    if (ch == '\n') ++line;
    ++i;
  }
  trailing = cur;
  trailing_line = cur_line;
  return out;
}

std::string normalise(std::string_view s) {
  std::string r;
  bool space = false;
  for (char ch : s) {
    if (std::isspace(static_cast<unsigned char>(ch))) { space = !r.empty(); continue; }
    if (space) r.push_back(' ');
    space = false;
    r.push_back(ch);
  }
  return r;
}

struct Pending {
  Item item;
  std::optional<Fixup> fix;
  std::optional<lab::v16::Cond> cond16;
  std::optional<lab::v17::Instruction> v17;
};

// Item::ins10: the v0.10 view of a v0.11 instruction. The MODE1 stores become op 127, which names no
// lab::v10::Op enumerator, so the projection never equals a decoded v0.10 word.
lab::v10::Instruction v10_projection(const Instruction& i) {
  constexpr int kV10Ops = static_cast<int>(lab::v10::Op::fext_se_i) + 1;
  auto op10 = [](Op o) {
    const int v = static_cast<int>(o);
    return static_cast<lab::v10::Op>(v < kV10Ops ? v : 127);
  };
  lab::v10::Instruction r{};
  r.op = op10(i.op);
  r.cond = static_cast<lab::v10::Cond>(static_cast<int>(i.cond));
  r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya;
  r.cop = op10(i.cop);
  r.else_compute = i.else_compute; r.count = i.count; r.mreg = i.mreg;
  r.dag = static_cast<lab::v10::Dag>(static_cast<int>(i.dag));
  return r;
}

// Item::ins: the v0.9 view of a v0.11 instruction. v0.10-only op or cop values become 63, which lies in
// the range of lab::v9::Op but names no enumerator, so the projection never equals a decoded v0.9 word.
lab::v9::Instruction v9_projection(const Instruction& i) {
  constexpr int kV9Ops = static_cast<int>(lab::v9::Op::dag_store_abs) + 1;
  static_assert(kV9Ops <= 63, "v0.9 sentinel op value");
  auto op9 = [](Op o) {
    const int v = static_cast<int>(o);
    return static_cast<lab::v9::Op>(v < kV9Ops ? v : 63);
  };
  lab::v9::Instruction r{};
  r.op = op9(i.op);
  r.cond = static_cast<lab::v9::Cond>(static_cast<int>(i.cond));
  r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya;
  r.cop = op9(i.cop);
  r.else_compute = i.else_compute; r.count = i.count; r.mreg = i.mreg;
  r.dag = static_cast<lab::v9::Dag>(static_cast<int>(i.dag));
  return r;
}

using Lookup = std::function<std::optional<std::pair<std::uint32_t, bool>>(const std::string&)>;

// Resolves a fixup and encodes. Throws AsmError.
// Item::ins13 of a v0.11 instruction: the same op values (lab::v13::Op extends lab::v11::Op).
lab::v13::Instruction v13_projection(const Instruction& i) {
  lab::v13::Instruction r{};
  r.op = static_cast<lab::v13::Op>(static_cast<int>(i.op));
  r.cond = i.cond;
  r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya;
  r.cop = static_cast<lab::v13::Op>(static_cast<int>(i.cop));
  r.else_compute = i.else_compute; r.count = i.count; r.mreg = i.mreg;
  r.dag = i.dag;
  return r;
}

// The contract v0.13 instruction of a P2-P5 form (DOMAIN_V13 B1-B4, contract_v13.hpp field usage).
lab::v13::Instruction v13_of_probe(const ProbeInstruction& p) {
  using O13 = lab::v13::Op;
  lab::v13::Instruction r{};
  switch (p.form) {
    case ProbeForm::jump_pc6_cond:
      // As the TRUE form built by parse_branch: the compute's fields, cop = its op.
      r = v13_projection(p.compute);
      r.cop = r.op;
      r.op = O13::jump_pc6;
      r.cond = p.cond;
      r.imm = p.imm;
      r.delayed = false;
      r.else_compute = false;
      break;
    case ProbeForm::modify:
      r.op = O13::modify;
      r.ireg = p.ireg;
      r.mreg = p.mreg;
      break;
    case ProbeForm::dm_post_cond:
      r.op = p.store ? O13::dm_store_post : O13::dm_load_post;
      r.cond = p.cond;
      r.rn = p.rn;
      r.ireg = p.ireg;
      r.mreg = p.mreg;
      break;
    case ProbeForm::do_until:
      r.op = O13::do_until;
      r.cond = p.cond;
      r.imm = p.imm;
      break;
    default:
      fail("internal: P1 has no contract instruction");
  }
  return r;
}

// Item::ins16 of a v0.13 instruction (the same values; lab::v16::Cond extends lab::v13::Cond).
lab::v16::Instruction v16_projection(const lab::v13::Instruction& i) {
  lab::v16::Instruction r{};
  r.op = i.op;
  r.cond = static_cast<lab::v16::Cond>(static_cast<int>(i.cond));
  r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya;
  r.cop = i.cop;
  r.else_compute = i.else_compute; r.count = i.count; r.mreg = i.mreg;
  r.dag = i.dag;
  return r;
}

// Sets Item::ins16 of an encoded contract item. For IF SZ / IF NOT SZ (cond16) the item was parsed and encoded
// with the stand-in EQ: encode(lab::v16::Instruction) gives the word, which must equal the EQ word with COND
// 37-33 = 8 / 24; the older views then get op values that name no enumerator.
void set_v16(Item& it, const std::optional<lab::v16::Cond>& cond16) {
  lab::v16::Instruction v = v16_projection(it.ins13);
  if (!cond16) {
    it.ins16 = v;
    return;
  }
  if (it.ins13.cond != lab::v13::Cond::eq) fail("internal: SZ stand-in condition lost");
  v.cond = *cond16;
  const Encoded e = encode(v);
  if (e.error != EncodeError::ok) fail(std::string("internal encoder rejection (") + to_string(e.error) + "): " + e.reason);
  const std::uint64_t code = *cond16 == lab::v16::Cond::sz ? 8u : 24u;
  const std::uint64_t want = (it.word & ~(std::uint64_t{0x1F} << 33)) | (code << 33);
  if (*e.word != want) fail("internal: encode(v16) " + hex12(*e.word) + " differs from the EQ word with COND " + std::to_string(code));
  it.word = *e.word;
  it.ins16 = v;
  it.ins13 = lab::v13::Instruction{};
  it.ins13.op = static_cast<lab::v13::Op>(255);
  it.ins11 = Instruction{};
  it.ins11.op = static_cast<Op>(255);
  it.ins10 = v10_projection(it.ins11);
  it.ins = v9_projection(it.ins11);
}

// Item::ins17 of an encoded v0.16 item: ins16 with the same values (lab::v17::Op extends lab::v13::Op); a probe-only
// item (ins16 op 255) gets op 255.
void set_v17(Item& it) {
  const lab::v16::Instruction& i = it.ins16;
  lab::v17::Instruction r{};
  r.op = static_cast<lab::v17::Op>(static_cast<int>(i.op));
  r.cond = i.cond;
  r.rn = i.rn; r.rx = i.rx; r.ry = i.ry; r.ireg = i.ireg; r.imm = i.imm; r.delayed = i.delayed;
  r.ra = i.ra; r.rs = i.rs; r.rxa = i.rxa; r.rya = i.rya;
  r.cop = static_cast<lab::v17::Op>(static_cast<int>(i.cop));
  r.else_compute = i.else_compute; r.count = i.count; r.mreg = i.mreg;
  r.dag = i.dag;
  it.ins17 = r;
}

// A v0.17 form (Item::ins17 holds it, imm resolved): encode(lab::v17::Instruction) gives the word; the older views get
// op values that name no enumerator.
void finish_v17(Item& it) {
  const Encoded e = encode(it.ins17);
  if (e.error != EncodeError::ok) fail(std::string("internal encoder rejection (") + to_string(e.error) + "): " + e.reason);
  it.word = *e.word;
  it.ok = true;
  it.ins16 = lab::v16::Instruction{};
  it.ins16.op = static_cast<lab::v16::Op>(255);
  it.ins13 = lab::v13::Instruction{};
  it.ins13.op = static_cast<lab::v13::Op>(255);
  it.ins11 = Instruction{};
  it.ins11.op = static_cast<Op>(255);
  it.ins10 = v10_projection(it.ins11);
  it.ins = v9_projection(it.ins11);
}

void finish(Item& it, const std::optional<Fixup>& fix, const Lookup& lookup, const Frame& frame, std::vector<Reloc>* relocs,
            std::size_t index, bool probe_ext, const std::optional<lab::v16::Cond>& cond16 = std::nullopt,
            bool v17form = false) {
  std::int64_t fix_rel = 0;  // symbol - P of the fixup (DO UNTIL body-length rule)
  if (fix) {
    auto v = lookup(fix->symbol);
    if (!v) {
      if (frame.relocatable) fail("undeclared symbol '" + fix->symbol + "' (not a label in this section and not declared .EXTERN)");
      fail("undefined label '" + fix->symbol + "'");
    }
    const std::uint32_t value = v->first;
    const bool external = v->second;
    const std::int64_t rel = static_cast<std::int64_t>(value) - static_cast<std::int64_t>(it.addr);
    fix_rel = rel;
    const std::int64_t k = fix->addend;
    const std::string expr = fix->symbol + (k > 0 ? " + " + hexs(k) : k < 0 ? " - " + hexs(-k) : std::string());
    // The resolved field: Instruction::imm, or ProbeInstruction::imm for a probe-only form.
    std::uint32_t& field = it.probe ? it.probe->imm : v17form ? it.ins17.imm : it.ins11.imm;
    switch (fix->kind) {
      case RelocKind::abs24:
        // Type 2 relocation, bits 23:0 (MODULE-PACKAGING.md s.1/s.3).
        if (k < -0x800000 || k > 0x7FFFFF) fail("addend of " + expr + " outside the 24-bit two's-complement range");
        if (frame.relocatable) {
          // Relocated against the extern (value 0) or against `sync` (value = label offset).
          const std::int64_t a = static_cast<std::int64_t>(value) + k;
          if (a < -0x800000 || a > 0x7FFFFF) fail("relocation addend of " + expr + " = " + hexs(a) + " outside the 24-bit two's-complement range");
          field = static_cast<std::uint32_t>(a) & 0xFFFFFFu;
        } else if (k == 0) {
          if (value > 0xFFFFFF) fail("branch target " + fix->symbol + " = " + hexs(value) + " outside 24 bits");
          field = value;
        } else {
          const std::int64_t t = static_cast<std::int64_t>(value) + k;
          if (t < 0 || t > 0xFFFFFF) fail("branch target " + expr + " = " + hexs(t) + " outside 0..0xFFFFFF (TR p. A-46)");
          field = static_cast<std::uint32_t>(t);
        }
        break;
      case RelocKind::abs32: {
        // Type 3 relocation, bits 31:0: Type 14 address, Type 15 modifier, Type 17 data.
        if (!external)
          fail("label " + fix->symbol + " in a DM address or data field: only .EXTERN symbols are relocated there "
               "(type 3, MODULE-PACKAGING.md s.3)");
        if (k < -0x80000000LL || k > 0x7FFFFFFFLL) fail("addend of " + expr + " outside the 32-bit two's-complement range");
        if (frame.relocatable) {
          field = static_cast<std::uint32_t>(k);
        } else {
          const std::int64_t t = static_cast<std::int64_t>(value) + k;
          if (fix->unsigned_field ? (t < 0 || t > 0xFFFFFFFFLL) : (t < -0x80000000LL || t > 0xFFFFFFFFLL))
            fail("value of " + expr + " = " + hexs(t) + (fix->unsigned_field ? " outside 0..0xFFFFFFFF (TR p. A-63)" : " does not fit in 32 bits"));
          field = static_cast<std::uint32_t>(t);
        }
        break;
      }
      case RelocKind::pcrel24:
        if (frame.relocatable && external)
          fail("PC-relative reference to external symbol " + fix->symbol +
               " would need a type 6 relocation, which lab.obj.v1 does not emit (MODULE-PACKAGING.md s.3)");
        if (frame.object_style) {
          if (value > 0xFFFFFF) fail("symbol " + fix->symbol + " outside 24 bits");
          field = value;  // asm21k object field: raw symbol value, linker subtracts P
        } else {
          if (rel < -0x800000 || rel > 0x7FFFFF) fail("PC-relative distance to " + fix->symbol + " outside the 24-bit range");
          field = static_cast<std::uint32_t>(rel) & 0xFFFFFFu;
        }
        break;
      case RelocKind::pcrel6:
        if (external) fail("6-bit PC-relative branch to external symbol " + fix->symbol + " is not supported");
        if (rel < -32 || rel > 31) fail("6-bit PC-relative distance to " + fix->symbol + " = " + std::to_string(rel) + " outside -32..31 (TR p. A-51)");
        field = static_cast<std::uint32_t>(rel) & 0x3Fu;
        break;
    }
    if (relocs) relocs->push_back(Reloc{it.addr, index, fix->symbol, fix->kind, external, value, k});
  }
  if (v17form) {
    if (it.probe || cond16) fail("internal: v0.17 form with a probe form or SZ");
    finish_v17(it);
    return;
  }
  if (it.probe && it.probe->form != ProbeForm::ureg_store_abs && it.probe->form != ProbeForm::ureg_store) {
    // P2-P5: contract v0.13 forms (DOMAIN_V13 B1-B4), encoded by encode(lab::v13::Instruction). B4 needs a
    // loop body of at least three instructions (end >= DO address + 3; the machine reports bad_sequence
    // otherwise). With --probe-ext a shorter DO UNTIL stays a probe-only form (PROBE-EXT.md P5).
    const bool short_do = it.probe->form == ProbeForm::do_until && fix && fix_rel < 3;
    if (short_do && !probe_ext)
      fail("DO " + fix->symbol + " UNTIL: the loop body must hold at least 3 instructions (end label >= DO address + 3, "
           "DOMAIN_V13 B4); here end - DO = " + std::to_string(fix_rel));
    if (!short_do) {
      const lab::v13::Instruction v = v13_of_probe(*it.probe);
      const Encoded e = encode(v);
      if (e.error != EncodeError::ok) fail(std::string("internal encoder rejection (") + to_string(e.error) + "): " + e.reason);
      // Cross-check with the PROBE-EXT encoder (the same TR fields, derived per form).
      const Encoded pe = encode_probe(*it.probe);
      if (pe.error != EncodeError::ok || *pe.word != *e.word)
        fail("internal: encode(v13) " + hex12(*e.word) + " differs from encode_probe " + (pe.word ? hex12(*pe.word) : "-"));
      it.probe.reset();
      it.word = *e.word;
      it.ok = true;
      it.ins13 = v;
      // The v0.11/v0.10/v0.9 views: op values that name no enumerator (not a form of those contracts).
      it.ins11 = Instruction{};
      it.ins11.op = static_cast<Op>(255);
      it.ins10 = v10_projection(it.ins11);
      it.ins = v9_projection(it.ins11);
      set_v16(it, cond16);
      set_v17(it);
      return;
    }
  }
  if (it.probe) {
    // Probe-only form: the contract views get op values that name no enumerator (see Item::probe).
    const Encoded pe = encode_probe(*it.probe);
    if (pe.error != EncodeError::ok) fail(std::string("internal probe encoder rejection (") + to_string(pe.error) + "): " + pe.reason);
    it.word = *pe.word;
    it.ok = true;
    it.ins11 = Instruction{};
    it.ins11.op = static_cast<Op>(255);
    it.ins13 = lab::v13::Instruction{};
    it.ins13.op = static_cast<lab::v13::Op>(255);
    it.ins16 = lab::v16::Instruction{};
    it.ins16.op = static_cast<lab::v16::Op>(255);
    it.ins17 = lab::v17::Instruction{};
    it.ins17.op = static_cast<lab::v17::Op>(255);
    it.ins10 = v10_projection(it.ins11);
    it.ins = v9_projection(it.ins11);
    if (cond16) fail("internal: probe-only form with SZ");
    return;
  }
  Encoded e = encode(it.ins11);
  if (e.error != EncodeError::ok) fail(std::string("internal encoder rejection (") + to_string(e.error) + "): " + e.reason);
  it.word = *e.word;
  it.ok = true;
  it.ins13 = v13_projection(it.ins11);
  it.ins10 = v10_projection(it.ins11);
  it.ins = v9_projection(it.ins11);
  set_v16(it, cond16);
  set_v17(it);
}

bool is_v17_form(const Item& it) {
  const int o = static_cast<int>(it.ins17.op);
  return it.ok && o >= static_cast<int>(lab::v17::Op::mode1_load_abs) && o <= static_cast<int>(lab::v17::Op::bit_clr_mode1);
}

// Contract v0.17 placement (DOMAIN_V17 s.1, "never in a delay slot or as the last instruction of a DO loop"): a v0.17
// form in one of the two delay slots of a (DB) jump / call / return, or at the end address of a DO loop of this
// program, is refused. Only what the program text shows is checked: a slot reached by a branch from outside the
// source, or a loop end set up elsewhere, is the machine's check (unsupported). Items keep their PM slot.
void check_v17_placement(Program& prog, std::uint32_t base) {
  bool any = false;
  for (const auto& it : prog.items) any = any || is_v17_form(it);
  if (!any) return;
  std::map<std::size_t, std::uint32_t> target;  // item index -> resolved symbol of its PC-relative 24-bit field
  for (const auto& r : prog.relocs)
    if (r.kind == RelocKind::pcrel24) target[r.index] = r.value;
  std::vector<std::string> why(prog.items.size());
  const std::size_t n_items = prog.items.size();
  for (std::size_t n = 0; n < n_items; ++n) {
    const Item& b = prog.items[n];
    if (!b.ok) continue;
    using O17 = lab::v17::Op;
    const O17 op = b.ins17.op;
    if (b.ins17.delayed) {
      for (std::size_t k = 1; k <= 2 && n + k < n_items; ++k)
        if (is_v17_form(prog.items[n + k]) && why[n + k].empty())
          why[n + k] = "a MODE1 write is not allowed in a delay slot (DOMAIN_V17 s.1): this is delay slot " + std::to_string(k) +
                       " of the (DB) branch at " + hexs(b.addr) + " [" + b.text + "]";
    }
    const bool is_do = op == O17::do_lce || op == O17::do_lce_r || op == O17::do_until ||
                       (b.probe && b.probe->form == ProbeForm::do_until);
    if (!is_do) continue;
    std::int64_t end = 0;
    if (auto f = target.find(n); f != target.end()) {
      end = f->second;
    } else {
      // (PC, n) loop end: the 24-bit field is end - DO address.
      const std::uint32_t raw = b.ins17.imm & 0xFFFFFFu;
      const std::int64_t rel = (raw & 0x800000u) ? static_cast<std::int64_t>(raw) - 0x1000000 : static_cast<std::int64_t>(raw);
      end = static_cast<std::int64_t>(b.addr) + rel;
    }
    const std::int64_t idx = end - static_cast<std::int64_t>(base);
    if (idx < 0 || idx >= static_cast<std::int64_t>(n_items)) continue;
    const auto e = static_cast<std::size_t>(idx);
    if (is_v17_form(prog.items[e]) && why[e].empty())
      why[e] = "a MODE1 write is not allowed as the last instruction of a DO loop (DOMAIN_V17 s.1): this is the end of the "
               "loop started at " + hexs(b.addr) + " [" + b.text + "]";
  }
  for (std::size_t n = 0; n < n_items; ++n) {
    if (why[n].empty()) continue;
    Item& it = prog.items[n];
    it.ok = false;
    it.word = 0;
    it.error = why[n];
    prog.errors.push_back({it.line, it.text, why[n]});
  }
}

}  // namespace

std::string hex12(std::uint64_t w) {
  char b[16];
  std::snprintf(b, sizeof b, "%012llx", static_cast<unsigned long long>(w));
  return b;
}

Item assemble_statement(std::string_view statement, std::uint32_t addr, const std::map<std::string, std::uint32_t>& labels,
                        const Frame& frame, bool probe_ext, int contract) {
  Item it;
  it.addr = addr;
  std::string s(statement);
  while (!s.empty() && (std::isspace(static_cast<unsigned char>(s.back())) || s.back() == ';')) s.pop_back();
  it.text = normalise(s) + ";";
  try {
    const auto toks = lex(s, 1);
    if (contract < 13 || contract > 17) fail("contract " + std::to_string(contract) + " is not one of 13, 14, 15, 16, 17");
    Parsed p = parse_instruction(toks, probe_ext, contract >= 16, contract == 17);
    it.ins11 = p.ins;
    it.probe = p.probe;
    if (p.v17) it.ins17 = *p.v17;
    Lookup lookup = [&](const std::string& sym) -> std::optional<std::pair<std::uint32_t, bool>> {
      for (const auto& [k, v] : labels)
        if (upper(k) == upper(sym)) return std::make_pair(v, false);
      for (const auto& [k, v] : frame.externs)
        if (upper(k) == upper(sym)) return std::make_pair(frame.object_style ? 0u : v, true);
      return std::nullopt;
    };
    finish(it, p.fix, lookup, frame, nullptr, 0, probe_ext, p.cond16, p.v17.has_value());
  } catch (const AsmError& e) {
    it.ok = false;
    it.word = 0;
    it.error = e.what();
  }
  return it;
}

Program assemble(std::string_view source, const Options& opt) {
  Program prog;
  const Frame& frame = opt.frame;
  const bool reloc = frame.relocatable;
  const std::uint32_t base = (frame.object_style || reloc) ? 0u : frame.base;
  std::vector<Pending> pend;
  std::map<std::string, std::pair<std::string, std::uint32_t>> labels;  // UPPER -> (spelling, addr)
  std::set<std::string> declared_extern;                                // UPPER
  std::map<std::string, std::pair<std::string, int>> extern_decl;       // UPPER -> (first spelling, line)
  std::vector<std::pair<std::string, int>> globals;                     // (spelling, line), first per name
  int segments = 0;
  auto error = [&](int line, const std::string& text, const std::string& msg) { prog.errors.push_back({line, text, msg}); };
  if (opt.contract < 13 || opt.contract > 17) {
    error(0, "", "contract " + std::to_string(opt.contract) + " is not one of 13, 14, 15, 16, 17");
    return prog;
  }

  std::string trailing;
  int trailing_line = 1;
  std::vector<RawStatement> stmts;
  try {
    stmts = split_statements(source, trailing, trailing_line);
  } catch (const AsmError& e) {
    error(0, "", e.what());
    return prog;
  }
  bool in_segment = false;
  auto define_label = [&](const Tok& t, std::uint32_t addr) {
    if (!is_symbol(t)) fail("'" + t.raw + "' cannot be a label (register or keyword)");
    if (labels.count(t.up)) fail("label '" + t.raw + "' defined twice");
    labels[t.up] = {t.raw, addr};
  };
  auto handle = [&](const RawStatement& rs, bool is_trailing) {
    std::vector<Tok> toks;
    try {
      toks = lex(rs.text, rs.line);
    } catch (const AsmError& e) {
      error(rs.line, normalise(rs.text), e.what());
      if (!is_trailing) {
        Pending p;
        p.item.addr = base + static_cast<std::uint32_t>(pend.size());
        p.item.line = rs.line;
        p.item.text = normalise(rs.text) + ";";
        p.item.error = e.what();
        pend.push_back(std::move(p));
      }
      return;
    }
    std::size_t k = 0;
    const std::uint32_t addr = base + static_cast<std::uint32_t>(pend.size());
    while (k + 1 < toks.size() && toks[k].kind == Tok::ident && toks[k + 1].up == ":") {
      try {
        define_label(toks[k], addr);
      } catch (const AsmError& e) {
        error(toks[k].line, toks[k].raw + ":", e.what());
      }
      k += 2;
    }
    if (k == toks.size()) {
      if (!is_trailing && !toks.empty()) error(toks.back().line, normalise(rs.text), "empty statement after label");
      return;  // empty statement (e.g. ';;') or trailing labels at end of file
    }
    if (is_trailing) {
      error(toks[k].line, normalise(rs.text.substr(toks[k].begin)), "missing ';' at end of file");
      return;
    }
    const std::string text = normalise(rs.text.substr(toks[k].begin)) + ";";
    const int line = toks[k].line;
    std::vector<Tok> body(toks.begin() + static_cast<std::ptrdiff_t>(k), toks.end());
    if (body[0].kind == Tok::ident && body[0].up[0] == '.') {
      try {
        const std::string& d = body[0].up;
        if (d == ".SEGMENT") {
          if (in_segment) fail(".SEGMENT inside a segment");
          std::size_t q = 1;
          if (q < body.size() && body[q].up == "/") {
            if (q + 1 >= body.size()) fail("malformed .SEGMENT");
            if (body[q + 1].up != "PM") fail("only /PM code segments are supported");
            q += 2;
          } else if (reloc) {
            fail("a lab.obj.v1 object has the single section seg_sync (PM): write .SEGMENT /PM seg_sync (MODULE-PACKAGING.md s.6 Q-G4-3)");
          }
          if (q + 1 != body.size() || body[q].kind != Tok::ident) fail("malformed .SEGMENT (expected a name)");
          if (reloc && body[q].raw != "seg_sync")
            fail("a lab.obj.v1 object has the single section seg_sync (MODULE-PACKAGING.md s.3), not " + body[q].raw);
          if (reloc && segments > 0) fail("a lab.obj.v1 object has a single .SEGMENT seg_sync (MODULE-PACKAGING.md s.3)");
          ++segments;
          in_segment = true;
        } else if (d == ".ENDSEG") {
          if (body.size() != 1) fail("malformed .ENDSEG");
          if (!in_segment) fail(".ENDSEG without .SEGMENT");
          in_segment = false;
        } else if (d == ".EXTERN" || d == ".GLOBAL") {
          if (body.size() < 2) fail("missing symbol after " + body[0].raw);
          for (std::size_t q = 1; q < body.size(); ++q) {
            if (q % 2 == 0) {
              if (body[q].up != ",") fail("expected ',' between symbols");
              continue;
            }
            if (!is_symbol(body[q])) fail("bad symbol '" + body[q].raw + "'");
            if (d == ".EXTERN") {
              if (reloc && body[q].up == "SYNC")
                fail("'" + body[q].raw + "' is the section start symbol of a lab.obj.v1 object and cannot be .EXTERN");
              declared_extern.insert(body[q].up);
              extern_decl.emplace(body[q].up, std::make_pair(body[q].raw, line));
            } else {
              bool seen = false;
              for (const auto& g : globals) seen = seen || upper(g.first) == body[q].up;
              if (!seen) globals.emplace_back(body[q].raw, line);
            }
          }
        } else {
          fail("unsupported directive " + body[0].raw);
        }
      } catch (const AsmError& e) {
        error(line, text, e.what());
      }
      return;
    }
    Pending p;
    p.item.addr = addr;
    p.item.line = line;
    p.item.text = text;
    try {
      Parsed parsed = parse_instruction(body, opt.probe_ext, opt.contract >= 16, opt.contract == 17);
      p.item.ins11 = parsed.ins;
      p.item.probe = parsed.probe;
      p.fix = parsed.fix;
      p.cond16 = parsed.cond16;
      p.v17 = parsed.v17;
      if (parsed.v17) p.item.ins17 = *parsed.v17;
    } catch (const AsmError& e) {
      p.item.error = e.what();
      error(line, text, e.what());
    }
    pend.push_back(std::move(p));
  };
  for (const auto& rs : stmts) handle(rs, false);
  handle({trailing, trailing_line}, true);
  if (in_segment) error(0, "", "missing .ENDSEG at end of file");

  if (reloc) {
    // lab.obj.v1 section rules (MODULE-PACKAGING.md s.3): `sync` is the section start, the entry is
    // the single .GLOBAL label, an extern is not also a label.
    if (auto it = labels.find("SYNC"); it != labels.end() && it->second.second != 0)
      error(0, it->second.first + ":", "label " + it->second.first + " must be at offset 0: sync is the section start of a lab.obj.v1 object");
    for (const auto& [u, d] : extern_decl)
      if (labels.count(u)) error(d.second, ".EXTERN " + d.first + ";", "symbol " + d.first + " is both .EXTERN and a label in this section");
    if (globals.size() != 1) {
      error(globals.empty() ? 0 : globals[1].second, "",
            "a lab.obj.v1 object needs exactly one .GLOBAL entry label, found " + std::to_string(globals.size()));
    } else if (auto it = labels.find(upper(globals[0].first)); it == labels.end()) {
      error(globals[0].second, ".GLOBAL " + globals[0].first + ";", ".GLOBAL " + globals[0].first + " is not a label in this section");
    } else if (it->second.second != 0) {
      error(globals[0].second, ".GLOBAL " + globals[0].first + ";",
            "entry label " + globals[0].first + " must be at offset 0 (the module enters at sync, MODULE-PACKAGING.md s.4)");
    } else {
      prog.entry = it->second.first;
    }
  }
  Lookup lookup = [&](const std::string& sym) -> std::optional<std::pair<std::uint32_t, bool>> {
    const std::string u = upper(sym);
    if (auto it = labels.find(u); it != labels.end()) return std::make_pair(it->second.second, false);
    if (reloc) {
      if (declared_extern.count(u)) return std::make_pair(0u, true);
      return std::nullopt;
    }
    for (const auto& [k, v] : frame.externs)
      if (upper(k) == u) return std::make_pair(frame.object_style ? 0u : v, true);
    if (declared_extern.count(u)) {
      if (frame.object_style) return std::make_pair(0u, true);
      fail("external symbol '" + sym + "' has no address in this frame (use --extern " + sym + "=<addr>)");
    }
    return std::nullopt;
  };
  for (std::size_t n = 0; n < pend.size(); ++n) {
    Pending& p = pend[n];
    if (p.item.error.empty()) {
      try {
        finish(p.item, p.fix, lookup, frame, &prog.relocs, n, opt.probe_ext, p.cond16, p.v17.has_value());
      } catch (const AsmError& e) {
        p.item.error = e.what();
        p.item.ok = false;
        error(p.item.line, p.item.text, e.what());
      }
    }
    prog.items.push_back(p.item);
  }
  if (opt.contract == 17) check_v17_placement(prog, base);
  for (const auto& [u, v] : labels) prog.labels[v.first] = v.second;
  if (reloc) {
    // Externs are named as first declared; at most one relocation per word (one fixup per
    // statement makes a second one unreachable in the v0.10 forms; checked anyway).
    std::set<std::size_t> seen;
    for (auto& r : prog.relocs) {
      if (r.external) {
        r.symbol = extern_decl.at(upper(r.symbol)).first;
        prog.externs.push_back(r.symbol);
      }
      if (r.kind == RelocKind::abs24 || r.kind == RelocKind::abs32)
        if (!seen.insert(r.index).second)
          error(prog.items[r.index].line, prog.items[r.index].text, "two relocations in one word are not allowed (MODULE-PACKAGING.md s.3)");
    }
    // G4-A1 Q-G4-8: only the referenced declared names, sorted by byte value.
    std::sort(prog.externs.begin(), prog.externs.end());
    prog.externs.erase(std::unique(prog.externs.begin(), prog.externs.end()), prog.externs.end());
  }
  std::stable_sort(prog.errors.begin(), prog.errors.end(), [](const Diagnostic& a, const Diagnostic& b) { return a.line < b.line; });
  if (!opt.keep_going && !prog.errors.empty()) {
    prog.items.clear();
    prog.relocs.clear();
  }
  return prog;
}

const char* kind_name(RelocKind k) {
  switch (k) {
    case RelocKind::abs24: return "abs24";
    case RelocKind::pcrel24: return "pcrel24";
    case RelocKind::pcrel6: return "pcrel6";
    case RelocKind::abs32: return "abs32";
  }
  return "?";
}

std::vector<ObjReloc> object_relocs(const Program& p) {
  std::vector<ObjReloc> out;
  for (const auto& r : p.relocs) {
    if (r.kind != RelocKind::abs24 && r.kind != RelocKind::abs32) continue;  // PC-relative: none
    ObjReloc o;
    o.word = r.index;
    o.type = r.kind == RelocKind::abs24 ? 2 : 3;
    o.symbol = r.external ? r.symbol : std::string("sync");
    o.addend = r.external ? r.addend : static_cast<std::int64_t>(r.value) + r.addend;
    out.push_back(o);
  }
  std::stable_sort(out.begin(), out.end(), [](const ObjReloc& a, const ObjReloc& b) { return a.word < b.word; });
  return out;
}

std::string object_json(const Program& p) {
  std::string o = "{\"schema\":\"lab.obj.v1\",\"section\":\"seg_sync\",\"space\":\"pm\",\"entry\":\"" + p.entry +
                  "\",\"words\":[";
  for (std::size_t k = 0; k < p.items.size(); ++k) o += (k ? ",\"" : "\"") + hex12(p.items[k].word) + "\"";
  o += "],\"relocs\":[";
  const auto rs = object_relocs(p);
  for (std::size_t k = 0; k < rs.size(); ++k) {
    o += (k ? ",{" : "{");
    o += "\"word\":" + std::to_string(rs[k].word) + ",\"type\":" + std::to_string(rs[k].type) + ",\"symbol\":\"" + rs[k].symbol +
         "\",\"addend\":" + std::to_string(rs[k].addend) + "}";
  }
  o += "],\"externs\":[";
  for (std::size_t k = 0; k < p.externs.size(); ++k) o += (k ? ",\"" : "\"") + p.externs[k] + "\"";
  o += "]}\n";
  return o;
}

std::string listing(const Program& p) {
  std::ostringstream o;
  for (const auto& it : p.items) {
    char head[48];
    std::snprintf(head, sizeof head, "%06x %s %5d  ", static_cast<unsigned>(it.addr), it.ok ? hex12(it.word).c_str() : "------------",
                  it.line);
    o << head << it.text;
    if (!it.ok) o << "    ! error: " << it.error;
    o << "\n";
  }
  if (!p.relocs.empty()) {
    o << "! relocations\n";
    for (const auto& r : p.relocs) {
      char b[96];
      const char* k = kind_name(r.kind);
      std::snprintf(b, sizeof b, "!   %06x %-8s %s %06x ", static_cast<unsigned>(r.addr), k, r.external ? "extern" : "local ",
                    static_cast<unsigned>(r.value));
      o << b << r.symbol << "\n";
    }
  }
  return o.str();
}

}  // namespace lab::assembler
