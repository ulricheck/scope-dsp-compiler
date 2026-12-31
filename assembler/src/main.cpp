// lab-asm: SHARC Lab text assembler / encoder front end (assembler lane, D-028).
//
//   lab-asm [--base ADDR] [--extern SYM=ADDR]... [--object] [--keep-going] [--probe-ext]
//           [--format listing|words|tsv|relocs] FILE|-
//   --probe-ext  also accept the probe-only forms of include/lab/PROBE-EXT.md (D-040) in every output
//                format including obj: P1, and DO UNTIL loops with a body under 3 instructions. P2-P5
//                are contract v0.13 forms (D-042) and need no option.
//   --contract N contract level 13, 14, 15 (the default; the three accept the same forms) or 16 (DOMAIN_V16
//                s.2, D-051: also IF SZ / IF NOT SZ wherever IF EQ..GT is accepted, not DO UNTIL SZ). Without
//                --contract 16 SZ / NOT SZ are refused with the v0.10 diagnostic, as before. 17 (DOMAIN_V17 s.1,
//                D-053): 16 plus MODE1 = DM(<addr32>), BIT SET MODE1 0x10000 and BIT CLR MODE1 0x10000 (other masks
//                refused, DOMAIN_V17 s.2; also refused in a (DB) delay slot and at a DO loop end of the source).
//   lab-asm [--probe-ext] --format obj FILE|-  (lab.obj.v1 relocatable object, include/lab/MODULE-PACKAGING.md
//                                 s.3; --base, --extern and --object are usage errors with it)
//   lab-asm --encode            (stdin: one logical instruction per line, runner field order
//                                op cond rn rx ry ireg imm8 delayed ra rs rxa rya cop else count8
//                                [mreg dag]; the two v0.9 fields are optional, default 0 none;
//                                ops and cops by their lab::v13 names, e.g. fdep_se_i,
//                                mode1_store_abs, modify, do_until; with a preceding --contract 16
//                                also the conds sz and not_sz, encoded as lab::v16; with --contract 17
//                                also the ops mode1_load_abs, bit_set_mode1, bit_clr_mode1 (any 32-bit
//                                imm), encoded as lab::v17)
//
// Exit status: 0 on success, 1 if any statement is rejected, 2 on usage errors.
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>
#include <string>
#include <vector>

#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"

namespace la = lab::assembler;

namespace {

int usage() {
  std::cerr << "usage: lab-asm [--base ADDR] [--extern SYM=ADDR] [--object] [--keep-going] [--probe-ext]\n"
               "               [--contract 13|14|15|16|17] [--format listing|words|tsv|relocs] FILE|-\n"
               "       lab-asm [--keep-going] [--probe-ext] [--contract 13|14|15|16|17] --format obj FILE|-\n"
               "       lab-asm [--contract 13|14|15|16|17] --encode < fields\n";
  return 2;
}

bool parse_u32(const std::string& s, std::uint32_t& out) {
  char* end = nullptr;
  const unsigned long long v = std::strtoull(s.c_str(), &end, 0);
  if (s.empty() || *end != '\0' || v > 0xFFFFFFFFull) return false;
  out = static_cast<std::uint32_t>(v);
  return true;
}

bool parse_field(const std::string& s, unsigned& out, int base = 10) {
  char* end = nullptr;
  const unsigned long v = std::strtoul(s.c_str(), &end, base);
  if (s.empty() || *end != '\0' || v > 0xFFFFFFFFul) return false;
  out = static_cast<unsigned>(v);
  return true;
}

int encode_mode(int contract) {
  const bool v16 = contract >= 16, v17 = contract == 17;
  std::string line;
  int bad = 0;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::vector<std::string> f{std::istream_iterator<std::string>(in), std::istream_iterator<std::string>()};
    if (f.empty() || f[0][0] == '#') continue;
    if (f.size() != 15 && f.size() != 17) {
      std::cout << "error usage expected 15 or 17 fields\n";
      ++bad;
      continue;
    }
    lab::v13::Instruction i{};  // contract v0.13 (D-042): the v0.11 names plus modify, do_until
    // With 17 the v0.17 names; op / cop then go through lab::v17 (v13 value range kept in `i` for the others).
    const auto op17 = la::op_from_name_v17(f[0]);
    const auto cop17 = la::op_from_name_v17(f[12]);
    const bool op_is17 = v17 && op17 && static_cast<int>(*op17) > static_cast<int>(lab::v17::Op::do_until);
    const bool cop_is17 = v17 && cop17 && static_cast<int>(*cop17) > static_cast<int>(lab::v17::Op::do_until);
    auto op = op_is17 ? std::optional<lab::v13::Op>(lab::v13::Op::nop) : la::op_from_name_v13(f[0]);
    // Plain value + flag (no optional reset: GCC 13 -O2 reports a false maybe-uninitialized on that).
    const auto cond_name = la::cond_from_name_v16(f[1]);
    const lab::v16::Cond cond = cond_name.value_or(lab::v16::Cond::always);
    const bool cond_ok =
        cond_name.has_value() && (v16 || (cond != lab::v16::Cond::sz && cond != lab::v16::Cond::not_sz));
    auto cop = cop_is17 ? std::optional<lab::v13::Op>(lab::v13::Op::nop) : la::op_from_name_v13(f[12]);
    unsigned rn, rx, ry, ireg, imm, del, ra, rs, rxa, rya, el, count;
    if (!op || !cond_ok || !cop || !parse_field(f[2], rn) || !parse_field(f[3], rx) || !parse_field(f[4], ry) ||
        !parse_field(f[5], ireg) || !parse_field(f[6], imm, 16) || !parse_field(f[7], del) || !parse_field(f[8], ra) ||
        !parse_field(f[9], rs) || !parse_field(f[10], rxa) || !parse_field(f[11], rya) || !parse_field(f[13], el) ||
        !parse_field(f[14], count, 16) || del > 1 || el > 1) {
      std::cout << "error usage malformed fields\n";
      ++bad;
      continue;
    }
    i.op = *op; i.cond = static_cast<lab::v13::Cond>(static_cast<int>(cond)); i.rn = rn; i.rx = rx; i.ry = ry; i.ireg = ireg; i.imm = imm; i.delayed = del != 0;
    i.ra = ra; i.rs = rs; i.rxa = rxa; i.rya = rya; i.cop = *cop; i.else_compute = el != 0; i.count = count;
    if (f.size() == 17) {
      unsigned mreg;
      auto dag = la::dag_from_name_v11(f[16]);
      if (!parse_field(f[15], mreg) || !dag) {
        std::cout << "error usage malformed fields\n";
        ++bad;
        continue;
      }
      i.mreg = mreg;
      i.dag = *dag;
    }
    la::Encoded e;
    if (v17) {
      lab::v17::Instruction j{};
      j.op = op_is17 ? op17.value_or(lab::v17::Op::nop) : static_cast<lab::v17::Op>(static_cast<int>(i.op));
      j.cond = cond; j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm;
      j.delayed = i.delayed; j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
      j.cop = cop_is17 ? cop17.value_or(lab::v17::Op::nop) : static_cast<lab::v17::Op>(static_cast<int>(i.cop));
      j.else_compute = i.else_compute; j.count = i.count; j.mreg = i.mreg; j.dag = i.dag;
      e = la::encode(j);
    } else if (v16) {
      lab::v16::Instruction j{};
      j.op = i.op; j.cond = cond; j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm;
      j.delayed = i.delayed; j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya; j.cop = i.cop;
      j.else_compute = i.else_compute; j.count = i.count; j.mreg = i.mreg; j.dag = i.dag;
      e = la::encode(j);
    } else {
      e = la::encode(i);
    }
    if (e.error == la::EncodeError::ok) {
      std::cout << la::hex12(*e.word) << "\n";
    } else {
      std::cout << "error " << la::to_string(e.error) << " " << e.reason << "\n";
      ++bad;
    }
  }
  return bad ? 1 : 0;
}

}  // namespace

int main(int argc, char** argv) {
  la::Options opt;
  std::string format = "listing", file;
  bool frame_options = false;  // --base / --extern / --object given
  for (int k = 1; k < argc; ++k) {
    const std::string a = argv[k];
    if (a == "--encode") return encode_mode(opt.contract);
    if (a == "--contract" && k + 1 < argc) {
      const std::string v = argv[++k];
      if (v != "13" && v != "14" && v != "15" && v != "16" && v != "17") return usage();
      opt.contract = std::stoi(v);
      continue;
    }
    if (a == "--object") { opt.frame.object_style = true; frame_options = true; continue; }
    if (a == "--keep-going") { opt.keep_going = true; continue; }
    if (a == "--probe-ext") { opt.probe_ext = true; continue; }
    if ((a == "--base" || a == "--extern" || a == "--format") && k + 1 < argc) {
      const std::string v = argv[++k];
      if (a != "--format") frame_options = true;
      if (a == "--base") {
        if (!parse_u32(v, opt.frame.base) || opt.frame.base > 0xFFFFFF) return usage();
      } else if (a == "--format") {
        format = v;
      } else {
        const auto eq = v.find('=');
        std::uint32_t addr = 0;
        if (eq == std::string::npos || !parse_u32(v.substr(eq + 1), addr) || addr > 0xFFFFFF) return usage();
        opt.frame.externs[v.substr(0, eq)] = addr;
      }
      continue;
    }
    if (!a.empty() && a[0] == '-' && a != "-") return usage();
    if (!file.empty()) return usage();
    file = a;
  }
  if (file.empty()) return usage();
  if (format != "listing" && format != "words" && format != "tsv" && format != "relocs" && format != "obj") return usage();
  if (format == "obj") {
    if (frame_options) return usage();  // the object has base 0 and unresolved externs
    opt.frame.relocatable = true;
  }
  std::string src;
  if (file == "-") {
    src.assign(std::istreambuf_iterator<char>(std::cin), std::istreambuf_iterator<char>());
  } else {
    std::ifstream in(file, std::ios::binary);
    if (!in) { std::cerr << "lab-asm: cannot open " << file << "\n"; return 2; }
    src.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
  }
  const la::Program p = la::assemble(src, opt);
  for (const auto& d : p.errors)
    std::cerr << file << ":" << d.line << ": error: " << d.message << (d.text.empty() ? "" : "  [" + d.text + "]") << "\n";
  if (format == "obj") {
    if (p.ok()) std::cout << la::object_json(p);
  } else if (format == "listing") {
    std::cout << la::listing(p);
  } else if (format == "words") {
    for (const auto& it : p.items) std::cout << (it.ok ? la::hex12(it.word) : std::string("------------")) << "\n";
  } else if (format == "tsv") {
    std::cout << "line\taddr\tword\ttext\terror\n";
    for (const auto& it : p.items) {
      char a[16];
      std::snprintf(a, sizeof a, "%06x", static_cast<unsigned>(it.addr));
      std::cout << it.line << "\t" << a << "\t" << (it.ok ? la::hex12(it.word) : std::string("-")) << "\t" << it.text << "\t"
                << (it.ok ? "" : it.error) << "\n";
    }
  } else {
    std::cout << "addr\tkind\texternal\tvalue\tsymbol\n";
    for (const auto& r : p.relocs) {
      char a[64];
      std::snprintf(a, sizeof a, "%06x\t%s\t%d\t%06x\t", static_cast<unsigned>(r.addr), la::kind_name(r.kind),
                    r.external ? 1 : 0, static_cast<unsigned>(r.value));
      std::cout << a << r.symbol << "\n";
    }
  }
  return p.ok() ? 0 : 1;
}
