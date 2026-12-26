// G3 integration runner for contract v0.2. Links lab_decoder + lab_machine and
// contains no ISA or numeric logic. Stateful line protocol (one reply per line):
//
//   reset                          -> ok              fresh lab::v2::Machine
//   pm <addr6> <word>              -> ok              program word (hex, word up to 16 digits)
//   region <first8> <last8> <r> <w>-> ok              r,w in {0,1}
//   dm <addr8> <val8>              -> ok
//   reg r|i|l <idx> <val8>         -> ok
//   status <hex2>                  -> ok              mn=1 mv=2 mu=4 mi=8 mos=16 mvs=32 mus=64 mis=128
//   pc <addr6>                     -> ok
//   pending <slots> <target6>      -> ok
//   decode <word>                  -> decode <err> <op> <rn> <rx> <ry> <ireg> <imm8> <delayed>   ('-' fields on error)
//   step                           -> step <err>
//   run <stop6> <max>              -> run <err> <steps> <pc6>
//   exec <op> <rn> <rx> <ry> <ireg> <imm8> <delayed>  -> exec <err>   (logical instruction on current machine)
//   dump                           -> dump r=<16 x hex8> i=<8> l=<8> st=<hex2> pc=<hex6> pend=<n>,<hex6> dm=<addr:val,...>
//
// Malformed input -> "error <reason>", and the process exits 3 at end of input.
#include "lab/contract_v2.hpp"

#include <charconv>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace v2 = lab::v2;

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
    case v2::Op::dm_load: return "dm_load";
    case v2::Op::dm_store: return "dm_store";
    case v2::Op::jump: return "jump";
  }
  return "invalid_op_value";
}

bool parse_op(std::string_view s, v2::Op& op) {
  if (s == "mul_f32") op = v2::Op::mul_f32;
  else if (s == "mul_ssfr") op = v2::Op::mul_ssfr;
  else if (s == "dm_load") op = v2::Op::dm_load;
  else if (s == "dm_store") op = v2::Op::dm_store;
  else if (s == "jump") op = v2::Op::jump;
  else return false;
  return true;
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

unsigned status_bits(const v2::MulStatus& s) {
  return (s.mn ? 1u : 0u) | (s.mv ? 2u : 0u) | (s.mu ? 4u : 0u) | (s.mi ? 8u : 0u) |
         (s.mos ? 16u : 0u) | (s.mvs ? 32u : 0u) | (s.mus ? 64u : 0u) | (s.mis ? 128u : 0u);
}

v2::MulStatus status_from(unsigned b) {
  v2::MulStatus s;
  s.mn = b & 1u; s.mv = b & 2u; s.mu = b & 4u; s.mi = b & 8u;
  s.mos = b & 16u; s.mvs = b & 32u; s.mus = b & 64u; s.mis = b & 128u;
  return s;
}

std::string dump(const v2::Machine& m) {
  std::string o = "dump r=";
  char b[32];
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
  std::snprintf(b, sizeof b, " st=%02x pc=%06x pend=%u,%06x", status_bits(m.status),
                static_cast<unsigned>(m.pc), m.pending_slots, static_cast<unsigned>(m.pending_target));
  o += b;
  o += " dm=";
  bool first = true;
  for (const auto& [a, v] : m.dm) {
    std::snprintf(b, sizeof b, "%s%08x:%08x", first ? "" : ",", static_cast<unsigned>(a), static_cast<unsigned>(v));
    o += b;
    first = false;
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
      if (!hex(t[1], 2, a)) { bad("bad_args"); continue; }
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
    } else if (c == "decode" && t.size() == 2) {
      if (!hex(t[1], 16, a)) { bad("bad_args"); continue; }
      const v2::Decoded d = v2::decode(a);
      std::cout << "decode " << err_name(d.error);
      if (d.instruction) {
        const auto& i = *d.instruction;
        char buf[96];
        std::snprintf(buf, sizeof buf, " %s %u %u %u %u %08x %d", op_name(i.op), i.rn, i.rx, i.ry, i.ireg,
                      static_cast<unsigned>(i.imm), i.delayed ? 1 : 0);
        std::cout << buf;
      } else {
        std::cout << " - - - - - - -";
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
    } else if (c == "exec" && t.size() == 8) {
      v2::Instruction i{};
      std::uint64_t rn = 0, rx = 0, ry = 0, ir = 0, imm = 0, dl = 0;
      if (!parse_op(t[1], i.op) || !dec(t[2], 0xffffffffULL, rn) || !dec(t[3], 0xffffffffULL, rx) ||
          !dec(t[4], 0xffffffffULL, ry) || !dec(t[5], 0xffffffffULL, ir) || !hex(t[6], 8, imm) || !dec(t[7], 1, dl)) {
        bad("bad_args");
        continue;
      }
      i.rn = static_cast<unsigned>(rn); i.rx = static_cast<unsigned>(rx); i.ry = static_cast<unsigned>(ry);
      i.ireg = static_cast<unsigned>(ir); i.imm = static_cast<std::uint32_t>(imm); i.delayed = dl == 1;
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
