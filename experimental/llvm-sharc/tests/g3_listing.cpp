// llvm_sharc.g3_listing: the compiler's contract v0.2 listing for
// kernels/gain_q31.c must equal, instruction by instruction, what the real
// decoder lane (lab_decoder) decodes from the coordinator's hand-assembled
// G3 words in integration/kernels/gain.tsv (read-only input).
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>

#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>

#include "lab/contract_v2.hpp"
#include "sharc_kc.hpp"

int main(int argc, char** argv) {
  if (argc != 2) return 1;
  const std::string dir = LS_DIR;
  std::string text, err;
  sharc::Abi abi;
  llvm::LLVMContext ctx;
  if (!sharc::read_text_file(dir + "/abi/gain_q31.abi", text) || !sharc::parse_abi(text, abi, err)) return 1;
  auto mod = sharc::load_ir_file(dir + "/kernels/gain_q31.ll", ctx, err);
  std::vector<sharc::Diagnostic> d;
  auto ck = mod ? sharc::check_kernel(*mod, abi, d) : std::nullopt;
  auto mk = ck ? sharc::compile(*ck, d) : std::nullopt;
  std::string why;
  auto lst = mk ? sharc::logical_listing(*ck, *mk, why) : std::nullopt;
  if (!lst) { std::fprintf(stderr, "FAIL: gain_q31 has no listing\n"); return 1; }
  std::ifstream f(argv[1]);
  std::string line;
  std::getline(f, line);  // header
  std::size_t row = 0;
  int failures = 0;
  while (std::getline(f, line)) {
    if (line.empty()) continue;
    std::istringstream ls(line);
    std::string pm, word;
    std::getline(ls, pm, '\t');
    std::getline(ls, word, '\t');
    const std::uint32_t pma = static_cast<std::uint32_t>(std::strtoul(pm.c_str(), nullptr, 16));
    const std::uint64_t w = std::strtoull(word.c_str(), nullptr, 16);
    auto dec = lab::v2::decode(w);
    if (row >= lst->size()) { std::fprintf(stderr, "FAIL: gain.tsv longer than compiled listing\n"); return 1; }
    const auto& l = (*lst)[row];
    lab::v2::Instruction want;
    want.op = l.op == "mul_f32" ? lab::v2::Op::mul_f32 : l.op == "mul_ssfr" ? lab::v2::Op::mul_ssfr
            : l.op == "dm_load" ? lab::v2::Op::dm_load : l.op == "dm_store" ? lab::v2::Op::dm_store : lab::v2::Op::jump;
    want.rn = l.rn; want.rx = l.rx; want.ry = l.ry; want.ireg = l.ireg; want.imm = l.imm; want.delayed = l.delayed;
    if (want.op == lab::v2::Op::jump) want.rn = 0;
    if (dec.error != lab::v2::Error::ok || !dec.instruction || !(*dec.instruction == want) || pma != l.pm) {
      std::fprintf(stderr, "FAIL row %zu pm %s word %s: decoded differs from compiled `%s`\n", row, pm.c_str(), word.c_str(),
                   l.source.c_str());
      ++failures;
    } else {
      std::printf("ok %06x %s  %s\n", pma, word.c_str(), l.source.c_str());
    }
    ++row;
  }
  if (row != lst->size()) { std::fprintf(stderr, "FAIL: %zu rows vs %zu compiled\n", row, lst->size()); ++failures; }
  if (failures) return 1;
  std::puts("llvm_sharc.g3_listing: OK (compiled C kernel == G3 hand-assembled listing)");
  return 0;
}
