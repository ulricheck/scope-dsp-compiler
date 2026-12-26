// G2 integration runner. Links lab_decoder and lab_machine; contains no ISA or
// numeric logic of its own. Line protocol on stdin/stdout (one reply per line):
//
//   decode <word-hex>
//     -> decode <status> <dst> <lhs> <rhs> <op>   (indices/op are '-' on error)
//   step <word-hex> <r0> ... <r15>                (registers: 8 hex digits)
//     -> step <decode-status> <exec-status> <r0> ... <r15>
//        exec-status is '-' when decoding failed (no execution happens).
//   exec <op> <dst> <lhs> <rhs> <r0> ... <r15>    (logical instruction, decimal
//     indices up to 2^32-1; op in move|add_f32|sub_f32|mul_f32)
//     -> exec <exec-status> <r0> ... <r15>
//
// Malformed input lines produce "error <reason>" and a non-zero exit status at
// end of input, so the driver can never mistake a parse failure for a result.
#include "lab/contract.hpp"

#include <charconv>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

namespace {

const char* error_name(lab::Error e) {
  switch (e) {
    case lab::Error::ok: return "ok";
    case lab::Error::bad_word: return "bad_word";
    case lab::Error::unsupported: return "unsupported";
    case lab::Error::bad_register: return "bad_register";
    case lab::Error::unsupported_number: return "unsupported_number";
  }
  return "invalid_error_value";
}

const char* op_name(lab::Op op) {
  switch (op) {
    case lab::Op::move: return "move";
    case lab::Op::add_f32: return "add_f32";
    case lab::Op::sub_f32: return "sub_f32";
    case lab::Op::mul_f32: return "mul_f32";
  }
  return "invalid_op_value";
}

bool parse_op(std::string_view s, lab::Op& op) {
  if (s == "move") op = lab::Op::move;
  else if (s == "add_f32") op = lab::Op::add_f32;
  else if (s == "sub_f32") op = lab::Op::sub_f32;
  else if (s == "mul_f32") op = lab::Op::mul_f32;
  else return false;
  return true;
}

template <class T>
bool parse_hex(std::string_view s, std::size_t max_digits, T& out) {
  if (s.empty() || s.size() > max_digits) return false;
  for (char c : s)
    if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
  auto [p, ec] = std::from_chars(s.data(), s.data() + s.size(), out, 16);
  return ec == std::errc{} && p == s.data() + s.size();
}

bool parse_dec(std::string_view s, unsigned& out) {
  if (s.empty() || s.size() > 10) return false;
  for (char c : s)
    if (c < '0' || c > '9') return false;
  std::uint64_t v = 0;
  auto [p, ec] = std::from_chars(s.data(), s.data() + s.size(), v, 10);
  if (ec != std::errc{} || p != s.data() + s.size() || v > 0xffffffffULL) return false;
  out = static_cast<unsigned>(v);
  return true;
}

bool parse_regs(const std::vector<std::string>& t, std::size_t first, lab::State& s) {
  if (t.size() != first + 16) return false;
  for (std::size_t i = 0; i < 16; ++i)
    if (t[first + i].size() != 8 || !parse_hex(t[first + i], 8, s.r[i])) return false;
  return true;
}

std::string regs(const lab::State& s) {
  std::string out;
  char buf[10];
  for (auto v : s.r) {
    std::snprintf(buf, sizeof buf, " %08x", static_cast<unsigned>(v));
    out += buf;
  }
  return out;
}

}  // namespace

int main() {
  std::ios::sync_with_stdio(false);
  std::string line;
  int failures = 0;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::vector<std::string> t;
    for (std::string w; in >> w;) t.push_back(w);
    if (t.empty()) continue;
    const std::string& cmd = t[0];
    if (cmd == "decode" && t.size() == 2) {
      std::uint64_t w = 0;
      if (!parse_hex(t[1], 16, w)) { std::cout << "error bad_hex\n"; ++failures; continue; }
      const lab::Decoded d = lab::decode(w);
      std::cout << "decode " << error_name(d.error);
      if (d.instruction) {
        const auto& i = *d.instruction;
        std::cout << ' ' << i.dst << ' ' << i.lhs << ' ' << i.rhs << ' ' << op_name(i.op);
      } else {
        std::cout << " - - - -";
      }
      // Contract: an error never carries an instruction; ok always carries one.
      if ((d.error == lab::Error::ok) != d.instruction.has_value()) std::cout << " CONTRACT_VIOLATION";
      std::cout << '\n';
    } else if (cmd == "step" && t.size() == 18) {
      std::uint64_t w = 0;
      lab::State s;
      if (!parse_hex(t[1], 16, w) || !parse_regs(t, 2, s)) { std::cout << "error bad_args\n"; ++failures; continue; }
      const lab::Decoded d = lab::decode(w);
      std::cout << "step " << error_name(d.error);
      if (d.error == lab::Error::ok && d.instruction) {
        const lab::Error e = lab::execute(s, *d.instruction);
        std::cout << ' ' << error_name(e);
      } else {
        std::cout << " -";
      }
      std::cout << regs(s) << '\n';
    } else if (cmd == "exec" && t.size() == 21) {
      lab::Instruction ins{};
      lab::State s;
      if (!parse_op(t[1], ins.op) || !parse_dec(t[2], ins.dst) || !parse_dec(t[3], ins.lhs) ||
          !parse_dec(t[4], ins.rhs) || !parse_regs(t, 5, s)) {
        std::cout << "error bad_args\n"; ++failures; continue;
      }
      const lab::Error e = lab::execute(s, ins);
      std::cout << "exec " << error_name(e) << regs(s) << '\n';
    } else {
      std::cout << "error unknown_command\n";
      ++failures;
    }
  }
  std::cout.flush();
  return failures == 0 ? 0 : 3;
}
