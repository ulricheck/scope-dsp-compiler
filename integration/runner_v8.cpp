// G3g integration runner for contract v0.8 (derived from runner_v7.cpp; protocol unchanged, new op names). Links lab_decoder + lab_machine and
// contains no ISA or numeric logic. Stateful line protocol (one reply per line):
//
//   reset                          -> ok              fresh lab::v8::Machine
//   pm <addr6> <word>              -> ok              program word (hex, word up to 16 digits)
//   region <first8> <last8> <r> <w>-> ok              r,w in {0,1}
//   dm <addr8> <val8>              -> ok
//   reg r|i|l <idx> <val8>         -> ok
//   status <hex5>                  -> ok              19-bit mask, DOMAIN_V3..V7 "Text encodings"
//   pc <addr6>                     -> ok
//   pending <slots> <target6>      -> ok
//   stack <hex6,...|->             -> ok              PC stack, top last (DOMAIN_V6 section 4)
//   loops <end6>:<rem8>,...|-      -> ok              loop stack, innermost last (DOMAIN_V7 section 4)
//   decode <word>                  -> decode <err> <op> <cond> <rn> <rx> <ry> <ireg> <imm8> <delayed> <ra> <rs> <rxa> <rya> <cop> <else> <count8>   ('-' fields on error)
//   step                           -> step <err>
//   run <stop6> <max>              -> run <err> <steps> <pc6>
//   exec <op> <cond> <rn> <rx> <ry> <ireg> <imm8> <delayed> <ra> <rs> <rxa> <rya> <cop> <else> <count8>  -> exec <err>   (logical instruction on current machine)
//   dump                           -> dump r=<16 x hex8> i=<8> l=<8> st=<hex5> pc=<hex6> pend=<n>,<hex6> dm=<addr:val,...> stk=<hex6,...|-> lstk=<end6>:<rem8>,...|-
//
// Malformed input -> "error <reason>", and the process exits 3 at end of input.
#include "lab/contract_v8.hpp"

#include <charconv>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace v2 = lab::v8;  // alias kept short; this is v0.8

namespace {

const char* err_name(v2::Error e) {
  switch (e) {
    case v2::Error::ok: return "ok";
    case v2::Error::bad_word: return "bad_word";
    case v2::Error::unsupported: return "unsupported";
    case v2::Error::bad_register: return "bad_register";
    case v2::Error::unsupported_number: return "unsupported_number";
    case v2::Error::bad_address: return "bad_address";
    case v2::Error::unsupported_state: return "unsupported_state";
    case v2::Error::step_limit: return "step_limit";
    case v2::Error::bad_sequence: return "bad_sequence";
  }
  return "invalid_error_value";
}

const char* op_name(v2::Op op) {
  switch (op) {
    case v2::Op::mul_f32: return "mul_f32";
    case v2::Op::mul_ssfr: return "mul_ssfr";
    case v2::Op::add_f32: return "add_f32";
    case v2::Op::sub_f32: return "sub_f32";
    case v2::Op::pass_f32: return "pass_f32";
    case v2::Op::comp_f32: return "comp_f32";
    case v2::Op::add_i32: return "add_i32";
    case v2::Op::dm_load: return "dm_load";
    case v2::Op::dm_store: return "dm_store";
    case v2::Op::dm_load_abs: return "dm_load_abs";
    case v2::Op::dm_store_abs: return "dm_store_abs";
    case v2::Op::load_imm: return "load_imm";
    case v2::Op::jump: return "jump";
    case v2::Op::nop: return "nop";
    case v2::Op::mf_mul_add: return "mf_mul_add";
    case v2::Op::mf_mul_sub: return "mf_mul_sub";
    case v2::Op::addsub_f32: return "addsub_f32";
    case v2::Op::mf_mul_addsub: return "mf_mul_addsub";
    case v2::Op::jump_pc: return "jump_pc";
    case v2::Op::call: return "call";
    case v2::Op::call_pc: return "call_pc";
    case v2::Op::rts: return "rts";
    case v2::Op::jump_pc6: return "jump_pc6";
    case v2::Op::call_pc6: return "call_pc6";
    case v2::Op::do_lce: return "do_lce";
    case v2::Op::do_lce_r: return "do_lce_r";
    case v2::Op::sub_i32: return "sub_i32";
    case v2::Op::add_ci_i32: return "add_ci_i32";
    case v2::Op::sub_ci_i32: return "sub_ci_i32";
    case v2::Op::pass_i32: return "pass_i32";
    case v2::Op::comp_i32: return "comp_i32";
    case v2::Op::and_i32: return "and_i32";
    case v2::Op::or_i32: return "or_i32";
    case v2::Op::xor_i32: return "xor_i32";
    case v2::Op::not_i32: return "not_i32";
    case v2::Op::min_i32: return "min_i32";
    case v2::Op::max_i32: return "max_i32";
    case v2::Op::clip_i32: return "clip_i32";
    case v2::Op::abs_f32: return "abs_f32";
    case v2::Op::neg_f32: return "neg_f32";
    case v2::Op::min_f32: return "min_f32";
    case v2::Op::max_f32: return "max_f32";
    case v2::Op::fix_f32: return "fix_f32";
    case v2::Op::trunc_f32: return "trunc_f32";
    case v2::Op::fix_by_f32: return "fix_by_f32";
    case v2::Op::trunc_by_f32: return "trunc_by_f32";
    case v2::Op::float_i32: return "float_i32";
    case v2::Op::float_by_i32: return "float_by_i32";
  }
  return "invalid_op_value";
}

bool parse_op(std::string_view s, v2::Op& op) {
  for (int k = 0; k <= static_cast<int>(v2::Op::float_by_i32); ++k)
    if (s == op_name(static_cast<v2::Op>(k))) { op = static_cast<v2::Op>(k); return true; }
  return false;
}

const char* cond_name(v2::Cond c) {
  switch (c) {
    case v2::Cond::always: return "always";
    case v2::Cond::eq: return "eq";
    case v2::Cond::ne: return "ne";
    case v2::Cond::lt: return "lt";
    case v2::Cond::ge: return "ge";
    case v2::Cond::le: return "le";
    case v2::Cond::gt: return "gt";
  }
  return "invalid_cond_value";
}

bool parse_cond(std::string_view s, v2::Cond& c) {
  for (int k = 0; k <= static_cast<int>(v2::Cond::gt); ++k)
    if (s == cond_name(static_cast<v2::Cond>(k))) { c = static_cast<v2::Cond>(k); return true; }
  return false;
}

template <class T>
bool hex(std::string_view s, std::size_t max_digits, T& out) {
  if (s.empty() || s.size() > max_digits) return false;
  for (char c : s)
    if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
  auto [p, ec] = std::from_chars(s.data(), s.data() + s.size(), out, 16);
  return ec == std::errc{} && p == s.data() + s.size();
}

bool dec(std::string_view s, std::uint64_t max, std::uint64_t& out) {
  if (s.empty() || s.size() > 20) return false;
  for (char c : s)
    if (c < '0' || c > '9') return false;
  auto [p, ec] = std::from_chars(s.data(), s.data() + s.size(), out, 10);
  return ec == std::errc{} && p == s.data() + s.size() && out <= max;
}

// DOMAIN_V3 bit order from bit 0.
#define LAB_V3_STATUS_BITS(X) X(az) X(av) X(an) X(ac) X(as) X(ai) X(af) X(mn) X(mv) X(mu) X(mi) \
  X(aus) X(avs) X(aos) X(ais) X(mos) X(mvs) X(mus) X(mis)

unsigned status_bits(const v2::Status& s) {
  unsigned b = 0, k = 0;
#define X(f) b |= (s.f ? 1u : 0u) << k++;
  LAB_V3_STATUS_BITS(X)
#undef X
  return b;
}

v2::Status status_from(unsigned b) {
  v2::Status s;
  unsigned k = 0;
#define X(f) s.f = (b >> k++) & 1u;
  LAB_V3_STATUS_BITS(X)
#undef X
  return s;
}

std::string dump(const v2::Machine& m) {
  std::string o = "dump r=";
  char b[80];
  for (std::size_t k = 0; k < m.r.size(); ++k) {
    std::snprintf(b, sizeof b, "%s%08x", k ? "," : "", static_cast<unsigned>(m.r[k]));
    o += b;
  }
  o += " i=";
  for (std::size_t k = 0; k < m.i.size(); ++k) {
    std::snprintf(b, sizeof b, "%s%08x", k ? "," : "", static_cast<unsigned>(m.i[k]));
    o += b;
  }
  o += " l=";
  for (std::size_t k = 0; k < m.l.size(); ++k) {
    std::snprintf(b, sizeof b, "%s%08x", k ? "," : "", static_cast<unsigned>(m.l[k]));
    o += b;
  }
  std::snprintf(b, sizeof b, " st=%05x pc=%06x pend=%u,%06x", status_bits(m.status),
                static_cast<unsigned>(m.pc), m.pending_slots, static_cast<unsigned>(m.pending_target));
  o += b;
  o += " dm=";
  bool first = true;
  for (const auto& [a, v] : m.dm) {
    std::snprintf(b, sizeof b, "%s%08x:%08x", first ? "" : ",", static_cast<unsigned>(a), static_cast<unsigned>(v));
    o += b;
    first = false;
  }
  o += " stk=";
  if (m.pc_stack.empty()) o += "-";
  for (std::size_t k = 0; k < m.pc_stack.size(); ++k) {
    std::snprintf(b, sizeof b, "%s%06x", k ? "," : "", static_cast<unsigned>(m.pc_stack[k]));
    o += b;
  }
  o += " lstk=";
  if (m.loop_stack.empty()) o += "-";
  for (std::size_t k = 0; k < m.loop_stack.size(); ++k) {
    std::snprintf(b, sizeof b, "%s%06x:%08x", k ? "," : "", static_cast<unsigned>(m.loop_stack[k].end),
                  static_cast<unsigned>(m.loop_stack[k].remaining));
    o += b;
  }
  return o;
}

}  // namespace

int main() {
  std::ios::sync_with_stdio(false);
  v2::Machine m;
  std::string line;
  int failures = 0;
  auto bad = [&](const char* why) { std::cout << "error " << why << '\n'; ++failures; };
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::vector<std::string> t;
    for (std::string w; in >> w;) t.push_back(w);
    if (t.empty()) continue;
    const std::string& c = t[0];
    std::uint64_t a = 0, b = 0, x = 0, y = 0;
    if (c == "reset" && t.size() == 1) {
      m = v2::Machine{};
      std::cout << "ok\n";
    } else if (c == "pm" && t.size() == 3) {
      if (!hex(t[1], 6, a) || !hex(t[2], 16, b)) { bad("bad_args"); continue; }
      m.pm[static_cast<std::uint32_t>(a)] = b;
      std::cout << "ok\n";
    } else if (c == "region" && t.size() == 5) {
      if (!hex(t[1], 8, a) || !hex(t[2], 8, b) || !dec(t[3], 1, x) || !dec(t[4], 1, y)) { bad("bad_args"); continue; }
      m.regions.push_back({static_cast<std::uint32_t>(a), static_cast<std::uint32_t>(b), x == 1, y == 1});
      std::cout << "ok\n";
    } else if (c == "dm" && t.size() == 3) {
      if (!hex(t[1], 8, a) || !hex(t[2], 8, b)) { bad("bad_args"); continue; }
      m.dm[static_cast<std::uint32_t>(a)] = static_cast<std::uint32_t>(b);
      std::cout << "ok\n";
    } else if (c == "reg" && t.size() == 4) {
      if (!dec(t[2], 15, a) || !hex(t[3], 8, b)) { bad("bad_args"); continue; }
      const auto v = static_cast<std::uint32_t>(b);
      if (t[1] == "r") m.r[a] = v;
      else if (t[1] == "i" && a < 8) m.i[a] = v;
      else if (t[1] == "l" && a < 8) m.l[a] = v;
      else { bad("bad_args"); continue; }
      std::cout << "ok\n";
    } else if (c == "status" && t.size() == 2) {
      if (!hex(t[1], 5, a) || a >= (1u << 19)) { bad("bad_args"); continue; }
      m.status = status_from(static_cast<unsigned>(a));
      std::cout << "ok\n";
    } else if (c == "pc" && t.size() == 2) {
      if (!hex(t[1], 6, a)) { bad("bad_args"); continue; }
      m.pc = static_cast<std::uint32_t>(a);
      std::cout << "ok\n";
    } else if (c == "pending" && t.size() == 3) {
      if (!dec(t[1], 2, a) || !hex(t[2], 6, b)) { bad("bad_args"); continue; }
      m.pending_slots = static_cast<unsigned>(a);
      m.pending_target = static_cast<std::uint32_t>(b);
      std::cout << "ok\n";
    } else if (c == "stack" && t.size() == 2) {
      std::vector<std::uint32_t> st;
      bool okk = true;
      if (t[1] != "-") {
        std::stringstream ss(t[1]);
        for (std::string e; std::getline(ss, e, ',');) {
          if (!hex(e, 6, a)) { okk = false; break; }
          st.push_back(static_cast<std::uint32_t>(a));
        }
      }
      if (!okk || st.size() > 64) { bad("bad_args"); continue; }
      m.pc_stack = st;
      std::cout << "ok\n";
    } else if (c == "loops" && t.size() == 2) {
      std::vector<v2::Loop> ls;
      bool okk = true;
      if (t[1] != "-") {
        std::stringstream ss(t[1]);
        for (std::string e; std::getline(ss, e, ',');) {
          const auto colon = e.find(':');
          if (colon == std::string::npos || !hex(std::string_view(e).substr(0, colon), 6, a) ||
              !hex(std::string_view(e).substr(colon + 1), 8, b)) { okk = false; break; }
          ls.push_back({static_cast<std::uint32_t>(a), static_cast<std::uint32_t>(b)});
        }
      }
      if (!okk || ls.size() > 64) { bad("bad_args"); continue; }
      m.loop_stack = ls;
      std::cout << "ok\n";
    } else if (c == "decode" && t.size() == 2) {
      if (!hex(t[1], 16, a)) { bad("bad_args"); continue; }
      const v2::Decoded d = v2::decode(a);
      std::cout << "decode " << err_name(d.error);
      if (d.instruction) {
        const auto& i = *d.instruction;
        char buf[220];
        std::snprintf(buf, sizeof buf, " %s %s %u %u %u %u %08x %d %u %u %u %u %s %d %08x", op_name(i.op), cond_name(i.cond),
                      i.rn, i.rx, i.ry, i.ireg, static_cast<unsigned>(i.imm), i.delayed ? 1 : 0, i.ra, i.rs, i.rxa, i.rya,
                      op_name(i.cop), i.else_compute ? 1 : 0, static_cast<unsigned>(i.count));
        std::cout << buf;
      } else {
        std::cout << " - - - - - - - - - - - - - - -";
      }
      if ((d.error == v2::Error::ok) != d.instruction.has_value()) std::cout << " CONTRACT_VIOLATION";
      std::cout << '\n';
    } else if (c == "step" && t.size() == 1) {
      std::cout << "step " << err_name(v2::step(m)) << '\n';
    } else if (c == "run" && t.size() == 3) {
      if (!hex(t[1], 6, a) || !dec(t[2], 100000000, b)) { bad("bad_args"); continue; }
      const v2::RunResult r = v2::run(m, static_cast<std::uint32_t>(a), b);
      char buf[64];
      std::snprintf(buf, sizeof buf, " %llu %06x", static_cast<unsigned long long>(r.steps), static_cast<unsigned>(r.pc));
      std::cout << "run " << err_name(r.error) << buf << '\n';
    } else if (c == "exec" && t.size() == 16) {
      v2::Instruction i{};
      std::uint64_t rn = 0, rx = 0, ry = 0, ir = 0, imm = 0, dl = 0, ra = 0, rs = 0, rxa = 0, rya = 0, el = 0, cnt = 0;
      if (!parse_op(t[1], i.op) || !parse_cond(t[2], i.cond) || !dec(t[3], 0xffffffffULL, rn) ||
          !dec(t[4], 0xffffffffULL, rx) || !dec(t[5], 0xffffffffULL, ry) || !dec(t[6], 0xffffffffULL, ir) ||
          !hex(t[7], 8, imm) || !dec(t[8], 1, dl) || !dec(t[9], 0xffffffffULL, ra) || !dec(t[10], 0xffffffffULL, rs) ||
          !dec(t[11], 0xffffffffULL, rxa) || !dec(t[12], 0xffffffffULL, rya) || !parse_op(t[13], i.cop) ||
          !dec(t[14], 1, el) || !hex(t[15], 8, cnt)) {
        bad("bad_args");
        continue;
      }
      i.rn = static_cast<unsigned>(rn); i.rx = static_cast<unsigned>(rx); i.ry = static_cast<unsigned>(ry);
      i.ireg = static_cast<unsigned>(ir); i.imm = static_cast<std::uint32_t>(imm); i.delayed = dl == 1;
      i.ra = static_cast<unsigned>(ra); i.rs = static_cast<unsigned>(rs);
      i.rxa = static_cast<unsigned>(rxa); i.rya = static_cast<unsigned>(rya);
      i.else_compute = el == 1;
      i.count = static_cast<std::uint32_t>(cnt);
      std::cout << "exec " << err_name(v2::execute(m, i)) << '\n';
    } else if (c == "dump" && t.size() == 1) {
      std::cout << dump(m) << '\n';
    } else {
      bad("unknown_command");
    }
  }
  std::cout.flush();
  return failures == 0 ? 0 : 3;
}
