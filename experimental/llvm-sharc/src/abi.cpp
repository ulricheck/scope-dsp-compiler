// Kernel ABI manifest parser (MEMORY-MODEL.md §4). Original code.
#include <algorithm>
#include <fstream>
#include <sstream>

#include "sharc_kc.hpp"

namespace sharc {

const char* kind_name(SlotKind k) {
  switch (k) {
    case SlotKind::sync_in: return "sync_in";
    case SlotKind::sync_out: return "sync_out";
    case SlotKind::state: return "state";
    case SlotKind::param: return "param";
  }
  return "?";
}
const char* scalar_name(Scalar s) { return s == Scalar::f32 ? "f32" : "i32"; }

static bool parse_u32(const std::string& s, std::uint32_t& v) {
  if (s.empty()) return false;
  try {
    std::size_t pos = 0;
    unsigned long long x = std::stoull(s, &pos, 0);
    if (pos != s.size() || x > 0xffffffffull) return false;
    v = static_cast<std::uint32_t>(x);
    return true;
  } catch (...) {
    return false;
  }
}

bool parse_abi(const std::string& text, Abi& out, std::string& err) {
  Abi abi;
  std::istringstream in(text);
  std::string line;
  unsigned lineno = 0;
  bool have_kernel = false;
  std::map<unsigned, Slot> slots;
  while (std::getline(in, line)) {
    ++lineno;
    auto hash = line.find('#');
    if (hash != std::string::npos) line.erase(hash);
    std::istringstream ls(line);
    std::vector<std::string> f;
    for (std::string w; ls >> w;) f.push_back(w);
    if (f.empty()) continue;
    auto bad = [&](const std::string& why) {
      err = "abi line " + std::to_string(lineno) + ": " + why;
      return false;
    };
    if (f[0] == "kernel") {
      if (f.size() != 2) return bad("expected: kernel <name>");
      abi.kernel = f[1];
      have_kernel = true;
    } else if (f[0] == "code_base" || f[0] == "ret_sync") {
      std::uint32_t v;
      if (f.size() != 2 || !parse_u32(f[1], v) || v >= (1u << 24)) return bad("expected a 24-bit PM address");
      (f[0] == "code_base" ? abi.code_base : abi.ret_sync) = v;
    } else if (f[0] == "max_regs") {
      std::uint32_t v;
      if (f.size() != 2 || !parse_u32(f[1], v) || v < 1 || v > 16) return bad("max_regs must be 1..16");
      abi.max_regs = v;
    } else if (f[0] == "slot") {
      // slot <arg> <name> <kind> <type> <addr>
      if (f.size() != 6) return bad("expected: slot <arg> <name> <kind> <type> <addr>");
      std::uint32_t argn, addr;
      if (!parse_u32(f[1], argn) || argn > 63) return bad("bad argument index");
      Slot s;
      s.arg = argn;
      s.name = f[2];
      if (f[3] == "sync_in") s.kind = SlotKind::sync_in;
      else if (f[3] == "sync_out") s.kind = SlotKind::sync_out;
      else if (f[3] == "state") s.kind = SlotKind::state;
      else if (f[3] == "param") s.kind = SlotKind::param;
      else return bad("unknown slot kind '" + f[3] + "' (sync_in, sync_out, state, param)");
      if (f[4] == "f32") s.type = Scalar::f32;
      else if (f[4] == "i32") s.type = Scalar::i32;
      else return bad("unknown scalar type '" + f[4] + "' (f32, i32)");
      if (!parse_u32(f[5], addr)) return bad("bad DM address");
      s.addr = addr;
      if (slots.count(argn)) return bad("duplicate slot for argument " + f[1]);
      slots[argn] = s;
    } else {
      return bad("unknown directive '" + f[0] + "'");
    }
  }
  if (!have_kernel) { err = "abi: missing 'kernel' line"; return false; }
  unsigned expect = 0;
  for (auto& [n, s] : slots) {
    if (n != expect) { err = "abi: arguments must be numbered 0..N-1 without gaps"; return false; }
    ++expect;
    abi.slots.push_back(s);
  }
  // Word ranges must not overlap: sync slots occupy addr and addr+1.
  std::vector<std::pair<std::uint64_t, std::uint64_t>> ranges;
  for (auto& s : abi.slots) {
    std::uint64_t w = (s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out) ? 2 : 1;
    if (s.addr + w - 1 > 0xffffffffull) { err = "abi: slot '" + s.name + "' exceeds the 32-bit DM space"; return false; }
    for (auto& r : ranges)
      if (s.addr < r.second && r.first < s.addr + w) {
        err = "abi: slot '" + s.name + "' overlaps another slot";
        return false;
      }
    ranges.push_back({s.addr, s.addr + w});
  }
  out = abi;
  return true;
}

bool read_text_file(const std::string& path, std::string& out) {
  std::ifstream f(path, std::ios::binary);
  if (!f) return false;
  std::ostringstream ss;
  ss << f.rdbuf();
  out = ss.str();
  return true;
}

}  // namespace sharc
