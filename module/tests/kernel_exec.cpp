// module_kernel_exec: run kernel words in the lab machine (lab::v2::run).
//
//   steps <integration/kernels/gain.tsv>
//       Runs the coordinator's gain words for I7 = 0 and 1 and checks that the
//       sync kernel takes exactly 5 steps (= instruction count used by the
//       cycle model) and writes only the output word.
//   spec  (reads a spec on stdin)
//       pm <addr> <word48hex> | dm <addr> <value32hex> | wr <addr> | i7 <v> |
//       stop <addr> | nop_literal    (addresses hex). Prints "error <e>",
//       "steps <n>", "pc <hex>" and every DM word as "dm <addr> <value>".
//
// nop_literal: NOP (TR Type 21, p. A-77, word 000000000000) is not a contract
// v0.2 form, so lab::v2::step returns `unsupported` for it. With this keyword
// the harness first records that pure lab_machine result ("pure_error",
// "pure_steps", "pure_pc"), then reruns and, only when step() returns
// `unsupported` for a word that is exactly 000000000000, applies the TR
// semantics "only increments the fetch address" with the contract's own
// pc/delay-slot bookkeeping (DOMAIN_V2 `step` rule 3). No other word is ever
// emulated outside lab_machine.
#include <cstdint>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

#include "lab/contract_v2.hpp"

namespace {

const char* err_name(lab::v2::Error e) {
  using E = lab::v2::Error;
  switch (e) {
    case E::ok: return "ok";
    case E::bad_word: return "bad_word";
    case E::unsupported: return "unsupported";
    case E::bad_register: return "bad_register";
    case E::unsupported_number: return "unsupported_number";
    case E::bad_address: return "bad_address";
    case E::unsupported_state: return "unsupported_state";
    case E::step_limit: return "step_limit";
    case E::bad_sequence: return "bad_sequence";
  }
  return "?";
}

int run_steps(const std::string& path) {
  std::ifstream in(path);
  if (!in) { std::cerr << "cannot open " << path << "\n"; return 2; }
  std::string line;
  std::getline(in, line);
  lab::v2::Machine base;
  std::uint32_t first = 0;
  bool have_first = false;
  int n = 0;
  while (std::getline(in, line)) {
    std::istringstream ss(line);
    std::string addr, word;
    if (!std::getline(ss, addr, '\t') || !std::getline(ss, word, '\t')) continue;
    const auto a = static_cast<std::uint32_t>(std::stoul(addr, nullptr, 16));
    if (!have_first) { first = a; have_first = true; }
    base.pm[a] = std::stoull(word, nullptr, 16);
    ++n;
  }
  if (n != 5) { std::cerr << "expected 5 words\n"; return 1; }
  int fails = 0;
  for (std::uint32_t i7 = 0; i7 < 2; ++i7) {
    lab::v2::Machine m = base;
    m.pc = first;
    m.i[7] = i7;
    m.regions = {{0xC100, 0xC105, true, true}};
    m.dm[0xC100 + i7] = 0x40000000u;  // In  = 0.5
    m.dm[0xC102 + i7] = 0x40000000u;  // Vol = 0.5
    const auto before = m.dm;
    const auto r = lab::v2::run(m, 0x8192, 16);
    if (r.error != lab::v2::Error::ok || r.steps != 5) {
      std::cerr << "I7=" << i7 << ": error " << err_name(r.error) << " steps " << r.steps << "\n";
      ++fails;
      continue;
    }
    auto expect = before;
    expect[0xC104 + i7] = 0x20000000u;  // 0.25, exact
    if (m.dm != expect) { std::cerr << "I7=" << i7 << ": DM differs\n"; ++fails; }
  }
  if (fails == 0) std::cout << "gain kernel: 5 steps for I7=0 and I7=1\n";
  return fails ? 1 : 0;
}

int run_spec() {
  lab::v2::Machine m;
  std::uint32_t stop = 0;
  bool pc_set = false;
  bool nop_literal = false;
  std::string kw;
  while (std::cin >> kw) {
    if (kw == "pm") {
      std::string a, w;
      std::cin >> a >> w;
      const auto addr = static_cast<std::uint32_t>(std::stoul(a, nullptr, 16));
      if (!pc_set) { m.pc = addr; pc_set = true; }
      m.pm[addr] = std::stoull(w, nullptr, 16);
    } else if (kw == "dm") {
      std::string a, v;
      std::cin >> a >> v;
      const auto addr = static_cast<std::uint32_t>(std::stoul(a, nullptr, 16));
      m.dm[addr] = static_cast<std::uint32_t>(std::stoul(v, nullptr, 16));
      m.regions.push_back({addr, addr, true, true});
    } else if (kw == "wr") {
      std::string a;
      std::cin >> a;
      const auto addr = static_cast<std::uint32_t>(std::stoul(a, nullptr, 16));
      m.regions.push_back({addr, addr, true, true});
    } else if (kw == "i7") {
      std::cin >> m.i[7];
    } else if (kw == "nop_literal") {
      nop_literal = true;
    } else if (kw == "stop") {
      std::string a;
      std::cin >> a;
      stop = static_cast<std::uint32_t>(std::stoul(a, nullptr, 16));
    } else {
      std::cerr << "unknown keyword " << kw << "\n";
      return 2;
    }
  }
  if (nop_literal) {
    lab::v2::Machine pure = m;
    const auto pr = lab::v2::run(pure, stop, 64);
    std::cout << "pure_error " << err_name(pr.error) << "\npure_steps " << pr.steps << "\npure_pc " << std::hex
              << pr.pc << std::dec << "\n";
    std::uint64_t steps = 0;
    lab::v2::Error err = lab::v2::Error::ok;
    while (!(m.pc == stop && m.pending_slots == 0)) {
      if (steps >= 64) { err = lab::v2::Error::step_limit; break; }
      const auto e = lab::v2::step(m);
      if (e == lab::v2::Error::unsupported && m.pm.count(m.pc) && m.pm.at(m.pc) == 0) {
        if (m.pending_slots > 0) {                      // DOMAIN_V2 step rule 3
          --m.pending_slots;
          m.pc = m.pending_slots == 0 ? m.pending_target : m.pc + 1;
        } else {
          m.pc = m.pc + 1;
        }
      } else if (e != lab::v2::Error::ok) {
        err = e;
        break;
      }
      ++steps;
    }
    std::cout << "nops_applied_by_harness 1\nerror " << err_name(err) << "\nsteps " << steps << "\npc " << std::hex
              << m.pc << "\n";
  } else {
    const auto r = lab::v2::run(m, stop, 64);
    std::cout << "error " << err_name(r.error) << "\nsteps " << r.steps << "\npc " << std::hex << r.pc << "\n";
  }
  for (const auto& [a, v] : m.dm) std::cout << "dm " << a << ' ' << v << "\n";
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "";
  if (mode == "steps" && argc == 3) return run_steps(argv[2]);
  if (mode == "spec" && argc == 2) return run_spec();
  std::cerr << "usage: module_kernel_exec steps <gain.tsv> | spec < spec\n";
  return 2;
}
