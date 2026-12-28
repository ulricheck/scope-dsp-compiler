// Native host build of the contract v0.9 kernels (independent reference for
// llvm_sharc.v9.golden and llvm_sharc.v9.emulator). Compiled with
// -ffp-contract=off -fno-fast-math. The circular-buffer builtins are defined
// here from IR-SUBSET-V9.md §3 with their own arithmetic (a loop of single
// steps, not src/v8num.cpp's circ_step), and they report an input outside
// the kernel domain through `excluded`.
#include <bit>
#include <cstdint>
#include <map>
#include <stdint.h>
#include <string>
#include <vector>

#include "sharc_kc.hpp"

namespace hostk9 {
#include "../kernels/delayv.c"
#include "../kernels/fir8.c"
#include "../kernels/comb.c"
#include "../kernels/blockgain.c"

bool excluded = false;

namespace {
// One registered circular buffer: host words of the buffer, B, L and the
// pointer word (a DM address).
struct Circ { float* words; std::uint32_t base, len; std::uint32_t* p; };
std::map<const float*, Circ> circs;

Circ* find(const float* buf) {
  auto it = circs.find(buf);
  if (it == circs.end()) { excluded = true; return nullptr; }
  Circ& c = it->second;
  if (*c.p < c.base || *c.p - c.base >= c.len) { excluded = true; return nullptr; }  // B <= p < B + L
  return &c;
}
// p moved by k single steps of +-1 with wrap (UM 4-10 applied |k| times).
std::uint32_t walk(const Circ& c, std::int32_t k) {
  std::uint32_t i = *c.p - c.base;
  for (std::int32_t n = 0; n < (k < 0 ? -k : k); ++n) i = k < 0 ? (i == 0 ? c.len - 1 : i - 1) : (i + 1 == c.len ? 0 : i + 1);
  return i;
}
bool small(const Circ& c, std::int32_t k) {
  const std::int64_t a = k < 0 ? -static_cast<std::int64_t>(k) : k;
  if (a >= c.len) { excluded = true; return false; }
  return true;
}
}  // namespace

float __sharc_circ_read(const float* buf, int32_t k) {
  Circ* c = find(buf);
  if (!c || !small(*c, k)) return 0.0f;
  return c->words[walk(*c, k)];
}
void __sharc_circ_write(float* buf, float v) {
  Circ* c = find(buf);
  if (c) c->words[*c->p - c->base] = v;
}
void __sharc_circ_advance(float* buf, int32_t s) {
  Circ* c = find(buf);
  if (!c || !small(*c, s)) return;
  *c->p = c->base + walk(*c, s);
}

// Runs kernel k on the flat slot words (Abi::flat layout). Returns false for
// an unknown kernel. Float slots go through host floats, pointer words and
// i32 slots stay integers.
bool native_v9(const sharc::Abi& abi, const std::string& k, std::vector<std::uint32_t>& w) {
  std::vector<float> f(w.size());
  for (std::size_t n = 0; n < w.size(); ++n) f[n] = std::bit_cast<float>(w[n]);
  std::vector<std::int32_t> i(w.size());
  for (std::size_t n = 0; n < w.size(); ++n) i[n] = static_cast<std::int32_t>(w[n]);
  circs.clear();
  std::vector<bool> is_int(w.size(), false);
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.type == sharc::Scalar::i32) is_int[o] = true;
    if (s.kind == sharc::SlotKind::circ) {
      circs[&f[o]] = {&f[o], s.addr, s.len, &w[o + s.len]};
      is_int[o + s.len] = true;
    }
  }
  auto P = [&](unsigned a) { return &f[abi.flat(a)]; };
  auto Q = [&](unsigned a) { return &i[abi.flat(a)]; };
  if (k == "delayv") delayv(P(0), Q(1), Q(2), P(3), P(4), P(5));
  else if (k == "fir8") fir8(P(0), P(1), P(2), P(3), P(4));
  else if (k == "comb") comb(P(0), P(1), P(2), P(3), P(4), P(5));
  else if (k == "blockgain") blockgain(P(0), P(1), P(2), P(3), P(4), P(5), P(6));
  else return false;
  // i32 slots are read-only in these kernels; pointer words were updated in place in w.
  for (std::size_t n = 0; n < w.size(); ++n)
    if (!is_int[n]) w[n] = std::bit_cast<std::uint32_t>(f[n]);
  return true;
}
}  // namespace hostk9
