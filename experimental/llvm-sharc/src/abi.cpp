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
    case SlotKind::param_array: return "param_array";
    case SlotKind::state_array: return "state_array";
    case SlotKind::circ: return "circ";
    case SlotKind::async_in: return "async_in";
  }
  return "?";
}
bool is_array(SlotKind k) { return k == SlotKind::param_array || k == SlotKind::state_array; }

std::size_t Abi::flat(unsigned arg) const {
  std::size_t o = 0;
  for (unsigned a = 0; a < arg && a < slots.size(); ++a)
    o += slots[a].kind == SlotKind::circ ? slots[a].len + 1u : is_array(slots[a].kind) ? slots[a].len : 1u;
  return o;
}
std::size_t Abi::flat_size() const { return flat(static_cast<unsigned>(slots.size())); }

// Contract v0.9 bounds (IR-SUBSET-V9.md §1).
static constexpr std::uint32_t kMaxArray = 1024;  // array words
static constexpr std::uint32_t kMaxCirc = 1024;   // circular buffer length L (UM 4-11 allows up to 2^31 - 1)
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
    } else if (f[0] == "spill") {
      // spill <addr> <N> (IR-SUBSET-V13.md §2)
      std::uint32_t a, n;
      if (f.size() != 3 || !parse_u32(f[1], a) || !parse_u32(f[2], n)) return bad("expected: spill <DM address> <N>");
      if (abi.spill_len) return bad("duplicate spill line");
      if (n < 1 || n > kMaxSpill) return bad("the spill area must be 1.." + std::to_string(kMaxSpill) + " words");
      abi.spill_addr = a;
      abi.spill_len = n;
    } else if (f[0] == "local") {
      // local <addr> <N> (IR-SUBSET-V15.md §3): the words of the local arrays
      std::uint32_t a, n;
      if (f.size() != 3 || !parse_u32(f[1], a) || !parse_u32(f[2], n)) return bad("expected: local <DM address> <N>");
      if (abi.local_len) return bad("duplicate local line");
      if (n < 1 || n > kMaxLocal) return bad("the local area must be 1.." + std::to_string(kMaxLocal) + " words");
      abi.local_addr = a;
      abi.local_len = n;
    } else if (f[0] == "mode1save") {
      // mode1save <addr> (IR-SUBSET-V16.md §3): the MODE1 save word
      std::uint32_t a;
      if (f.size() != 2 || !parse_u32(f[1], a)) return bad("expected: mode1save <DM address>");
      if (abi.has_mode1save) return bad("duplicate mode1save line");
      abi.has_mode1save = true;
      abi.mode1save = a;
    } else if (f[0] == "slot") {
      // slot <arg> <name> <kind> <type> <addr>
      // slot <arg> <name> param_array|state_array <type> <addr> <N>        (contract v0.9)
      // slot <arg> <name> circ <type> <base> <L> <pointer word address>   (contract v0.9)
      const bool arr = f.size() >= 4 && (f[3] == "param_array" || f[3] == "state_array");
      const bool circ = f.size() >= 4 && f[3] == "circ";
      if (arr && f.size() != 7) return bad("expected: slot <arg> <name> " + f[3] + " <type> <addr> <N>");
      if (circ && f.size() != 8) return bad("expected: slot <arg> <name> circ <type> <base> <L> <pointer address>");
      if (!arr && !circ && f.size() != 6) return bad("expected: slot <arg> <name> <kind> <type> <addr>");
      std::uint32_t argn, addr;
      if (!parse_u32(f[1], argn) || argn > 63) return bad("bad argument index");
      Slot s;
      s.arg = argn;
      s.name = f[2];
      if (f[3] == "sync_in") s.kind = SlotKind::sync_in;
      else if (f[3] == "sync_out") s.kind = SlotKind::sync_out;
      else if (f[3] == "state") s.kind = SlotKind::state;
      else if (f[3] == "param") s.kind = SlotKind::param;
      else if (f[3] == "param_array") s.kind = SlotKind::param_array;
      else if (f[3] == "state_array") s.kind = SlotKind::state_array;
      else if (f[3] == "circ") s.kind = SlotKind::circ;
      else if (f[3] == "async_in") s.kind = SlotKind::async_in;
      else if (f[3] == "async_out")
        return bad("slot kind 'async_out' is not supported yet (phase 2: an async output needs a seg_asyn part, "
                   "module/ASYNC-PADS.md §6.6; IR-SUBSET-V17.md §3)");
      else return bad("unknown slot kind '" + f[3] + "' (sync_in, sync_out, state, param, param_array, state_array, circ, "
                      "async_in)");
      if (f[4] == "f32") s.type = Scalar::f32;
      else if (f[4] == "i32") s.type = Scalar::i32;
      else if (f[4] == "midi" && s.kind == SlotKind::async_in) { s.type = Scalar::i32; s.midi = true; }
      else if (f[4] == "midi") return bad("type 'midi' is only an async_in type (IR-SUBSET-V17.md §1)");
      else return bad("unknown scalar type '" + f[4] + "' (f32, i32" + (s.kind == SlotKind::async_in ? ", midi" : "") + ")");
      if (!parse_u32(f[5], addr)) return bad("bad DM address");
      s.addr = addr;
      if (arr) {
        if (!parse_u32(f[6], s.len) || s.len < 1 || s.len > kMaxArray)
          return bad("array length must be 1.." + std::to_string(kMaxArray) + " words");
      }
      if (circ) {
        if (!parse_u32(f[6], s.len) || s.len < 2 || s.len > kMaxCirc)
          return bad("circular buffer length L must be 2.." + std::to_string(kMaxCirc) +
                     " (IR-SUBSET-V9.md §1; DOMAIN_V9 §3 needs |M| < L for every modify)");
        if (!parse_u32(f[7], s.ptr)) return bad("bad DM address of the pointer word");
        if (s.type != Scalar::f32) return bad("circular buffers hold f32 words (the __sharc_circ_* builtins are float)");
      }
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
  // Word ranges must not overlap: sync slots occupy addr and addr+1, arrays
  // and circular buffers len words, and a circular buffer's pointer word one.
  std::vector<std::pair<std::uint64_t, std::uint64_t>> ranges;
  for (auto& s : abi.slots) {
    std::uint64_t w = (s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out) ? 2 : (is_array(s.kind) || s.kind == SlotKind::circ) ? s.len : 1;
    std::vector<std::pair<std::uint64_t, std::uint64_t>> mine{{s.addr, s.addr + w}};
    if (s.kind == SlotKind::circ) {
      if (s.ptr >= s.addr && std::uint64_t{s.ptr} < std::uint64_t{s.addr} + s.len) {
        err = "abi: slot '" + s.name + "': the pointer word lies inside its own buffer (overlaps another slot word)";
        return false;
      }
      mine.push_back({s.ptr, std::uint64_t{s.ptr} + 1});
    }
    for (auto& [lo, hi] : mine) {
      if (hi - 1 > 0xffffffffull) { err = "abi: slot '" + s.name + "' exceeds the 32-bit DM space"; return false; }
      // DOMAIN_V9 §3: computed addresses in the short-word space are outside the domain.
      if ((is_array(s.kind) || s.kind == SlotKind::circ) && lo < 0x20000ull && hi > 0x10000ull) {
        err = "abi: slot '" + s.name + "' intersects the short-word space 0x10000-0x1FFFF (DOMAIN_V9 §3)";
        return false;
      }
      for (auto& r : ranges)
        if (lo < r.second && r.first < hi) {
          err = "abi: slot '" + s.name + "' overlaps another slot";
          return false;
        }
    }
    ranges.insert(ranges.end(), mine.begin(), mine.end());
  }
  if (abi.spill_len) {
    const std::uint64_t lo = abi.spill_addr, hi = lo + abi.spill_len;
    if (hi - 1 > 0xffffffffull) { err = "abi: the spill area exceeds the 32-bit DM space"; return false; }
    if (lo < 0x20000ull && hi > 0x10000ull) {
      err = "abi: the spill area intersects the short-word space 0x10000-0x1FFFF (IR-SUBSET-V13.md §2)";
      return false;
    }
    for (auto& r : ranges)
      if (lo < r.second && r.first < hi) { err = "abi: the spill area overlaps a slot word"; return false; }
  }
  if (abi.local_len) {
    const std::uint64_t lo = abi.local_addr, hi = lo + abi.local_len;
    if (hi - 1 > 0xffffffffull) { err = "abi: the local area exceeds the 32-bit DM space"; return false; }
    if (lo < 0x20000ull && hi > 0x10000ull) {
      err = "abi: the local area intersects the short-word space 0x10000-0x1FFFF (IR-SUBSET-V15.md §3)";
      return false;
    }
    for (auto& r : ranges)
      if (lo < r.second && r.first < hi) { err = "abi: the local area overlaps a slot word"; return false; }
    if (abi.spill_len && lo < std::uint64_t{abi.spill_addr} + abi.spill_len && abi.spill_addr < hi) {
      err = "abi: the local area overlaps the spill area";
      return false;
    }
  }
  if (abi.has_mode1save) {
    const std::uint64_t a = abi.mode1save;
    if (a >= 0x10000ull && a < 0x20000ull) {
      err = "abi: the mode1save word lies in the short-word space 0x10000-0x1FFFF (IR-SUBSET-V16.md §3)";
      return false;
    }
    for (auto& r : ranges)
      if (r.first <= a && a < r.second) { err = "abi: the mode1save word overlaps a slot word"; return false; }
    if (abi.spill_len && a >= abi.spill_addr && a < std::uint64_t{abi.spill_addr} + abi.spill_len) {
      err = "abi: the mode1save word lies in the spill area";
      return false;
    }
    if (abi.local_len && a >= abi.local_addr && a < std::uint64_t{abi.local_addr} + abi.local_len) {
      err = "abi: the mode1save word lies in the local area";
      return false;
    }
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

// First match of "LLVM [0-9]+\.[0-9]+\.[0-9]+[^)\n]*" in the first line
// (hand-written, no std::regex: the library is built without RTTI).
std::string version_neutral(const std::string& text) {
  static const std::string kHeader = "/* Generated by sharc-kc";
  if (text.compare(0, kHeader.size(), kHeader) != 0) return text;
  const std::size_t eol = std::min(text.find('\n'), text.size());
  auto digit = [&](std::size_t i) { return i < eol && text[i] >= '0' && text[i] <= '9'; };
  for (std::size_t p = text.find("LLVM ", 0); p != std::string::npos && p < eol; p = text.find("LLVM ", p + 1)) {
    std::size_t i = p + 5;
    bool ok = true;
    for (int part = 0; part < 3 && ok; ++part) {
      if (part > 0) {
        if (i < eol && text[i] == '.') ++i;
        else ok = false;
      }
      if (ok && !digit(i)) ok = false;
      while (ok && digit(i)) ++i;
    }
    if (!ok) continue;
    while (i < eol && text[i] != ')') ++i;
    return text.substr(0, p) + "LLVM <version>" + text.substr(i);
  }
  return text;
}

bool golden_text_equal(const std::string& expected, const std::string& got) {
  return version_neutral(expected) == version_neutral(got);
}

}  // namespace sharc
