// lab_module_encode: kernel listing (logical instructions) -> 48-bit words.
//
// Input TSV (module/kernels/*.kernel.tsv), header required:
//   idx op rn rx ry ireg imm delayed reloc symbol source
// '-' means "field not used" (0). imm is hex; reloc/symbol are passed through
// unchanged for the module writer. Output TSV on stdout:
//   idx word reloc symbol op
// Any rejected instruction aborts with exit 1 and a message naming the row.
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "lab_module/encoder.hpp"

namespace {

std::vector<std::string> split_tabs(const std::string& line) {
  std::vector<std::string> out;
  std::string cur;
  std::istringstream ss(line);
  while (std::getline(ss, cur, '\t')) out.push_back(cur);
  return out;
}

bool parse_uint(const std::string& s, int base, std::uint64_t limit, std::uint64_t& out) {
  if (s == "-") { out = 0; return true; }
  if (s.empty()) return false;
  for (char c : s) {
    const bool ok = base == 10 ? (c >= '0' && c <= '9')
                               : ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'));
    if (!ok) return false;
  }
  if (s.size() > 16) return false;
  out = std::stoull(s, nullptr, base);
  return out <= limit;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    std::cerr << "usage: lab_module_encode <kernel.tsv>\n";
    return 2;
  }
  std::ifstream in(argv[1]);
  if (!in) {
    std::cerr << "cannot open " << argv[1] << "\n";
    return 2;
  }
  std::string line;
  std::getline(in, line);
  if (line != "idx\top\trn\trx\try\tireg\timm\tdelayed\treloc\tsymbol\tsource") {
    std::cerr << "bad header: " << line << "\n";
    return 1;
  }
  std::cout << "idx\tword\treloc\tsymbol\top\n";
  int row = 0;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    auto f = split_tabs(line);
    if (f.size() != 11) {
      std::cerr << "row " << row << ": expected 11 fields\n";
      return 1;
    }
    lab::v2::Instruction ins{};
    const std::string& op = f[1];
    if (op == "mul_f32") ins.op = lab::v2::Op::mul_f32;
    else if (op == "mul_ssfr") ins.op = lab::v2::Op::mul_ssfr;
    else if (op == "dm_load") ins.op = lab::v2::Op::dm_load;
    else if (op == "dm_store") ins.op = lab::v2::Op::dm_store;
    else if (op == "jump") ins.op = lab::v2::Op::jump;
    else {
      std::cerr << "row " << f[0] << ": unsupported op '" << op << "'\n";
      return 1;
    }
    std::uint64_t idx = 0, rn = 0, rx = 0, ry = 0, ireg = 0, imm = 0, del = 0;
    if (!parse_uint(f[0], 10, 0xFFFFFF, idx) || !parse_uint(f[2], 10, 255, rn) || !parse_uint(f[3], 10, 255, rx) ||
        !parse_uint(f[4], 10, 255, ry) || !parse_uint(f[5], 10, 255, ireg) ||
        !parse_uint(f[6], 16, 0xFFFFFFFFull, imm) || !parse_uint(f[7], 10, 1, del)) {
      std::cerr << "row " << f[0] << ": malformed field\n";
      return 1;
    }
    if (idx != static_cast<std::uint64_t>(row)) {
      std::cerr << "row " << f[0] << ": idx must be consecutive from 0\n";
      return 1;
    }
    ins.rn = static_cast<unsigned>(rn);
    ins.rx = static_cast<unsigned>(rx);
    ins.ry = static_cast<unsigned>(ry);
    ins.ireg = static_cast<unsigned>(ireg);
    ins.imm = static_cast<std::uint32_t>(imm);
    ins.delayed = del == 1;
    const auto e = lab::module::encode(ins);
    if (e.error != lab::module::EncodeError::ok) {
      std::cerr << "row " << f[0] << ": encoder rejected (" << lab::module::to_string(e.error) << ")\n";
      return 1;
    }
    char buf[32];
    std::snprintf(buf, sizeof buf, "%012llx", static_cast<unsigned long long>(e.word));
    std::cout << f[0] << '\t' << buf << '\t' << f[8] << '\t' << f[9] << '\t' << op << '\n';
    ++row;
  }
  if (row == 0) {
    std::cerr << "empty kernel\n";
    return 1;
  }
  return 0;
}
