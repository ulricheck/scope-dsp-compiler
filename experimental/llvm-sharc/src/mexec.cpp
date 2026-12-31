// Lane-local executor of scheduled sharc-kc machine code. Original code.
// This is NOT the lab emulator (machine lane). It checks the code generator
// (register allocation, select lowering, delay-slot order) against the IR
// interpreter, using the documented semantics of each form:
//   F add/sub/mul: TR B-26/B-27 and the multiplier page, RND32=1 TRUNC=0 (K-1)
//   COMP(Fx,Fy):   TR B-31 (AZ = equal, AN = Fx < Fy)
//   IF cond:       UM Table 3-4 footnotes (p. 3-15), AF = 1 after a float op
//   Rn = Rx + Ry:  wraps modulo 2^32 with ALUSAT = 0 (UM p. 2-14, K-1)
//   SSFR:          include/lab/DOMAIN_V2.md
//   multifunction: DOMAIN_V4 (all operands read first, ALU flags ORed for addsub)
//   jumps, calls:  DOMAIN_V4..V6 (nondelayed: next instruction is the target;
//                  Type 9/11 compute in parallel, or ELSE when not taken)
//   DO UNTIL LCE:  DOMAIN_V7 architectural model (body runs n times)
//   v0.8 ALU:      DOMAIN_V8 §2-§4 (fixed-point flags with AC/AV, CI from AC,
//                  COMP(Rx, Ry), CLIP, ABS/NEG/MIN/MAX, FIX/TRUNC/FLOAT [BY])
//   v0.9 DAG1:     DOMAIN_V9 §2-§3 (B write sets I, premodify ignores L,
//                  postmodify linear for L = 0, UM 4-10 wrap, no I7 update)
//   v0.10 shifter: DOMAIN_V10 §3-§4 (operand domains; ALU flags untouched;
//                  SV is not modelled: sharc-kc never reads it)
//   v0.16 BTST:    DOMAIN_V16 §2-§3 (IR-SUBSET-V14.md): sz = 1 iff p > 31,
//                  p < 0 (register form) or x[p] = 0; IF SZ / IF NOT SZ. sz
//                  is unknown at entry and after every other shifter op
//                  (rule F1); reading an unknown sz leaves the domain.
//   v0.17 MODE1:   DOMAIN_V17 (IR-SUBSET-V16.md): a kernel with the MODE1
//                  sequence starts with MODE1 = 0x14FC (the Pulsar II word,
//                  RND32 = 0); a MODE1 write takes effect after the settling
//                  instruction, which must be settling-safe; every
//                  RND32-dependent op must run with RND32 = 1 in effect (the
//                  float semantics here are the RND32 = 1 ones, K-1); MODE1
//                  must be 0x14FC again at the exit. Without the sequence, K-1
//                  is assumed as before.
#include <bit>
#include <functional>
#include <map>

#include "sharc_kc.hpp"

namespace sharc {

std::optional<std::uint32_t> v10_shift(MOp op, std::uint32_t x, std::int32_t n, std::uint32_t z) {
  const bool bitop = op == MOp::sh_bset || op == MOp::sh_bclr || op == MOp::sh_btgl;
  if (bitop) {
    if (n < 0 || n > 127) return std::nullopt;
    if (n > 31) return x;  // TR B-70..B-72: no bit is changed
    const std::uint32_t b = 1u << n;
    return op == MOp::sh_bset ? (x | b) : op == MOp::sh_bclr ? (x & ~b) : (x ^ b);
  }
  if (n < -31 || n > 31) return std::nullopt;
  std::uint32_t v;
  if (op == MOp::sh_rot) {
    const unsigned r = static_cast<unsigned>(n + 32) % 32u;  // rotate left by n mod 32
    return r == 0 ? x : (x << r) | (x >> (32u - r));
  }
  if (n >= 0) {
    v = x << n;
  } else if (op == MOp::sh_lshift || op == MOp::sh_or_lshift) {
    v = x >> -n;
  } else {
    // arithmetic: the vacated bits are copies of x[31]
    const std::uint32_t fill = (x >> 31) ? ~(0xffffffffu >> -n) : 0u;
    v = (x >> -n) | fill;
  }
  if (op == MOp::sh_or_lshift || op == MOp::sh_or_ashift) v |= z;
  return v;
}

std::optional<std::uint32_t> v10_field(MOp op, std::uint32_t x, unsigned bit6, unsigned len6, std::uint32_t z) {
  if (len6 < 1 || bit6 + len6 > 32) return std::nullopt;
  const std::uint32_t mask = len6 == 32 ? 0xffffffffu : (1u << len6) - 1u;
  if (op == MOp::sh_fext || op == MOp::sh_fext_se) {
    std::uint32_t f = (x >> bit6) & mask;
    if (op == MOp::sh_fext_se && (f >> (len6 - 1) & 1u)) f |= ~mask;
    return f;
  }
  const std::uint32_t d = (x & mask) << bit6;
  return op == MOp::sh_or_fdep ? (z | d) : d;
}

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
    const std::size_t fo = k.abi.flat(static_cast<unsigned>(i));
    if (is_array(s.kind) || s.kind == SlotKind::circ) {  // contract v0.9 (IR-SUBSET-V9.md §1)
      for (std::uint32_t e = 0; e < s.len; ++e) dm[s.addr + e] = slot_words[fo + e];
      if (s.kind == SlotKind::circ) dm[s.ptr] = slot_words[fo + s.len];
      continue;
    }
    if (s.kind != SlotKind::sync_out) dm[s.addr + (pair ? i7 : 0u)] = slot_words[fo];
  }
  // IR-SUBSET-V17.md §2: loads of each async_in word in this sample (at most one).
  std::map<std::uint32_t, unsigned> async_loads;
  for (const Slot& s : k.abi.slots)
    if (s.kind == SlotKind::async_in) async_loads[s.addr] = 0;
  // Contract v0.9 DAG1 registers (DOMAIN_V9 §2): no reset values, so every
  // register is undefined until written, except the sync ABI's I7 and L7.
  std::uint32_t I[8] = {}, M[8] = {}, L[8] = {}, B[8] = {};  // DAG1
  bool vI[8] = {}, vM[8] = {}, vL[8] = {}, vB[8] = {};
  I[7] = i7; vI[7] = true; L[7] = 0; vL[7] = true;
  std::map<std::uint32_t, const MInst*> at;
  std::map<int, std::uint32_t> label_pm, end_pm;
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    const MInst& m = mk.code[i];
    if (m.op == MOp::label) label_pm[m.label] = mk.pm[i];
    else if (m.op == MOp::loop_end) end_pm[m.label] = mk.pm[i] - 1;
    else if (m.op != MOp::fentry && m.op != MOp::exit && m.op != MOp::copy) at[mk.pm[i]] = &m;
  }
  std::uint32_t r[16] = {};
  bool valid[16] = {};
  bool AZ = false, AN = false, AF = false, AV = false, AC = false;
  int SZ = -1;  // contract v0.16 sz: -1 unknown (entry, after a shifter op other than BTST), else 0 / 1
  auto rd = [&](int x) -> std::uint32_t {
    if (x < 0 || x > 15 || !valid[x]) { bad("read of undefined register"); return 0; }
    return r[x];
  };
  auto f = [](std::uint32_t b) { return std::bit_cast<float>(b); };
  auto u = [](float x) { return std::bit_cast<std::uint32_t>(x); };
  auto cond = [&](Cond c) -> bool {
    // UM Table 3-4 footnotes; the lab domain excludes AZ and AN together and a
    // fixed-point overflow before LT/GE/LE/GT (DOMAIN_V3, D-020).
    if (c == Cond::always) return true;
    if (c == Cond::sz || c == Cond::not_sz) {
      if (SZ < 0) { bad("SZ condition while sz is unknown (DOMAIN_V16 §3)"); return false; }
      return (SZ == 1) == (c == Cond::sz);
    }
    if (c == Cond::eq) return AZ;
    if (c == Cond::ne) return !AZ;
    if (AZ && AN) { bad("condition with AZ and AN set"); return false; }
    if (!AF && AV) { bad("signed condition after a fixed-point overflow"); return false; }
    const bool lt = AN, le = AN || AZ;
    switch (c) {
      case Cond::lt: return lt;
      case Cond::le: return le;
      case Cond::ge: return !lt;
      case Cond::gt: return !le;
      default: return false;
    }
  };
  // Pending register writes of one instruction (all reads happen first).
  struct Write { int reg; std::uint32_t v; };
  auto fop = [&](MOp op, std::uint32_t ab, std::uint32_t bb, std::uint32_t& out) {
    if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb)) bad("float operand outside domain");
    const float a = f(ab), b = f(bb);
    const float v = op == MOp::fadd ? a + b : op == MOp::fsub ? a - b : a * b;
    out = u(v);
    if (!f32_value_in_domain(out)) bad("float result outside domain");
    if (op != MOp::fmul && v == 0.0f) bad("exact-zero sum");
    if (op == MOp::fmul && v == 0.0f && a != 0.0f && b != 0.0f) bad("product underflow");
    if (op == MOp::fmul && v == 0.0f && (a < 0.0f || b < 0.0f)) bad("negative zero product");
    return v;
  };
  // Contract v0.8 ALU ops (DOMAIN_V8 §2-§4). Returns false after a domain error.
  auto fixed = [&](std::uint32_t v, bool av, bool ac) {
    AZ = v == 0; AN = (v >> 31) != 0; AV = av; AC = ac; AF = false;
  };
  auto v8 = [&](const MInst& m, std::vector<Write>& w) -> bool {
    const bool two = !(m.op == MOp::ipass || m.op == MOp::inot || m.op == MOp::fneg || m.op == MOp::fabs ||
                       m.op == MOp::fix || m.op == MOp::trunc || m.op == MOp::ffloat);
    const std::uint32_t x = rd(m.a), y = two ? rd(m.b) : 0u;
    const std::int32_t sx = static_cast<std::int32_t>(x), sy = static_cast<std::int32_t>(y);
    const std::uint64_t c = AC ? 1u : 0u;
    auto out_of_int = [](std::int64_t v) { return v < INT32_MIN || v > INT32_MAX; };
    std::uint32_t v = 0;
    switch (m.op) {
      case MOp::isub: {
        v = x - y;
        fixed(v, out_of_int(static_cast<std::int64_t>(sx) - sy), x >= y);
        break;
      }
      case MOp::iadd_ci: {
        const std::uint64_t wide = static_cast<std::uint64_t>(x) + y + c;
        v = static_cast<std::uint32_t>(wide);
        fixed(v, out_of_int(static_cast<std::int64_t>(sx) + sy + static_cast<std::int64_t>(c)), (wide >> 32) != 0);
        break;
      }
      case MOp::isub_ci: {
        const std::uint64_t wide = static_cast<std::uint64_t>(x) + static_cast<std::uint32_t>(~y) + c;
        v = static_cast<std::uint32_t>(wide);
        fixed(v, out_of_int(static_cast<std::int64_t>(sx) - sy + static_cast<std::int64_t>(c) - 1), (wide >> 32) != 0);
        break;
      }
      case MOp::icomp:
        AZ = x == y; AN = sx < sy; AV = false; AC = false; AF = false;
        return true;
      case MOp::ipass: v = x; fixed(v, false, false); break;
      case MOp::iand: v = x & y; fixed(v, false, false); break;
      case MOp::ior: v = x | y; fixed(v, false, false); break;
      case MOp::ixor: v = x ^ y; fixed(v, false, false); break;
      case MOp::inot: v = ~x; fixed(v, false, false); break;
      case MOp::imin: v = sx < sy ? x : y; fixed(v, false, false); break;
      case MOp::imax: v = sx > sy ? x : y; fixed(v, false, false); break;
      case MOp::iclip: {
        auto cr = v8_clip(sx, sy);
        if (!cr) { bad("CLIP operand 0x80000000"); return false; }
        v = static_cast<std::uint32_t>(*cr);
        fixed(v, false, false);
        break;
      }
      case MOp::fneg: case MOp::fabs: case MOp::fmin: case MOp::fmax: {
        if (!f32_value_in_domain(x) || (two && !f32_value_in_domain(y))) { bad("float operand outside N0"); return false; }
        if (m.op == MOp::fneg && x == 0u) { bad("negation of +0"); return false; }
        if (m.op == MOp::fneg) v = x ^ 0x80000000u;
        else if (m.op == MOp::fabs) v = x & 0x7fffffffu;
        else v = (m.op == MOp::fmin) == (f(x) < f(y)) ? x : y;
        AZ = v == 0u; AN = m.op != MOp::fabs && (v >> 31) != 0; AF = true; AV = false; AC = false;
        break;
      }
      case MOp::fix: case MOp::fix_by: case MOp::trunc: case MOp::trunc_by: {
        auto fr = v8_fix(x, m.op == MOp::fix_by || m.op == MOp::trunc_by ? sy : 0, m.op == MOp::trunc || m.op == MOp::trunc_by);
        if (!fr) { bad("FIX/TRUNC input outside DOMAIN_V8 §4"); return false; }
        v = static_cast<std::uint32_t>(*fr);
        AZ = v == 0u; AN = *fr < 0; AF = true; AV = false; AC = false;
        break;
      }
      case MOp::ffloat: case MOp::ffloat_by: {
        auto lr = v8_float(sx, m.op == MOp::ffloat_by ? sy : 0);
        if (!lr) { bad("FLOAT input outside DOMAIN_V8 §4"); return false; }
        v = *lr;
        AZ = v == 0u; AN = sx < 0; AF = true; AV = false; AC = false;
        break;
      }
      default:
        bad("unexpected v0.8 op");
        return false;
    }
    w.push_back({m.d, v});
    return true;
  };
  // Executes a compute op; returns false if it is not a compute.
  std::function<bool(const MInst&)> compute = [&](const MInst& m) -> bool {
    std::vector<Write> w;
    switch (m.op) {
      case MOp::fadd: case MOp::fsub: case MOp::fmul: {
        std::uint32_t o;
        const float v = fop(m.op, rd(m.a), rd(m.b), o);
        w.push_back({m.d, o});
        if (m.op != MOp::fmul) { AZ = v == 0.0f; AN = v < 0.0f; AF = true; AV = false; AC = false; }
        break;
      }
      case MOp::mf_mul_add: case MOp::mf_mul_sub: case MOp::addsub: case MOp::mf_mul_addsub: {
        const bool mul = m.op != MOp::addsub;
        const std::uint32_t xa = rd(m.a2), ya = rd(m.b2);
        std::uint32_t xm = 0, ym = 0;
        if (mul) { xm = rd(m.a); ym = rd(m.b); }
        if (mul && (m.a > 3 || m.b < 4 || m.b > 7 || m.a2 < 8 || m.a2 > 11 || m.b2 < 12)) bad("multifunction register bank");
        std::uint32_t pm_ = 0, sa = 0, sd = 0;
        if (mul) fop(MOp::fmul, xm, ym, pm_);
        bool an = false;
        if (m.op != MOp::mf_mul_sub) { const float v = fop(MOp::fadd, xa, ya, sa); an = v < 0.0f; }
        if (m.op != MOp::mf_mul_add) { const float v = fop(MOp::fsub, xa, ya, sd); an = an || v < 0.0f; }
        if (mul) w.push_back({m.d, pm_});
        if (m.op == MOp::mf_mul_add) w.push_back({m.d2, sa});
        if (m.op == MOp::mf_mul_sub) w.push_back({m.d2, sd});
        if (m.op == MOp::addsub || m.op == MOp::mf_mul_addsub) { w.push_back({m.d2, sa}); w.push_back({m.d3, sd}); }
        AZ = false; AN = an; AF = true; AV = false; AC = false;
        break;
      }
      case MOp::iadd: {
        const std::uint32_t x = rd(m.a), y = rd(m.b), v = x + y;
        w.push_back({m.d, v});
        AZ = v == 0; AN = (v >> 31) != 0; AF = false;
        AV = ((~(x ^ y) & (x ^ v)) >> 31) != 0;
        AC = (static_cast<std::uint64_t>(x) + y) >> 32 != 0;
        break;
      }
      case MOp::mul_ssfr: {
        auto p = ssfr_mul(static_cast<std::int32_t>(rd(m.a)), static_cast<std::int32_t>(rd(m.b)));
        if (!p) { bad("SSFR excluded case"); w.push_back({m.d, 0}); break; }
        w.push_back({m.d, static_cast<std::uint32_t>(*p)});
        break;
      }
      case MOp::fpass: {
        const std::uint32_t v = rd(m.a);
        if (!f32_value_in_domain(v)) bad("PASS operand outside domain");
        w.push_back({m.d, v});
        AZ = f(v) == 0.0f; AN = f(v) < 0.0f; AF = true; AV = false; AC = false;
        break;
      }
      case MOp::fcomp: {
        const std::uint32_t ab = rd(m.a), bb = rd(m.b);
        if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb)) bad("COMP operand outside domain");
        AZ = f(ab) == f(bb); AN = f(ab) < f(bb); AF = true; AV = false; AC = false;
        break;
      }
      case MOp::cond_fpass: {
        if (m.d != m.tie_src) { bad("tied register mismatch"); break; }
        if (cond(m.cond)) {
          const std::uint32_t v = rd(m.a);
          if (!f32_value_in_domain(v)) bad("PASS operand outside domain");
          w.push_back({m.d, v});
          AZ = f(v) == 0.0f; AN = f(v) < 0.0f; AF = true; AV = false; AC = false;
        } else {
          (void)rd(m.d);
        }
        break;
      }
      default:
        if (is_v10_op(m.op)) {
          // Contract v0.10 shifter: no ALU flag changes (DOMAIN_V10 §4).
          if (m.cond != Cond::always) { bad("conditional shifter op (not emitted)"); break; }
          const std::uint32_t x = rd(m.a);
          if (m.op == MOp::sh_btst) {
            // DOMAIN_V16 §3: no register written; register form total (R16-1),
            // immediate form 0 <= p <= 127 with DATAEX = sext(DATA[7]).
            std::int64_t p;
            if (m.b >= 0) {
              p = static_cast<std::int32_t>(rd(m.b));
            } else {
              const std::int32_t n = static_cast<std::int8_t>(m.imm & 0xffu);
              if (m.imm >= 4096u || (m.imm >> 8) != (n < 0 ? 0xfu : 0u)) { bad("BTST immediate field"); break; }
              if (n < 0) { bad("BTST BY a negative immediate (outside DOMAIN_V16 §3)"); break; }
              p = n;
            }
            SZ = (p < 0 || p > 31) ? 1 : ((x >> p) & 1u) ? 0 : 1;
            break;
          }
          SZ = -1;  // DOMAIN_V16 §3 F1: every other shifter op leaves sz unknown
          std::uint32_t z = 0;
          if (is_v10_or(m.op)) {
            if (m.d != m.tie_src) { bad("tied register mismatch"); break; }
            z = rd(m.d);
          }
          const bool field = m.op == MOp::sh_fext || m.op == MOp::sh_fext_se || m.op == MOp::sh_fdep || m.op == MOp::sh_or_fdep;
          std::optional<std::uint32_t> v;
          if (m.b >= 0) {
            if (field) { bad("register-form field op (not emitted)"); break; }
            v = v10_shift(m.op, x, static_cast<std::int32_t>(rd(m.b)), z);
          } else if (m.imm >= 4096u) {
            bad("Type 6 immediate wider than 12 bits");
            break;
          } else if (field) {
            v = v10_field(m.op, x, m.imm & 0x3fu, m.imm >> 6, z);
          } else {
            const std::int32_t n = static_cast<std::int8_t>(m.imm & 0xffu);
            if ((m.imm >> 8) != (n < 0 ? 0xfu : 0u)) { bad("Type 6 DATAEX is not the sign extension of DATA (O10-1)"); break; }
            v = v10_shift(m.op, x, n, z);
          }
          if (!v) { bad("shifter operand outside DOMAIN_V10 §3 (unsupported_number)"); break; }
          w.push_back({m.d, *v});
          break;
        }
        if (!is_v8_op(m.op)) return false;
        if (m.cond != Cond::always) {
          // IF cond v0.8 compute, tied to the register holding the false value.
          if (m.d != m.tie_src) { bad("tied register mismatch"); break; }
          if (!cond(m.cond)) { (void)rd(m.d); break; }
        }
        if (!v8(m, w)) return true;
        break;
    }
    for (auto& x : w) {
      if (x.reg < 0 || x.reg > 15) { bad("bad destination register"); continue; }
      r[x.reg] = x.v;
      valid[x.reg] = true;
    }
    return true;
  };

  // IR-SUBSET-V16.md: MODE1 (architectural and in effect) when the code has the sequence.
  const bool v17 = uses_v17(mk);
  constexpr std::uint32_t kPulsar2 = 0x000014FCu, kRnd32 = 0x00010000u;
  std::uint32_t mode1 = kPulsar2, mode1_eff = kPulsar2;
  bool settling = false;
  struct Loop { std::uint32_t end, remaining; };
  std::vector<std::uint32_t> pcs;
  std::vector<Loop> loops;
  std::uint32_t pc = k.abi.code_base;
  int slots_left = -1;
  std::uint32_t pending = 0;
  const std::uint64_t limit = 1ull << 26;
  while (res.in_domain) {
    if (slots_left < 0 && pc == k.abi.ret_sync) break;
    if (++res.steps > limit) { bad("step limit"); break; }
    auto it = at.find(pc);
    if (it == at.end()) { bad("execution left the kernel code"); break; }
    const MInst& m = *it->second;
    std::uint32_t next = pc + 1;
    const bool in_slot = slots_left > 0;
    const bool was_settling = settling;
    if (v17) {
      if (settling && !settling_safe(m)) { bad("the settling instruction after a MODE1 write is not settling-safe (DOMAIN_V17 §3)"); break; }
      if (rnd32_dependent(m) && !(mode1_eff & kRnd32)) { bad("RND32-dependent op with RND32 = 0 in effect (IR-SUBSET-V16.md)"); break; }
    }
    settling = false;
    switch (m.op) {
      case MOp::mode1_save:
        if (in_slot) { bad("MODE1 form in a delay slot"); break; }
        if (was_settling) { bad("MODE1 store while settling"); break; }
        dm[m.imm] = mode1;
        break;
      case MOp::bit_set_mode1:
        if (in_slot) { bad("MODE1 form in a delay slot"); break; }
        if (m.imm != kRnd32) { bad("BIT SET MODE1 mask other than RND32 (DOMAIN_V17 §2)"); break; }
        mode1 |= m.imm;
        settling = true;
        break;
      case MOp::mode1_restore: {
        if (in_slot) { bad("MODE1 form in a delay slot"); break; }
        auto d = dm.find(m.imm);
        if (d == dm.end()) { bad("read of unwritten DM word"); break; }
        if ((d->second ^ mode1) & ~kRnd32) { bad("MODE1 load changes a bit other than RND32 (DOMAIN_V17 §2)"); break; }
        mode1 = d->second;
        settling = true;
        break;
      }
      case MOp::load_sync:
      case MOp::load_abs: {
        const std::uint32_t a = m.imm + (m.op == MOp::load_sync ? i7 : 0u);
        if (auto q = async_loads.find(m.imm); q != async_loads.end()) {
          if (m.op != MOp::load_abs) bad("an async_in word is read with I7 (IR-SUBSET-V17.md §2)");
          if (++q->second > 1) bad("an async_in word is loaded twice in one sample (IR-SUBSET-V17.md §2)");
        }
        auto d = dm.find(a);
        if (d == dm.end()) { bad("read of unwritten DM word"); break; }
        r[m.d] = d->second;
        valid[m.d] = true;
        break;
      }
      case MOp::store_sync:
      case MOp::store_abs:
        dm[m.imm + (m.op == MOp::store_sync ? i7 : 0u)] = rd(m.a);
        break;
      case MOp::load_imm: r[m.d] = m.imm; valid[m.d] = true; break;
      case MOp::nop: break;
      // ---- contract v0.9 DAG1 moves (DOMAIN_V9 §2-§3)
      case MOp::dag_imm: case MOp::dag_load: case MOp::dag_store: {
        const int x = m.ireg;
        if (x < 0 || x > 7) { bad("bad DAG register"); break; }
        std::uint32_t* reg = m.dag == 'I' ? I : m.dag == 'M' ? M : m.dag == 'L' ? L : B;
        bool* v = m.dag == 'I' ? vI : m.dag == 'M' ? vM : m.dag == 'L' ? vL : vB;
        if (m.op == MOp::dag_store) {
          if (!v[x]) { bad("store of an undefined DAG register"); break; }
          dm[m.imm] = reg[x];
          break;
        }
        std::uint32_t val = m.imm;
        if (m.op == MOp::dag_load) {
          auto d = dm.find(m.imm);
          if (d == dm.end()) { bad("read of unwritten DM word"); break; }
          val = d->second;
        }
        reg[x] = val;
        v[x] = true;
        if (m.dag == 'B') { I[x] = val; vI[x] = true; }  // a B write also writes I (UM 4-11)
        break;
      }
      case MOp::load_pre: case MOp::store_pre: case MOp::load_post: case MOp::store_post:
      case MOp::load_post6: case MOp::store_post6: case MOp::load_mpre: case MOp::store_mpre: {
        const int a = m.ireg;
        if (a < 0 || a > 7 || !vI[a]) { bad("undefined I register"); break; }
        const bool mpre = m.op == MOp::load_mpre || m.op == MOp::store_mpre;  // Type 3 premodify (IR-SUBSET-V15.md §3)
        const bool pre = m.op == MOp::load_pre || m.op == MOp::store_pre || mpre;
        const bool six = m.op == MOp::load_post6 || m.op == MOp::store_post6;
        const bool store = m.op == MOp::store_pre || m.op == MOp::store_post || m.op == MOp::store_post6 || m.op == MOp::store_mpre;
        std::int64_t mod = 0;
        if (mpre) {
          if (m.mreg < 0 || m.mreg > 7 || !vM[m.mreg]) { bad("undefined M register"); break; }
          mod = static_cast<std::int32_t>(M[m.mreg]);
        } else if (pre) mod = static_cast<std::int32_t>(m.imm);
        else if (six) {
          const std::uint32_t f6 = m.imm & 0x3fu;
          mod = f6 >= 32 ? static_cast<std::int64_t>(f6) - 64 : f6;
          if (static_cast<std::int32_t>(m.imm) != mod) { bad("Type 4 modify outside -32..31"); break; }
        } else {
          if (m.mreg < 0 || m.mreg > 7 || !vM[m.mreg]) { bad("undefined M register"); break; }
          mod = static_cast<std::int32_t>(M[m.mreg]);
        }
        std::uint32_t addr = I[a], upd = I[a];
        if (pre) {
          addr = I[a] + static_cast<std::uint32_t>(mod);  // premodify ignores L (UM 4-6)
        } else {
          if (a == 7) { bad("postmodify through I7"); break; }
          if (!vL[a]) { bad("undefined L register"); break; }
          if (L[a] == 0) {
            upd = I[a] + static_cast<std::uint32_t>(mod);
          } else {
            if (six) { bad("Type 4 postmodify with L != 0"); break; }
            if (!vB[a]) { bad("undefined B register"); break; }
            const std::int64_t i = I[a], b = B[a], l = L[a];
            if (l > 0x7fffffff || b + l > 0x100000000ll || i < b || i >= b + l || mod <= -l || mod >= l) {
              bad("circular postmodify outside DOMAIN_V9 §3");
              break;
            }
            std::int64_t n = i + mod;  // UM 4-10
            if (mod >= 0 && n >= b + l) n -= l;
            if (mod < 0 && n < b) n += l;
            upd = static_cast<std::uint32_t>(n);
          }
        }
        if (store) {
          dm[addr] = rd(m.a);
        } else {
          auto d = dm.find(addr);
          if (d == dm.end()) { bad("read of unwritten DM word"); break; }
          r[m.d] = d->second;
          valid[m.d] = true;
        }
        I[a] = upd;
        break;
      }
      case MOp::jump_db:
        if (in_slot || slots_left == 0) { bad("jump in delay slot"); break; }
        if (!loops.empty()) { bad("branch while a loop is active"); break; }
        slots_left = 3;  // decremented below for this instruction
        pending = k.abi.ret_sync;
        break;
      case MOp::jump:
      case MOp::call:
      case MOp::rts: {
        if (in_slot) { bad("branch in delay slot"); break; }
        if (!loops.empty()) { bad("branch while a loop is active"); break; }
        const bool taken = cond(m.cond);
        if (!m.cop.empty() && (m.else_compute ? !taken : true)) compute(m.cop[0]);
        if (!taken) break;
        if (m.op == MOp::rts) {
          if (pcs.empty()) { bad("RTS with an empty PC stack"); break; }
          next = pcs.back();
          pcs.pop_back();
        } else {
          if (m.op == MOp::call) {
            if (pcs.size() >= 28) { bad("PC stack full"); break; }
            pcs.push_back(pc + 1);
          }
          next = label_pm.at(m.label);
        }
        break;
      }
      case MOp::do_loop: {
        if (in_slot) { bad("DO in a delay slot"); break; }
        const std::uint32_t n = m.count_reg ? rd(m.a) : m.imm;
        if (n < 1 || n > 0xFFFFu) { bad("loop count outside 1..0xFFFF"); break; }
        const std::uint32_t e = end_pm.at(m.label);
        if (e <= pc) { bad("empty loop"); break; }
        if (loops.size() >= 6 || pcs.size() >= 28) { bad("loop or PC stack full"); break; }
        if (!loops.empty() && (e + 3 > loops.back().end || pc < pcs.back())) { bad("loop nesting rule"); break; }
        loops.push_back({e, n});
        pcs.push_back(pc + 1);
        break;
      }
      default:
        if (!compute(m)) bad("unexpected instruction");
    }
    if (!res.in_domain) break;
    if (was_settling) mode1_eff = mode1;  // the new MODE1 counts from the instruction after the settling one
    if (settling && !loops.empty() && pc == loops.back().end) { bad("MODE1 write as the last instruction of a loop"); break; }
    if (slots_left > 0) {
      --slots_left;
      if (slots_left == 0) { next = pending; slots_left = -1; }
    }
    if (!loops.empty() && pc == loops.back().end && slots_left < 0) {
      if (loops.back().remaining > 1) {
        --loops.back().remaining;
        next = pcs.back();
      } else {
        loops.pop_back();
        pcs.pop_back();
      }
    }
    pc = next;
  }
  if (res.in_domain && (!pcs.empty() || !loops.empty())) bad("PC or loop stack not empty at exit");
  if (res.in_domain && v17 && (mode1 != kPulsar2 || settling)) bad("MODE1 is not restored to 0x14FC at the exit (IR-SUBSET-V16.md)");
  for (std::size_t i = 0; i < k.abi.slots.size(); ++i) {
    const Slot& s = k.abi.slots[i];
    const std::size_t fo = k.abi.flat(static_cast<unsigned>(i));
    if (s.kind == SlotKind::state_array || s.kind == SlotKind::circ) {
      for (std::uint32_t e = 0; e < s.len; ++e) slot_words[fo + e] = dm.at(s.addr + e);
      if (s.kind == SlotKind::circ) slot_words[fo + s.len] = dm.at(s.ptr);
    }
    if (s.kind == SlotKind::sync_out || s.kind == SlotKind::state) {
      auto it = dm.find(s.addr + (s.kind == SlotKind::sync_out ? i7 : 0u));
      if (it != dm.end()) slot_words[fo] = it->second;
      else if (s.kind == SlotKind::sync_out) bad("sync_out not written");
    }
  }
  return res;
}

}  // namespace sharc
