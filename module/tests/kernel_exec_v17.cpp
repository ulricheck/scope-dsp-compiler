// module_kernel_exec_v17: run linked module words on the lab machine, contract v0.17 (lab::v17::run).
//
//   spec  (reads a spec on stdin; addresses and values hex)
//       pm <addr> <word48> | dm <addr> <value32> | rw <first> <last> | ro <first> <last> |
//       i7 <v> | mode1 <value32> | pc <addr> | stop <addr> | junk
//   The first `pm` address is the start PC unless `pc` is given. `rw`/`ro` add DM regions
//   (readable; writable for rw). `junk` fills R0-R15, I0-I6, M0-M7, L0-L6 and B0-B7 with
//   fixed non-zero words (L7 = 0, I7 as given) so a kernel cannot rely on reset values.
//   Prints "error <e>", "steps <n>", "pc <hex>", then every DM word as "dm <addr> <value>".
//
// Used by tests/test_mode1.py (IR-SUBSET-V16, contract v0.17 MODE1 sequence). MODE1 starts at 0x14FC
// (mode1_pulsar2) unless `mode1` is given; prints "mode1 <hex>" and "settling <0|1>" after the run.
// No word is emulated outside lab_machine.
#include <cstdint>
#include <iostream>
#include <string>

#include "lab/contract_v17.hpp"

namespace {

std::uint32_t hex32(const std::string& s) { return static_cast<std::uint32_t>(std::stoul(s, nullptr, 16)); }

const char* err_name(lab::v17::Error e) {
  using E = lab::v17::Error;
  switch (e) {
    case E::ok: return "ok";
    case E::step_limit: return "step_limit";
    case E::bad_address: return "bad_address";
    case E::unsupported: return "unsupported";
    case E::unsupported_number: return "unsupported_number";
    case E::unsupported_state: return "unsupported_state";
    case E::bad_sequence: return "bad_sequence";
    case E::bad_word: return "bad_word";
    default: return "other";
  }
}

int run_spec() {
  lab::v17::Machine m;
  m.mode1 = lab::v17::mode1_pulsar2;
  std::uint32_t stop = 0;
  bool pc_set = false;
  std::string kw;
  while (std::cin >> kw) {
    std::string a, b;
    if (kw == "pm") {
      std::cin >> a >> b;
      const auto addr = hex32(a);
      if (!pc_set) { m.pc = addr; pc_set = true; }
      m.pm[addr] = std::stoull(b, nullptr, 16);
    } else if (kw == "dm") {
      std::cin >> a >> b;
      m.dm[hex32(a)] = hex32(b);
    } else if (kw == "rw" || kw == "ro") {
      std::cin >> a >> b;
      m.regions.push_back({hex32(a), hex32(b), true, kw == "rw"});
    } else if (kw == "i7") {
      std::cin >> a;
      m.i[7] = hex32(a);
    } else if (kw == "mode1") {
      std::cin >> a;
      m.mode1 = hex32(a);
    } else if (kw == "pc") {
      std::cin >> a;
      m.pc = hex32(a);
      pc_set = true;
    } else if (kw == "stop") {
      std::cin >> a;
      stop = hex32(a);
    } else if (kw == "junk") {
      for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
      for (unsigned r = 0; r < 7; ++r) {
        m.i[r] = 0x100u + r;
        m.l[r] = 0x30u + r;
      }
      for (unsigned r = 0; r < 8; ++r) {
        m.m[r] = 0x7000u + r;
        m.b[r] = 0xB000u + r;
      }
      m.l[7] = 0;
    } else {
      std::cerr << "unknown keyword " << kw << "\n";
      return 2;
    }
  }
  const auto r = lab::v17::run(m, stop, 1u << 20);
  std::cout << "error " << err_name(r.error) << "\nsteps " << r.steps << "\npc " << std::hex << r.pc << "\nmode1 " << m.mode1
            << "\nsettling " << (m.mode1_settling ? 1 : 0) << "\n";
  for (const auto& [addr, v] : m.dm) std::cout << "dm " << addr << " " << v << "\n";
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc == 2 && std::string(argv[1]) == "spec") return run_spec();
  std::cerr << "usage: module_kernel_exec_v17 spec < SPEC\n";
  return 2;
}
