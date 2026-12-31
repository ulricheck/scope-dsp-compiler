// sharc-kc: experimental restricted LLVM IR -> SHARC assembly translator.
// Usage: sharc-kc <kernel.ll> --abi <kernel.abi> [-o out.s] [--listing out.tsv]
//                 [--listing7 out.tsv] [--listing8 out.tsv] [--listing9 out.tsv] [--listing10 out.tsv] [--stats]
//                 [--abs-branches] [--no-multifunction] [--module] [--contract 15|16|17] [--listing16 out.tsv]
//                 [--listing17 out.tsv]
//                 [--no-short-branches] [--switch auto|chain|tree]
//                 [--interpret --set name=value ... --samples N]
// Exit status: 0 ok, 1 usage or I/O error, 2 rejected by the subset checker or
// register allocator, 3 logical listing requested but not expressible in v0.2
// or v0.7 (the other listings, if requested, are still written), 4 --module
// requested but the kernel has an access with no relocatable operand form
// (include/lab/MODULE-PACKAGING.md §2).
// --module writes the relocatable text (symbolic slot operands, D-031) instead
// of the absolute one; it cannot be combined with a listing option (the
// listings describe the absolute words). The v0.8
// listing (--listing8) has the v0.7 format with lab::v8::Op names; the v0.9
// listing (--listing9) adds the mreg and dag columns (IR-SUBSET-V9.md §6); the
// v0.10 listing (--listing10) has the v0.9 columns with lab::v10::Op names
// (IR-SUBSET-V10.md §6).
// A listing of an older contract is refused (exit 3) when the kernel needs a
// newer form.
// --contract 16 (IR-SUBSET-V14.md) lowers single-bit tests to BTST + IF SZ /
// IF NOT SZ (contract v0.16; assemble with lab-asm --contract 16). The default
// (15) is byte-identical to the earlier subsets. --listing16 writes the
// v0.10-format listing with the lab::v16::Cond names sz / not_sz; the older
// listings are refused (exit 3) for a kernel that reads SZ.
// --contract 17 (IR-SUBSET-V16.md) adds the per-module RND32 sequence to a
// kernel with RND32-dependent float ops (contract v0.17; the .abi needs a
// `mode1save <addr>` line; assemble with lab-asm --contract 17); it includes
// the contract 16 lowering. --listing17 writes the v0.10-format listing with
// the lab::v17::Op names; the older listings are refused (exit 3) for a kernel
// with the MODE1 sequence.
// --switch (IR-SUBSET-V15.md §1) forces the compare chain or the balanced
// compare tree for every switch; the default (auto) picks by test count.
#include <algorithm>
#include <bit>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>

#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>

#include "sharc_kc.hpp"

using namespace sharc;

static int usage() {
  std::cerr << "usage: sharc-kc <kernel.ll> --abi <kernel.abi> [-o out.s] [--listing out.tsv] [--listing7 out.tsv]\n"
               "                [--listing8 out.tsv] [--listing9 out.tsv] [--listing10 out.tsv]\n"
               "                [--stats] [--abs-branches] [--no-multifunction] [--no-short-branches] [--module]\n"
               "                [--contract 15|16|17] [--listing16 out.tsv] [--listing17 out.tsv] [--switch auto|chain|tree]\n"
               "                [--interpret [--set name=value]... [--samples N]]\n";
  return 1;
}

static bool write_file(const std::string& path, const std::string& text) {
  if (path == "-") { std::cout << text; return true; }
  std::ofstream f(path, std::ios::binary);
  f << text;
  return static_cast<bool>(f);
}

int main(int argc, char** argv) {
  std::string in, abi_path, out_path, listing_path, listing7_path, listing8_path, listing9_path, listing10_path, listing16_path, listing17_path;
  bool stats = false, interp = false, module = false;
  CompileOptions opt;
  SwitchMode swmode = SwitchMode::automatic;
  unsigned samples = 1;
  std::vector<std::pair<std::string, std::string>> sets;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    auto next = [&]() -> std::string { return i + 1 < argc ? argv[++i] : std::string(); };
    if (a == "--abi") abi_path = next();
    else if (a == "-o") out_path = next();
    else if (a == "--listing") listing_path = next();
    else if (a == "--listing7") listing7_path = next();
    else if (a == "--listing8") listing8_path = next();
    else if (a == "--listing9") listing9_path = next();
    else if (a == "--listing10") listing10_path = next();
    else if (a == "--listing16") listing16_path = next();
    else if (a == "--listing17") listing17_path = next();
    else if (a == "--contract") {
      const std::string c = next();
      if (c != "15" && c != "16" && c != "17") return usage();
      opt.contract = static_cast<unsigned>(std::stoul(c));
    }
    else if (a == "--switch") {
      const std::string v = next();
      if (v == "auto") swmode = SwitchMode::automatic;
      else if (v == "chain") swmode = SwitchMode::chain;
      else if (v == "tree") swmode = SwitchMode::tree;
      else return usage();
    }
    else if (a == "--abs-branches") opt.pcrel = false;
    else if (a == "--no-multifunction") opt.multifunction = false;
    else if (a == "--no-short-branches") opt.short_branches = false;
    else if (a == "--stats") stats = true;
    else if (a == "--module") module = true;
    else if (a == "--interpret") interp = true;
    else if (a == "--samples") samples = static_cast<unsigned>(std::strtoul(next().c_str(), nullptr, 10));
    else if (a == "--set") {
      std::string kv = next();
      auto eq = kv.find('=');
      if (eq == std::string::npos) return usage();
      sets.push_back({kv.substr(0, eq), kv.substr(eq + 1)});
    } else if (!a.empty() && a[0] == '-') return usage();
    else if (in.empty()) in = a;
    else return usage();
  }
  if (in.empty() || abi_path.empty()) return usage();
  if (module && (interp || !listing_path.empty() || !listing7_path.empty() || !listing8_path.empty() ||
                 !listing9_path.empty() || !listing10_path.empty() || !listing16_path.empty() ||
                 !listing17_path.empty()))
    return usage();
  std::string abi_text, err;
  if (!read_text_file(abi_path, abi_text)) { std::cerr << "sharc-kc: cannot read " << abi_path << "\n"; return 1; }
  Abi abi;
  if (!parse_abi(abi_text, abi, err)) { std::cerr << "sharc-kc: " << abi_path << ": " << err << "\n"; return 1; }
  llvm::LLVMContext ctx;
  auto mod = load_ir_file(in, ctx, err);
  if (!mod) { std::cerr << err; return 1; }
  std::vector<Diagnostic> diags;
  auto ck = check_kernel(*mod, abi, diags, swmode);
  if (!ck) {
    for (auto& d : diags) std::cerr << in << ": " << d.message << "\n";
    return 2;
  }
  if (interp) {
    // --set name=v sets a slot once (state: initial value); a comma list
    // v0,v1,... gives one value per sample for inputs (the last one repeats).
    // Flat layout (Abi::flat): an array or circular buffer takes its words in
    // order from the comma list; `name.ptr=` sets a circular buffer's pointer.
    std::vector<std::uint32_t> words(abi.flat_size(), 0);
    std::vector<std::vector<std::uint32_t>> seq(abi.slots.size());
    std::vector<bool> multi(abi.slots.size(), false);
    for (auto& [name, value] : sets) {
      bool found = false;
      for (auto& s : abi.slots)
        if (s.kind == SlotKind::circ && name == s.name + ".ptr") {
          found = true;
          words[abi.flat(s.arg) + s.len] = static_cast<std::uint32_t>(std::strtoul(value.c_str(), nullptr, 0));
        }
      for (auto& s : abi.slots)
        if (s.name == name) {
          found = true;
          std::size_t start = 0;
          while (start <= value.size()) {
            std::size_t comma = value.find(',', start);
            std::string v = value.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
            std::uint32_t w;
            if (v.rfind("0x", 0) == 0) w = static_cast<std::uint32_t>(std::strtoul(v.c_str(), nullptr, 16));
            else if (s.type == Scalar::f32) w = std::bit_cast<std::uint32_t>(std::strtof(v.c_str(), nullptr));
            else w = static_cast<std::uint32_t>(std::strtoll(v.c_str(), nullptr, 10));
            seq[s.arg].push_back(w);
            if (comma == std::string::npos) break;
            start = comma + 1;
          }
          multi[s.arg] = is_array(s.kind) || s.kind == SlotKind::circ;
          if (multi[s.arg])
            for (std::size_t e = 0; e < seq[s.arg].size() && e < s.len; ++e) words[abi.flat(s.arg) + e] = seq[s.arg][e];
          else
            words[abi.flat(s.arg)] = seq[s.arg].front();
        }
      if (!found) { std::cerr << "sharc-kc: no slot named " << name << "\n"; return 1; }
    }
    for (unsigned n = 0; n < samples; ++n) {
      for (auto& s : abi.slots)
        if (s.kind != SlotKind::state && !multi[s.arg] && !seq[s.arg].empty())
          words[abi.flat(s.arg)] = seq[s.arg][std::min<std::size_t>(n, seq[s.arg].size() - 1)];
      ExecResult r = interpret(*ck, words);
      std::cout << "sample " << n << (r.in_domain ? "" : " OUT-OF-DOMAIN(" + r.why + ")");
      for (auto& s : abi.slots) {
        if (s.kind != SlotKind::sync_out && s.kind != SlotKind::state && s.kind != SlotKind::state_array &&
            s.kind != SlotKind::circ)
          continue;
        const std::size_t f = abi.flat(s.arg);
        const std::size_t n_words = s.kind == SlotKind::circ ? s.len + 1u : is_array(s.kind) ? s.len : 1u;
        for (std::size_t e = 0; e < n_words; ++e) {
          const std::uint32_t w = words[f + e];
          const std::string nm = n_words == 1 ? s.name
                                 : (s.kind == SlotKind::circ && e == s.len) ? s.name + ".ptr"
                                 : s.name + "[" + std::to_string(e) + "]";
          char b[96];
          if (s.type == Scalar::f32 && !(s.kind == SlotKind::circ && e == s.len))
            std::snprintf(b, sizeof b, " %s=%08x(%.9g)", nm.c_str(), w, static_cast<double>(std::bit_cast<float>(w)));
          else
            std::snprintf(b, sizeof b, " %s=%08x", nm.c_str(), w);
          std::cout << b;
        }
      }
      std::cout << "\n";
    }
    return 0;
  }
  auto mk = compile(*ck, diags, opt);
  if (!mk) {
    for (auto& d : diags) std::cerr << in << ": " << d.message << "\n";
    return 2;
  }
  std::string text;
  if (module) {
    std::string why;
    auto t = emit_module_asm(*ck, *mk, why);
    if (!t) {
      std::cerr << in << ": error: --module: " << why << "\n";
      return 4;
    }
    text = *t;
  } else {
    text = emit_asm(*ck, *mk);
  }
  if (!out_path.empty() && !write_file(out_path, text)) { std::cerr << "sharc-kc: cannot write " << out_path << "\n"; return 1; }
  if (out_path.empty() && listing_path.empty() && listing7_path.empty() && listing8_path.empty() && listing9_path.empty() &&
      listing10_path.empty() && listing16_path.empty() && listing17_path.empty() && !stats)
    std::cout << text;
  if (stats)
    std::cout << "kernel " << abi.kernel << " instructions " << mk->size << " body " << mk->body_len
              << " nops " << mk->nops << " regs " << mk->regs_used << " s2 " << (ck->uses_s2 ? 1 : 0) << " spills "
              << mk->spills << " reloads " << mk->reloads << " remats " << mk->remats << " spill_words " << mk->spill_words
              << "\n";
  bool v7_refused = false;
  const bool v10 = uses_v10(*mk);
  const bool v16 = uses_v16(*mk);
  const bool v17 = uses_v17(*mk);
  if (!listing17_path.empty() && !write_file(listing17_path, listing9_tsv(logical_listing7(*ck, *mk)))) {
    std::cerr << "sharc-kc: cannot write " << listing17_path << "\n";
    return 1;
  }
  if (v17 && (!listing16_path.empty() || !listing10_path.empty() || !listing9_path.empty() || !listing8_path.empty() ||
              !listing7_path.empty() || !listing_path.empty())) {
    std::cerr << in << ": note: the kernel has the MODE1 sequence (contract v0.17 forms); no older listing (use --listing17)\n";
    return 3;
  }
  if (!listing16_path.empty() && !write_file(listing16_path, listing9_tsv(logical_listing7(*ck, *mk)))) {
    std::cerr << "sharc-kc: cannot write " << listing16_path << "\n";
    return 1;
  }
  if (v16 && (!listing10_path.empty() || !listing9_path.empty() || !listing8_path.empty() || !listing7_path.empty() ||
              !listing_path.empty())) {
    std::cerr << in << ": note: the kernel reads SZ (contract v0.16 forms); no older listing (use --listing16)\n";
    return 3;
  }
  auto refuse10 = [&](const char* which) {
    std::cerr << in << ": note: the kernel uses contract v0.10 forms; no " << which << " listing (use --listing10)\n";
    v7_refused = true;
  };
  if (!listing10_path.empty() && !write_file(listing10_path, listing9_tsv(logical_listing7(*ck, *mk)))) {
    std::cerr << "sharc-kc: cannot write " << listing10_path << "\n";
    return 1;
  }
  if (!listing9_path.empty()) {
    if (v10) {
      refuse10("v0.9");
    } else if (!write_file(listing9_path, listing9_tsv(logical_listing7(*ck, *mk)))) {
      std::cerr << "sharc-kc: cannot write " << listing9_path << "\n";
      return 1;
    }
  }
  if (!listing8_path.empty()) {
    if (v10) {
      refuse10("v0.8");
    } else if (uses_v9(*mk)) {
      std::cerr << in << ": note: the kernel uses contract v0.9 forms; no v0.8 listing (use --listing9)\n";
      v7_refused = true;
    } else if (!write_file(listing8_path, listing7_tsv(logical_listing7(*ck, *mk)))) {
      std::cerr << "sharc-kc: cannot write " << listing8_path << "\n";
      return 1;
    }
  }
  if (!listing7_path.empty()) {
    if (v10) {
      refuse10("v0.7");
    } else if (uses_v9(*mk)) {
      std::cerr << in << ": note: the kernel uses contract v0.9 forms; no v0.7 listing (use --listing9)\n";
      v7_refused = true;
    } else if (uses_v8(*mk)) {
      std::cerr << in << ": note: the kernel uses contract v0.8 forms; no v0.7 listing (use --listing8)\n";
      v7_refused = true;
    } else if (!write_file(listing7_path, listing7_tsv(logical_listing7(*ck, *mk)))) {
      std::cerr << "sharc-kc: cannot write " << listing7_path << "\n";
      return 1;
    }
  }
  if (!listing_path.empty()) {
    std::string why;
    auto l = logical_listing(*ck, *mk, why);
    if (!l) { std::cerr << in << ": note: " << why << "\n"; return 3; }
    if (!write_file(listing_path, listing_tsv(*l))) { std::cerr << "sharc-kc: cannot write " << listing_path << "\n"; return 1; }
  }
  return v7_refused ? 3 : 0;
}
