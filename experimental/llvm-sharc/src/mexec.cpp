// Lane-local executor of scheduled sharc-kc machine code. Original code.
// This is NOT the lab emulator (machine lane). It checks the code generator
// (register allocation, select lowering, delay-slot order) against the IR
// interpreter, using the documented semantics of each form:
//   F add/sub/mul: TR B-26/B-27 and the multiplier page, RND32=1 TRUNC=0 (K-1)
//   COMP(Fx,Fy):   TR B-31 (AZ = equal, AN = Fx < Fy)
//   IF cond:       UM Table 3-4 footnotes (p. 3-15), AF = 1 after a float op
//   Rn = Rx + Ry:  wraps modulo 2^32 with ALUSAT = 0 (UM p. 2-14, K-1)
//   SSFR:          include/lab/DOMAIN_V2.md
#include <bit>
#include <map>

#include "sharc_kc.hpp"

namespace sharc {

ExecResult machine_execute(const CheckedKernel& k, const MachineKernel& mk, std::vector<std::uint32_t>& slot_words,
                           unsigned i7) {
  ExecResult res;
  auto bad = [&](const std::string& why) {
    if (res.in_domain) { res.in_domain = false; res.why = why; }
  };
  std::map<std::uint32_t, std::uint32_t> dm;
  for (std::size_t i = 0; i < k.abi.slots.size(); ++i) {
    const Slot& s = k.abi.slots[i];
    const bool pair = s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out;
    if (s.kind != SlotKind::sync_out) dm[s.addr + (pair ? i7 : 0u)] = slot_words[i];
  }
  std::uint32_t r[16] = {};
  bool valid[16] = {};
  bool AZ = false, AN = false, AF = false;
  auto rd = [&](int x) -> std::uint32_t {
    if (x < 0 || x > 15 || !valid[x]) { bad("read of undefined register"); return 0; }
    return r[x];
  };
  auto wr = [&](int x, std::uint32_t v) { r[x] = v; valid[x] = true; };
  auto f = [](std::uint32_t b) { return std::bit_cast<float>(b); };
  auto u = [](float x) { return std::bit_cast<std::uint32_t>(x); };
  auto cond = [&](Cond c) -> bool {
    // UM Table 3-4 footnotes with AF = 1:
    //   LT: AN and not AZ;  LE: AN or AZ;  GE = not LT;  GT = not LE.
    if (!AF) { bad("condition evaluated after a non-float ALU op"); return false; }
    const bool lt = AN && !AZ, le = AN || AZ;
    switch (c) {
      case Cond::eq: return AZ;
      case Cond::ne: return !AZ;
      case Cond::lt: return lt;
      case Cond::le: return le;
      case Cond::ge: return !lt;
      case Cond::gt: return !le;
      case Cond::always: return true;
    }
    return false;
  };
  auto falu = [&](int d, float v, bool is_sum, float a, float b) {
    const std::uint32_t vb = u(v);
    if (!f32_value_in_domain(vb)) bad("float result outside domain");
    if (is_sum && v == 0.0f) bad("exact-zero sum");
    if (!is_sum && v == 0.0f && a != 0.0f && b != 0.0f) bad("product underflow");
    wr(d, vb);
  };
  int slots_left = -1;  // -1: no jump seen yet
  for (const MInst& m : mk.code) {
    if (slots_left == 0) { bad("instruction after the delay slots would not execute"); break; }
    if (slots_left > 0) {
      --slots_left;
      if (m.op == MOp::jump_db) { bad("jump in delay slot"); break; }
    }
    switch (m.op) {
      case MOp::load_sync:
      case MOp::load_abs: {
        const std::uint32_t a = m.imm + (m.op == MOp::load_sync ? i7 : 0u);
        auto it = dm.find(a);
        if (it == dm.end()) { bad("read of unwritten DM word"); break; }
        wr(m.d, it->second);
        break;
      }
      case MOp::store_sync:
      case MOp::store_abs:
        dm[m.imm + (m.op == MOp::store_sync ? i7 : 0u)] = rd(m.a);
        break;
      case MOp::load_imm: wr(m.d, m.imm); break;
      case MOp::fadd:
      case MOp::fsub:
      case MOp::fmul: {
        const std::uint32_t ab = rd(m.a), bb = rd(m.b);
        if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb)) bad("float operand outside domain");
        const float a = f(ab), b = f(bb);
        const float v = m.op == MOp::fadd ? a + b : m.op == MOp::fsub ? a - b : a * b;
        falu(m.d, v, m.op != MOp::fmul, a, b);
        if (m.op != MOp::fmul) { AZ = v == 0.0f; AN = v < 0.0f; AF = true; }
        break;
      }
      case MOp::iadd: {
        const std::uint32_t v = rd(m.a) + rd(m.b);
        wr(m.d, v);
        AZ = v == 0; AN = (v >> 31) != 0; AF = false;
        break;
      }
      case MOp::mul_ssfr: {
        auto p = ssfr_mul(static_cast<std::int32_t>(rd(m.a)), static_cast<std::int32_t>(rd(m.b)));
        if (!p) { bad("SSFR excluded case"); wr(m.d, 0); break; }
        wr(m.d, static_cast<std::uint32_t>(*p));
        break;
      }
      case MOp::fpass: {
        const std::uint32_t v = rd(m.a);
        wr(m.d, v);
        AZ = f(v) == 0.0f; AN = f(v) < 0.0f; AF = true;
        break;
      }
      case MOp::fcomp: {
        const float a = f(rd(m.a)), b = f(rd(m.b));
        AZ = a == b; AN = a < b; AF = true;
        break;
      }
      case MOp::cond_fpass: {
        if (m.d != m.tie_src) { bad("tied register mismatch"); break; }
        if (cond(m.cond)) {
          const std::uint32_t v = rd(m.a);
          wr(m.d, v);
          AZ = f(v) == 0.0f; AN = f(v) < 0.0f; AF = true;
        } else {
          (void)rd(m.d);
        }
        break;
      }
      case MOp::jump_db:
        if (slots_left >= 0) { bad("second jump"); break; }
        slots_left = 2;
        break;
      case MOp::nop: break;
    }
  }
  if (slots_left != 0) bad("kernel does not end with JUMP (DB) and exactly two delay slots");
  for (std::size_t i = 0; i < k.abi.slots.size(); ++i) {
    const Slot& s = k.abi.slots[i];
    if (s.kind == SlotKind::sync_out || s.kind == SlotKind::state) {
      auto it = dm.find(s.addr + (s.kind == SlotKind::sync_out ? i7 : 0u));
      if (it != dm.end()) slot_words[i] = it->second;
      else if (s.kind == SlotKind::sync_out) bad("sync_out not written");
    }
  }
  return res;
}

}  // namespace sharc
