// integration.a8.threeway (coordinator): lab-asm words -> lab::v8::run (I7 = 0/1) vs oracle
// lab.a8kernels.v1 rows. Driven by a8_threeway.py.
#include <cstdio>
#include <cstdint>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>
#include "lab/contract_v8.hpp"
using namespace lab::v8;
struct Slot { std::string name, kind, type; std::uint32_t addr; };
static std::vector<std::string> split(const std::string& s, char c) {
  std::vector<std::string> v; std::string x; std::istringstream is(s);
  while (std::getline(is, x, c)) v.push_back(x);
  return v;
}
int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: a8run words.txt rows.tsv ret_sync\n"); return 2; }
  std::vector<std::uint64_t> words;
  {
    std::ifstream wf(argv[1]);
    std::string l;
    while (wf >> l) words.push_back(std::stoull(l, nullptr, 16));
  }
  const std::uint32_t ret = std::stoul(argv[3], nullptr, 16);
  std::ifstream f(argv[2]); std::string line; std::vector<Slot> slots; std::vector<std::string> cols;
  long n = 0, ok = 0, rej = 0, either_ok = 0, either_rej = 0, fails = 0;
  while (std::getline(f, line)) {
    if (line.rfind("# slot ", 0) == 0) { auto p = split(line.substr(7), ' '); slots.push_back({p[0], p[1], p[2], (std::uint32_t)std::stoul(p[3], nullptr, 16)}); continue; }
    if (line.empty() || line[0] == '#') continue;
    auto v = split(line, '\t');
    if (v[0] == "idx") { cols = v; continue; }
    std::map<std::string, std::string> row; for (size_t i = 0; i < cols.size() && i < v.size(); ++i) row[cols[i]] = v[i];
    const std::string outc = row["outcome"];
    for (unsigned i7 = 0; i7 < 2; ++i7) {
      ++n;
      Machine m;
      for (size_t k = 0; k < words.size(); ++k) m.pm[0x9000u + (std::uint32_t)k] = words[k];
      m.pm[ret] = 0;  // ret_sync stub: one NOP (as llvm_sharc.v8.emulator)
      m.regions.push_back({0xC000u, 0xC3FFu, true, true});
      m.i[7] = i7; m.pc = 0x9000u;
      for (auto& s : slots) {
        if (s.kind == "sync_out") continue;
        const std::uint32_t a = s.addr + (s.kind == "sync_in" ? i7 : 0u);
        m.dm[a] = (std::uint32_t)std::stoul(row[s.name], nullptr, 16);
      }
      const Machine before = m;
      RunResult rr = run(m, ret, 1u << 22);
      const bool ran = rr.error == Error::ok && m.pc == ret && m.pc_stack.empty() && m.loop_stack.empty() && m.pending_slots == 0;
      bool match = ran;
      std::string why;
      if (ran) {
        for (auto& s : slots) {
          std::string key = s.kind == "state" ? s.name + "'" : s.name;
          if (s.kind != "state" && s.kind != "sync_out") continue;
          const std::uint32_t a = s.addr + (s.kind == "sync_out" ? i7 : 0u);
          auto it = m.dm.find(a);
          const std::uint32_t want = (std::uint32_t)std::stoul(row[key], nullptr, 16);
          if (it == m.dm.end() || it->second != want) { match = false; char b[96]; std::snprintf(b, 96, " %s got=%08x want=%08x", key.c_str(), it == m.dm.end() ? 0u : it->second, want); why += b; }
        }
        // no DM writes outside the declared slots
        for (auto& [a, w] : m.dm) {
          bool declared = false;
          for (auto& s : slots) declared |= a == s.addr + ((s.kind == "sync_in" || s.kind == "sync_out") ? i7 : 0u);
          auto b = before.dm.find(a);
          if (!declared && (b == before.dm.end() || b->second != w)) { match = false; why += " stray-dm-write"; }
        }
      }
      bool good;
      if (outc == "ok") { good = match; ok += good; }
      else if (outc == "rejected") { good = rr.error == Error::unsupported_number; rej += good; }
      else { good = match || rr.error == Error::unsupported_number; if (match) ++either_ok; else if (good) ++either_rej; }
      if (!good && fails++ < 10)
        std::printf("FAIL idx=%s tag=%s outcome=%s I7=%u err=%d pc=%x%s\n", row["idx"].c_str(), row["tag"].c_str(), outc.c_str(), i7, (int)rr.error, m.pc, why.c_str());
    }
  }
  std::printf("runs=%ld ok_match=%ld rejected_match=%ld either:ran=%ld either:rejected=%ld failures=%ld\n", n, ok, rej, either_ok, either_rej, fails);
  return fails ? 1 : 0;
}
