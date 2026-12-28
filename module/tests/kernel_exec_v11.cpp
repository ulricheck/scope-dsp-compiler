// module_kernel_exec_v11: the T2b MODE1 read-back module (labmode1, D-033) on contract v0.11.
//
//   decode SLOT RET W0 W1 ...
//       lab::v11::decode of the linked seg_sync words (link_image output). Checks the module
//       shape: W0 = mode1_store (ireg 7, imm = SLOT), W1 = jump RET (DB), every later word nop.
//       Also checks that lab::v10::decode returns `unsupported` for W0 (a v0.11-only form).
//   run SLOT RET PMBASE W0 W1 ...
//       lab::v11::run from PMBASE to RET for every MODE1 value M of the T2b list and I7 = 0, 1:
//       error ok, steps = number of words (store, jump, 2 delay slots), DM[SLOT + I7] = M, the other
//       slot half and every other machine field unchanged. Then, for every required-0 MODE1 bit
//       (DOMAIN_V11 s.2 mask 0x0000A003, alone and with carried bits): unsupported_state, 0 steps,
//       machine unchanged. Needs the machine lane's lab::v11 (LAB_MODULE_HAVE_V11_MACHINE);
//       without it `run` exits 77 (skip).
// Exit: 0 pass, 1 fail, 2 usage, 77 skip.
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>

#include "lab/contract_v10.hpp"
#include "lab/contract_v11.hpp"

namespace {

using lab::v11::Error;
using lab::v11::Op;

// T2b list (task: HV-mode1bits) and the RND32 = 0 expectation under R1.
constexpr std::uint32_t kModes[] = {0x00000000u, 0x00010000u, 0x00001800u /* IRPTEN | NESTM */, 0x00011C84u};
constexpr std::uint32_t kRequiredZero[] = {0x00000001u /* BR8 */, 0x00000002u /* BR0 */, 0x00002000u /* ALUSAT */,
                                           0x00008000u /* TRUNC */, 0x0000A003u};

std::uint32_t hex32(const char* s) { return static_cast<std::uint32_t>(std::stoul(s, nullptr, 16)); }

int decode_check(std::uint32_t slot, std::uint32_t ret, const std::vector<std::uint64_t>& words) {
  int fails = 0;
  auto fail = [&](const std::string& m) { std::cerr << "FAIL: " << m << "\n"; ++fails; };
  if (words.size() < 2) { fail("fewer than 2 words"); return 1; }
  const auto d0 = lab::v11::decode(words[0]);
  if (d0.error != Error::ok || !d0.instruction) {
    fail("word 0 does not decode under v0.11");
  } else {
    lab::v11::Instruction want{};
    want.op = Op::mode1_store;
    want.ireg = 7;
    want.imm = slot;
    if (!(*d0.instruction == want)) fail("word 0 is not mode1_store DM(slot, I7) = MODE1 with default fields");
  }
  if (lab::v10::decode(words[0]).error != lab::v10::Error::unsupported) fail("word 0 is not unsupported under v0.10");
  const auto d1 = lab::v11::decode(words[1]);
  if (d1.error != Error::ok || !d1.instruction || d1.instruction->op != Op::jump || d1.instruction->imm != ret ||
      !d1.instruction->delayed || d1.instruction->cond != lab::v11::Cond::always)
    fail("word 1 is not JUMP ret_sync (DB)");
  for (std::size_t k = 2; k < words.size(); ++k) {
    const auto d = lab::v11::decode(words[k]);
    if (d.error != Error::ok || !d.instruction || d.instruction->op != Op::nop) fail("word " + std::to_string(k) + " is not NOP");
  }
  if (fails == 0) std::cout << "decode: mode1_store I7 slot 0x" << std::hex << slot << ", jump 0x" << ret << " (DB), "
                            << std::dec << words.size() - 2 << " nop\n";
  return fails ? 1 : 0;
}

#ifdef LAB_MODULE_HAVE_V11_MACHINE
const char* err_name(Error e) {
  switch (e) {
    case Error::ok: return "ok";
    case Error::bad_word: return "bad_word";
    case Error::unsupported: return "unsupported";
    case Error::bad_register: return "bad_register";
    case Error::unsupported_number: return "unsupported_number";
    case Error::bad_address: return "bad_address";
    case Error::unsupported_state: return "unsupported_state";
    case Error::step_limit: return "step_limit";
    case Error::bad_sequence: return "bad_sequence";
  }
  return "?";
}

int run_check(std::uint32_t slot, std::uint32_t ret, std::uint32_t base, const std::vector<std::uint64_t>& words) {
  int fails = 0;
  lab::v11::Machine init;
  for (std::size_t k = 0; k < words.size(); ++k) init.pm[base + static_cast<std::uint32_t>(k)] = words[k];
  init.pc = base;
  init.regions = {{slot, slot + 1, true, true}};
  init.dm[slot] = 0xA5A5A5A5u;       // sentinels: the other half must keep its word
  init.dm[slot + 1] = 0x5A5A5A5Au;
  for (unsigned k = 0; k < 16; ++k) init.r[k] = 0x01010101u * k;  // unrelated state must not change
  for (const auto mode : kModes) {
    for (std::uint32_t i7 = 0; i7 < 2; ++i7) {
      lab::v11::Machine m = init;
      m.mode1 = mode;
      m.i[7] = i7;
      const auto r = lab::v11::run(m, ret, 64);
      lab::v11::Machine want = init;
      want.mode1 = mode;
      want.i[7] = i7;
      want.dm[slot + i7] = mode;
      want.pc = ret;
      want.pending_target = m.pending_target;  // bookkeeping only (DOMAIN_V2 step rule 3)
      if (r.error != Error::ok || r.steps != words.size() || r.pc != ret) {
        std::cerr << "FAIL: MODE1 " << std::hex << mode << " I7=" << i7 << ": " << err_name(r.error) << std::dec
                  << " steps " << r.steps << "\n";
        ++fails;
      } else if (!(m == want)) {
        std::cerr << "FAIL: MODE1 " << std::hex << mode << " I7=" << i7 << ": DM[slot+I7] = " << m.dm[slot + i7]
                  << " (other half " << m.dm[slot + 1 - i7] << ", mode1 " << m.mode1 << ") or other state differs\n";
        ++fails;
      } else {
        std::cout << "MODE1 " << std::hex << mode << " I7=" << i7 << ": DM[" << slot + i7 << "] = " << m.dm[slot + i7]
                  << std::dec << ", " << r.steps << " steps\n";
      }
    }
  }
  for (const auto bad : kRequiredZero) {
    for (const auto carried : {0x00000000u, 0x00011C84u}) {
      lab::v11::Machine m = init;
      m.mode1 = bad | carried;
      const lab::v11::Machine before = m;
      const auto r = lab::v11::run(m, ret, 64);
      if (r.error != Error::unsupported_state || r.steps != 0 || !(m == before)) {
        std::cerr << "FAIL: MODE1 " << std::hex << (bad | carried) << ": " << err_name(r.error) << std::dec << " steps "
                  << r.steps << (m == before ? "" : ", machine changed") << "\n";
        ++fails;
      } else {
        std::cout << "MODE1 " << std::hex << (bad | carried) << std::dec << ": unsupported_state, unchanged\n";
      }
    }
  }
  return fails ? 1 : 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "";
  try {
    if (mode == "decode" && argc >= 5) {
      std::vector<std::uint64_t> w;
      for (int k = 4; k < argc; ++k) w.push_back(std::stoull(argv[k], nullptr, 16));
      return decode_check(hex32(argv[2]), hex32(argv[3]), w);
    }
    if (mode == "run" && argc >= 6) {
#ifdef LAB_MODULE_HAVE_V11_MACHINE
      std::vector<std::uint64_t> w;
      for (int k = 5; k < argc; ++k) w.push_back(std::stoull(argv[k], nullptr, 16));
      return run_check(hex32(argv[2]), hex32(argv[3]), hex32(argv[4]), w);
#else
      std::cerr << "SKIP: lab::v11 machine not built (machine/execute_v11.cpp absent)\n";
      return 77;
#endif
    }
  } catch (const std::exception& e) {
    std::cerr << "bad argument: " << e.what() << "\n";
    return 2;
  }
  std::cerr << "usage: module_kernel_exec_v11 decode SLOT RET W... | run SLOT RET PMBASE W...\n";
  return 2;
}
