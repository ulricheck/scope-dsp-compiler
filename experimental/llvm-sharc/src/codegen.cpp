// Lowering, multifunction pairing, register allocation, layout of blocks,
// loops and calls, delay-slot filling, Type 9/11 folding and emission.
// Original code; design notes in research/llvm/ARCHITECTURE.md and
// experimental/llvm-sharc/IR-SUBSET-V7.md.
#include <algorithm>
#include <bit>
#include <cstdio>
#include <functional>
#include <set>
#include <sstream>

#include <llvm/Config/llvm-config.h>
#include <llvm/IR/Constants.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/IntrinsicInst.h>
#include <llvm/Support/raw_ostream.h>

#include "sharc_kc.hpp"

namespace sharc {

const char* cond_name(Cond c) {
  switch (c) {
    case Cond::eq: return "EQ";
    case Cond::ne: return "NE";
    case Cond::lt: return "LT";
    case Cond::ge: return "GE";
    case Cond::le: return "LE";
    case Cond::gt: return "GT";
    case Cond::always: return "TRUE";
    case Cond::sz: return "SZ";          // contract v0.16 COND 8 (DOMAIN_V16 §2)
    case Cond::not_sz: return "NOT SZ";  // COND 24
  }
  return "?";
}

// Valid inside the numeric domain only (no NaN operand reaches a compare;
// UM Table 3-4 with AF = 1 after COMP, or AF = 0 and AV = 0 after an add).
Cond negate(Cond c) {
  switch (c) {
    case Cond::eq: return Cond::ne;
    case Cond::ne: return Cond::eq;
    case Cond::lt: return Cond::ge;
    case Cond::ge: return Cond::lt;
    case Cond::le: return Cond::gt;
    case Cond::gt: return Cond::le;
    case Cond::always: return Cond::always;
    case Cond::sz: return Cond::not_sz;  // exact: SZ is a known bit after BTST
    case Cond::not_sz: return Cond::sz;
  }
  return Cond::always;
}

static std::string hex32(std::uint32_t v) {
  char b[16];
  std::snprintf(b, sizeof b, "0x%08X", v);
  return b;
}
static std::string hexaddr(std::uint32_t v) {
  char b[16];
  std::snprintf(b, sizeof b, "0x%X", v);
  return b;
}
static std::string float_text(std::uint32_t bits) {
  char b[48];
  std::snprintf(b, sizeof b, "%.9g", static_cast<double>(std::bit_cast<float>(bits)));
  return b;
}

bool is_v8_op(MOp op) {
  switch (op) {
    case MOp::isub: case MOp::iadd_ci: case MOp::isub_ci: case MOp::icomp: case MOp::ipass: case MOp::iand:
    case MOp::ior: case MOp::ixor: case MOp::inot: case MOp::imin: case MOp::imax: case MOp::iclip: case MOp::fneg:
    case MOp::fabs: case MOp::fmin: case MOp::fmax: case MOp::fix: case MOp::fix_by: case MOp::trunc:
    case MOp::trunc_by: case MOp::ffloat: case MOp::ffloat_by:
      return true;
    default:
      return false;
  }
}

bool is_v9_op(MOp op) {
  switch (op) {
    case MOp::load_pre: case MOp::store_pre: case MOp::load_post: case MOp::store_post: case MOp::load_post6:
    case MOp::store_post6: case MOp::dag_imm: case MOp::dag_load: case MOp::dag_store: case MOp::load_mpre:
    case MOp::store_mpre:
      return true;
    default:
      return false;
  }
}

bool is_v10_op(MOp op) {
  switch (op) {
    case MOp::sh_lshift: case MOp::sh_ashift: case MOp::sh_rot: case MOp::sh_or_lshift: case MOp::sh_or_ashift:
    case MOp::sh_bset: case MOp::sh_bclr: case MOp::sh_btgl: case MOp::sh_fext: case MOp::sh_fext_se: case MOp::sh_fdep:
    case MOp::sh_or_fdep: case MOp::sh_btst:
      return true;
    default:
      return false;
  }
}

bool is_v10_or(MOp op) { return op == MOp::sh_or_lshift || op == MOp::sh_or_ashift || op == MOp::sh_or_fdep; }

static bool is_v10_field(MOp op) {
  return op == MOp::sh_fext || op == MOp::sh_fext_se || op == MOp::sh_fdep || op == MOp::sh_or_fdep;
}

std::uint32_t v10_data8(std::int32_t n) {
  const std::uint32_t d = static_cast<std::uint32_t>(n) & 0xffu;
  return d | ((d & 0x80u) ? 0xf00u : 0u);
}

static bool is_pseudo(MOp op) {
  return op == MOp::label || op == MOp::loop_end || op == MOp::fentry || op == MOp::exit || op == MOp::copy;
}
static bool is_branch(MOp op) {
  return op == MOp::jump || op == MOp::call || op == MOp::rts || op == MOp::jump_db;
}
static bool reads_sz(const MInst& m);  // IR-SUBSET-V14.md §3 (below)
// Compute ops that may be the COMPUTE field of Type 9/11 (DOMAIN_V6 §2): the
// unconditional Type 2 forms.
static bool foldable(const MInst& m) {
  if (m.mode1_seq) return false;  // IR-SUBSET-V16.md §2: the MODE1 sequence stays unfolded
  switch (m.op) {
    case MOp::fadd: case MOp::fsub: case MOp::fmul: case MOp::iadd: case MOp::mul_ssfr: case MOp::fpass:
    case MOp::fcomp: case MOp::mf_mul_add: case MOp::mf_mul_sub: case MOp::addsub: case MOp::mf_mul_addsub:
      return m.cond == Cond::always;
    default:
      return is_v8_op(m.op) && m.cond == Cond::always;  // DOMAIN_V8 §1: every v0.8 op may be the cop
  }
}

// IR-SUBSET-V16.md §1: the ops whose result depends on MODE1 RND32. DOMAIN_V11
// §3.2 defines exactly these per RND32: the float add/sub/multiply and the
// multifunction and dual add/subtract forms (rounding to 24 or 32 bits), PASS,
// ABS, NEG, MIN, MAX and COMP (they read F40 operands under RND32 = 0), and
// FIX/TRUNC [BY] (their operand is F40). Not in the list: FLOAT [BY] (rounds
// to 40 bits regardless of RND32, DOMAIN_V11 §3.3), mul_ssfr and every
// fixed-point, shifter, move and branch form (DOMAIN_V11 §3: fixed-point
// operands are r, results set x = 0).
bool rnd32_dependent(const MInst& m) {
  switch (m.op) {
    case MOp::fadd: case MOp::fsub: case MOp::fmul: case MOp::fpass: case MOp::fcomp: case MOp::cond_fpass:
    case MOp::mf_mul_add: case MOp::mf_mul_sub: case MOp::addsub: case MOp::mf_mul_addsub:
    case MOp::fneg: case MOp::fabs: case MOp::fmin: case MOp::fmax:
    case MOp::fix: case MOp::fix_by: case MOp::trunc: case MOp::trunc_by:
      return true;
    case MOp::copy: return !m.int_copy;
    default: break;
  }
  for (const MInst& c : m.cop)
    if (rnd32_dependent(c)) return true;
  return false;
}

static bool rounds_f32(const MInst& m) {
  switch (m.op) {
    case MOp::fadd: case MOp::fsub: case MOp::fmul: case MOp::mf_mul_add: case MOp::mf_mul_sub: case MOp::addsub:
    case MOp::mf_mul_addsub:
      return true;
    default: break;
  }
  for (const MInst& c : m.cop)
    if (rounds_f32(c)) return true;
  return false;
}

bool needs_rnd32(const std::vector<MInst>& code) {
  bool flt = false, reader = false;
  for (const MInst& m : code) {
    if (is_pseudo(m.op) && m.op != MOp::copy) continue;
    if (rounds_f32(m)) return true;
    flt = flt || m.op == MOp::ffloat || m.op == MOp::ffloat_by;
    reader = reader || rnd32_dependent(m);
    for (const MInst& c : m.cop) flt = flt || c.op == MOp::ffloat || c.op == MOp::ffloat_by;
  }
  return flt && reader;
}

// DOMAIN_V17 §3: nop, load_imm, the integer ALU and shifter forms, the DM
// moves, the DAG forms. Not safe: every float compute, multifunction and
// conversion (FLOAT included), mul_ssfr, the MODE1 forms, branches and DO.
bool settling_safe(const MInst& m) {
  if (is_pseudo(m.op) || is_branch(m.op) || m.op == MOp::do_loop || !m.cop.empty() || rnd32_dependent(m)) return false;
  switch (m.op) {
    case MOp::mul_ssfr: case MOp::ffloat: case MOp::ffloat_by:
    case MOp::mode1_save: case MOp::mode1_restore: case MOp::bit_set_mode1:
      return false;
    default:
      return true;
  }
}

static bool is_mode1_op(MOp op) { return op == MOp::mode1_save || op == MOp::mode1_restore || op == MOp::bit_set_mode1; }

bool uses_v17(const MachineKernel& mk) {
  for (const MInst& m : mk.code)
    if (is_mode1_op(m.op)) return true;
  return false;
}

std::optional<std::string> mode1_rule_violation(const std::vector<MInst>& code, const std::vector<MachineFunction>& funcs) {
  bool any = false;
  for (const MInst& m : code) any = any || is_mode1_op(m.op);
  if (!any) return std::nullopt;
  auto at = [](std::size_t i) { return "instruction " + std::to_string(i); };
  // delay slots of the exit jump
  std::set<std::size_t> slot;
  for (std::size_t i = 0; i < code.size(); ++i)
    if (code[i].op == MOp::jump_db)
      for (std::size_t j = i + 1, n = 0; j < code.size() && n < 2; ++j)
        if (!is_pseudo(code[j].op)) { slot.insert(j); ++n; }
  for (std::size_t i = 0; i < code.size(); ++i) {
    const MInst& m = code[i];
    if (!is_mode1_op(m.op)) continue;
    if (slot.count(i)) return at(i) + ": a MODE1 form in a delay slot (DOMAIN_V17 §1)";
    if (m.cond != Cond::always) return at(i) + ": a conditional MODE1 form";
    if (m.op == MOp::mode1_save) continue;
    if (m.op == MOp::bit_set_mode1 && m.imm != 0x00010000u) return at(i) + ": BIT SET MODE1 with a mask other than RND32";
    if (i + 1 >= code.size() || is_pseudo(code[i + 1].op))
      return at(i) + ": a label, loop end or the end of the code follows a MODE1 write (the settling instruction must "
                     "follow it directly, DOMAIN_V17 §3)";
    if (!settling_safe(code[i + 1]))
      return at(i + 1) + " directly follows a MODE1 write and is not settling-safe (DOMAIN_V17 §3)";
    if (slot.count(i + 1)) return at(i + 1) + ": the settling instruction is in a delay slot";
  }
  // which functions do RND32-dependent work (directly or through calls)
  std::vector<bool> hf(funcs.size(), false);
  auto func_of = [&](std::size_t i) {
    for (std::size_t f = 0; f < funcs.size(); ++f)
      if (i >= funcs[f].first && i < funcs[f].end) return static_cast<int>(f);
    return -1;
  };
  for (std::size_t i = 0; i < code.size(); ++i) {
    const int f = func_of(i);
    if (f > 0 && is_mode1_op(code[i].op)) return at(i) + ": a MODE1 form in a helper function";
    if (f >= 0 && rnd32_dependent(code[i]) && !is_pseudo(code[i].op)) hf[static_cast<std::size_t>(f)] = true;
  }
  for (bool changed = true; changed;) {
    changed = false;
    for (std::size_t i = 0; i < code.size(); ++i) {
      const int f = func_of(i);
      if (f < 0 || code[i].op != MOp::call || code[i].callee < 0) continue;
      const std::size_t c = static_cast<std::size_t>(code[i].callee);
      if (c < hf.size() && hf[c] && !hf[static_cast<std::size_t>(f)]) { hf[static_cast<std::size_t>(f)] = true; changed = true; }
    }
  }
  // state on every path through the kernel: 0 unreached, 1 RND32 not set by
  // the kernel (MODE1 as at entry), 2 RND32 set (after BIT SET, before the restore)
  if (funcs.empty()) return std::string("no kernel function");
  std::map<int, int> in_label, loop_state;
  std::set<int> seen;
  int st = 1, slots_left = 0;
  bool saved = false, exit_seen = false;
  std::uint32_t save_addr = 0;
  auto join = [&](int a, int b, std::size_t i) -> std::optional<int> {
    if (a == 0) return b;
    if (b == 0 || a == b) return a;
    (void)i;
    return std::nullopt;
  };
  for (std::size_t i = funcs[0].first; i < funcs[0].end; ++i) {
    const MInst& m = code[i];
    if (m.op == MOp::label) {
      seen.insert(m.label);
      auto j = join(st, in_label.count(m.label) ? in_label[m.label] : 0, i);
      if (!j) return at(i) + ": paths with and without RND32 set join here (the MODE1 sequence is not on every path)";
      st = *j;
      continue;
    }
    if (m.op == MOp::loop_end) {
      if (st != 0 && loop_state.count(m.label) && loop_state[m.label] != st)
        return at(i) + ": the loop body changes the MODE1 state";
      continue;
    }
    if (is_pseudo(m.op) || st == 0) continue;
    if (rnd32_dependent(m) && st != 2)
      return at(i) + ": an RND32-dependent op runs without RND32 set (no BIT SET MODE1 before it on some path, or "
                     "after the restore)";
    if (m.op == MOp::call && m.callee >= 0 && static_cast<std::size_t>(m.callee) < hf.size() &&
        hf[static_cast<std::size_t>(m.callee)] && st != 2)
      return at(i) + ": a call of a helper with RND32-dependent ops without RND32 set";
    bool consumed_slot = false;
    switch (m.op) {
      case MOp::mode1_save:
        if (st != 1) return at(i) + ": MODE1 saved while RND32 is set by the kernel";
        saved = true;
        save_addr = m.imm;
        break;
      case MOp::bit_set_mode1:
        if (st != 1 || !saved) return at(i) + ": BIT SET MODE1 without DM(save) = MODE1 before it";
        st = 2;
        break;
      case MOp::mode1_restore:
        if (st != 2) return at(i) + ": MODE1 restored on a path where RND32 was not set";
        if (m.imm != save_addr) return at(i) + ": MODE1 restored from another word than the save word";
        st = 1;
        break;
      case MOp::do_loop: loop_state[m.label] = st; break;
      case MOp::jump: {
        if (seen.count(m.label)) return at(i) + ": a backward jump";
        auto j = join(in_label.count(m.label) ? in_label[m.label] : 0, st, i);
        if (!j) return at(i) + ": paths with and without RND32 set reach the same label";
        in_label[m.label] = *j;
        if (m.cond == Cond::always) st = 0;
        break;
      }
      case MOp::jump_db:
        if (st != 1) return at(i) + ": a path reaches the exit with RND32 still set (the MODE1 restore is missing on it)";
        exit_seen = true;
        slots_left = 2;
        consumed_slot = true;
        break;
      default: break;
    }
    if (!consumed_slot && slots_left > 0 && --slots_left == 0) st = 0;
  }
  if (!exit_seen) return std::string("no exit jump in the kernel");
  return std::nullopt;
}

// IR-SUBSET-V12.md §3: the non-adjacent form of s = int32(C), as (bit, +-1)
// pairs from the highest bit down. |s| <= 2^31, so every bit is <= 31 and
// there are at most 16 digits.
std::vector<std::pair<int, int>> mul_naf(std::uint32_t C) {
  std::int64_t s = static_cast<std::int32_t>(C);
  std::vector<std::pair<int, int>> d;
  for (int pos = 0; s != 0; ++pos) {
    if (s & 1) {
      const int z = (((s % 4) + 4) % 4) == 1 ? 1 : -1;
      s -= z;
      d.push_back({pos, z});
    }
    s /= 2;
  }
  std::reverse(d.begin(), d.end());
  return d;
}

namespace {

// Register classes for multifunction operands (TR pp. B-94...B-101).
constexpr std::uint16_t kAll = 0xffff;
constexpr std::uint16_t kBank[4] = {0x000f, 0x00f0, 0x0f00, 0xf000};

struct Labels {
  std::vector<std::string> names;
  int add(const std::string& n) {
    names.push_back(n);
    return static_cast<int>(names.size()) - 1;
  }
};

// ------------------------------------------------------------------ lowering
struct Lowering {
  const CheckedKernel& k;
  const CheckedFunction& cf;
  std::vector<Diagnostic>& diags;
  Labels& labels;
  std::string prefix;  // label prefix of this function
  std::vector<MInst> code;
  int next_vreg = 0;
  std::map<const llvm::Value*, int> vreg_of;
  std::map<std::uint32_t, int> const_vreg;  // shared immediates of the current block (never tied)
  std::map<const llvm::Instruction*, unsigned> llvm_pos;
  std::map<const llvm::BasicBlock*, int> block_label;
  std::map<int, int> loop_label;            // loop index -> end label id
  std::map<int, std::map<std::uint32_t, int>> loop_consts;  // outermost loop -> hoisted immediates
  std::map<int, std::size_t> hoist_point;   // outermost loop -> insertion index in code
  int cur_loop = -1;                        // outermost loop of the block being lowered
  std::vector<int> params;                  // helper parameter vregs
  int ret_vreg = -1;
  // Contract v0.8 (IR-SUBSET-V8.md): i64 values as (lo, hi) vreg pairs, -1 =
  // a half known to be zero; i32 values that share another value's vreg
  // (never tied by a select); v0.8 computes lowered as the IF-conditional
  // compute of their single select user.
  std::map<const llvm::Value*, std::pair<int, int>> pair_of;
  std::set<const llvm::Value*> alias;
  std::set<const llvm::Instruction*> deferred;

  Lowering(const CheckedKernel& kk, const CheckedFunction& f, std::vector<Diagnostic>& d, Labels& l, std::string p)
      : k(kk), cf(f), diags(d), labels(l), prefix(std::move(p)) {
    for (auto& bb : *cf.fn) {
      unsigned i = 0;
      for (auto& I : bb) llvm_pos[&I] = i++;
    }
  }

  int fresh() { return next_vreg++; }
  void error(const std::string& m) { diags.push_back({"error: " + m}); }

  static std::uint32_t const_bits(const llvm::Value* v) {
    if (auto* c = llvm::dyn_cast<llvm::ConstantFP>(v)) return std::bit_cast<std::uint32_t>(c->getValueAPF().convertToFloat());
    return static_cast<std::uint32_t>(llvm::cast<llvm::ConstantInt>(v)->getZExtValue());
  }

  int outermost(const llvm::BasicBlock* bb) const {
    auto it = cf.innermost.find(bb);
    if (it == cf.innermost.end()) return -1;
    int l = it->second;
    while (cf.loops[static_cast<std::size_t>(l)].parent >= 0) l = cf.loops[static_cast<std::size_t>(l)].parent;
    return l;
  }

  int imm_vreg(std::uint32_t bits, const std::string& comment) {
    auto& map = cur_loop >= 0 ? loop_consts[cur_loop] : const_vreg;
    auto it = map.find(bits);
    if (it != map.end()) return it->second;
    MInst m;
    m.op = MOp::load_imm;
    m.d = fresh();
    m.imm = bits;
    m.comment = comment;
    if (cur_loop >= 0) {
      // Hoisted to the preheader of the outermost loop (before its DO).
      m.comment += " (hoisted out of the loop)";
      std::size_t& at = hoist_point.at(cur_loop);
      code.insert(code.begin() + static_cast<long>(at), m);
      ++at;
    } else {
      code.push_back(m);
    }
    map[bits] = m.d;
    return m.d;
  }

  int operand(const llvm::Value* v) {
    if (llvm::isa<llvm::ConstantFP>(v) || llvm::isa<llvm::ConstantInt>(v)) {
      const std::uint32_t bits = const_bits(v);
      return imm_vreg(bits, llvm::isa<llvm::ConstantFP>(v) ? ("constant " + float_text(bits) + "f")
                                                           : ("constant " + std::to_string(bits)));
    }
    if (auto* a = llvm::dyn_cast<llvm::Argument>(v)) return params.at(a->getArgNo());
    if (llvm::isa<llvm::PHINode>(v)) return phi_vreg(v);
    return vreg_of.at(v);
  }

  int phi_vreg(const llvm::Value* p) {
    auto it = vreg_of.find(p);
    if (it != vreg_of.end()) return it->second;
    const int v = fresh();
    vreg_of[p] = v;
    return v;
  }

  const Slot& slot(const llvm::Value* p) { return k.abi.slots.at(llvm::cast<llvm::Argument>(p)->getArgNo()); }

  bool last_use_is(const llvm::Value* v, const llvm::Instruction* at) {
    auto later = [&](const llvm::Instruction* ui) {
      return ui != at && (ui->getParent() != at->getParent() || llvm_pos.at(ui) >= llvm_pos.at(at));
    };
    for (auto* u : v->users()) {
      auto* ui = llvm::cast<llvm::Instruction>(u);
      // IR-SUBSET-V14.md §2: an and / shl / lshr absorbed into a BTST is not
      // emitted; its operands are read where its bit tests are (below).
      if (bt_skip.count(ui)) {
        if (!last_use_is(ui, at)) return false;
        continue;
      }
      if (ui == at) continue;
      if (later(ui)) return false;  // used in another block or later
      // A signed or equality icmp, or an fcmp, is emitted again as COMP of its
      // operands at every select or branch it steers (flag_prep), so v is also
      // read there (IR-SUBSET-V13.md §6: a value that such a COMP reads after
      // `at` must not be overwritten by a tied result at `at`). An unsigned
      // icmp reads its biased operands instead (computed at the icmp).
      auto* F = llvm::dyn_cast<llvm::CmpInst>(ui);
      if (!F || is_unsigned_icmp(F)) continue;
      for (auto* w : F->users()) {
        auto* wi = llvm::cast<llvm::Instruction>(w);
        auto* S = llvm::dyn_cast<llvm::SelectInst>(wi);
        const bool steers = (S && S->getCondition() == F) || llvm::isa<llvm::BranchInst>(wi);
        if (steers && later(wi)) return false;
      }
    }
    return true;
  }

  static Cond cond_of(llvm::CmpInst::Predicate p) {
    using P = llvm::CmpInst::Predicate;
    // Valid only inside the numeric domain (no NaN operands): ordered and
    // unordered forms coincide there (IR-SUBSET.md §6).
    switch (p) {
      case P::FCMP_OEQ: case P::FCMP_UEQ: return Cond::eq;
      case P::FCMP_ONE: case P::FCMP_UNE: return Cond::ne;
      case P::FCMP_OLT: case P::FCMP_ULT: return Cond::lt;
      case P::FCMP_OLE: case P::FCMP_ULE: return Cond::le;
      case P::FCMP_OGT: case P::FCMP_UGT: return Cond::gt;
      case P::FCMP_OGE: case P::FCMP_UGE: return Cond::ge;
      // COMP(Rx, Ry) on i32 (IR-SUBSET-V8.md §1): AZ = equal, AN = signed less.
      case P::ICMP_EQ: return Cond::eq;
      case P::ICMP_NE: return Cond::ne;
      case P::ICMP_SLT: return Cond::lt;
      case P::ICMP_SLE: return Cond::le;
      case P::ICMP_SGT: return Cond::gt;
      case P::ICMP_SGE: return Cond::ge;
      default: return Cond::always;
    }
  }

  // ---- contract v0.8 helpers
  int zero() { return imm_vreg(0u, "constant 0"); }
  static const llvm::Function* intrinsic_fn(const llvm::Instruction* I) {
    auto* C = llvm::dyn_cast<llvm::CallInst>(I);
    return C && C->getCalledFunction() && C->getCalledFunction()->isIntrinsic() ? C->getCalledFunction() : nullptr;
  }
  // The v0.8 op of an instruction that lowers to exactly one compute
  // (IR-SUBSET-V8.md §1-§4), or false.
  static bool v8_kind(const llvm::Instruction* I, MOp& op) {
    const bool i32 = I->getType()->isIntegerTy(32);
    switch (I->getOpcode()) {
      case llvm::Instruction::Sub: op = MOp::isub; return i32;
      case llvm::Instruction::And: op = MOp::iand; return i32;
      case llvm::Instruction::Or: op = MOp::ior; return i32;
      case llvm::Instruction::Xor: {
        auto all_ones = [](const llvm::Value* v) {
          auto* c = llvm::dyn_cast<llvm::ConstantInt>(v);
          return c && c->isMinusOne();
        };
        op = all_ones(I->getOperand(0)) || all_ones(I->getOperand(1)) ? MOp::inot : MOp::ixor;
        return i32;
      }
      case llvm::Instruction::FNeg: op = MOp::fneg; return true;
      case llvm::Instruction::FPToSI: op = MOp::trunc; return true;
      case llvm::Instruction::SIToFP: op = MOp::ffloat; return true;
      case llvm::Instruction::Call: {
        if (const llvm::Function* f = intrinsic_fn(I)) {
          switch (f->getIntrinsicID()) {
            case llvm::Intrinsic::smin: op = MOp::imin; return true;
            case llvm::Intrinsic::smax: op = MOp::imax; return true;
            case llvm::Intrinsic::fabs: op = MOp::fabs; return true;
            case llvm::Intrinsic::minnum: op = MOp::fmin; return true;
            case llvm::Intrinsic::maxnum: op = MOp::fmax; return true;
            default: return false;
          }
        }
        const llvm::Function* f = llvm::cast<llvm::CallInst>(I)->getCalledFunction();
        if (!f || !f->isDeclaration()) return false;
        switch (builtin_of(f->getName().str())) {
          case Builtin::float_q31: case Builtin::float_by: op = MOp::ffloat_by; return true;
          case Builtin::fix_q31: case Builtin::fix_by: op = MOp::fix_by; return true;
          case Builtin::float_: op = MOp::ffloat; return true;
          case Builtin::fix: op = MOp::fix; return true;
          case Builtin::trunc_by: op = MOp::trunc_by; return true;
          case Builtin::clip: op = MOp::iclip; return true;
          default: return false;
        }
      }
      default: return false;
    }
  }
  // Builds (does not emit) the single v0.8 compute of I; operands (and
  // constant loads) are materialised now; d is left to the caller.
  MInst simple_v8(const llvm::Instruction* I) {
    MInst m;
    v8_kind(I, m.op);
    auto scale = [&](std::int32_t s) {
      return imm_vreg(static_cast<std::uint32_t>(s), "constant " + std::to_string(s) + " (scale)");
    };
    switch (I->getOpcode()) {
      case llvm::Instruction::Xor:
        if (m.op == MOp::inot) {
          auto* c = llvm::dyn_cast<llvm::ConstantInt>(I->getOperand(0));
          m.a = operand(I->getOperand(c && c->isMinusOne() ? 1 : 0));
          m.comment = "xor with -1";
          return m;
        }
        [[fallthrough]];
      case llvm::Instruction::Sub: case llvm::Instruction::And: case llvm::Instruction::Or:
        m.a = operand(I->getOperand(0));
        m.b = operand(I->getOperand(1));
        if (m.op == MOp::isub) m.comment = "i32 sub, wraps mod 2^32 (ALUSAT=0)";
        return m;
      case llvm::Instruction::FNeg:
        m.a = operand(I->getOperand(0));
        m.comment = "fneg (operand +0 is outside the domain)";
        return m;
      case llvm::Instruction::FPToSI:
        m.a = operand(I->getOperand(0));
        m.comment = "fptosi: both round toward zero";
        return m;
      case llvm::Instruction::SIToFP:
        m.a = operand(I->getOperand(0));
        m.comment = "sitofp of a value within +-2^24: exact";
        return m;
      default: break;
    }
    auto* C = llvm::cast<llvm::CallInst>(I);
    const llvm::Function* f = C->getCalledFunction();
    m.a = operand(C->getArgOperand(0));
    if (f->isIntrinsic()) {
      if (C->arg_size() == 2 && f->getIntrinsicID() != llvm::Intrinsic::abs) m.b = operand(C->getArgOperand(1));
      m.comment = f->getName().str();
      return m;
    }
    const Builtin bk = builtin_of(f->getName().str());
    if (bk == Builtin::float_q31) m.b = scale(-31);
    else if (bk == Builtin::fix_q31) m.b = scale(31);
    else if (C->arg_size() == 2) m.b = operand(C->getArgOperand(1));
    m.comment = f->getName().str();
    return m;
  }
  void emit_v8(const llvm::Instruction* I) {
    MInst m = simple_v8(I);
    m.d = fresh();
    code.push_back(m);
    vreg_of[I] = m.d;
  }
  MInst op3(MOp op, int d, int a, int b, const std::string& comment) {
    MInst m;
    m.op = op;
    m.d = d;
    m.a = a;
    m.b = b;
    m.comment = comment;
    return m;
  }
  std::pair<int, int> pair64(const llvm::Value* v) {
    if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) {
      const std::uint64_t x = c->getZExtValue();
      auto h = [&](std::uint32_t w) { return w ? imm_vreg(w, "constant " + std::to_string(w)) : -1; };
      return {h(static_cast<std::uint32_t>(x)), h(static_cast<std::uint32_t>(x >> 32))};
    }
    return pair_of.at(v);
  }
  int half(int h) { return h < 0 ? zero() : h; }
  // i64 as two 32-bit halves (IR-SUBSET-V8.md §2). add/sub: the low half
  // sets AC and the high half reads it in the very next instruction.
  void lower_i64(const llvm::Instruction* I) {
    switch (I->getOpcode()) {
      case llvm::Instruction::ZExt: pair_of[I] = {operand(I->getOperand(0)), -1}; return;
      case llvm::Instruction::Shl: pair_of[I] = {-1, pair64(I->getOperand(0)).first}; return;
      case llvm::Instruction::LShr: pair_of[I] = {pair64(I->getOperand(0)).second, -1}; return;
      case llvm::Instruction::Trunc:
        vreg_of[I] = half(pair64(I->getOperand(0)).first);
        alias.insert(I);
        return;
      default: break;
    }
    const auto a = pair64(I->getOperand(0)), b = pair64(I->getOperand(1));
    const unsigned opc = I->getOpcode();
    if (opc == llvm::Instruction::Add || opc == llvm::Instruction::Sub) {
      const bool add = opc == llvm::Instruction::Add;
      const int al = half(a.first), bl = half(b.first), ah = half(a.second), bh = half(b.second);
      const int lo = fresh(), hi = fresh();
      code.push_back(op3(add ? MOp::iadd : MOp::isub, lo, al, bl, add ? "i64 add, low half (sets AC)" : "i64 sub, low half (AC = no borrow)"));
      code.push_back(op3(add ? MOp::iadd_ci : MOp::isub_ci, hi, ah, bh, add ? "i64 add, high half with carry" : "i64 sub, high half with borrow"));
      pair_of[I] = {lo, hi};
      return;
    }
    const MOp op = opc == llvm::Instruction::And ? MOp::iand : opc == llvm::Instruction::Or ? MOp::ior : MOp::ixor;
    auto h = [&](int x, int y, const char* which) {
      if (op == MOp::iand && (x < 0 || y < 0)) return -1;
      if (x < 0) return y;
      if (y < 0) return x;
      const int d = fresh();
      code.push_back(op3(op, d, x, y, std::string("i64 logic, ") + which + " half"));
      return d;
    };
    const int lo = h(a.first, b.first, "low");
    const int hi = h(a.second, b.second, "high");
    pair_of[I] = {lo, hi};
  }

  // ---- contract v0.10 (IR-SUBSET-V10.md): shifter matching and lowering
  // A plan is one shifter op that computes an i32 instruction exactly. Each
  // plan is immediate (Type 6): n for shifts, rotates and bit ops, bit:len
  // for fields. A root may consume a single-use operand of the same block
  // (that operand is then not emitted, `sh_skip`), using the operand's plan
  // parameters, never its IR operands.
  struct ShPlan {
    MOp op = MOp::sh_lshift;
    const llvm::Value* x = nullptr;  // the shifted / source operand (Rx)
    const llvm::Value* z = nullptr;  // OR forms: the value ORed in (old Rn, tied)
    std::int32_t n = 0;              // shifts, rotates, bit ops
    unsigned bit = 0, len = 0;       // fields
    std::string comment;
  };
  std::map<const llvm::Instruction*, ShPlan> sh_plan;
  std::set<const llvm::Instruction*> sh_skip;
  const llvm::Value* m_holds = nullptr;  // IR-SUBSET-V18.md §2: the table index M holds in this block
  std::int64_t m_off = 0;
  std::map<const llvm::Value*, int> sh_neg, sh_mod, sh_negmod;  // per block: -y, c mod 32, -(c mod 32)
  std::set<const llvm::Value*> sh_checked;                      // per block: checked variable counts
  std::set<const llvm::Instruction*> sh_cand;                   // see-through operands (dead-value candidates)

  static std::optional<std::uint64_t> cval(const llvm::Value* v) {
    if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) return c->getZExtValue();
    return std::nullopt;
  }
  static bool is_i32(const llvm::Value* v) { return v->getType()->isIntegerTy(32); }
  static int log2_exact(std::uint32_t v) { return v && !(v & (v - 1)) ? std::countr_zero(v) : -1; }
  // len if v = 2^len - 1 (1 <= len <= 32), else 0.
  static unsigned low_mask(std::uint32_t v) { return v && !(v & (v + 1u)) ? static_cast<unsigned>(std::popcount(v)) : 0u; }
  // An i32 operand of `root` in the same block whose plan (or IR operands)
  // the root may read through. The operand is marked as a candidate for the
  // block's dead-value pass (sh_dead_pass).
  bool through_ok(const llvm::Value* v, const llvm::Instruction* root) {
    auto* a = llvm::dyn_cast<llvm::Instruction>(v);
    return a && is_i32(a) && a->getParent() == root->getParent() && !deferred.count(a) && !cf.absorbed(a) &&
           !llvm::isa<llvm::PHINode>(a) && !cf.mem.count(a);
  }
  const ShPlan* plan_of(const llvm::Value* v) const {
    auto* a = llvm::dyn_cast<llvm::Instruction>(v);
    if (!a) return nullptr;
    auto it = sh_plan.find(a);
    return it == sh_plan.end() ? nullptr : &it->second;
  }
  // The plan of a see-through operand, or nullptr.
  const ShPlan* through(const llvm::Value* v, const llvm::Instruction* root) {
    return through_ok(v, root) ? plan_of(v) : nullptr;
  }
  void seen(const llvm::Value* v) { sh_cand.insert(llvm::cast<llvm::Instruction>(v)); }
  static bool imm_shift(const ShPlan* p, MOp op, bool left) {
    return p && p->op == op && (left ? p->n > 0 : p->n < 0);
  }
  static bool right_shift(const ShPlan* p) {
    return imm_shift(p, MOp::sh_lshift, false) || imm_shift(p, MOp::sh_ashift, false);
  }
  // Values lowered to another value's vreg (no own register): never tied.
  static bool alias_like(const llvm::Instruction* z) {
    if (llvm::isa<llvm::TruncInst>(z)) return true;
    if (zext_of_i1(z)) return true;  // IR-SUBSET-V11.md §1: the 0/1 register itself
    if (llvm::isa<llvm::BinaryOperator>(z) && (z->getOpcode() == llvm::Instruction::Shl || z->getOpcode() == llvm::Instruction::LShr ||
                                               z->getOpcode() == llvm::Instruction::AShr)) {
      auto c = cval(z->getOperand(1));
      return c && *c == 0;
    }
    if (auto* f = intrinsic_fn(z); f && (f->getIntrinsicID() == llvm::Intrinsic::fshl || f->getIntrinsicID() == llvm::Intrinsic::fshr)) {
      auto c = cval(llvm::cast<llvm::CallInst>(z)->getArgOperand(2));
      return c && *c % 32 == 0;
    }
    return false;
  }
  // z may be the tied Rn of an OR form at `root`: its own register, defined in
  // this block, and dead after the root (every other user comes earlier).
  bool tie_ok(const llvm::Value* v, const llvm::Instruction* root) {
    auto* z = llvm::dyn_cast<llvm::Instruction>(v);
    return z && is_i32(z) && !llvm::isa<llvm::PHINode>(z) && z->getParent() == root->getParent() && !alias_like(z) &&
           !sh_skip.count(z) && !cf.absorbed(z) && !deferred.count(z) && last_use_is(z, root) && no_alias_users(z);
  }
  // A value with an alias user (a shift or rotate by 0) stays live through
  // that alias, so last_use_is alone does not show that it dies.
  static bool no_alias_users(const llvm::Value* v) {
    for (const llvm::User* u : v->users())
      if (auto* ui = llvm::dyn_cast<llvm::Instruction>(u); ui && ui->getOperand(0) == v && alias_like(ui) &&
                                                           !llvm::isa<llvm::TruncInst>(ui))
        return false;
    return true;
  }
  // FEXT of a right shift by p is FEXT of its operand at bit + p, while the
  // field stays inside bits 0..31 (no fill bit is read). FDEP of a low field
  // (FEXT 0:l, or FEXT 0:l (SE) when len <= l) deposits the operand's bits.
  void normalize(ShPlan& p, const llvm::Instruction* root) {
    for (int guard = 0; guard < 8; ++guard) {
      const ShPlan* q = through(p.x, root);
      if (!q) return;
      if ((p.op == MOp::sh_fext || p.op == MOp::sh_fext_se) && right_shift(q) &&
          static_cast<unsigned>(-q->n) + p.bit + p.len <= 32u) {
        seen(p.x);
        p.bit += static_cast<unsigned>(-q->n);
        p.x = q->x;
        continue;
      }
      if (p.op == MOp::sh_fdep && q->bit == 0 && (q->op == MOp::sh_fext || (q->op == MOp::sh_fext_se && p.len <= q->len))) {
        seen(p.x);
        p.len = std::min(p.len, q->len);
        p.x = q->x;
        continue;
      }
      return;
    }
  }

  // Plans the block's shifter ops (IR-SUBSET-V10.md §1-§5), in order, so that
  // a root sees the plans of its operands; then drops the operands that no
  // emitted instruction reads any more.
  void plan_shifter(const llvm::BasicBlock* bb) {
    for (auto& Iref : *bb) {
      const llvm::Instruction* I = &Iref;
      if (cf.absorbed(I) || deferred.count(I) || !is_i32(I) || cf.mem.count(I) || bt_skip.count(I)) continue;
      const unsigned opc = I->getOpcode();
      std::optional<ShPlan> P;
      const llvm::Value* A = I->getNumOperands() > 0 ? I->getOperand(0) : nullptr;
      auto field = [](MOp op, const llvm::Value* x, unsigned bit, unsigned len, const std::string& c) {
        ShPlan q;
        q.op = op;
        q.x = x;
        q.bit = bit;
        q.len = len;
        q.comment = c;
        return q;
      };
      auto num = [](MOp op, const llvm::Value* x, std::int32_t n, const std::string& c) {
        ShPlan q;
        q.op = op;
        q.x = x;
        q.n = n;
        q.comment = c;
        return q;
      };
      if (opc == llvm::Instruction::Shl || opc == llvm::Instruction::LShr || opc == llvm::Instruction::AShr) {
        auto c = cval(I->getOperand(1));
        if (!c || *c == 0 || *c > 31) continue;  // register count, alias, or rejected
        const std::int32_t C = static_cast<std::int32_t>(*c);
        const ShPlan* pa = through(A, I);
        if (opc == llvm::Instruction::Shl && pa && pa->bit == 0 && (pa->op == MOp::sh_fext || pa->op == MOp::sh_fext_se)) {
          // shl (low field of y), p = FDEP y BY p:len (bits past 31 are dropped)
          P = field(MOp::sh_fdep, A, static_cast<unsigned>(C), 32u - static_cast<unsigned>(C), "shl of a low field");
        } else if (opc != llvm::Instruction::Shl && imm_shift(pa, MOp::sh_lshift, true) && pa->n <= C) {
          // lshr/ashr (shl x, a), r with a <= r = FEXT x BY (r - a):(32 - r) [(SE)]
          seen(A);
          P = field(opc == llvm::Instruction::AShr ? MOp::sh_fext_se : MOp::sh_fext, pa->x,
                    static_cast<unsigned>(C - pa->n), 32u - static_cast<unsigned>(C),
                    opc == llvm::Instruction::AShr ? "ashr of shl: signed field" : "lshr of shl: field");
        } else if (opc == llvm::Instruction::LShr && through_ok(A, I) && !plan_of(A) &&
                   llvm::cast<llvm::Instruction>(A)->getOpcode() == llvm::Instruction::And &&
                   cval(llvm::cast<llvm::Instruction>(A)->getOperand(1)) &&
                   !llvm::isa<llvm::ConstantInt>(llvm::cast<llvm::Instruction>(A)->getOperand(0))) {
          // lshr (and x, (2^len - 1) << p), p = FEXT x BY p:len
          auto* ai = llvm::cast<llvm::Instruction>(A);
          const std::uint32_t K = static_cast<std::uint32_t>(*cval(ai->getOperand(1)));
          const unsigned len = low_mask(K >> C);
          if (len && (K & ((1u << C) - 1u)) == 0u) {
            seen(A);
            P = field(MOp::sh_fext, ai->getOperand(0), static_cast<unsigned>(C), len, "lshr of a masked field");
          }
        }
        if (!P)
          P = num(opc == llvm::Instruction::AShr ? MOp::sh_ashift : MOp::sh_lshift, A, opc == llvm::Instruction::Shl ? C : -C,
                  std::string(I->getOpcodeName()) + " " + std::to_string(C));
      } else if (opc == llvm::Instruction::And || opc == llvm::Instruction::Or || opc == llvm::Instruction::Xor) {
        auto c = cval(I->getOperand(1));
        if (c && !llvm::isa<llvm::ConstantInt>(A)) {
          const std::uint32_t K = static_cast<std::uint32_t>(*c);
          const int kb = log2_exact(opc == llvm::Instruction::And ? ~K : K);
          if (kb >= 0) {
            // single bits: or x, 1<<k = BSET; and x, ~(1<<k) = BCLR; xor x, 1<<k = BTGL
            P = num(opc == llvm::Instruction::Or ? MOp::sh_bset : opc == llvm::Instruction::And ? MOp::sh_bclr : MOp::sh_btgl, A,
                    kb, "single bit");
          } else if (opc == llvm::Instruction::And && low_mask(K)) {
            // and x, 2^len - 1 = FEXT x BY 0:len; of a right shift by p: FEXT p:len
            // (lshr: len clamped to 32 - p, the bits above are 0)
            const unsigned len = low_mask(K);
            const ShPlan* pa = through(A, I);
            if (imm_shift(pa, MOp::sh_lshift, false)) {
              seen(A);
              const unsigned p0 = static_cast<unsigned>(-pa->n);
              P = field(MOp::sh_fext, pa->x, p0, std::min(len, 32u - p0), "and of lshr: field");
            } else {
              P = field(MOp::sh_fext, A, 0, len, "and with 2^" + std::to_string(len) + " - 1: low field");
            }
          } else if (opc == llvm::Instruction::And && K && low_mask(K >> std::countr_zero(K))) {
            // and (shl y, p), (2^len - 1) << p = FDEP y BY p:len
            const unsigned p0 = static_cast<unsigned>(std::countr_zero(K)), len = low_mask(K >> p0);
            const ShPlan* pa = through(A, I);
            if (imm_shift(pa, MOp::sh_lshift, true) && static_cast<unsigned>(pa->n) == p0) {
              seen(A);
              P = field(MOp::sh_fdep, pa->x, p0, len, "and of shl: deposited field");
            }
          }
        }
        if (!P && opc == llvm::Instruction::Or) {
          // or z, w with w an LSHIFT/ASHIFT/FDEP immediate: the OR form, Rz tied
          for (int side = 0; side < 2 && !P; ++side) {
            const llvm::Value* w = I->getOperand(static_cast<unsigned>(side));
            const llvm::Value* z = I->getOperand(static_cast<unsigned>(1 - side));
            const ShPlan* pw = through(w, I);
            if (!pw || !(pw->op == MOp::sh_lshift || pw->op == MOp::sh_ashift || pw->op == MOp::sh_fdep)) continue;
            if (!tie_ok(z, I) || z == w) continue;
            ShPlan q = *pw;
            q.op = pw->op == MOp::sh_lshift ? MOp::sh_or_lshift : pw->op == MOp::sh_ashift ? MOp::sh_or_ashift : MOp::sh_or_fdep;
            q.z = z;
            q.comment = "or with " + (pw->comment.empty() ? std::string("a shift") : pw->comment);
            seen(w);
            P = q;
          }
        }
      } else if (opc == llvm::Instruction::Call) {
        const llvm::Function* f = intrinsic_fn(I);
        if (!f || !(f->getIntrinsicID() == llvm::Intrinsic::fshl || f->getIntrinsicID() == llvm::Intrinsic::fshr)) continue;
        auto* C = llvm::cast<llvm::CallInst>(I);
        auto c = cval(C->getArgOperand(2));
        if (!c || *c % 32 == 0) continue;
        const bool left = f->getIntrinsicID() == llvm::Intrinsic::fshl;
        const std::int32_t r = static_cast<std::int32_t>(*c % 32);
        P = num(MOp::sh_rot, C->getArgOperand(0), left ? r : -r,
                std::string(left ? "fshl" : "fshr") + "(x, x, " + std::to_string(*c) + "): rotate");
      } else if (opc == llvm::Instruction::SExt || opc == llvm::Instruction::ZExt) {
        auto* T = llvm::dyn_cast<llvm::TruncInst>(A);
        if (!T || !is_i32(T->getOperand(0))) continue;  // i32 -> i64 (v0.8)
        const unsigned N = T->getType()->getIntegerBitWidth();
        const bool se = opc == llvm::Instruction::SExt;
        P = field(se ? MOp::sh_fext_se : MOp::sh_fext, T->getOperand(0), 0, N,
                  std::string(se ? "sext" : "zext") + " of trunc to i" + std::to_string(N));
      }
      if (!P) continue;
      normalize(*P, I);
      sh_plan[I] = *P;
    }
    sh_dead_pass(bb);
  }
  // Does the emitted code of U read the register of A?
  bool reads(const llvm::Instruction* U, const llvm::Instruction* A, const llvm::BasicBlock* bb,
             const std::set<const llvm::Instruction*>& dead) const {
    if (auto it = sh_plan.find(U); it != sh_plan.end()) return it->second.x == A || it->second.z == A;
    if (llvm::isa<llvm::TruncInst>(U) && cf.absorbed(U)) {  // v0.10 trunc: read by the extensions that use it
      for (const llvm::User* e : U->users()) {
        auto* E = llvm::cast<llvm::Instruction>(e);
        if (E->getParent() != bb) return true;
        if (dead.count(E)) continue;
        auto pe = sh_plan.find(E);
        if (pe == sh_plan.end() || pe->second.x == A) return true;
      }
      return false;
    }
    return true;
  }
  // Drops the see-through operands that no live instruction reads.
  void sh_dead_pass(const llvm::BasicBlock* bb) {
    std::set<const llvm::Instruction*> dead;
    for (auto it = bb->rbegin(); it != bb->rend(); ++it) {
      const llvm::Instruction* A = &*it;
      if (!sh_cand.count(A)) continue;
      bool needed = A->use_empty();
      for (const llvm::User* u : A->users()) {
        auto* U = llvm::dyn_cast<llvm::Instruction>(u);
        if (!U || U->getParent() != bb || llvm::isa<llvm::PHINode>(U) || U->isTerminator()) { needed = true; break; }
        if (dead.count(U)) continue;
        if (reads(U, A, bb, dead)) { needed = true; break; }
      }
      if (needed) continue;
      dead.insert(A);
      sh_plan.erase(A);
      sh_skip.insert(A);
    }
  }

  MInst sh_inst(MOp op, int d, int a, std::uint32_t imm, const std::string& comment) {
    MInst m;
    m.op = op;
    m.d = d;
    m.a = a;
    m.imm = imm;
    m.comment = comment;
    return m;
  }
  void lower_plan(const llvm::Instruction* I, const ShPlan& p) {
    std::uint32_t imm;
    if (is_v10_field(p.op)) {
      if (p.len < 1 || p.bit + p.len > 32) { error("internal: shifter field outside DOMAIN_V10 §3"); return; }
      imm = p.bit | p.len << 6;
    } else {
      const bool bitop = p.op == MOp::sh_bset || p.op == MOp::sh_bclr || p.op == MOp::sh_btgl;
      if (bitop ? (p.n < 0 || p.n > 31) : (p.n < -31 || p.n > 31 || p.n == 0)) {
        error("internal: shifter operand outside DOMAIN_V10 §3");
        return;
      }
      imm = v10_data8(p.n);
    }
    MInst m = sh_inst(p.op, fresh(), operand(p.x), imm, p.comment);
    if (is_v10_or(p.op)) {
      m.tie_src = operand(p.z);
      m.tied_to_a = true;
    }
    code.push_back(m);
    vreg_of[I] = m.d;
  }
  // A variable count y must satisfy 0 <= y <= 31 (LLVM poison otherwise).
  // Unless that is proven, BCLR Ry BY Ry stops the machine with
  // unsupported_number for y outside 0..127, and the shift itself for
  // |count| > 31: together exactly y outside 0..31 (IR-SUBSET-V10.md §2).
  // y is proven in 0..31: by the checker's value range, as a zext of an iN
  // with N <= 5, or as an unsigned field (FEXT plan) of at most 5 bits.
  bool count_proven(const llvm::Value* y) const {
    const auto r = i32_value_range(y);
    if (r.first >= 0 && r.second <= 31) return true;
    if (auto* z = llvm::dyn_cast<llvm::ZExtInst>(y); z && z->getSrcTy()->getIntegerBitWidth() <= 5) return true;
    const ShPlan* p = plan_of(y);
    return p && p->op == MOp::sh_fext && p->len <= 5;
  }
  void count_check(const llvm::Value* y) {
    if (sh_checked.count(y)) return;
    sh_checked.insert(y);
    if (count_proven(y)) return;
    const int yv = operand(y);
    MInst c = sh_inst(MOp::sh_bclr, fresh(), yv, 0, "shift count check: unsupported_number unless 0 <= y <= 127");
    c.b = yv;
    code.push_back(c);
  }
  int memo_neg(std::map<const llvm::Value*, int>& memo, const llvm::Value* key, int v, const std::string& what) {
    auto it = memo.find(key);
    if (it != memo.end()) return it->second;
    const int t = fresh();
    code.push_back(op3(MOp::isub, t, zero(), v, what));
    memo[key] = t;
    return t;
  }
  // c mod 32 for a rotate count: FEXT c BY 0:5 unless c is proven in 0..31.
  int mod32(const llvm::Value* c) {
    auto it = sh_mod.find(c);
    if (it != sh_mod.end()) return it->second;
    int t = operand(c);
    if (!count_proven(c)) {
      MInst m = sh_inst(MOp::sh_fext, fresh(), t, 0u | 5u << 6, "rotate count mod 32");
      code.push_back(m);
      t = m.d;
    }
    sh_mod[c] = t;
    return t;
  }
  // i32 shifts and rotates without a plan: an alias (count 0) or a register count.
  void lower_v10(const llvm::Instruction* I) {
    auto* C = llvm::dyn_cast<llvm::CallInst>(I);
    const llvm::Value* x = C ? C->getArgOperand(0) : I->getOperand(0);
    const llvm::Value* y = C ? C->getArgOperand(2) : I->getOperand(1);
    if (auto c = cval(y); c && (C ? *c % 32 == 0 : *c == 0)) {
      vreg_of[I] = operand(x);  // shift or rotate by 0: the operand itself
      alias.insert(I);
      return;
    }
    MInst m;
    m.a = operand(x);
    if (C) {
      const bool left = C->getCalledFunction()->getIntrinsicID() == llvm::Intrinsic::fshl;
      const int t = mod32(y);
      m.op = MOp::sh_rot;
      // c already in 0..31: -(c mod 32) is the right-shift count 0 - c
      m.b = left ? t : t == operand(y) ? memo_neg(sh_neg, y, t, "rotate right: 0 - c") : memo_neg(sh_negmod, y, t, "rotate right: 0 - (c mod 32)");
      m.comment = left ? "fshl(x, x, c): rotate left by c mod 32" : "fshr(x, x, c): rotate right by c mod 32";
    } else {
      count_check(y);
      const unsigned opc = I->getOpcode();
      m.op = opc == llvm::Instruction::AShr ? MOp::sh_ashift : MOp::sh_lshift;
      m.b = opc == llvm::Instruction::Shl ? operand(y) : memo_neg(sh_neg, y, operand(y), "right shift: count 0 - y");
      m.comment = opc == llvm::Instruction::Shl ? "shl by a register count" : opc == llvm::Instruction::LShr ? "lshr by a register count" : "ashr by a register count";
    }
    m.d = fresh();
    code.push_back(m);
    vreg_of[I] = m.d;
  }

  // ---- IR-SUBSET-V11.md: compares as values, unsigned compares
  static constexpr std::uint32_t kBias = 0x80000000u;
  // zext i1 -> i32 of an i1 value (not of a trunc, which is a v0.10 field).
  static bool zext_of_i1(const llvm::Instruction* z) {
    auto* e = llvm::dyn_cast<llvm::ZExtInst>(z);
    return e && e->getSrcTy()->isIntegerTy(1) && !llvm::isa<llvm::TruncInst>(e->getOperand(0));
  }
  static bool is_unsigned_icmp(const llvm::Value* v) {
    auto* c = llvm::dyn_cast<llvm::ICmpInst>(v);
    return c && c->isUnsigned();
  }
  // select i1 c, X, false = c AND X; select i1 c, true, X = c OR X (0/1 registers).
  static int logic_select(const llvm::SelectInst* S) {
    if (!S->getType()->isIntegerTy(1)) return 0;
    auto* t = llvm::dyn_cast<llvm::ConstantInt>(S->getTrueValue());
    auto* f = llvm::dyn_cast<llvm::ConstantInt>(S->getFalseValue());
    if (f && f->isZero() && !t) return 1;
    if (t && t->isOne() && !f) return 2;
    return 0;
  }
  // ---- IR-SUBSET-V14.md (contract v0.16): single-bit tests as BTST + IF SZ / IF NOT SZ.
  bool btst = false;  // CompileOptions::contract >= 16
  struct BitTest {
    const llvm::Value* x = nullptr;  // the tested word
    int bit = -1;                    // a constant position 0..31, or
    const llvm::Value* n = nullptr;  // the position as a value (BTST Rx BY Rn)
    bool ne = false;                 // icmp ne (true iff the bit is 1): NOT SZ; eq: SZ
  };
  std::map<const llvm::Instruction*, BitTest> bt_of;  // the bit-test icmps
  std::set<const llvm::Instruction*> bt_skip;        // and / shl 1 / lshr read only by them: not emitted
  static const llvm::BinaryOperator* bin(const llvm::Value* v, unsigned opc) {
    auto* b = llvm::dyn_cast<llvm::BinaryOperator>(v);
    return b && b->getOpcode() == opc && b->getType()->isIntegerTy(32) ? b : nullptr;
  }
  // icmp eq|ne (and X, M), 0 with M = 1 << p (a constant, p 0..31) or M =
  // shl 1, n; or icmp eq|ne (and (lshr X, n), 1), 0 (n a constant 0..31 or a
  // value). With a value n the IR is poison unless 0 <= n <= 31, and there
  // BTST Rx BY Rn tests exactly bit n (DOMAIN_V16 §3); outside, BTST is
  // still defined (sz = 1, R16-1), which refines the poison.
  static std::optional<BitTest> match_bit_test(const llvm::Instruction* I) {
    auto* F = llvm::dyn_cast<llvm::ICmpInst>(I);
    if (!F || !F->isEquality() || !F->getOperand(0)->getType()->isIntegerTy(32)) return std::nullopt;
    auto* z = llvm::dyn_cast<llvm::ConstantInt>(F->getOperand(1));
    const llvm::BinaryOperator* A = bin(F->getOperand(0), llvm::Instruction::And);
    if (!z || !z->isZero() || !A) return std::nullopt;
    BitTest t;
    t.ne = F->getPredicate() == llvm::CmpInst::ICMP_NE;
    for (unsigned side = 0; side < 2; ++side) {
      const llvm::Value* m = A->getOperand(side);
      const llvm::Value* x = A->getOperand(1 - side);
      if (llvm::isa<llvm::ConstantInt>(x)) continue;
      if (auto c = cval(m)) {
        const std::uint32_t K = static_cast<std::uint32_t>(*c);
        if (const auto* L = bin(x, llvm::Instruction::LShr); K == 1u && L && !llvm::isa<llvm::ConstantInt>(L->getOperand(0))) {
          auto cn = cval(L->getOperand(1));
          if (!cn || *cn <= 31) {
            t.x = L->getOperand(0);
            if (cn) t.bit = static_cast<int>(*cn);
            else t.n = L->getOperand(1);
            return t;
          }
        }
        if (log2_exact(K) >= 0) {
          t.x = x;
          t.bit = log2_exact(K);
          return t;
        }
        continue;
      }
      if (const auto* S = bin(m, llvm::Instruction::Shl)) {
        auto one = cval(S->getOperand(0));
        if (!one || *one != 1u) continue;
        auto cn = cval(S->getOperand(1));
        if (cn && *cn > 31) continue;
        t.x = x;
        if (cn) t.bit = static_cast<int>(*cn);
        else t.n = S->getOperand(1);
        return t;
      }
    }
    return std::nullopt;
  }
  // The bit tests of the function and the instructions only they read.
  void plan_bit_tests() {
    if (!btst) return;
    // A branch on a bit test that the checker took as a range guard (the
    // interval [0, 0] of the and) is lowered as BTST + one conditional jump
    // instead (IR-SUBSET-V14.md §2): the same branch, fewer instructions.
    auto guard_cond = [&](const llvm::Instruction* I) {
      if (!I->hasOneUse()) return false;
      auto* br = llvm::dyn_cast<llvm::BranchInst>(*I->user_begin());
      return br && cf.guards.count(br) && br->getCondition() == I;
    };
    for (auto& bb : *cf.fn)
      for (auto& I : bb)
        if (!cf.absorbed(&I) || guard_cond(&I))
          if (auto t = match_bit_test(&I)) bt_of[&I] = *t;
    auto only_skipped_or_tests = [&](const llvm::Instruction* v) {
      if (v->use_empty()) return false;
      for (const llvm::User* u : v->users()) {
        auto* ui = llvm::dyn_cast<llvm::Instruction>(u);
        if (!ui || !(bt_of.count(ui) || bt_skip.count(ui))) return false;
      }
      return true;
    };
    for (auto& [cmp, t] : bt_of) {
      auto* A = llvm::cast<llvm::Instruction>(cmp->getOperand(0));
      if (!only_skipped_or_tests(A)) continue;
      bt_skip.insert(A);
      for (const llvm::Value* o : {A->getOperand(0), A->getOperand(1)}) {  // shl 1, n or lshr X, n
        auto* S = llvm::dyn_cast<llvm::Instruction>(o);
        if (S && o != t.x && (bin(S, llvm::Instruction::Shl) || bin(S, llvm::Instruction::LShr)) && !cf.absorbed(S) &&
            !cf.mem.count(S) && only_skipped_or_tests(S))
          bt_skip.insert(S);
      }
    }
  }
  // A compare needs a 0/1 register unless every user only reads its flags
  // (a select or branch it steers; COMP is then emitted at each reader).
  static bool needs_value(const llvm::Instruction* c) {
    for (const llvm::User* u : c->users()) {
      if (auto* S = llvm::dyn_cast<llvm::SelectInst>(u);
          S && S->getCondition() == c && S->getTrueValue() != c && S->getFalseValue() != c && !logic_select(S))
        continue;
      if (llvm::isa<llvm::BranchInst>(u)) continue;
      return true;
    }
    return false;
  }
  // The flag setter of a condition: COMP of the operands (biased for an
  // unsigned icmp), or PASS of a 0/1 register (AZ = (v = 0), condition NE).
  struct Flag { MOp op = MOp::icomp; int a = -1, b = -1; std::uint32_t imm = 0; Cond c = Cond::ne; std::string comment; };
  std::map<const llvm::Instruction*, std::pair<int, int>> ubias;  // unsigned icmp -> biased operands
  std::map<const llvm::Value*, int> bias_memo;                    // per block: v xor 0x80000000
  std::set<const llvm::Instruction*> bias_fold;                   // add x, k folded into its compare's bias
  Cond flag_cond(const llvm::Value* v) const {
    auto* F = llvm::dyn_cast<llvm::CmpInst>(v);
    if (!F) return Cond::ne;
    if (auto bt = bt_of.find(F); bt != bt_of.end()) return bt->second.ne ? Cond::not_sz : Cond::sz;  // IR-SUBSET-V14.md
    using P = llvm::CmpInst::Predicate;
    switch (F->getPredicate()) {
      case P::ICMP_ULT: return Cond::lt;
      case P::ICMP_ULE: return Cond::le;
      case P::ICMP_UGT: return Cond::gt;
      case P::ICMP_UGE: return Cond::ge;
      default: return cond_of(F->getPredicate());
    }
  }
  // Operands are materialised now (constants load before the setter).
  Flag flag_prep(const llvm::Value* v, const std::string& what) {
    Flag f;
    f.c = flag_cond(v);
    if (auto bt = bt_of.find(llvm::dyn_cast<llvm::Instruction>(v)); bt != bt_of.end()) {
      // IR-SUBSET-V14.md §2: BTST Rx BY p|Rn; SZ = 1 iff the bit is 0.
      const BitTest& t = bt->second;
      f.op = MOp::sh_btst;
      f.a = operand(t.x);
      if (t.n) f.b = operand(t.n);
      else f.imm = v10_data8(t.bit);
      f.comment = what + "bit test: x AND " + (t.n ? std::string("(1 << n)") : "(1 << " + std::to_string(t.bit) + ")") +
                  (t.ne ? " != 0 (BTST, NOT SZ)" : " == 0 (BTST, SZ)");
      return f;
    }
    if (auto* F = llvm::dyn_cast<llvm::CmpInst>(v)) {
      const bool icmp = llvm::isa<llvm::ICmpInst>(F);
      f.op = icmp ? MOp::icomp : MOp::fcomp;
      if (is_unsigned_icmp(F)) {
        const auto& ab = ubias.at(F);
        f.a = ab.first;
        f.b = ab.second;
      } else {
        f.a = operand(F->getOperand(0));
        f.b = operand(F->getOperand(1));
      }
      f.comment = what + (icmp ? "icmp " : "fcmp ") + std::string(llvm::CmpInst::getPredicateName(F->getPredicate()).str()) +
                  (is_unsigned_icmp(F) ? " (biased operands: signed COMP)" : "");
      return f;
    }
    f.op = MOp::ipass;
    f.a = operand(v);
    f.comment = what + "i1 value: PASS sets AZ = (v = 0), condition NE";
    return f;
  }
  void flag_emit(const Flag& f) {
    MInst m;
    m.op = f.op;
    m.a = f.a;
    if (f.op == MOp::ipass) m.d = f.a;  // rewrites the same value; only the flags matter
    else m.b = f.b;
    m.imm = f.imm;  // BTST by an immediate (Type 6 data8); 0 otherwise
    m.comment = f.comment;
    code.push_back(m);
  }
  // v xor 0x80000000: the order-preserving map of unsigned onto signed
  // words (IR-SUBSET-V11.md §2). Constants fold; add x, k folds to
  // x + (k xor 0x80000000), since xor 0x80000000 = + 2^31 mod 2^32.
  int bias_operand(const llvm::Value* v) {
    if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) {
      const std::uint32_t kc = static_cast<std::uint32_t>(c->getZExtValue());
      return imm_vreg(kc ^ kBias, "constant " + std::to_string(static_cast<std::int32_t>(kc)) + " xor 0x80000000");
    }
    if (auto it = bias_memo.find(v); it != bias_memo.end()) return it->second;
    int d = fresh();
    if (auto* a = llvm::dyn_cast<llvm::Instruction>(v); a && bias_fold.count(a)) {
      const bool c0 = llvm::isa<llvm::ConstantInt>(a->getOperand(0));
      const std::uint32_t kc = static_cast<std::uint32_t>(llvm::cast<llvm::ConstantInt>(a->getOperand(c0 ? 0 : 1))->getZExtValue());
      const int kv = imm_vreg(kc ^ kBias, "constant " + std::to_string(static_cast<std::int32_t>(kc)) + " xor 0x80000000");
      code.push_back(op3(MOp::iadd, d, operand(a->getOperand(c0 ? 1 : 0)), kv,
                         "unsigned compare: (x + " + std::to_string(static_cast<std::int32_t>(kc)) + ") xor 0x80000000, wraps"));
    } else {
      const int b = imm_vreg(kBias, "constant 0x80000000 (sign bias)");
      code.push_back(op3(MOp::ixor, d, operand(v), b, "unsigned compare: x xor 0x80000000"));
    }
    bias_memo[v] = d;
    return d;
  }
  // The 0/1 (one = 1) register of a compare: Rt = 0; COMP; IF cond Rt = PASS Rone.
  int materialise(const llvm::Instruction* c) {
    const int one = imm_vreg(1u, "constant 1");
    const Flag f = flag_prep(c, "value of ");
    MInst z;
    z.op = MOp::load_imm;
    z.d = fresh();
    z.imm = 0;
    z.comment = "i1 value: 0 unless the condition holds";
    code.push_back(z);
    flag_emit(f);
    MInst m;
    m.op = MOp::ipass;
    m.a = one;
    m.cond = f.c;
    m.d = fresh();
    m.tie_src = z.d;
    m.tied_to_a = true;
    m.comment = "i1 value: 1 if the condition holds";
    code.push_back(m);
    return m.d;
  }
  // Lowers the IR-SUBSET-V11.md forms; false for any other instruction.
  bool lower_v11(const llvm::Instruction* I) {
    const unsigned opc = I->getOpcode();
    if (opc == llvm::Instruction::ICmp || opc == llvm::Instruction::FCmp) {
      if (is_unsigned_icmp(I)) ubias[I] = {bias_operand(I->getOperand(0)), bias_operand(I->getOperand(1))};
      if (needs_value(I)) vreg_of[I] = materialise(I);
      return true;
    }
    if ((opc == llvm::Instruction::ZExt || opc == llvm::Instruction::SExt) && I->getOperand(0)->getType()->isIntegerTy(1)) {
      const int v = operand(I->getOperand(0));
      if (opc == llvm::Instruction::ZExt) {
        vreg_of[I] = v;  // the 0/1 register
        alias.insert(I);
      } else {
        const int d = fresh();
        code.push_back(op3(MOp::isub, d, zero(), v, "sext of i1: 0 - v"));
        vreg_of[I] = d;
      }
      return true;
    }
    if (I->getType()->isIntegerTy(1) && (opc == llvm::Instruction::And || opc == llvm::Instruction::Or || opc == llvm::Instruction::Xor)) {
      const MOp op = opc == llvm::Instruction::And ? MOp::iand : opc == llvm::Instruction::Or ? MOp::ior : MOp::ixor;
      const int d = fresh();
      code.push_back(op3(op, d, operand(I->getOperand(0)), operand(I->getOperand(1)), "i1 logic on 0/1 registers"));
      vreg_of[I] = d;
      return true;
    }
    if (auto* S = llvm::dyn_cast<llvm::SelectInst>(I); S && logic_select(S)) {
      const bool a = logic_select(S) == 1;
      const int d = fresh();
      code.push_back(op3(a ? MOp::iand : MOp::ior, d, operand(S->getCondition()), operand(a ? S->getTrueValue() : S->getFalseValue()),
                         a ? "select i1 c, x, false = c AND x" : "select i1 c, true, x = c OR x"));
      vreg_of[I] = d;
      return true;
    }
    if (auto* f = intrinsic_fn(I); f && (f->getIntrinsicID() == llvm::Intrinsic::umin || f->getIntrinsicID() == llvm::Intrinsic::umax)) {
      auto* C = llvm::cast<llvm::CallInst>(I);
      const bool mn = f->getIntrinsicID() == llvm::Intrinsic::umin;
      const int x = bias_operand(C->getArgOperand(0)), y = bias_operand(C->getArgOperand(1));
      const int m = fresh(), r = fresh();
      code.push_back(op3(mn ? MOp::imin : MOp::imax, m, x, y, std::string(mn ? "llvm.umin" : "llvm.umax") + ": signed " +
                                                                   (mn ? "MIN" : "MAX") + " of the biased operands"));
      code.push_back(op3(MOp::ixor, r, m, imm_vreg(kBias, "constant 0x80000000 (sign bias)"), "unbias: xor 0x80000000"));
      vreg_of[I] = r;
      return true;
    }
    return false;
  }

  // ---- contract v0.9 (IR-SUBSET-V9.md): DAG1 setup and memory operations
  static MInst dag_inst(const DagOp& d) {
    MInst m;
    m.op = d.how == DagOp::imm ? MOp::dag_imm : d.how == DagOp::load ? MOp::dag_load : MOp::dag_store;
    m.dag = d.reg;
    m.ireg = d.index;
    m.imm = d.value;
    m.comment = d.comment;
    return m;
  }
  void lower_v9(const llvm::Instruction* I, const MemAccess& a) {
    auto* St = llvm::dyn_cast<llvm::StoreInst>(I);
    auto* C = llvm::dyn_cast<llvm::CallInst>(I);
    const bool write = St || (C && circ_builtin_of(C->getCalledFunction()->getName().str()) == Circ::write);
    const llvm::Value* value = St ? St->getValueOperand() : (write ? C->getArgOperand(1) : nullptr);
    auto mov = [&](MOp op) {
      MInst m;
      m.op = op;
      m.ireg = a.ireg;
      m.mreg = a.mreg;
      m.comment = a.what;
      if (write) {
        m.a = operand(value);
      } else {
        m.d = fresh();
        if (!llvm::isa<llvm::CallInst>(I) || !I->getType()->isVoidTy()) vreg_of[I] = m.d;
      }
      return m;
    };
    switch (a.kind) {
      case Acc::abs: {
        MInst m = mov(write ? MOp::store_abs : MOp::load_abs);
        m.ireg = -1;
        m.imm = a.addr;
        code.push_back(m);
        return;
      }
      case Acc::pre: {
        MInst m = mov(write ? MOp::store_pre : MOp::load_pre);
        m.mreg = -1;
        m.imm = 0;
        code.push_back(m);
        return;
      }
      case Acc::post: {
        MInst m = mov(a.mreg < 0 ? (write ? MOp::store_post6 : MOp::load_post6) : (write ? MOp::store_post : MOp::load_post));
        if (a.mreg < 0) m.imm = static_cast<std::uint32_t>(a.step);
        code.push_back(m);
        return;
      }
      case Acc::circ:
      case Acc::advance:
        code.push_back(mov(write ? MOp::store_post : MOp::load_post));
        return;
      case Acc::cursor: {
        if (a.sync_ptr) code.push_back(dag_inst({'I', a.ireg, DagOp::store, a.addr, "cursor: current index pointer to its word"}));
        code.push_back(dag_inst({'I', a.creg, DagOp::load, a.addr, "cursor: start at the index pointer"}));
        MInst m = mov(MOp::load_post);
        m.ireg = a.creg;
        m.comment = a.what + ": advance the cursor (reads the current word)";
        code.push_back(m);
        MInst r = m;
        r.op = MOp::load_pre;
        r.mreg = -1;
        r.imm = 0;
        r.comment = a.what + ": the word at the cursor";
        code.push_back(r);
        return;
      }
      case Acc::mload:
        code.push_back(dag_inst({'M', a.mreg, DagOp::load, a.addr, a.what}));
        return;
      case Acc::vidx: {
        // IR-SUBSET-V15.md §3: the index reaches M through the transfer word.
        // IR-SUBSET-V18.md §2: a table access reuses M when an earlier access
        // in this block already loaded the same index (M holds only these).
        if (a.table && m_holds == a.index && m_off == a.off) {
          code.push_back(mov(write ? MOp::store_mpre : MOp::load_mpre));
          return;
        }
        m_holds = a.table ? a.index : nullptr;
        m_off = a.off;
        int x = operand(a.index);
        if (a.off != 0) {
          MInst add;
          add.op = MOp::iadd;
          add.a = x;
          add.b = imm_vreg(static_cast<std::uint32_t>(a.off), "constant " + std::to_string(a.off));
          add.d = fresh();
          add.comment = (a.table ? "table index + " : "local index + ") + std::to_string(a.off);
          code.push_back(add);
          x = add.d;
        }
        MInst st;
        st.op = MOp::store_abs;
        st.a = x;
        st.imm = a.addr;
        st.comment = a.table ? "table index to the transfer word" : "local index to the transfer word";
        code.push_back(st);
        code.push_back(dag_inst({'M', a.mreg, DagOp::load, a.addr, a.table ? "table index into M" : "local index into M"}));
        code.push_back(mov(write ? MOp::store_mpre : MOp::load_mpre));
        return;
      }
    }
  }

  void lower_inst(const llvm::Instruction* I) {
    if (auto mi = cf.mem.find(I); mi != cf.mem.end()) {
      lower_v9(I, mi->second);
      return;
    }
    if (auto pi = sh_plan.find(I); pi != sh_plan.end()) {  // contract v0.10 shifter op
      lower_plan(I, pi->second);
      return;
    }
    if (I->getType()->isIntegerTy(32) && (I->getOpcode() == llvm::Instruction::Shl || I->getOpcode() == llvm::Instruction::LShr ||
                                          I->getOpcode() == llvm::Instruction::AShr)) {
      lower_v10(I);
      return;
    }
    if (auto* f = intrinsic_fn(I); f && (f->getIntrinsicID() == llvm::Intrinsic::fshl || f->getIntrinsicID() == llvm::Intrinsic::fshr)) {
      lower_v10(I);
      return;
    }
    if (lower_v11(I)) return;  // IR-SUBSET-V11.md
    if (I->getOpcode() == llvm::Instruction::Mul && I->getType()->isIntegerTy(32)) {
      lower_mul(I);  // IR-SUBSET-V12.md §3
      return;
    }
    if (I->getType()->isIntegerTy(64) || (I->getOpcode() == llvm::Instruction::Trunc)) {
      lower_i64(I);
      return;
    }
    switch (I->getOpcode()) {
      case llvm::Instruction::Load: {
        auto* L = llvm::cast<llvm::LoadInst>(I);
        const llvm::Value* p = L->getPointerOperand();
        if (llvm::isa<llvm::PHINode>(p)) {
          // IR-SUBSET-V12.md §1: loaded at the end of every predecessor (phi_copies).
          phi_vreg(L);
          break;
        }
        vreg_of[I] = llvm::isa<llvm::SelectInst>(p) ? chosen_value(p, L) : load_slot(slot(p), "");
        break;
      }
      case llvm::Instruction::Store: {
        auto* S = llvm::cast<llvm::StoreInst>(I);
        const Slot& s = slot(S->getPointerOperand());
        MInst m;
        m.op = (s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out) ? MOp::store_sync : MOp::store_abs;
        m.a = operand(S->getValueOperand());
        m.imm = s.addr;
        m.comment = std::string("store ") + s.name + " (" + kind_name(s.kind) + ", " + scalar_name(s.type) + ")";
        code.push_back(m);
        break;
      }
      case llvm::Instruction::FAdd:
      case llvm::Instruction::FSub:
      case llvm::Instruction::FMul: {
        const llvm::Value* x = I->getOperand(0);
        const llvm::Value* y = I->getOperand(1);
        MOp op = I->getOpcode() == llvm::Instruction::FAdd ? MOp::fadd
                 : I->getOpcode() == llvm::Instruction::FSub ? MOp::fsub : MOp::fmul;
        // x + (-c) == x - c exactly (IEEE 754 defines subtraction as
        // addition of the negated operand); lets 1.0 be shared.
        if (op == MOp::fadd) {
          auto neg_const = [](const llvm::Value* v) {
            auto* c = llvm::dyn_cast<llvm::ConstantFP>(v);
            return c && c->isNegative() && !c->isZero();
          };
          if (!neg_const(y) && neg_const(x)) std::swap(x, y);  // addition is commutative
          if (neg_const(y)) {
            auto* c = llvm::cast<llvm::ConstantFP>(y);
            const float pos = -c->getValueAPF().convertToFloat();
            const std::uint32_t bits = std::bit_cast<std::uint32_t>(pos);
            const int cv = imm_vreg(bits, "constant " + float_text(bits) + "f");
            MInst m;
            m.op = MOp::fsub;
            m.a = operand(x);
            m.b = cv;
            m.d = fresh();
            m.comment = "x + (" + float_text(std::bit_cast<std::uint32_t>(-pos)) + ") as x - " + float_text(bits);
            code.push_back(m);
            vreg_of[I] = m.d;
            break;
          }
        }
        MInst m;
        m.op = op;
        m.a = operand(x);
        m.b = operand(y);
        m.d = fresh();
        code.push_back(m);
        vreg_of[I] = m.d;
        break;
      }
      case llvm::Instruction::Sub: case llvm::Instruction::And: case llvm::Instruction::Or:
      case llvm::Instruction::Xor: case llvm::Instruction::FNeg: case llvm::Instruction::FPToSI:
      case llvm::Instruction::SIToFP:
        emit_v8(I);
        break;
      case llvm::Instruction::Add: {
        MInst m;
        m.op = MOp::iadd;
        m.a = operand(I->getOperand(0));
        m.b = operand(I->getOperand(1));
        m.d = fresh();
        m.comment = "i32 add, wraps mod 2^32 (ALUSAT=0)";
        code.push_back(m);
        vreg_of[I] = m.d;
        break;
      }
      case llvm::Instruction::Call: {
        auto* C = llvm::cast<llvm::CallInst>(I);
        const llvm::Function* callee = C->getCalledFunction();
        if (!callee->isDeclaration()) {
          lower_call(C, k.func_index(callee));
          break;
        }
        if (callee->isIntrinsic() && callee->getIntrinsicID() == llvm::Intrinsic::abs) {
          // llvm.abs(x) = MAX(x, 0 - x): exact for every x, abs(INT_MIN) =
          // INT_MIN (IR-SUBSET-V8.md §2; fixed ABS is outside contract v0.8).
          const int x = operand(C->getArgOperand(0));
          const int z = zero();
          const int t = fresh(), r = fresh();
          code.push_back(op3(MOp::isub, t, z, x, "llvm.abs: 0 - x"));
          code.push_back(op3(MOp::imax, r, x, t, "llvm.abs: MAX(x, 0 - x)"));
          vreg_of[I] = r;
          break;
        }
        if (callee->isIntrinsic() || builtin_of(callee->getName().str()) != Builtin::mul_ssfr) {
          emit_v8(I);
          break;
        }
        MInst m;
        m.op = MOp::mul_ssfr;
        m.a = operand(C->getArgOperand(0));
        m.b = operand(C->getArgOperand(1));
        m.d = fresh();
        m.comment = "1.31 fractional multiply, rounded";
        code.push_back(m);
        vreg_of[I] = m.d;
        break;
      }
      case llvm::Instruction::Select: {
        auto* S = llvm::cast<llvm::SelectInst>(I);
        // The condition is a compare (COMP directly before the conditional
        // PASS) or, IR-SUBSET-V11.md §1, any i1 value (PASS Rv, IF NE).
        auto* F = llvm::dyn_cast<llvm::CmpInst>(S->getCondition());
        const bool icmp = F && llvm::isa<llvm::ICmpInst>(F);
        const bool is_int = S->getType()->isIntegerTy(32) || S->getType()->isIntegerTy(1);
        Cond c = flag_cond(S->getCondition());
        const llvm::Value* tv = S->getTrueValue();
        const llvm::Value* fv = S->getFalseValue();
        if (icmp && is_int && !is_unsigned_icmp(F)) {
          // select (icmp slt/sle/sgt/sge a, b), a|b, b|a = MIN/MAX(a, b) exactly.
          const llvm::Value* x = F->getOperand(0);
          const llvm::Value* y = F->getOperand(1);
          const bool less = c == Cond::lt || c == Cond::le, more = c == Cond::gt || c == Cond::ge;
          if ((less || more) && ((tv == x && fv == y) || (tv == y && fv == x))) {
            const bool mn = (tv == x) == less;
            const int d = fresh();
            code.push_back(op3(mn ? MOp::imin : MOp::imax, d, operand(x), operand(y),
                               std::string("select of icmp ") + llvm::CmpInst::getPredicateName(F->getPredicate()).str() +
                                   (mn ? " as MIN" : " as MAX")));
            vreg_of[I] = d;
            break;
          }
        }
        // A v0.8 compute used only here becomes the IF-conditional compute;
        // on the false side the condition is negated (valid in the domain).
        const llvm::Instruction* fold = nullptr;
        if (auto* ti = llvm::dyn_cast<llvm::Instruction>(tv); ti && deferred.count(ti)) {
          fold = ti;
        } else if (auto* fi = llvm::dyn_cast<llvm::Instruction>(fv); fi && deferred.count(fi)) {
          fold = fi;
          std::swap(tv, fv);
          c = negate(c);
        }
        const Flag fl = flag_prep(S->getCondition(), "");
        MInst body;
        int t = -1;
        if (fold) body = simple_v8(fold);
        else t = operand(tv);
        int f = operand(fv);
        int base = f;
        const bool f_reusable = llvm::isa<llvm::Instruction>(fv) && !llvm::isa<llvm::PHINode>(fv) && !alias.count(fv) &&
                                last_use_is(fv, S) && no_alias_users(fv);
        if (!f_reusable) {
          MInst cp;
          cp.op = is_int ? MOp::ipass : MOp::fpass;
          cp.d = fresh();
          cp.a = f;
          cp.comment = "copy false value (still live afterwards)";
          code.push_back(cp);
          base = cp.d;
        }
        flag_emit(fl);
        MInst m;
        if (fold) {
          m = body;
          m.comment = "select: " + (body.comment.empty() ? std::string("the v0.8 compute") : body.comment) +
                      " if condition holds";
        } else {
          m.op = is_int ? MOp::ipass : MOp::cond_fpass;
          m.a = t;
          m.comment = "select: true value if condition holds";
        }
        m.cond = c;
        m.d = fresh();
        m.tie_src = base;
        m.tied_to_a = true;
        code.push_back(m);
        vreg_of[I] = m.d;
        break;
      }
      default:
        error("internal: unexpected opcode in lowering");
    }
  }

  int load_slot(const Slot& s, const std::string& why) {
    MInst m;
    m.op = (s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out) ? MOp::load_sync : MOp::load_abs;
    m.d = fresh();
    m.imm = s.addr;
    m.comment = std::string("load ") + s.name + " (" + kind_name(s.kind) + ", " + scalar_name(s.type) + ")" + why;
    code.push_back(m);
    return m.d;
  }
  // IR-SUBSET-V12.md §1: the value of a load through a select tree of slot
  // pointers: every candidate slot is loaded (a slot read has no side effect
  // and is always in range), then the values are selected exactly as the
  // pointers are. Each loaded or selected vreg is used once, so the false
  // value's register is tied (no copy).
  int chosen_value(const llvm::Value* p, const llvm::LoadInst* L) {
    if (llvm::isa<llvm::Argument>(p)) return load_slot(slot(p), ", a candidate of a chosen pointer");
    auto* S = llvm::cast<llvm::SelectInst>(p);
    const int t = chosen_value(S->getTrueValue(), L);
    const int f = chosen_value(S->getFalseValue(), L);
    const Flag fl = flag_prep(S->getCondition(), "");
    flag_emit(fl);
    MInst m;
    m.op = L->getType()->isFloatTy() ? MOp::cond_fpass : MOp::ipass;
    m.a = t;
    m.cond = fl.c;
    m.d = fresh();
    m.tie_src = f;
    m.tied_to_a = true;
    m.comment = "chosen pointer: the true candidate's value if the condition holds";
    code.push_back(m);
    return m.d;
  }

  // IR-SUBSET-V12.md §3: i32 mul x, C (C a constant) without a multiply.
  // With s = int32(C) and its non-adjacent form s = sum d_j 2^p_j (d_j = +-1,
  // p_1 > ... > p_w, all p_j <= 31), Horner's rule gives
  //   x * C = (((d_1 x) << (p_1 - p_2) + d_2 x) << ... + d_w x) << p_w  (mod 2^32),
  // using LSHIFT Rx BY n (0 < n <= 31, x << n mod 2^32, DOMAIN_V10 §4) and
  // the wrapping add/sub. A digit at bit 31 has either sign (2^31 = -2^31 mod
  // 2^32). acc may hold the negated partial sum (neg): then the next +x is
  // x - acc and the next -x is acc + x; a final 0 - acc fixes the sign.
  void lower_mul(const llvm::Instruction* I) {
    const bool c0 = llvm::isa<llvm::ConstantInt>(I->getOperand(0));
    const llvm::Value* xv = I->getOperand(c0 ? 1 : 0);
    const std::uint32_t C = static_cast<std::uint32_t>(llvm::cast<llvm::ConstantInt>(I->getOperand(c0 ? 0 : 1))->getZExtValue());
    const auto digits = mul_naf(C);
    const int x = operand(xv);
    const std::string what = "mul by " + std::to_string(static_cast<std::int32_t>(C));
    if (digits.empty()) {  // C = 0
      MInst z;
      z.op = MOp::load_imm;
      z.d = fresh();
      z.imm = 0;
      z.comment = what + ": 0";
      code.push_back(z);
      vreg_of[I] = z.d;
      return;
    }
    int acc = x;
    bool neg = digits[0].second < 0 && digits[0].first != 31;
    for (std::size_t j = 1; j < digits.size(); ++j) {
      const int gap = digits[j - 1].first - digits[j].first;
      const int t = fresh();
      code.push_back(sh_inst(MOp::sh_lshift, t, acc, v10_data8(gap), what + ": partial sum << " + std::to_string(gap)));
      const int r = fresh();
      const bool plus = digits[j].second > 0;
      if (!neg) code.push_back(op3(plus ? MOp::iadd : MOp::isub, r, t, x, what + (plus ? ": + x" : ": - x")));
      else if (plus) { code.push_back(op3(MOp::isub, r, x, t, what + ": + x (partial sum was negated)")); neg = false; }
      else code.push_back(op3(MOp::iadd, r, t, x, what + ": - x (partial sum stays negated)"));
      acc = r;
    }
    if (const int p = digits.back().first; p > 0) {
      const int t = fresh();
      code.push_back(sh_inst(MOp::sh_lshift, t, acc, v10_data8(p), what + ": << " + std::to_string(p)));
      acc = t;
    }
    if (neg) {
      const int r = fresh();
      code.push_back(op3(MOp::isub, r, zero(), acc, what + ": negate"));
      acc = r;
    }
    if (acc == x) {  // C = 1
      const int r = fresh();
      code.push_back(op3(MOp::ipass, r, x, -1, what + ": x"));
      acc = r;
    }
    vreg_of[I] = acc;
  }

  void lower_call(const llvm::CallInst* C, int callee) {
    m_holds = nullptr;  // IR-SUBSET-V18.md §2: a helper may load M
    MInst call;
    call.op = MOp::call;
    call.callee = callee;
    const std::string name = C->getCalledFunction()->getName().str();
    for (unsigned i = 0; i < C->arg_size(); ++i) {
      MInst cp;
      cp.op = MOp::copy;
      cp.a = operand(C->getArgOperand(i));
      cp.d = fresh();
      cp.comment = "argument " + std::to_string(i) + " of @" + name;
      code.push_back(cp);
      call.uses.push_back(cp.d);
    }
    const int rv = fresh();
    call.defs.push_back(rv);
    call.comment = "call @" + name;
    code.push_back(call);
    MInst res;
    res.op = MOp::copy;
    res.a = rv;
    res.d = fresh();
    res.comment = "result of @" + name;
    code.push_back(res);
    vreg_of[C] = res.d;
  }

  void jump_to(const llvm::BasicBlock* bb, Cond c, const std::string& comment) {
    MInst j;
    j.op = MOp::jump;
    j.cond = c;
    j.label = block_label.at(bb);
    j.comment = comment;
    code.push_back(j);
  }

  // Copies into the phi registers of `succ` for the edge from `from`, in an
  // order that reads every phi's old value before it is overwritten.
  void phi_copies(const llvm::BasicBlock* from, const llvm::BasicBlock* succ) {
    std::vector<const llvm::PHINode*> ps;
    for (auto& I : *succ) {
      auto* p = llvm::dyn_cast<llvm::PHINode>(&I);
      if (!p) break;
      if (cf.absorbed(p)) continue;
      ps.push_back(p);
    }
    std::vector<const llvm::PHINode*> done;
    while (done.size() < ps.size()) {
      bool progress = false;
      for (const llvm::PHINode* p : ps) {
        if (std::find(done.begin(), done.end(), p) != done.end()) continue;
        // p may be written once no pending phi still reads it.
        bool blocked = false;
        for (const llvm::PHINode* q : ps)
          if (q != p && std::find(done.begin(), done.end(), q) == done.end() && q->getIncomingValueForBlock(from) == p)
            blocked = true;
        if (blocked) continue;
        MInst cp;
        cp.op = MOp::copy;
        cp.a = operand(p->getIncomingValueForBlock(from));
        cp.d = phi_vreg(p);
        cp.int_copy = !p->getType()->isFloatTy();  // i32/i1 phi (IR-SUBSET-V11.md §1)
        std::string pn;
        llvm::raw_string_ostream os(pn);
        p->printAsOperand(os, false);
        cp.comment = "phi " + os.str();
        code.push_back(cp);
        done.push_back(p);
        progress = true;
      }
      if (!progress) {
        error("@" + cf.fn->getName().str() + ": phi nodes read each other in a cycle; a register swap is not "
              "supported (IR-SUBSET-V7.md §1)");
        return;
      }
    }
    // IR-SUBSET-V12.md §1: a load through a pointer phi of `succ` is a value
    // phi: on this edge it is the value of the incoming candidate (tree).
    for (auto& I : *succ) {
      auto* L = llvm::dyn_cast<llvm::LoadInst>(&I);
      auto* P = L ? llvm::dyn_cast<llvm::PHINode>(L->getPointerOperand()) : nullptr;
      if (!P || P->getParent() != succ) continue;
      const llvm::Value* in = P->getIncomingValueForBlock(from);
      MInst cp;
      cp.op = MOp::copy;
      cp.a = llvm::isa<llvm::Argument>(in) ? load_slot(slot(in), ", a candidate of a pointer phi") : chosen_value(in, L);
      cp.d = phi_vreg(L);
      cp.int_copy = !L->getType()->isFloatTy();
      cp.comment = "load through a pointer phi";
      code.push_back(cp);
    }
  }

  void lower_guard(const RangeGuard& g, bool in_next) {
    // DOMAIN_V3 add_i32 flags: an = r[31], az = (r = 0), av = 0 here, af = 0,
    // so LT/GE/LE conditions are in domain (D-020). x >= 0 is tested first,
    // so x - lo and x - (hi + 1) cannot overflow.
    const int x = operand(g.x);
    const int out = block_label.at(g.out);
    // All constants first, so each later test can become the ELSE compute
    // of the previous out-of-range jump (Type 9 folding).
    std::vector<std::uint32_t> addends{0u};
    if (g.lo > 1) addends.push_back(0u - g.lo);
    if (g.hi < 0x7fffffffu) addends.push_back(0u - (g.hi + 1u));
    for (std::uint32_t a : addends) imm_vreg(a, "constant " + std::to_string(static_cast<std::int32_t>(a)));
    auto test = [&](std::uint32_t addend, Cond fail_if, const std::string& what) {
      const int c = imm_vreg(addend, "constant " + std::to_string(static_cast<std::int32_t>(addend)));
      MInst add;
      add.op = MOp::iadd;
      add.a = x;
      add.b = c;
      add.d = fresh();
      add.comment = "range test: flags of x " + what;
      code.push_back(add);
      MInst j;
      j.op = MOp::jump;
      j.cond = fail_if;
      j.label = out;
      j.comment = "out of range";
      code.push_back(j);
    };
    if (g.lo >= 1) test(0u, Cond::le, "+ 0 (x <= 0)");
    else test(0u, Cond::lt, "+ 0 (x < 0)");
    if (g.lo > 1) test(0u - g.lo, Cond::lt, "- " + std::to_string(g.lo));
    if (g.hi < 0x7fffffffu) test(0u - (g.hi + 1u), Cond::ge, "- " + std::to_string(g.hi + 1u));
    if (!in_next) jump_to(g.in, Cond::always, "in range");
  }

  void lower() {
    const bool helper = !cf.is_kernel;
    for (std::size_t bi = 0; bi < cf.layout.size(); ++bi)
      block_label[cf.layout[bi]] = labels.add(helper && bi == 0 ? prefix : prefix + "_b" + std::to_string(bi));
    for (std::size_t li = 0; li < cf.loops.size(); ++li)
      loop_label[static_cast<int>(li)] = labels.add(prefix + "_e" + std::to_string(li));
    plan_bit_tests();  // IR-SUBSET-V14.md (contract v0.16 only)
    if (helper) {
      MInst l;
      l.op = MOp::label;
      l.label = block_label.at(cf.layout[0]);
      code.push_back(l);
      MInst e;
      e.op = MOp::fentry;
      for (std::size_t i = 0; i < cf.fn->arg_size(); ++i) {
        params.push_back(fresh());
        e.defs.push_back(params.back());
      }
      e.comment = "entry of @" + cf.fn->getName().str();
      code.push_back(e);
    }
    for (std::size_t bi = 0; bi < cf.layout.size(); ++bi) {
      const llvm::BasicBlock* bb = cf.layout[bi];
      const llvm::BasicBlock* next = bi + 1 < cf.layout.size() ? cf.layout[bi + 1] : nullptr;
      if (bi > 0) {
        MInst l;
        l.op = MOp::label;
        l.label = block_label.at(bb);
        code.push_back(l);
      }
      const_vreg.clear();
      cur_loop = outermost(bb);
      if (bi == 0)
        for (const DagOp& d : cf.prologue) code.push_back(dag_inst(d));  // contract v0.9 DAG1 setup
      for (auto& I : *bb) {
        auto* S = llvm::dyn_cast<llvm::SelectInst>(&I);
        if (!S) continue;
        for (const llvm::Value* v : {S->getTrueValue(), S->getFalseValue()}) {
          auto* vi = llvm::dyn_cast<llvm::Instruction>(v);
          MOp op;
          if (vi && vi->getParent() == bb && vi->hasOneUse() && !cf.absorbed(vi) && v8_kind(vi, op)) {
            deferred.insert(vi);
            break;
          }
        }
      }
      bias_memo.clear();
      for (auto& I : *bb) {  // IR-SUBSET-V11.md §2: add x, k used only by an unsigned compare
        if (!is_unsigned_icmp(&I) || cf.absorbed(&I)) continue;
        for (const llvm::Value* o : {I.getOperand(0), I.getOperand(1)}) {
          auto* a = llvm::dyn_cast<llvm::BinaryOperator>(o);
          if (a && a->getOpcode() == llvm::Instruction::Add && a->getParent() == bb && a->hasOneUse() && !cf.absorbed(a) &&
              !deferred.count(a) && llvm::isa<llvm::ConstantInt>(a->getOperand(0)) != llvm::isa<llvm::ConstantInt>(a->getOperand(1)))
            bias_fold.insert(a);
        }
      }
      sh_neg.clear();
      sh_mod.clear();
      sh_negmod.clear();
      sh_checked.clear();
      m_holds = nullptr;  // IR-SUBSET-V18.md §2: M reuse within one block only
      plan_shifter(bb);  // contract v0.10 (IR-SUBSET-V10.md)
      for (auto& I : *bb) {
        if (llvm::isa<llvm::PHINode>(&I) || I.isTerminator() || cf.absorbed(&I) || deferred.count(&I) || sh_skip.count(&I) ||
            bias_fold.count(&I) || bt_skip.count(&I))
          continue;
        lower_inst(&I);
      }
      const llvm::Instruction* term = bb->getTerminator();
      if (auto* r = llvm::dyn_cast<llvm::ReturnInst>(term)) {
        if (helper) {
          MInst rts;
          rts.op = MOp::rts;
          ret_vreg = operand(r->getReturnValue());
          rts.uses.push_back(ret_vreg);
          rts.comment = "return from @" + cf.fn->getName().str();
          code.push_back(rts);
        } else {
          for (const DagOp& d : cf.epilogue) code.push_back(dag_inst(d));  // contract v0.9: save pointers, L = 0
          MInst e;
          e.op = MOp::exit;
          code.push_back(e);
        }
        continue;
      }
      auto* br = llvm::cast<llvm::BranchInst>(term);
      // Latch of a counted loop: carried values, then the loop end.
      int latch_of = -1;
      for (std::size_t li = 0; li < cf.loops.size(); ++li)
        if (cf.loops[li].latch == bb) latch_of = static_cast<int>(li);
      if (latch_of >= 0) {
        const CountedLoop& L = cf.loops[static_cast<std::size_t>(latch_of)];
        phi_copies(bb, L.header);
        MInst e;
        e.op = MOp::loop_end;
        e.label = loop_label.at(latch_of);
        code.push_back(e);
        cur_loop = L.parent >= 0 ? cur_loop : -1;
        const_vreg.clear();
        phi_copies(bb, L.exit);
        if (L.exit != next) jump_to(L.exit, Cond::always, "after the loop");
        continue;
      }
      if (!br->isConditional()) {
        const llvm::BasicBlock* s = br->getSuccessor(0);
        int pre_of = -1;
        for (std::size_t li = 0; li < cf.loops.size(); ++li)
          if (cf.loops[li].preheader == bb) pre_of = static_cast<int>(li);
        if (pre_of >= 0) {
          const CountedLoop& L = cf.loops[static_cast<std::size_t>(pre_of)];
          if (L.parent < 0) {
            hoist_point[pre_of] = code.size();
            loop_consts[pre_of].clear();
          }
          phi_copies(bb, s);
          if (auto ls = cf.loop_setup.find(pre_of); ls != cf.loop_setup.end())
            for (const DagOp& g : ls->second) code.push_back(dag_inst(g));  // contract v0.9 stream starts
          MInst d;
          d.op = MOp::do_loop;
          d.label = loop_label.at(pre_of);
          if (L.const_count) {
            d.imm = L.const_count;
            d.comment = "counted loop, " + std::to_string(L.const_count) + " passes";
          } else {
            d.count_reg = true;
            d.a = operand(L.count);
            d.comment = "counted loop, trip count from a guarded register";
          }
          code.push_back(d);
          continue;  // the header follows directly (checked)
        }
        phi_copies(bb, s);
        if (s != next) jump_to(s, Cond::always, "");
        continue;
      }
      phi_copies(bb, br->getSuccessor(0));
      phi_copies(bb, br->getSuccessor(1));
      auto git = cf.guards.find(br);
      if (git != cf.guards.end() && !bt_of.count(llvm::dyn_cast<llvm::Instruction>(br->getCondition()))) {
        lower_guard(git->second, git->second.in == next);
        continue;
      }
      // icmp: COMP(Rx, Ry), contract v0.8; any other i1 value: PASS Rv, IF NE
      // (IR-SUBSET-V11.md §1). The setter directly precedes the jump.
      const Flag fl = flag_prep(br->getCondition(), "branch on ");
      const Cond c = fl.c;
      flag_emit(fl);
      const llvm::BasicBlock* t = br->getSuccessor(0);
      const llvm::BasicBlock* f = br->getSuccessor(1);
      if (t == next) {
        jump_to(f, negate(c), "branch: condition false");
      } else {
        jump_to(t, c, "branch: condition true");
        if (f != next) jump_to(f, Cond::always, "");
      }
    }
  }
};

// ------------------------------------------------------ multifunction pairing
// Pairs an fmul with an independent fadd/fsub (mf_mul_add/sub), an fadd and
// fsub of the same operands (addsub), or both (mf_mul_addsub), inside
// segments without labels, branches, loop boundaries, copies or flag
// readers. Operand banks become register classes (DOMAIN_V4 table).
struct Pairing {
  std::vector<MInst>& code;
  std::vector<std::uint16_t>& cls;  // per vreg allowed registers
  unsigned pairs = 0;
  Pairing(std::vector<MInst>& c, std::vector<std::uint16_t>& k) : code(c), cls(k) {}

  static bool barrier(const MInst& m) {
    return is_pseudo(m.op) || is_branch(m.op) || m.op == MOp::do_loop || m.op == MOp::fcomp ||
           m.op == MOp::cond_fpass || m.op == MOp::iadd || is_v8_op(m.op) || is_v10_op(m.op);
  }
  static std::vector<int> uses_of(const MInst& m) {
    std::vector<int> u;
    for (int x : {m.a, m.b, m.a2, m.b2, m.tie_src})
      if (x >= 0) u.push_back(x);
    return u;
  }
  static std::vector<int> defs_of(const MInst& m) {
    std::vector<int> d;
    for (int x : {m.d, m.d2, m.d3})
      if (x >= 0) d.push_back(x);
    return d;
  }
  // Tries to constrain (x, y) to banks (bx, by); commutative allows a swap.
  bool constrain(int& x, int& y, int bx, int by, bool commutative, std::map<int, std::uint16_t>& tmp) {
    auto fits = [&](int v, int bank, std::map<int, std::uint16_t>& t) {
      const std::uint16_t cur = t.count(v) ? t[v] : cls[static_cast<std::size_t>(v)];
      const std::uint16_t nw = cur & kBank[bank];
      if (!nw) return false;
      t[v] = nw;
      return true;
    };
    for (int sw = 0; sw < (commutative ? 2 : 1); ++sw) {
      const int a = sw ? y : x, b = sw ? x : y;
      if (a == b) continue;
      std::map<int, std::uint16_t> t = tmp;
      if (fits(a, bx, t) && fits(b, by, t)) {
        x = a;
        y = b;
        tmp = t;
        return true;
      }
    }
    return false;
  }

  // Can s[i] and s[j] (i < j) execute together at position j (s[i] moves
  // down) or at position i (s[j] moves up)? Returns 'j', 'i' or 0.
  static char placement(const std::vector<MInst>& s, std::size_t i, std::size_t j) {
    auto di = defs_of(s[i]);
    auto uj = uses_of(s[j]);
    for (int d : di)
      if (std::find(uj.begin(), uj.end(), d) != uj.end()) return 0;  // dependent
    bool down = true;
    for (std::size_t t = i + 1; t < j && down; ++t)
      for (int u : uses_of(s[t]))
        if (std::find(di.begin(), di.end(), u) != di.end()) down = false;
    if (down) return 'j';
    for (std::size_t t = i; t < j; ++t)
      for (int d : defs_of(s[t]))
        if (std::find(uj.begin(), uj.end(), d) != uj.end()) return 0;
    return 'i';
  }

  static void merge(std::vector<MInst>& s, std::size_t i, std::size_t j, char at, const MInst& combined) {
    if (at == 'j') {
      s[j] = combined;
      s.erase(s.begin() + static_cast<long>(i));
    } else {
      s[i] = combined;
      s.erase(s.begin() + static_cast<long>(j));
    }
  }

  void segment(std::vector<MInst>& s) {
    // 1. fadd x, y + fsub x, y -> addsub
    for (std::size_t i = 0; i < s.size(); ++i) {
      if (s[i].op != MOp::fadd && s[i].op != MOp::fsub) continue;
      for (std::size_t j = i + 1; j < s.size(); ++j) {
        if (s[j].op != MOp::fadd && s[j].op != MOp::fsub) continue;
        const MInst& add = s[i].op == MOp::fadd ? s[i] : s[j];
        const MInst& sub = s[i].op == MOp::fadd ? s[j] : s[i];
        if (add.op == sub.op) continue;
        const bool same = (sub.a == add.a && sub.b == add.b) || (sub.a == add.b && sub.b == add.a);
        if (!same || sub.a == sub.b) continue;
        const char at = placement(s, i, j);
        if (!at) continue;
        MInst m;
        m.op = MOp::addsub;
        m.d2 = add.d;
        m.d3 = sub.d;
        m.a2 = sub.a;
        m.b2 = sub.b;
        m.comment = "dual add/subtract";
        merge(s, i, j, at, m);
        ++pairs;
        break;
      }
    }
    // 2. fmul + independent fadd/fsub/addsub -> multifunction (banks)
    auto alu = [](MOp op) { return op == MOp::fadd || op == MOp::fsub || op == MOp::addsub; };
    for (std::size_t i = 0; i < s.size(); ++i) {
      for (std::size_t j = i + 1; j < s.size(); ++j) {
        const bool im = s[i].op == MOp::fmul, jm = s[j].op == MOp::fmul;
        if (!((im && alu(s[j].op)) || (jm && alu(s[i].op)))) continue;
        const MInst& mul = im ? s[i] : s[j];
        const MInst& al = im ? s[j] : s[i];
        const char at = placement(s, i, j);
        if (!at) continue;
        std::map<int, std::uint16_t> tmp;
        int mx = mul.a, my = mul.b;
        int ax = al.op == MOp::addsub ? al.a2 : al.a, ay = al.op == MOp::addsub ? al.b2 : al.b;
        // A vreg can sit in only one bank: reject overlaps between the two halves.
        if (mx == ax || mx == ay || my == ax || my == ay) continue;
        if (!constrain(mx, my, 0, 1, true, tmp)) continue;
        if (!constrain(ax, ay, 2, 3, al.op == MOp::fadd, tmp)) continue;
        MInst m;
        m.op = al.op == MOp::fadd ? MOp::mf_mul_add : al.op == MOp::fsub ? MOp::mf_mul_sub : MOp::mf_mul_addsub;
        m.d = mul.d;
        m.a = mx;
        m.b = my;
        if (al.op == MOp::addsub) {
          m.d2 = al.d2;
          m.d3 = al.d3;
        } else {
          m.d2 = al.d;
        }
        m.a2 = ax;
        m.b2 = ay;
        m.comment = "multifunction";
        for (auto& [v, c] : tmp) cls[static_cast<std::size_t>(v)] = c;
        merge(s, i, j, at, m);
        ++pairs;
        break;
      }
    }
  }

  void run() {
    std::vector<MInst> out, seg;
    for (const MInst& m : code) {
      if (barrier(m)) {
        segment(seg);
        out.insert(out.end(), seg.begin(), seg.end());
        seg.clear();
        out.push_back(m);
      } else {
        seg.push_back(m);
      }
    }
    segment(seg);
    out.insert(out.end(), seg.begin(), seg.end());
    code = std::move(out);
  }
};

// ------------------------------------------------------ register allocation
// Liveness over the instruction graph (jumps, loop back edges), tie and copy
// coalescing, then greedy colouring in order of first occupancy. A register
// is occupied from a definition through every instruction where the value is
// live on entry, so a destination never takes the register of an operand
// that dies in the same instruction (this keeps the v0.2/G3 allocation),
// except where a copy is coalesced away (read-before-write, UM p. 2-10).
struct Alloc {
  const std::vector<MInst>& code;
  int nv;
  unsigned limit;
  bool from_top;
  std::vector<std::uint16_t> cls;
  std::map<int, int> precolor;
  std::map<std::size_t, std::uint16_t> clobber;  // call index -> clobbered registers
  std::vector<int> color;
  std::string err;
  // On failure (IR-SUBSET-V13.md §3): the node that found no register, the
  // instruction of its first occupancy, and the coloured nodes that block it
  // (their register is one it may take); spill candidates of the caller.
  int fail_node = -1;
  std::size_t fail_at = 0;
  std::vector<int> fail_cands;
  std::map<int, std::vector<bool>> occ;

  std::vector<std::vector<int>> defs, uses;
  std::vector<std::vector<bool>> live_in, live_out;
  std::vector<int> parent;

  Alloc(const std::vector<MInst>& c, int n, unsigned lim, bool top) : code(c), nv(n), limit(lim), from_top(top) {}

  int find(int v) {
    while (parent[static_cast<std::size_t>(v)] != v) v = parent[static_cast<std::size_t>(v)];
    return v;
  }

  void operands() {
    const std::size_t n = code.size();
    defs.assign(n, {});
    uses.assign(n, {});
    for (std::size_t i = 0; i < n; ++i) {
      const MInst& m = code[i];
      for (int x : {m.d, m.d2, m.d3})
        if (x >= 0) defs[i].push_back(x);
      for (int x : {m.a, m.b, m.a2, m.b2, m.tie_src})
        if (x >= 0) uses[i].push_back(x);
      for (int x : m.uses) uses[i].push_back(x);
      for (int x : m.defs) defs[i].push_back(x);
    }
  }

  std::vector<std::vector<std::size_t>> successors() const {
    const std::size_t n = code.size();
    std::map<int, std::size_t> label_at, body_at;
    for (std::size_t i = 0; i < n; ++i) {
      if (code[i].op == MOp::label) label_at[code[i].label] = i;
      if (code[i].op == MOp::do_loop) body_at[code[i].label] = i + 1;
    }
    std::vector<std::vector<std::size_t>> s(n);
    for (std::size_t i = 0; i < n; ++i) {
      const MInst& m = code[i];
      const bool fall = !(m.op == MOp::rts || m.op == MOp::exit || (m.op == MOp::jump && m.cond == Cond::always));
      if (fall && i + 1 < n) s[i].push_back(i + 1);
      if (m.op == MOp::jump) s[i].push_back(label_at.at(m.label));
      if (m.op == MOp::loop_end) s[i].push_back(body_at.at(m.label));
    }
    return s;
  }

  void liveness() {
    const std::size_t n = code.size();
    const auto succ = successors();
    live_in.assign(n, std::vector<bool>(static_cast<std::size_t>(nv), false));
    live_out = live_in;
    bool changed = true;
    while (changed) {
      changed = false;
      for (std::size_t ii = n; ii-- > 0;) {
        std::vector<bool> out(static_cast<std::size_t>(nv), false);
        for (std::size_t s : succ[ii])
          for (std::size_t v = 0; v < out.size(); ++v)
            if (live_in[s][v]) out[v] = true;
        std::vector<bool> in = out;
        for (int d : defs[ii]) in[static_cast<std::size_t>(d)] = false;
        for (int u : uses[ii]) in[static_cast<std::size_t>(u)] = true;
        if (out != live_out[ii] || in != live_in[ii]) {
          live_out[ii] = out;
          live_in[ii] = in;
          changed = true;
        }
      }
    }
  }

  // Standard interference between two vreg sets: one is defined where the
  // other is live afterwards, or both are defined together (the copy being
  // coalesced is exempt).
  bool interfere_std(const std::vector<int>& A, const std::vector<int>& B, std::size_t copy_at) const {
    auto in = [](const std::vector<int>& S, int v) { return std::find(S.begin(), S.end(), v) != S.end(); };
    for (std::size_t i = 0; i < code.size(); ++i) {
      if (i == copy_at) continue;
      for (int d : defs[i]) {
        const bool da = in(A, d), db = in(B, d);
        if (!da && !db) continue;
        const std::vector<int>& other = da ? B : A;
        for (int u : other) {
          if (u == d) continue;
          if (live_out[i][static_cast<std::size_t>(u)] || in(defs[i], u)) return true;
        }
      }
    }
    return false;
  }

  bool run() {
    operands();
    liveness();
    parent.resize(static_cast<std::size_t>(nv));
    for (int v = 0; v < nv; ++v) parent[static_cast<std::size_t>(v)] = v;
    auto members = [&](int r) {
      std::vector<int> m;
      for (int v = 0; v < nv; ++v)
        if (find(v) == r) m.push_back(v);
      return m;
    };
    auto node_mask = [&](int r) {
      std::uint16_t m = kAll;
      for (int v : members(r)) m &= cls[static_cast<std::size_t>(v)];
      return m;
    };
    auto node_pre = [&](int r) {
      int c = -1;
      for (int v : members(r))
        if (precolor.count(v)) c = precolor.at(v);
      return c;
    };
    // Registers a value may not take because it is live across a call.
    std::vector<std::uint16_t> vforbid(static_cast<std::size_t>(nv), 0);
    for (auto& [ci, mask] : clobber)
      for (int v = 0; v < nv; ++v)
        if (live_out[ci][static_cast<std::size_t>(v)] &&
            std::find(defs[ci].begin(), defs[ci].end(), v) == defs[ci].end())
          vforbid[static_cast<std::size_t>(v)] |= mask;
    auto node_forbid = [&](int r) {
      std::uint16_t m = 0;
      for (int v : members(r)) m |= vforbid[static_cast<std::size_t>(v)];
      return m;
    };
    // Ties of conditional PASS: the result inherits the false value's register.
    for (const MInst& m : code)
      if ((m.op == MOp::cond_fpass || is_v8_op(m.op) || is_v10_or(m.op)) && m.tie_src >= 0 && find(m.d) != find(m.tie_src))
        parent[static_cast<std::size_t>(find(m.d))] = find(m.tie_src);
    // Copy coalescing (phi, argument and result copies).
    for (std::size_t i = 0; i < code.size(); ++i) {
      const MInst& m = code[i];
      if (m.op != MOp::copy) continue;
      const int rd = find(m.d), ra = find(m.a);
      if (rd == ra) continue;
      const int pd = node_pre(rd), pa = node_pre(ra);
      if (pd >= 0 && pa >= 0 && pd != pa) continue;
      const std::uint16_t mask =
          static_cast<std::uint16_t>(node_mask(rd) & node_mask(ra) & ~(node_forbid(rd) | node_forbid(ra)));
      const int pc = pd >= 0 ? pd : pa;
      if (!mask || (pc >= 0 && !(mask >> pc & 1u))) continue;
      if (interfere_std(members(rd), members(ra), i)) continue;
      parent[static_cast<std::size_t>(rd)] = ra;
    }
    // Occupancy per node.
    const std::size_t n = code.size();
    occ.clear();
    std::map<int, std::size_t> first;
    for (std::size_t i = 0; i < n; ++i) {
      // A call's result is written by the callee after the arguments were
      // read, so it occupies its register only from the next instruction on.
      std::vector<int> here = code[i].op == MOp::call ? std::vector<int>{} : defs[i];
      for (int v = 0; v < nv; ++v)
        if (live_in[i][static_cast<std::size_t>(v)]) here.push_back(v);
      for (int v : here) {
        const int r = find(v);
        auto& o = occ[r];
        if (o.empty()) o.assign(n, false);
        o[i] = true;
        if (!first.count(r)) first[r] = i;
      }
    }
    std::map<int, std::uint16_t> forbid;
    for (int v = 0; v < nv; ++v) forbid[find(v)] |= vforbid[static_cast<std::size_t>(v)];
    std::vector<int> nodes;
    for (auto& [r, o] : occ) nodes.push_back(r);
    // Bank-constrained nodes (multifunction operands) are coloured first; the
    // others then prefer registers of banks that fewer constrained nodes need.
    // Without multifunction pairs this is the plain order of first occupancy.
    std::map<int, std::uint16_t> nmask;
    int demand[4] = {0, 0, 0, 0};
    for (int r : nodes) {
      nmask[r] = node_mask(r);
      for (int b = 0; b < 4; ++b)
        if (nmask[r] != kAll && (nmask[r] & kBank[b])) ++demand[b];
    }
    std::sort(nodes.begin(), nodes.end(), [&](int x, int y) {
      const bool cx = nmask[x] != kAll, cy = nmask[y] != kAll;
      if (cx != cy) return cx;
      return first[x] != first[y] ? first[x] < first[y] : x < y;
    });
    std::vector<int> pref;
    for (int t = 0; t < 16; ++t) pref.push_back(from_top ? 15 - t : t);
    std::stable_sort(pref.begin(), pref.end(), [&](int x, int y) { return demand[x / 4] < demand[y / 4]; });
    std::map<int, int> ncolor;
    // Occupancy as bit words (the same relation, faster for long spill-rewritten code).
    std::map<int, std::vector<std::uint64_t>> occw;
    for (auto& [r, o] : occ) {
      auto& w = occw[r];
      w.assign((n + 63) / 64, 0);
      for (std::size_t i = 0; i < n; ++i)
        if (o[i]) w[i / 64] |= std::uint64_t{1} << (i % 64);
    }
    auto clash = [&](int x, int y) {
      const auto& ox = occw[x];
      const auto& oy = occw[y];
      for (std::size_t i = 0; i < ox.size(); ++i)
        if (ox[i] & oy[i]) return true;
      return false;
    };
    for (int r : nodes)
      if (node_pre(r) >= 0) ncolor[r] = node_pre(r);
    for (int r : nodes) {
      const int pre = node_pre(r);
      std::uint16_t allowed = static_cast<std::uint16_t>(node_mask(r) & ~forbid[r]);
      if (limit < 16) allowed &= static_cast<std::uint16_t>((1u << limit) - 1u);
      std::uint16_t taken = 0;
      for (auto& [o, c] : ncolor)
        if (o != r && clash(o, r)) taken |= static_cast<std::uint16_t>(1u << c);
      auto blockers = [&](std::uint16_t want) {
        fail_node = r;
        fail_at = first[r];
        fail_cands.clear();
        for (auto& [o, c] : ncolor)
          if (o != r && (want >> c & 1u) && clash(o, r)) fail_cands.push_back(o);
      };
      if (pre >= 0) {
        if (!(allowed >> pre & 1u) || (taken >> pre & 1u)) {
          err = "register allocation: fixed register R" + std::to_string(pre) +
                " (call argument or result) is not available at machine instruction " + std::to_string(first[r]) +
                "; spilling is not implemented in this prototype (IR-SUBSET-V7.md §4)";
          blockers(static_cast<std::uint16_t>(1u << pre));
          return false;
        }
        continue;
      }
      int got = -1;
      for (int c : pref)
        if ((allowed >> c & 1u) && !(taken >> c & 1u)) { got = c; break; }
      if (got < 0) {
        err = "register pressure exceeds max_regs=" + std::to_string(limit) + " at machine instruction " +
              std::to_string(first[r]) + "; spilling is not implemented in this prototype (IR-SUBSET.md §7)";
        blockers(allowed);
        return false;
      }
      ncolor[r] = got;
    }
    color.assign(static_cast<std::size_t>(nv), -1);
    for (int v = 0; v < nv; ++v) {
      if (ncolor.count(find(v))) color[static_cast<std::size_t>(v)] = ncolor[find(v)];
      else if (node_pre(find(v)) >= 0) color[static_cast<std::size_t>(v)] = node_pre(find(v));  // unused call result
    }
    return true;
  }
};

// ------------------------------------------------------ spilling
// IR-SUBSET-V13.md §3. Iterated spill-everywhere: when the colouring fails,
// one node (a coalesced set of vregs) that blocks the failing node is spilled
// to one word of the .abi spill area (or, if every definition is the same
// immediate, rematerialised), the code is rewritten and allocation starts
// again. Kernels whose values fit the register file never reach this code.

// A flag reader: a conditional instruction, or an add/sub with carry (CI).
// It must directly follow its flag setter (IR-SUBSET-V11.md §1), so no spill
// code may be placed between them.
static bool flag_reader(const MInst& m) {
  if (is_pseudo(m.op) || m.op == MOp::do_loop) return false;
  if (m.op == MOp::iadd_ci || m.op == MOp::isub_ci) return true;
  return m.cond != Cond::always;
}

// Flag groups: a setter and the readers that directly follow it, or a single
// instruction. Spill code goes before or after a whole group.
static std::vector<std::pair<std::size_t, std::size_t>> flag_groups(const std::vector<MInst>& code) {
  std::vector<std::pair<std::size_t, std::size_t>> g;
  for (std::size_t i = 0; i < code.size();) {
    std::size_t j = i;
    if (!is_pseudo(code[i].op))
      while (j + 1 < code.size() && flag_reader(code[j + 1])) ++j;
    g.push_back({i, j});
    i = j + 1;
  }
  return g;
}

static void use_fields(MInst& m, const std::function<void(int&)>& f) {
  for (int* x : {&m.a, &m.b, &m.a2, &m.b2, &m.tie_src})
    if (*x >= 0) f(*x);
  for (int& x : m.uses) f(x);
}
static void def_fields(MInst& m, const std::function<void(int&)>& f) {
  for (int* x : {&m.d, &m.d2, &m.d3})
    if (*x >= 0) f(*x);
  for (int& x : m.defs) f(x);
}
// `Rv = PASS Rv` that only sets flags (a branch on an i1 value): no new value.
static bool self_pass(const MInst& m) { return m.op == MOp::ipass && m.d >= 0 && m.d == m.a && m.cond == Cond::always; }
static bool has_branch(const MInst& m) {
  return is_branch(m.op) || m.op == MOp::do_loop || m.op == MOp::exit;
}

struct SpillNode {
  std::set<int> members;
  bool remat = false;     // every definition is `Rk = imm` with the same imm
  std::uint32_t imm = 0;
};

// Can node S be spilled? Fills remat/imm. A definition whose value is live
// after its group needs a store after the group; that is impossible when the
// group ends in a branch (the store would be skipped on the taken path).
static bool spillable(const std::vector<MInst>& code, const std::vector<std::pair<std::size_t, std::size_t>>& groups,
                      const std::vector<std::vector<bool>>& live_out, SpillNode& S) {
  auto in = [&](int v) { return S.members.count(v) > 0; };
  bool any_def = false, all_imm = true, have_imm = false, blocked = false;
  // A value that a pseudo op other than a copy defines or reads (a helper's
  // parameters at its entry) stays in its register.
  for (const MInst& c : code) {
    if (!is_pseudo(c.op) || c.op == MOp::copy) continue;
    MInst m = c;
    bool hit = false;
    use_fields(m, [&](int& x) { hit = hit || in(x); });
    def_fields(m, [&](int& x) { hit = hit || in(x); });
    if (hit) return false;
  }
  for (auto [g0, g1] : groups) {
    bool defines = false, branch = false;
    for (std::size_t i = g0; i <= g1; ++i) {
      MInst m = code[i];
      bool d_here = false;
      def_fields(m, [&](int& x) { if (in(x)) d_here = true; });
      if (has_branch(m)) branch = true;
      if (!d_here || self_pass(m)) continue;
      defines = any_def = true;
      if (m.op != MOp::load_imm || m.cond != Cond::always || g0 != g1) all_imm = false;
      else if (!have_imm) { S.imm = m.imm; have_imm = true; }
      else if (S.imm != m.imm) all_imm = false;
    }
    if (!defines || !branch) continue;
    for (int v : S.members)
      if (live_out[g1][static_cast<std::size_t>(v)]) blocked = true;
  }
  S.remat = any_def && all_imm && have_imm;
  return any_def && (S.remat || !blocked);
}

struct SpillCount { unsigned stores = 0, loads = 0, remats = 0; };

// Rewrites `code` so that node S lives in spill word `word` at DM `addr`
// (or is rematerialised). New temporaries are added to `temps`.
static SpillCount spill_rewrite(std::vector<MInst>& code, int& next_vreg, const SpillNode& S, std::uint32_t addr, int word,
                                const std::vector<std::vector<bool>>& live_out, std::set<int>& temps) {
  auto in = [&](int v) { return S.members.count(v) > 0; };
  const auto groups = flag_groups(code);
  std::vector<MInst> out;
  SpillCount n;
  const std::string where = S.remat ? "" : " (spill word " + std::to_string(word) + ")";
  auto reload = [&](int t) {
    MInst m;
    if (S.remat) {
      m.op = MOp::load_imm;
      m.imm = S.imm;
      m.spill = 3;
      m.comment = "rematerialised constant";
      ++n.remats;
    } else {
      m.op = MOp::load_abs;
      m.imm = addr;
      m.spill = 2;
      m.spill_word = word;
      m.comment = "spill reload" + where;
      ++n.loads;
    }
    m.d = t;
    out.push_back(m);
  };
  auto store = [&](int t) {
    MInst m;
    m.op = MOp::store_abs;
    m.a = t;
    m.imm = addr;
    m.spill = 1;
    m.spill_word = word;
    m.comment = "spill store" + where;
    ++n.stores;
    out.push_back(m);
  };
  auto fresh = [&]() {
    const int t = next_vreg++;
    temps.insert(t);
    return t;
  };
  // A run: consecutive groups that all reference the node share one
  // temporary, which is reloaded at most once before the run and stored at
  // most once after it (only if the run defines the value and it is live
  // afterwards). A run ends before a label or other pseudo op, a group without
  // a reference, and after a group with a branch (a pending store is placed
  // before such a group, so every path sees the stored word).
  int t = -1;
  bool pending = false;
  std::size_t last = 0;
  auto live_after = [&](std::size_t i) {
    for (int v : S.members)
      if (live_out[i][static_cast<std::size_t>(v)]) return true;
    return false;
  };
  auto flush = [&]() {
    if (t >= 0 && pending && !S.remat && live_after(last)) store(t);
    t = -1;
    pending = false;
  };
  for (auto [g0, g1] : groups) {
    const MInst& c = code[g0];
    if (c.op == MOp::copy) {  // phi, argument and result copies (pseudo, own group)
      flush();
      const bool d = in(c.d), a = in(c.a);
      if (d && a) continue;  // both in the node: one word, nothing to move
      if (d) {  // a copy definition is never an immediate, so the node is not rematerialised
        if (!live_after(g0)) continue;  // a dead copy (an unused phi): nothing to keep
        MInst m;
        m.op = MOp::store_abs;
        m.a = c.a;
        m.imm = addr;
        m.spill = 1;
        m.spill_word = word;
        m.comment = "spill store" + where + ": " + c.comment;
        ++n.stores;
        out.push_back(m);
        continue;
      }
      if (a) {
        MInst m;
        if (S.remat) {
          m.op = MOp::load_imm;
          m.imm = S.imm;
          m.spill = 3;
          m.comment = "rematerialised constant: " + c.comment;
          ++n.remats;
        } else {
          m.op = MOp::load_abs;
          m.imm = addr;
          m.spill = 2;
          m.spill_word = word;
          m.comment = "spill reload" + where + ": " + c.comment;
          ++n.loads;
        }
        m.d = c.d;
        out.push_back(m);
        continue;
      }
      out.push_back(c);
      continue;
    }
    bool touches = false, branch = false;
    for (std::size_t i = g0; i <= g1; ++i) {
      MInst m = code[i];
      use_fields(m, [&](int& x) { if (in(x)) touches = true; });
      def_fields(m, [&](int& x) { if (in(x)) touches = true; });
      if (has_branch(m)) branch = true;
    }
    if (!touches || is_pseudo(c.op)) {
      flush();
      for (std::size_t i = g0; i <= g1; ++i) out.push_back(code[i]);
      continue;
    }
    // Rematerialised node: its immediate definitions disappear.
    if (S.remat && g0 == g1 && c.op == MOp::load_imm && in(c.d)) {
      flush();
      continue;
    }
    if (branch && t >= 0 && pending && !S.remat) {  // the word is current before the branch
      store(t);
      pending = false;
    }
    const bool fresh_run = t < 0;
    if (fresh_run) t = fresh();
    bool defined = !fresh_run, need_reload = false;
    std::vector<MInst> body;
    for (std::size_t i = g0; i <= g1; ++i) {
      MInst m = code[i];
      const bool sp = self_pass(m);
      use_fields(m, [&](int& x) {
        if (!in(x)) return;
        if (!defined) need_reload = true;
        x = t;
      });
      def_fields(m, [&](int& x) {
        if (!in(x)) return;
        x = t;
        if (!sp) { defined = true; pending = true; }
      });
      body.push_back(m);
    }
    if (need_reload) reload(t);
    out.insert(out.end(), body.begin(), body.end());
    last = g1;
    if (branch) flush();
  }
  flush();
  code = std::move(out);
  return n;
}

static std::vector<unsigned> loop_depth(const std::vector<MInst>& code) {
  std::vector<unsigned> d(code.size(), 0);
  unsigned cur = 0;
  for (std::size_t i = 0; i < code.size(); ++i) {
    d[i] = cur;
    if (code[i].op == MOp::do_loop) ++cur;
    if (code[i].op == MOp::loop_end && cur > 0) --cur;
  }
  return d;
}

struct FuncResult {
  std::vector<MInst> code;  // physical registers, copies resolved
  std::vector<int> param_color;
  int ret_color = -1;
  std::uint16_t clobber = 0;
  int entry_label = -1;
};

MInst map_regs(const MInst& m, const std::vector<int>& col) {
  MInst r = m;
  auto f = [&](int& x) {
    if (x >= 0) x = col.at(static_cast<std::size_t>(x));
  };
  f(r.d); f(r.a); f(r.b); f(r.d2); f(r.d3); f(r.a2); f(r.b2); f(r.tie_src);
  for (int& x : r.uses) f(x);
  for (int& x : r.defs) f(x);
  return r;
}

std::uint16_t written_regs(const MInst& m) {
  std::uint16_t w = 0;
  for (int x : {m.d, m.d2, m.d3})
    if (x >= 0) w |= static_cast<std::uint16_t>(1u << x);
  for (int x : m.defs) w |= static_cast<std::uint16_t>(1u << x);
  for (const MInst& c : m.cop) w |= written_regs(c);
  return w;
}

}  // namespace

// --------------------------------------------------------------- compile
std::optional<MachineKernel> compile(const CheckedKernel& k, std::vector<Diagnostic>& diags, const CompileOptions& opt) {
  const std::size_t nf = k.funcs.size();
  // Callee-first allocation order (the call graph is acyclic, checked).
  std::vector<int> order;
  std::function<void(int)> post = [&](int f) {
    if (std::find(order.begin(), order.end(), f) != order.end()) return;
    for (int c : k.funcs[static_cast<std::size_t>(f)].callees) post(c);
    order.push_back(f);
  };
  post(0);
  std::string last_err;
  for (int attempt = 0; attempt < 2; ++attempt) {
    const bool pair = opt.multifunction && attempt == 0;
    Labels labels;
    std::vector<std::unique_ptr<Lowering>> lw;
    for (std::size_t f = 0; f < nf; ++f) {
      const std::string prefix =
          f == 0 ? k.abi.kernel : k.abi.kernel + "_" + k.funcs[f].fn->getName().str();
      lw.push_back(std::make_unique<Lowering>(k, k.funcs[f], diags, labels, prefix));
      lw.back()->btst = opt.contract >= 16;
      lw.back()->lower();
    }
    if (!diags.empty()) return std::nullopt;
    std::vector<FuncResult> res(nf);
    for (std::size_t f = 0; f < nf; ++f) res[f].entry_label = lw[f]->block_label.at(k.funcs[f].layout[0]);
    unsigned pairs = 0;
    bool ok = true;
    // IR-SUBSET-V13.md §3: spill words of this attempt (kernel and helpers
    // share the spill area; every spilled node has its own word).
    unsigned spill_words = 0, spill_rounds = 0;
    auto spill_one = [&](Lowering& L, Alloc& a, std::set<int>& temps) -> bool {
      const std::string pressure = "register pressure exceeds max_regs=" + std::to_string(k.abi.max_regs) +
                                   " at machine instruction " + std::to_string(a.fail_at);
      if (++spill_rounds > 20000) {
        last_err = pressure + "; the spill rewriting did not converge (IR-SUBSET-V13.md §3)";
        return false;
      }
      std::vector<int> cands = a.fail_cands;
      cands.push_back(a.fail_node);
      const auto groups = flag_groups(L.code);
      const auto depth = loop_depth(L.code);
      double best = -1.0;
      int best_root = -1;
      std::size_t best_first = 0;
      SpillNode best_node;
      for (int root : cands) {
        if (root < 0 || !a.occ.count(root)) continue;
        SpillNode S;
        for (int v = 0; v < a.nv; ++v)
          if (a.find(v) == root) S.members.insert(v);
        bool usable = !S.members.empty();
        for (int v : S.members)
          if (a.precolor.count(v) || temps.count(v)) usable = false;
        if (!usable || !spillable(L.code, groups, a.live_out, S)) continue;
        // Cost: references weighted by 10^loop depth (definitions of a
        // rematerialised node vanish); benefit: occupied instructions.
        double w = 0.0;
        for (std::size_t i = 0; i < L.code.size(); ++i) {
          bool hit = false;
          for (int v : a.uses[i]) hit = hit || S.members.count(v);
          if (!S.remat)
            for (int v : a.defs[i]) hit = hit || S.members.count(v);
          if (hit) {
            double p = 1.0;
            for (unsigned d = 0; d < std::min(depth[i], 4u); ++d) p *= 10.0;
            w += p;
          }
        }
        const auto& o = a.occ.at(root);
        std::size_t len = 0, first = o.size();
        for (std::size_t i = 0; i < o.size(); ++i)
          if (o[i]) { ++len; first = std::min(first, i); }
        double score = static_cast<double>(len) / std::max(w, 0.5);
        if (S.remat) score *= 2.0;
        if (score > best || (score == best && (first < best_first || (first == best_first && root < best_root)))) {
          best = score;
          best_root = root;
          best_first = first;
          best_node = S;
        }
      }
      if (best_root < 0) {
        last_err = pressure + " even with spilling: every value that blocks it is a spill temporary, a call operand or "
                   "result, a helper parameter, or a value defined right before a branch (IR-SUBSET-V13.md §3)";
        return false;
      }
      int word = -1;
      std::uint32_t addr = 0;
      if (!best_node.remat) {
        if (!k.abi.spill_len) {
          last_err = pressure + ": the values do not fit the register file, and the .abi declares no spill area "
                     "(add `spill <addr> <N>`, IR-SUBSET-V13.md §2)";
          return false;
        }
        word = static_cast<int>(spill_words++);
        addr = k.abi.spill_addr + static_cast<std::uint32_t>(word);
      }
      SpillCount c = spill_rewrite(L.code, L.next_vreg, best_node, addr, word, a.live_out, temps);
      if (!best_node.remat && c.loads == 0 && c.stores > 0) {
        // The node is never read (its only uses were copies inside the node,
        // e.g. an unused phi): the stores are dead, the word is not needed.
        std::erase_if(L.code, [&](const MInst& m) { return m.spill == 1 && m.spill_word == word; });
        c.stores = 0;
      }
      if (!best_node.remat && c.stores == 0 && c.loads == 0) --spill_words;  // nothing moved: the word is free again
      else if (!best_node.remat && (c.stores == 0 || c.loads == 0)) {
        last_err = "internal: spill word " + std::to_string(word) + " is only " + (c.stores ? "stored" : "loaded");
        return false;
      }
      for (const MInst& m : L.code) {
        if (m.op == MOp::fentry) L.params = m.defs;
        if (m.op == MOp::rts && !m.uses.empty()) L.ret_vreg = m.uses[0];
      }
      return true;
    };
    for (int fi : order) {
      const std::size_t f = static_cast<std::size_t>(fi);
      Lowering& L = *lw[f];
      std::vector<std::uint16_t> cls(static_cast<std::size_t>(L.next_vreg), kAll);
      if (pair) {
        Pairing p(L.code, cls);
        p.run();
        pairs += p.pairs;
      }
      std::uint16_t clob = 0;
      std::unique_ptr<Alloc> ap;
      std::set<int> temps;  // spill temporaries (never spilled again)
      for (;;) {
        cls.resize(static_cast<std::size_t>(L.next_vreg), kAll);
        ap = std::make_unique<Alloc>(L.code, L.next_vreg, k.abi.max_regs, fi != 0);
        Alloc& a = *ap;
        a.cls = cls;
        clob = 0;
        for (std::size_t i = 0; i < L.code.size(); ++i) {
          MInst& m = L.code[i];
          if (m.op != MOp::call) continue;
          const FuncResult& cr = res[static_cast<std::size_t>(m.callee)];
          for (std::size_t u = 0; u < m.uses.size(); ++u) a.precolor[m.uses[u]] = cr.param_color.at(u);
          a.precolor[m.defs.at(0)] = cr.ret_color;
          a.clobber[i] = cr.clobber;
          clob |= cr.clobber;
          m.label = cr.entry_label;
        }
        if (a.run()) break;
        last_err = a.err;
        // Without multifunction pairs first (the retry below); then spill
        // (IR-SUBSET-V13.md §3). A kernel that fits never gets here.
        if (pair && pairs > 0) { ok = false; break; }
        if (!spill_one(L, a, temps)) { ok = false; break; }
      }
      if (!ok) break;
      Alloc& a = *ap;
      FuncResult& r = res[f];
      for (int p : L.params) r.param_color.push_back(a.color.at(static_cast<std::size_t>(p)));
      if (L.ret_vreg >= 0) r.ret_color = a.color.at(static_cast<std::size_t>(L.ret_vreg));
      for (const MInst& m0 : L.code) {
        MInst m = map_regs(m0, a.color);
        if (m.op == MOp::copy) {
          if (m.d == m.a) continue;  // coalesced
          m.op = m.int_copy ? MOp::ipass : MOp::fpass;
          m.comment = "copy: " + m.comment;
        }
        clob |= written_regs(m);
        r.code.push_back(m);
      }
      for (int p : r.param_color) clob |= static_cast<std::uint16_t>(1u << p);
      r.clobber = clob;
    }
    if (!ok) {
      if (pair && pairs > 0) continue;  // retry without multifunction pairs
      diags.push_back({"error: " + last_err});
      return std::nullopt;
    }
    if (spill_words > k.abi.spill_len) {
      diags.push_back({"error: the kernel needs " + std::to_string(spill_words) + " spill words, but the .abi spill area has " +
                       std::to_string(k.abi.spill_len) + " (spill <addr> <N>, IR-SUBSET-V13.md §2)"});
      return std::nullopt;
    }

    // ---- assemble the functions: kernel first, then helpers.
    MachineKernel mk;
    mk.labels = labels.names;
    mk.pcrel = opt.pcrel;
    std::vector<MInst> code;
    for (std::size_t f = 0; f < nf; ++f) {
      MachineFunction mf;
      mf.name = f == 0 ? k.abi.kernel + "_sync" : mk.labels.at(static_cast<std::size_t>(res[f].entry_label));
      mf.first = static_cast<unsigned>(code.size());
      code.insert(code.end(), res[f].code.begin(), res[f].code.end());
      mf.end = static_cast<unsigned>(code.size());
      mk.funcs.push_back(mf);
    }
    auto insert_at = [&](std::size_t at, const MInst& m) { code.insert(code.begin() + static_cast<long>(at), m); };
    auto nop = [](const std::string& c) {
      MInst n;
      n.op = MOp::nop;
      n.comment = c;
      return n;
    };
    // ---- loop bodies: at least one instruction; an inner loop ends at least
    // three instructions before its outer loop's end (DOMAIN_V7 §2 nesting).
    for (std::size_t i = 0; i < code.size(); ++i) {
      if (code[i].op != MOp::loop_end) continue;
      const int id = code[i].label;
      std::size_t d = i;
      while (d-- > 0)
        if (code[d].op == MOp::do_loop && code[d].label == id) break;
      unsigned body = 0;
      std::size_t last_inner = d;
      bool inner = false;
      for (std::size_t t = d + 1; t < i; ++t) {
        if (!is_pseudo(code[t].op)) ++body;
        if (code[t].op == MOp::loop_end) { last_inner = t; inner = true; }
      }
      if (body == 0) {
        insert_at(i, nop("loop body padding (empty body)"));
        i = 0;  // rescan
        continue;
      }
      if (inner) {
        unsigned after = 0;
        for (std::size_t t = last_inner + 1; t < i; ++t)
          if (!is_pseudo(code[t].op)) ++after;
        if (after < 3) {
          insert_at(i, nop("nesting padding: the inner loop must end 3 instructions before the outer end (DOMAIN_V7)"));
          i = 0;
          continue;
        }
      }
    }
    // ---- IR-SUBSET-V16.md §2 (contract v0.17): RND32 for the kernel body.
    // DM(save) = MODE1; BIT SET MODE1 RND32; <settling-safe instruction> at the
    // entry; MODE1 = DM(save); <settling-safe instruction> in the exit block
    // after its last non-settling-safe op (every path passes the exit block,
    // the single exit). Both MODE1 writes and their settling instructions are
    // kept out of the delay slots and out of Type 9/11 folding.
    const bool rnd32 = needs_rnd32(code);
    if (opt.contract >= 17 && rnd32) {
      if (!k.abi.has_mode1save) {
        diags.push_back({"error: the kernel has RND32-dependent float ops; --contract 17 sets RND32 for the body and "
                         "needs a MODE1 save word: add `mode1save <DM address>` to the .abi (IR-SUBSET-V16.md §3)"});
        return std::nullopt;
      }
      auto seq = [&](MOp op, std::uint32_t imm, const std::string& c) {
        MInst m;
        m.op = op;
        m.imm = imm;
        m.comment = c;
        m.mode1_seq = true;
        return m;
      };
      const std::uint32_t sv = k.abi.mode1save;
      std::size_t p = 0;
      while (p < code.size() && is_pseudo(code[p].op)) ++p;
      insert_at(p, seq(MOp::mode1_save, sv, "save MODE1 (IR-SUBSET-V16.md §2)"));
      insert_at(p + 1, seq(MOp::bit_set_mode1, 0x00010000u, "RND32 = 1 for the body (K-1, DOMAIN_V17)"));
      if (opt.mode1_fault == 3) {
        MInst f;
        f.op = MOp::fmul;
        f.d = f.a = f.b = 0;
        f.comment = "fault 3";
        insert_at(p + 2, f);
      } else if (!settling_safe(code[p + 2])) {
        insert_at(p + 2, nop("settling: the new MODE1 counts from the next instruction (DOMAIN_V17 §3)"));
      }
      code[p + 2].mode1_seq = true;
      if (opt.mode1_fault != 3 && code[p + 2].op != MOp::nop)
        code[p + 2].comment += code[p + 2].comment.empty() ? "settling (DOMAIN_V17 §3)" : " (settling, DOMAIN_V17 §3)";
      std::size_t x = 0;
      while (code[x].op != MOp::exit) ++x;
      std::size_t s0 = x;
      while (s0 > 0 && !is_pseudo(code[s0 - 1].op) && !is_branch(code[s0 - 1].op) && code[s0 - 1].op != MOp::do_loop &&
             !code[s0 - 1].mode1_seq)
        --s0;
      std::size_t r = s0;
      for (std::size_t i = s0; i < x; ++i)
        if (!settling_safe(code[i])) r = i + 1;
      if (opt.mode1_fault == 4) {  // the restore (and a NOP) before the last RND32-dependent op of the kernel
        std::size_t f = x;
        while (f-- > p + 3)
          if (!is_pseudo(code[f].op) && rnd32_dependent(code[f])) break;
        insert_at(f, seq(MOp::mode1_restore, sv, "fault 4"));
        insert_at(f + 1, nop("fault 4"));
        code[f + 1].mode1_seq = true;
      }
      if (opt.mode1_fault != 1 && opt.mode1_fault != 4) {
        insert_at(r, seq(MOp::mode1_restore, sv, "restore MODE1 (IR-SUBSET-V16.md §2)"));
        ++x;
        if (opt.mode1_fault != 2) {
          if (r + 1 == x) {
            insert_at(r + 1, nop("settling: MODE1 restored from the next instruction (DOMAIN_V17 §3)"));
          } else {
            code[r + 1].comment += code[r + 1].comment.empty() ? "settling (DOMAIN_V17 §3)" : " (settling, DOMAIN_V17 §3)";
          }
          code[r + 1].mode1_seq = true;
        }
      }
    }
    // ---- exit: JUMP ret_sync (DB) with its two delay slots filled from the
    // end of the exit block (any non-branch instruction after the last label
    // may occupy a slot; slots execute in program order before the target,
    // contract v0.2 / UM 3-x delayed branch).
    {
      std::size_t x = 0;
      while (code[x].op != MOp::exit) ++x;
      std::vector<std::size_t> movable;
      std::size_t t = x;
      while (t-- > 0 && movable.size() < 2) {
        const MOp op = code[t].op;
        if (is_pseudo(op) || is_branch(op) || op == MOp::do_loop || code[t].mode1_seq) break;
        movable.push_back(t);
      }
      std::vector<MInst> slots;
      for (auto it = movable.rbegin(); it != movable.rend(); ++it) slots.push_back(code[*it]);
      const std::size_t start = movable.empty() ? x : movable.back();
      code.erase(code.begin() + static_cast<long>(start), code.begin() + static_cast<long>(x) + 1);
      MInst j;
      j.op = MOp::jump_db;
      j.comment = "exit to ret_sync; two delay slots follow";
      std::vector<MInst> seq{j};
      for (auto& s : slots) seq.push_back(s);
      while (seq.size() < 3) {
        seq.push_back(nop("unfilled delay slot"));
      }
      for (std::size_t s = 1; s < seq.size(); ++s) {
        if (seq[s].op == MOp::nop) continue;
        seq[s].comment = seq[s].comment.empty() ? "delay slot" : "delay slot: " + seq[s].comment;
      }
      code.insert(code.begin() + static_cast<long>(start), seq.begin(), seq.end());
    }
    // ---- Type 9/11 folding: a compute joins the adjacent branch
    // (DOMAIN_V6 §2). Before a jump/call/RTS the compute runs in parallel;
    // after a conditional jump it becomes the ELSE compute of the
    // fall-through path. Type 9 offsets must fit 6 bits, so folds whose
    // branch ends up out of range are dropped until the layout is stable.
    std::set<int> referenced;
    for (const MInst& m : code)
      if (m.op == MOp::jump || m.op == MOp::call) referenced.insert(m.label);
    std::map<int, std::size_t> label_at;
    auto index_labels = [&]() {
      label_at.clear();
      for (std::size_t i = 0; i < code.size(); ++i)
        if (code[i].op == MOp::label) label_at[code[i].label] = i;
    };
    auto layout = [&]() {
      mk.pm.assign(code.size(), 0);
      std::uint32_t pc = k.abi.code_base;
      for (std::size_t i = 0; i < code.size(); ++i) {
        mk.pm[i] = pc;
        if (!is_pseudo(code[i].op)) ++pc;
      }
      mk.size = pc - k.abi.code_base;
    };
    if (opt.short_branches) {
      struct Fold { std::size_t branch, compute; bool else_side; bool type9; };
      std::vector<Fold> folds;
      std::set<std::size_t> claimed;
      for (std::size_t i = 0; i < code.size(); ++i) {
        const MInst& b = code[i];
        const bool type9 = (b.op == MOp::jump || b.op == MOp::call) && opt.pcrel;
        if (!(type9 || b.op == MOp::rts)) continue;
        if (b.op == MOp::jump && b.cond != Cond::always) {
          std::size_t t = i + 1;
          while (t < code.size() && code[t].op == MOp::label && !referenced.count(code[t].label)) ++t;
          if (t < code.size() && foldable(code[t]) && !claimed.count(t)) {
            folds.push_back({i, t, true, true});
            claimed.insert(t);
          }
          continue;
        }
        if (b.cond != Cond::always || i == 0 || !foldable(code[i - 1]) || claimed.count(i - 1)) continue;
        folds.push_back({i, i - 1, false, type9});
        claimed.insert(i - 1);
      }
      const std::vector<MInst> unfolded = code;
      std::vector<bool> active(folds.size(), true);
      for (int round = 0; round <= static_cast<int>(folds.size()); ++round) {
        code.clear();
        std::vector<std::size_t> where(folds.size(), 0);
        std::map<std::size_t, std::size_t> fold_of_branch;
        std::set<std::size_t> skip;
        for (std::size_t f = 0; f < folds.size(); ++f)
          if (active[f]) { fold_of_branch[folds[f].branch] = f; skip.insert(folds[f].compute); }
        for (std::size_t i = 0; i < unfolded.size(); ++i) {
          if (skip.count(i)) continue;
          MInst m = unfolded[i];
          auto it = fold_of_branch.find(i);
          if (it != fold_of_branch.end()) {
            m.cop.push_back(unfolded[folds[it->second].compute]);
            m.else_compute = folds[it->second].else_side;
            where[it->second] = code.size();
          }
          code.push_back(m);
        }
        layout();
        index_labels();
        bool dropped = false;
        for (std::size_t f = 0; f < folds.size(); ++f) {
          if (!active[f] || !folds[f].type9) continue;
          const std::size_t i = where[f];
          const std::int64_t rel =
              static_cast<std::int64_t>(mk.pm[label_at.at(code[i].label)]) - static_cast<std::int64_t>(mk.pm[i]);
          if (rel < -32 || rel > 31) { active[f] = false; dropped = true; }
        }
        if (!dropped) break;
      }
    }
    layout();
    index_labels();
    // ---- statistics
    for (const MInst& m : code) {
      if (m.op == MOp::nop) ++mk.nops;
      if (m.spill == 1) ++mk.spills;
      if (m.spill == 2) ++mk.reloads;
      if (m.spill == 3) ++mk.remats;
    }
    mk.spill_words = spill_words;
    mk.body_len = mk.size - 1 - mk.nops;
    unsigned high = 0;
    std::function<void(const MInst&)> regs = [&](const MInst& m) {
      for (int x : {m.d, m.a, m.b, m.d2, m.d3, m.a2, m.b2})
        if (x >= 0) high = std::max(high, static_cast<unsigned>(x) + 1);
      for (int x : m.uses) high = std::max(high, static_cast<unsigned>(x) + 1);
      for (int x : m.defs) high = std::max(high, static_cast<unsigned>(x) + 1);
      for (const MInst& c : m.cop) regs(c);
    };
    for (const MInst& m : code) regs(m);
    mk.regs_used = high;
    // function ranges in the final code
    for (std::size_t f = 0; f < mk.funcs.size(); ++f) {
      mk.funcs[f].first = 0;
      for (std::size_t i = 0; f > 0 && i < code.size(); ++i)
        if (code[i].op == MOp::label && mk.labels[static_cast<std::size_t>(code[i].label)] == mk.funcs[f].name) {
          mk.funcs[f].first = static_cast<unsigned>(i);
          break;
        }
    }
    for (std::size_t f = 0; f < mk.funcs.size(); ++f)
      mk.funcs[f].end = f + 1 < mk.funcs.size() ? mk.funcs[f + 1].first : static_cast<unsigned>(code.size());
    // IR-SUBSET-V14.md §3: SZ is read only right after its BTST, and only
    // when contract v0.16 was asked for. A violation is a compiler bug.
    {
      bool sz = false;
      for (const MInst& m : code) sz = sz || reads_sz(m) || m.op == MOp::sh_btst;
      if (sz && opt.contract < 16) {
        diags.push_back({"error: internal: a BTST or SZ condition without --contract 16 (IR-SUBSET-V14.md §3)"});
        return std::nullopt;
      }
      if (auto v = sz_rule_violation(code)) {
        diags.push_back({"error: internal: the SZ rule is broken: " + *v + " (IR-SUBSET-V14.md §3)"});
        return std::nullopt;
      }
    }
    // IR-SUBSET-V16.md §2: the MODE1 sequence exactly when contract v0.17 and
    // RND32-dependent ops; every path follows the MODE1 rule. A violation is a
    // compiler bug.
    {
      bool m1 = false;
      for (const MInst& m : code) m1 = m1 || is_mode1_op(m.op);
      if (m1 != (opt.contract >= 17 && rnd32)) {
        diags.push_back({"error: internal: the MODE1 sequence is " + std::string(m1 ? "present" : "missing") +
                         " (IR-SUBSET-V16.md §2)"});
        return std::nullopt;
      }
      if (auto v = mode1_rule_violation(code, mk.funcs)) {
        diags.push_back({"error: internal: the MODE1 rule is broken: " + *v + " (IR-SUBSET-V16.md §2)"});
        return std::nullopt;
      }
    }
    if (auto v = async_rule_violation(code, k.abi)) {  // IR-SUBSET-V17.md §2
      diags.push_back({"error: internal: the async_in rule is broken: " + *v + " (IR-SUBSET-V17.md §2)"});
      return std::nullopt;
    }
    mk.code = std::move(code);
    return mk;
  }
  diags.push_back({"error: " + last_err});
  return std::nullopt;
}

std::optional<std::string> async_rule_violation(const std::vector<MInst>& code, const Abi& abi) {
  for (const Slot& s : abi.slots) {
    if (s.kind != SlotKind::async_in) continue;
    unsigned loads = 0;
    int depth = 0;
    for (std::size_t i = 0; i < code.size(); ++i) {
      const MInst& m = code[i];
      if (m.op == MOp::do_loop) ++depth;
      if (m.op == MOp::loop_end) --depth;
      const bool addr = m.op == MOp::load_abs || m.op == MOp::load_sync || m.op == MOp::store_abs ||
                        m.op == MOp::store_sync || m.op == MOp::dag_load || m.op == MOp::dag_store;
      if (!addr || m.imm != s.addr) continue;
      const std::string at = "instruction " + std::to_string(i) + ": async_in '" + s.name + "' ";
      if (m.op != MOp::load_abs) return at + "is accessed by another form than a Type 14 load";
      if (m.cond != Cond::always) return at + "is loaded under a condition";
      if (depth > 0) return at + "is loaded inside a DO loop (more than once per sample)";
      if (++loads > 1) return at + "is loaded a second time (one load per sample)";
    }
  }
  return std::nullopt;
}

// --------------------------------------------------------------- emission
static std::string compute_text(const MInst& m) {
  auto R = [](int r) { return "R" + std::to_string(r); };
  auto F = [](int r) { return "F" + std::to_string(r); };
  switch (m.op) {
    case MOp::fadd: return F(m.d) + " = " + F(m.a) + " + " + F(m.b);
    case MOp::fsub: return F(m.d) + " = " + F(m.a) + " - " + F(m.b);
    case MOp::fmul: return F(m.d) + " = " + F(m.a) + " * " + F(m.b);
    case MOp::iadd: return R(m.d) + " = " + R(m.a) + " + " + R(m.b);
    case MOp::mul_ssfr: return R(m.d) + " = " + R(m.a) + " * " + R(m.b) + " (SSFR)";
    case MOp::fpass: return F(m.d) + " = PASS " + F(m.a);
    case MOp::fcomp: return "COMP(" + F(m.a) + ", " + F(m.b) + ")";
    case MOp::mf_mul_add: return F(m.d) + " = " + F(m.a) + " * " + F(m.b) + ", " + F(m.d2) + " = " + F(m.a2) + " + " + F(m.b2);
    case MOp::mf_mul_sub: return F(m.d) + " = " + F(m.a) + " * " + F(m.b) + ", " + F(m.d2) + " = " + F(m.a2) + " - " + F(m.b2);
    case MOp::addsub: return F(m.d2) + " = " + F(m.a2) + " + " + F(m.b2) + ", " + F(m.d3) + " = " + F(m.a2) + " - " + F(m.b2);
    case MOp::mf_mul_addsub:
      return F(m.d) + " = " + F(m.a) + " * " + F(m.b) + ", " + F(m.d2) + " = " + F(m.a2) + " + " + F(m.b2) + ", " + F(m.d3) +
             " = " + F(m.a2) + " - " + F(m.b2);
    // contract v0.8 (syntax as TR Tables B-1/B-2, accepted by asm21k)
    case MOp::isub: return R(m.d) + " = " + R(m.a) + " - " + R(m.b);
    case MOp::iadd_ci: return R(m.d) + " = " + R(m.a) + " + " + R(m.b) + " + CI";
    case MOp::isub_ci: return R(m.d) + " = " + R(m.a) + " - " + R(m.b) + " + CI - 1";
    case MOp::icomp: return "COMP(" + R(m.a) + ", " + R(m.b) + ")";
    case MOp::ipass: return R(m.d) + " = PASS " + R(m.a);
    case MOp::iand: return R(m.d) + " = " + R(m.a) + " AND " + R(m.b);
    case MOp::ior: return R(m.d) + " = " + R(m.a) + " OR " + R(m.b);
    case MOp::ixor: return R(m.d) + " = " + R(m.a) + " XOR " + R(m.b);
    case MOp::inot: return R(m.d) + " = NOT " + R(m.a);
    case MOp::imin: return R(m.d) + " = MIN(" + R(m.a) + ", " + R(m.b) + ")";
    case MOp::imax: return R(m.d) + " = MAX(" + R(m.a) + ", " + R(m.b) + ")";
    case MOp::iclip: return R(m.d) + " = CLIP " + R(m.a) + " BY " + R(m.b);
    case MOp::fneg: return F(m.d) + " = -" + F(m.a);
    case MOp::fabs: return F(m.d) + " = ABS " + F(m.a);
    case MOp::fmin: return F(m.d) + " = MIN(" + F(m.a) + ", " + F(m.b) + ")";
    case MOp::fmax: return F(m.d) + " = MAX(" + F(m.a) + ", " + F(m.b) + ")";
    case MOp::fix: return R(m.d) + " = FIX " + F(m.a);
    case MOp::fix_by: return R(m.d) + " = FIX " + F(m.a) + " BY " + R(m.b);
    case MOp::trunc: return R(m.d) + " = TRUNC " + F(m.a);
    case MOp::trunc_by: return R(m.d) + " = TRUNC " + F(m.a) + " BY " + R(m.b);
    case MOp::ffloat: return F(m.d) + " = FLOAT " + R(m.a);
    case MOp::ffloat_by: return F(m.d) + " = FLOAT " + R(m.a) + " BY " + R(m.b);
    default: break;
  }
  if (is_v10_op(m.op)) {  // contract v0.10 (TR Table B-6 syntax, accepted by asm21k and lab-asm)
    const char* name = "?";
    switch (m.op) {
      case MOp::sh_lshift: case MOp::sh_or_lshift: name = "LSHIFT"; break;
      case MOp::sh_ashift: case MOp::sh_or_ashift: name = "ASHIFT"; break;
      case MOp::sh_rot: name = "ROT"; break;
      case MOp::sh_bset: name = "BSET"; break;
      case MOp::sh_bclr: name = "BCLR"; break;
      case MOp::sh_btgl: name = "BTGL"; break;
      case MOp::sh_fext: case MOp::sh_fext_se: name = "FEXT"; break;
      case MOp::sh_btst: name = "BTST"; break;
      default: name = "FDEP"; break;
    }
    std::string by;
    if (m.b >= 0) by = R(m.b);
    else if (is_v10_field(m.op)) by = std::to_string(m.imm & 0x3fu) + ":" + std::to_string(m.imm >> 6 & 0x3fu);
    else by = std::to_string(static_cast<std::int32_t>(static_cast<std::int8_t>(m.imm & 0xffu)));
    if (m.op == MOp::sh_btst) return std::string("BTST ") + R(m.a) + " BY " + by;  // no destination (TR B-73)
    return R(m.d) + " = " + (is_v10_or(m.op) ? R(m.d) + " OR " : std::string()) + name + " " + R(m.a) + " BY " + by +
           (m.op == MOp::sh_fext_se ? " (SE)" : "");
  }
  return "?";
}

static std::string priv_text(std::int64_t off) {
  return off == 0 ? std::string("_priv") : "_priv + " + std::to_string(off);
}

// --module: the symbolic operand of every slot address (MODULE-PACKAGING.md §2).
// G4-A4 (§9): a param that the absolute emission loads straight into a DAG
// register is read through a dead data register and a private scratch word.
struct ModRoute {
  int rk = -1;             // the dead data register Rk
  std::uint32_t off = 0;   // scratch word: _priv + off
  std::string param;       // the param's .abi name
};
struct ModCtx {
  const Abi* abi = nullptr;
  ModuleLayout lay;
  std::map<std::size_t, ModRoute> routes;  // code index of the routed dag_load
  std::string at(std::uint32_t a) const { return module_operand(*abi, lay, a)->text; }
  bool pad(std::uint32_t a) const {
    auto o = module_operand(*abi, lay, a);
    return o && o->kind == SlotKind::param;
  }
};

static std::string inst_text_impl(const MInst& m, const MachineKernel& mk, const ModCtx* mc) {
  auto A = [&](std::uint32_t a) { return mc ? mc->at(a) : hexaddr(a); };
  auto R = [](int r) { return "R" + std::to_string(r); };
  auto F = [](int r) { return "F" + std::to_string(r); };
  auto lbl = [&](int id) { return mk.labels.at(static_cast<std::size_t>(id)); };
  auto with_cop = [&](std::string t) {
    if (!m.cop.empty()) t += std::string(", ") + (m.else_compute ? "ELSE " : "") + compute_text(m.cop[0]);
    return t + ";";
  };
  const std::string ifc = m.cond == Cond::always ? "" : std::string("IF ") + cond_name(m.cond) + " ";
  switch (m.op) {
    case MOp::load_sync: return R(m.d) + " = DM(" + A(m.imm) + ", I7);";
    case MOp::store_sync: return "DM(" + A(m.imm) + ", I7) = " + R(m.a) + ";";
    case MOp::load_abs:  // --module: a scalar param is a sync input pad (HYP-P1), Type 15 with I7
      return R(m.d) + " = DM(" + A(m.imm) + (mc && mc->pad(m.imm) ? ", I7);" : ");");
    case MOp::store_abs: return "DM(" + A(m.imm) + ") = " + R(m.a) + ";";
    case MOp::load_imm: return R(m.d) + " = " + hex32(m.imm) + ";";
    case MOp::cond_fpass: return std::string("IF ") + cond_name(m.cond) + " " + F(m.d) + " = PASS " + F(m.a) + ";";
    case MOp::jump_db: return "JUMP ret_sync (DB);";
    case MOp::nop: return "NOP;";
    case MOp::jump: return with_cop(ifc + (mk.pcrel ? "JUMP (PC, " + lbl(m.label) + ")" : "JUMP " + lbl(m.label)));
    case MOp::call: return with_cop(ifc + (mk.pcrel ? "CALL (PC, " + lbl(m.label) + ")" : "CALL " + lbl(m.label)));
    case MOp::rts: return with_cop(ifc + "RTS");
    case MOp::do_loop:
      return "LCNTR = " + (m.count_reg ? R(m.a) : std::to_string(m.imm)) + ", DO " +
             mk.labels.at(static_cast<std::size_t>(m.label) + 0) + " UNTIL LCE;";
    case MOp::label: case MOp::loop_end: case MOp::fentry: case MOp::exit: case MOp::copy: return "";
    // contract v0.9 (DOMAIN_V9 §6 spellings)
    case MOp::load_pre: return R(m.d) + " = DM(" + hexaddr(m.imm) + ", I" + std::to_string(m.ireg) + ");";
    case MOp::store_pre: return "DM(" + hexaddr(m.imm) + ", I" + std::to_string(m.ireg) + ") = " + R(m.a) + ";";
    case MOp::load_mpre: return R(m.d) + " = DM(M" + std::to_string(m.mreg) + ", I" + std::to_string(m.ireg) + ");";
    case MOp::store_mpre: return "DM(M" + std::to_string(m.mreg) + ", I" + std::to_string(m.ireg) + ") = " + R(m.a) + ";";
    case MOp::load_post: return R(m.d) + " = DM(I" + std::to_string(m.ireg) + ", M" + std::to_string(m.mreg) + ");";
    case MOp::store_post: return "DM(I" + std::to_string(m.ireg) + ", M" + std::to_string(m.mreg) + ") = " + R(m.a) + ";";
    case MOp::load_post6:
      return R(m.d) + " = DM(I" + std::to_string(m.ireg) + ", " + std::to_string(static_cast<std::int32_t>(m.imm)) + ");";
    case MOp::store_post6:
      return "DM(I" + std::to_string(m.ireg) + ", " + std::to_string(static_cast<std::int32_t>(m.imm)) + ") = " + R(m.a) + ";";
    case MOp::dag_imm: {
      const std::string r = std::string(1, m.dag) + std::to_string(m.ireg);
      if (m.dag == 'M') return r + " = " + std::to_string(static_cast<std::int32_t>(m.imm)) + ";";
      if (m.dag == 'L') return r + " = " + std::to_string(m.imm) + ";";
      return r + " = " + A(m.imm) + ";";  // I or B: an address
    }
    case MOp::dag_load: return std::string(1, m.dag) + std::to_string(m.ireg) + " = DM(" + A(m.imm) + ");";
    case MOp::dag_store: return "DM(" + A(m.imm) + ") = " + std::string(1, m.dag) + std::to_string(m.ireg) + ";";
    case MOp::mode1_save: return "DM(" + A(m.imm) + ") = MODE1;";
    case MOp::mode1_restore: return "MODE1 = DM(" + A(m.imm) + ");";
    case MOp::bit_set_mode1: return "BIT SET MODE1 " + hex32(m.imm) + ";";
    default: return (is_v8_op(m.op) ? ifc : std::string()) + compute_text(m) + ";";
  }
}

std::string inst_text(const MInst& m, const MachineKernel& mk) { return inst_text_impl(m, mk, nullptr); }

static const char* type_of(const MInst& m, bool pcrel, const ModCtx* mc = nullptr) {
  switch (m.op) {
    case MOp::load_sync: case MOp::store_sync: return "T15";
    case MOp::load_abs: return mc && mc->pad(m.imm) ? "T15" : "T14";
    case MOp::store_abs: return "T14";
    case MOp::load_imm: return "T17";
    case MOp::jump_db: return "T8";
    case MOp::jump: case MOp::call: return pcrel && !m.cop.empty() ? "T9" : "T8";
    case MOp::rts: return "T11";
    case MOp::do_loop: return "T12";
    case MOp::nop: return "T21";
    case MOp::load_pre: case MOp::store_pre: return "T15";
    case MOp::load_post: case MOp::store_post: case MOp::load_mpre: case MOp::store_mpre: return "T3";
    case MOp::load_post6: case MOp::store_post6: return "T4";
    case MOp::dag_imm: return "T17";
    case MOp::dag_load: case MOp::dag_store: return "T14";
    case MOp::mode1_save: case MOp::mode1_restore: return "T14";
    case MOp::bit_set_mode1: return "T18";
    default: return is_v10_op(m.op) && m.b < 0 ? "T6" : "T2";
  }
}

// IR-SUBSET-V13.md §3: the spill code counts (only for a kernel that spills).
static void spill_note(std::ostringstream& o, const MachineKernel& mk) {
  o << " * Spill code (IR-SUBSET-V13.md section 3): " << mk.spills << " spill stores, " << mk.reloads << " reloads (Type 14), "
    << mk.remats << " rematerialised constants (Type 17).\n";
}

// Header lines shared by the absolute and the --module emission.
// extra: instructions added by G4-A4 param routing (--module only; 0 otherwise).
static void header_trailer(std::ostringstream& o, const CheckedKernel& k, const MachineKernel& mk, unsigned extra = 0) {
  if (k.uses_dag)
    o << " * DAG1 (contract v0.9, experimental/llvm-sharc/IR-SUBSET-V9.md): I0-I6 and M0-M7 allocated, I7 is\n"
      << " * never postmodified; every B, L, I and M is set explicitly; circular L restored to 0 at exit.\n";
  if (uses_v16(mk))
    o << " * Shifter (contract v0.10, experimental/llvm-sharc/IR-SUBSET-V10.md): register shift counts are\n"
      << " * checked to 0..31 on the machine (unsupported_number otherwise). Bit tests (contract v0.16,\n"
      << " * experimental/llvm-sharc/IR-SUBSET-V14.md): each IF SZ / IF NOT SZ directly follows its BTST,\n"
      << " * no other SZ writer between them, no SV reader; assemble with lab-asm --contract 16.\n";
  else if (uses_v10(mk))
    o << " * Shifter (contract v0.10, experimental/llvm-sharc/IR-SUBSET-V10.md): no SV/SZ reader; register\n"
      << " * shift counts are checked to 0..31 on the machine (unsupported_number otherwise).\n";
  if (uses_v17(mk))
    o << " * MODE1 (contract v0.17, experimental/llvm-sharc/IR-SUBSET-V16.md): MODE1 is saved to the mode1save\n"
      << " * word, RND32 is set for the body (K-1 holds there) and MODE1 is restored before the exit, each MODE1\n"
      << " * write followed by a settling-safe instruction (DOMAIN_V17 section 3); assemble with lab-asm --contract 17.\n";
  o << " * Instructions: " << mk.size + extra << " (body " << mk.body_len + extra << ", jump 1, nop " << mk.nops
    << "); registers R0-R" << (mk.regs_used ? mk.regs_used - 1 : 0);
  if (k.uses_cfg)
    o << "; cycles depend on the path and trip counts\n * (contract v0.4-v0.7 forms: branches, loops or calls; see experimental/llvm-sharc/IR-SUBSET-V7.md)\n */\n";
  else
    o << "; cycle estimate " << mk.size + extra << " (HYP: one cycle each, internal memory, no stalls)\n */\n";
}

// The body: labels and instructions (mc: --module operands).
static void emit_body(std::ostringstream& o, const MachineKernel& mk, const ModCtx* mc) {
  // Labels that are referenced, and DO end labels before each loop's last instruction.
  std::set<int> referenced;
  std::map<std::size_t, std::vector<int>> end_label_before;
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    const MInst& m = mk.code[i];
    if (m.op == MOp::jump || m.op == MOp::call) referenced.insert(m.label);
    if (m.op == MOp::loop_end) {
      std::size_t t = i;
      while (t-- > 0 && is_pseudo(mk.code[t].op)) {}
      end_label_before[t].push_back(m.label);
    }
  }
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    const MInst& m = mk.code[i];
    if (m.op == MOp::label) {
      const std::string& ln = mk.labels.at(static_cast<std::size_t>(m.label));
      bool entry = false;
      for (std::size_t f = 1; f < mk.funcs.size(); ++f) entry |= mk.funcs[f].name == ln;
      if (referenced.count(m.label) || entry) o << ln << ":\n";
      continue;
    }
    if (is_pseudo(m.op)) continue;
    for (int id : end_label_before[i]) o << mk.labels.at(static_cast<std::size_t>(id)) << ":\n";
    auto put = [&](const std::string& text, const std::string& comment) {
      std::string t = "        " + text;
      if (t.size() < 44) t.append(44 - t.size(), ' ');
      o << t << "/* " << comment << " */\n";
    };
    const std::string tc = std::string(type_of(m, mk.pcrel, mc)) + (m.comment.empty() ? "" : " " + m.comment);
    auto route = mc ? mc->routes.find(i) : std::map<std::size_t, ModRoute>::const_iterator{};
    if (mc && route != mc->routes.end()) {  // G4-A4: Rk = DM(input<i>, I7); DM(_priv + s) = Rk; <dag> = DM(_priv + s);
      const ModRoute& r = route->second;
      const std::string rk = "R" + std::to_string(r.rk), scratch = priv_text(r.off);
      const std::string dag = std::string(1, m.dag) + std::to_string(m.ireg);
      put(rk + " = DM(" + mc->at(m.imm) + ", I7);",
          "T15 G4-A4: param " + r.param + " (sync pad) into the dead data register " + rk + " for " + dag);
      put("DM(" + scratch + ") = " + rk + ";", "T14 G4-A4: param " + r.param + " to its scratch word");
      put(dag + " = DM(" + scratch + ");", tc);
      continue;
    }
    put(inst_text_impl(m, mk, mc), tc);
  }
  o << ".ENDSEG;\n";
}

std::string emit_asm(const CheckedKernel& k, const MachineKernel& mk) {
  std::ostringstream o;
  const std::string& name = k.abi.kernel;
  o << "/* Generated by sharc-kc (SHARC Lab A8, LLVM " << LLVM_VERSION_STRING << "): EXPERIMENTAL.\n"
    << " * Kernel " << name << ": sync-module body (integration/kernels/GAIN.md conventions).\n"
    << " * Not assembled and not run on hardware. Semantics are exact only inside the\n"
    << " * numeric domain of research/llvm/IR-SUBSET.md section 5, under assumptions K-1..K-4\n"
    << " * (MODE1 RND32=1 TRUNC=0 ALUSAT=0, I7 = wclk&1, L7 = 0, absolute slot addresses).\n"
    << " * Slots (research/llvm/MEMORY-MODEL.md):\n";
  for (auto& s : k.abi.slots) {
    const bool pair = s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out;
    o << " *   arg " << s.arg << "  " << s.name << "  " << kind_name(s.kind) << "  " << (s.midi ? "midi" : scalar_name(s.type)) << "  DM "
      << hexaddr(s.addr);
    if (is_array(s.kind))
      o << ".." << hexaddr(s.addr + s.len - 1) << " (" << s.len << " words)\n";
    else if (s.kind == SlotKind::circ)
      o << ".." << hexaddr(s.addr + s.len - 1) << " (circular, L = " << s.len << "; saved index pointer at DM "
        << hexaddr(s.ptr) << ", B <= p < B + L)\n";
    else
      o << (pair ? " (+I7, double-buffered pair)"
                 : s.kind == SlotKind::async_in ? " (single word, async: loaded once per sample, IR-SUBSET-V17.md)"
                                                : " (single word)")
        << "\n";
  }
  if (mk.spills || mk.reloads || mk.remats) {
    o << " * Spill area (experimental/llvm-sharc/IR-SUBSET-V13.md section 2): DM " << hexaddr(k.abi.spill_addr) << ".."
      << hexaddr(k.abi.spill_addr + k.abi.spill_len - 1) << " (" << k.abi.spill_len << " words), " << mk.spill_words
      << " used.\n";
    spill_note(o, mk);
  }
  if (k.local_words) {
    o << " * Local area (experimental/llvm-sharc/IR-SUBSET-V15.md section 3): DM " << hexaddr(k.abi.local_addr) << ".."
      << hexaddr(k.abi.local_addr + k.abi.local_len - 1) << " (" << k.abi.local_len << " words), " << k.local_words
      << " used; every local word is written before it is read in each sample (not state):\n";
    for (const LocalArray& l : k.locals)
      o << " *   local " << l.name << "  DM " << hexaddr(k.abi.local_addr + l.off) << ".."
        << hexaddr(k.abi.local_addr + l.off + l.len - 1) << "  " << scalar_name(l.type) << "\n";
    if (k.local_xfer >= 0)
      o << " *   index transfer word DM " << hexaddr(k.abi.local_addr + static_cast<std::uint32_t>(k.local_xfer))
        << " (DM(xfer) = Rx; Mm = DM(xfer); DM(Mm, Ia) with Ia = the array base)\n";
  }
  header_trailer(o, k, mk);
  o << ".SEGMENT /PM seg_sync;\n.EXTERN ret_sync;\n.GLOBAL " << name << "_sync;\n" << name << "_sync:\n";
  emit_body(o, mk, nullptr);
  return o.str();
}

// ------------------------------------------------------------ --module (D-031)
ModuleLayout module_layout(const Abi& abi) {
  ModuleLayout l;
  l.priv_off.assign(abi.slots.size(), -1);
  l.pad_of.assign(abi.slots.size(), -1);
  l.out_of.assign(abi.slots.size(), -1);
  for (const Slot& s : abi.slots) {
    switch (s.kind) {
      case SlotKind::sync_in:
      case SlotKind::param:
      case SlotKind::async_in:  // IR-SUBSET-V17.md §3: an async input pad, numbered with the other inputs
        l.pad_of[s.arg] = static_cast<int>(l.pads.size());
        l.pads.push_back(s.arg);
        break;
      case SlotKind::sync_out:
        l.out_of[s.arg] = static_cast<int>(l.outs.size());
        l.outs.push_back(s.arg);
        break;
      case SlotKind::state:
      case SlotKind::state_array:
      case SlotKind::param_array:
      case SlotKind::circ:
        l.priv_off[s.arg] = l.priv_size;
        l.priv_size += s.kind == SlotKind::state ? 1u : s.kind == SlotKind::circ ? s.len + 1u : s.len;
        break;
    }
  }
  l.spill_off = l.priv_size;
  return l;
}

std::optional<ModuleOperand> module_operand(const Abi& abi, const ModuleLayout& lay, std::uint32_t a) {
  if (abi.has_mode1save && a == abi.mode1save) {
    ModuleOperand o;  // IR-SUBSET-V16.md §3: the MODE1 save word, a private word after the spill words
    o.kind = SlotKind::state;
    o.mode1 = true;
    o.text = priv_text(lay.mode1_off);
    return o;
  }
  if (abi.local_len && a >= abi.local_addr && std::uint64_t{a} < std::uint64_t{abi.local_addr} + abi.local_len) {
    ModuleOperand o;  // IR-SUBSET-V15.md §3: a local word is a private word after the spill words
    o.kind = SlotKind::state;
    o.local = true;
    o.text = priv_text(std::int64_t{lay.local_off} + (a - abi.local_addr));
    return o;
  }
  if (abi.spill_len && a >= abi.spill_addr && std::uint64_t{a} < std::uint64_t{abi.spill_addr} + abi.spill_len) {
    ModuleOperand o;  // IR-SUBSET-V13.md §4: a spill word is a private word after the layout and the scratch words
    o.kind = SlotKind::state;
    o.spill = true;
    o.text = priv_text(std::int64_t{lay.spill_off} + (a - abi.spill_addr));
    return o;
  }
  for (const Slot& s : abi.slots) {
    ModuleOperand o;
    o.kind = s.kind;
    o.arg = s.arg;
    if (lay.pad_of[s.arg] >= 0 && a == s.addr) {
      o.text = "input" + std::to_string(lay.pad_of[s.arg]);
      o.pair = s.kind != SlotKind::async_in;  // a param is a sync input pad (HYP-P1); async_in is one word
      return o;
    }
    if (lay.out_of[s.arg] >= 0 && a == s.addr) {
      o.text = "_out" + std::to_string(lay.out_of[s.arg]);
      o.pair = true;
      return o;
    }
    const std::int64_t off = lay.priv_off[s.arg];
    if (off < 0) continue;
    if (a >= s.addr && std::uint64_t{a} < std::uint64_t{s.addr} + s.len) {
      o.text = priv_text(off + (a - s.addr));
      return o;
    }
    if (s.kind == SlotKind::circ && a == s.ptr) {
      o.text = priv_text(off + s.len);
      return o;
    }
  }
  return std::nullopt;
}

std::optional<std::string> emit_module_asm(const CheckedKernel& k, const MachineKernel& mk, std::string& why) {
  ModCtx mc;
  mc.abi = &k.abi;
  mc.lay = module_layout(k.abi);
  const Abi& abi = k.abi;
  // Every slot address must have a relocatable operand of the form §2 allows.
  std::set<std::string> used;
  std::set<unsigned> routed_args;
  for (const MInst& m : mk.code) {
    if (is_pseudo(m.op)) continue;
    const bool addr = m.op == MOp::load_sync || m.op == MOp::store_sync || m.op == MOp::load_abs ||
                      m.op == MOp::store_abs || m.op == MOp::dag_load || m.op == MOp::dag_store ||
                      (m.op == MOp::dag_imm && (m.dag == 'I' || m.dag == 'B')) || m.op == MOp::mode1_save ||
                      m.op == MOp::mode1_restore;
    if (!addr) continue;
    const std::string text = inst_text(m, mk);
    auto op = module_operand(abi, mc.lay, m.imm);
    if (!op) {
      why = "`" + text + "`: address " + hexaddr(m.imm) + " lies in no .abi slot, so it has no relocatable operand";
      return std::nullopt;
    }
    const bool sync = m.op == MOp::load_sync || m.op == MOp::store_sync;
    if (op->mode1 != (m.op == MOp::mode1_save || m.op == MOp::mode1_restore)) {
      why = "`" + text + "`: the MODE1 save word is accessed by another form than DM(save) = MODE1 / MODE1 = DM(save) "
            "(IR-SUBSET-V16.md §3)";
      return std::nullopt;
    }
    if (op->mode1) {
      used.insert("_priv");
      continue;
    }
    if (op->spill && m.op != MOp::load_abs && m.op != MOp::store_abs) {
      why = "`" + text + "`: a spill word is accessed by a form other than Type 14 (IR-SUBSET-V13.md §4)";
      return std::nullopt;
    }
    if (sync != (op->pair && op->kind != SlotKind::param)) {
      why = "`" + text + "`: unexpected access to slot '" + abi.slots[op->arg].name + "' (" + kind_name(op->kind) + ")";
      return std::nullopt;
    }
    if (op->kind == SlotKind::param && m.op == MOp::dag_load) {
      // G4-A4 (§9): read through a dead data register and a scratch word.
      ModRoute r;
      r.param = abi.slots[op->arg].name;
      if (routed_args.count(op->arg)) {  // one Type 14 store and one Type 14 load per scratch word
        why = "G4-A4: param '" + r.param + "' is loaded into a DAG register more than once; its scratch word takes one "
              "store and one load";
        return std::nullopt;
      }
      mc.routes[static_cast<std::size_t>(&m - mk.code.data())] = r;
      routed_args.insert(op->arg);
      used.insert("_priv");
    } else if (op->kind == SlotKind::async_in && m.op != MOp::load_abs) {
      why = "`" + text + "`: async_in '" + abi.slots[op->arg].name + "' is read only as Type 14 Rn = DM(input<i>) " +
            "(IR-SUBSET-V17.md §3)";
      return std::nullopt;
    } else if (op->kind == SlotKind::param && m.op != MOp::load_abs) {
      why = "`" + text + "`: param '" + abi.slots[op->arg].name + "' is a sync input pad (HYP-P1) and must be read as " +
            "Type 15 with I7, but it is not a load";
      return std::nullopt;
    }
    used.insert(op->text.substr(0, op->text.find(' ')));
  }
  // G4-A4: scratch words after the §2 layout, one per routed param, in .abi order.
  std::map<unsigned, std::uint32_t> scratch_of;
  for (const Slot& s : abi.slots)
    if (routed_args.count(s.arg)) scratch_of[s.arg] = mc.lay.priv_size + static_cast<std::uint32_t>(scratch_of.size());
  mc.lay.spill_off = mc.lay.priv_size + static_cast<std::uint32_t>(scratch_of.size());  // IR-SUBSET-V13.md §4
  const std::uint32_t m1 = uses_v17(mk) ? 1u : 0u;                                       // IR-SUBSET-V16.md §3
  mc.lay.mode1_off = mc.lay.spill_off + mk.spill_words;
  mc.lay.local_off = mc.lay.mode1_off + m1;                                              // IR-SUBSET-V15.md §3
  if (!mc.routes.empty()) {
    // Straight-line code only: the routing adds two words per site, which moves
    // branch targets, loop ends and the short (Type 9, +-32) branch range.
    for (const MInst& m : mk.code)
      if (m.op == MOp::jump || m.op == MOp::call || m.op == MOp::rts || m.op == MOp::do_loop) {
        why = "G4-A4 param routing (MODULE-PACKAGING.md §9) is implemented for straight-line kernels only, and this "
              "kernel has branches, loops or calls";
        return std::nullopt;
      }
    // Data registers the kernel writes (Rk is taken from these, so no register
    // outside the absolute emission's set changes).
    auto data_defs = [](const MInst& m) {
      std::vector<int> d;
      for (int x : {m.d, m.d2, m.d3})
        if (x >= 0) d.push_back(x);
      if (m.op == MOp::fcomp || m.op == MOp::icomp || m.op == MOp::store_sync || m.op == MOp::store_abs ||
          m.op == MOp::store_pre || m.op == MOp::store_post || m.op == MOp::store_post6 || m.op == MOp::dag_imm ||
          m.op == MOp::dag_load || m.op == MOp::dag_store || m.op == MOp::jump_db || m.op == MOp::nop)
        d.clear();
      for (int x : m.defs) d.push_back(x);
      return d;
    };
    auto data_uses = [&](const MInst& m) {
      std::vector<int> u;
      for (int x : {m.a, m.b, m.a2, m.b2})
        if (x >= 0) u.push_back(x);
      for (int x : m.uses) u.push_back(x);
      // A conditional or OR-ing destination keeps (reads) its old value.
      if (m.cond != Cond::always || is_v10_or(m.op) || m.op == MOp::cond_fpass)
        for (int x : data_defs(m)) u.push_back(x);
      return u;
    };
    std::set<int> written;
    for (const MInst& m : mk.code)
      if (!is_pseudo(m.op))
        for (int x : data_defs(m)) written.insert(x);
    for (auto& [at, r] : mc.routes) {
      const MInst& site = mk.code[at];
      std::size_t prev = at;  // not in a delay slot of the exit jump
      for (int back = 0; back < 2 && prev > 0;) {
        --prev;
        if (is_pseudo(mk.code[prev].op)) continue;
        ++back;
        if (mk.code[prev].op == MOp::jump_db) {
          why = "G4-A4: the DAG load of param '" + r.param + "' is in a delay slot of the exit jump";
          return std::nullopt;
        }
      }
      for (int c : written) {
        bool dead = true;  // the first reference after the site is a definition, or there is none
        for (std::size_t j = at + 1; j < mk.code.size(); ++j) {
          const MInst& m = mk.code[j];
          if (is_pseudo(m.op)) continue;
          const auto u = data_uses(m), d = data_defs(m);
          if (std::find(u.begin(), u.end(), c) != u.end()) { dead = false; break; }
          if (std::find(d.begin(), d.end(), c) != d.end()) break;
        }
        if (dead) { r.rk = c; break; }
      }
      if (r.rk < 0) {
        why = "G4-A4: no data register of this kernel is dead at the DAG load of param '" + r.param + "' (" +
              std::string(1, site.dag) + std::to_string(site.ireg) + ")";
        return std::nullopt;
      }
      for (const Slot& s : abi.slots)
        if (s.name == r.param) r.off = scratch_of.at(s.arg);
    }
  }
  std::ostringstream o;
  const std::string& name = abi.kernel;
  const ModuleLayout& lay = mc.lay;
  o << "/* Generated by sharc-kc --module (SHARC Lab A8, LLVM " << LLVM_VERSION_STRING << "): EXPERIMENTAL.\n"
    << " * Kernel " << name << ": relocatable sync-module body (include/lab/MODULE-PACKAGING.md section 2, D-031).\n"
    << " * Not run on hardware. Semantics are exact only inside the numeric domain of\n"
    << " * research/llvm/IR-SUBSET.md section 5, under assumptions K-1..K-4 (MODE1 RND32=1 TRUNC=0\n"
    << " * ALUSAT=0, I7 = wclk&1, L7 = 0). Slot operands are symbols: pads input<i> and outputs _out<j>\n"
    << " * are read and written with I7 (Type 15), private words are _priv + off (Type 14 or Type 17).\n"
    << " * Layout (.abi order; pads over sync_in and param, private: state 1 word, arrays N words,\n"
    << " * circ L buffer words then the index pointer word):\n";
  for (const Slot& s : abi.slots) {
    std::string sym;
    std::string what;
    if (lay.pad_of[s.arg] >= 0) {
      sym = "input" + std::to_string(lay.pad_of[s.arg]);
      what = "pad " + std::to_string(lay.pad_of[s.arg]) +
             (s.kind == SlotKind::param ? "  (HYP-P1: a scalar param is a sync input pad)"
              : s.kind == SlotKind::async_in
                  ? "  (async input pad: one word, read once per sample as Type 14 DM(input<i>), no I7; IR-SUBSET-V17.md)"
                  : "");
    } else if (lay.out_of[s.arg] >= 0) {
      sym = "_out" + std::to_string(lay.out_of[s.arg]);
      what = "output " + std::to_string(lay.out_of[s.arg]);
    } else {
      const std::int64_t off = lay.priv_off[s.arg];
      sym = priv_text(off);
      const std::uint32_t n = s.kind == SlotKind::state ? 1u : s.kind == SlotKind::circ ? s.len + 1u : s.len;
      what = "private " + std::to_string(n) + (n == 1 ? " word" : " words");
      if (s.kind == SlotKind::circ)
        what += "  (L = " + std::to_string(s.len) + " buffer words, index pointer word " + priv_text(off + s.len) + ")";
    }
    o << " *   " << sym << "  arg " << s.arg << "  " << s.name << "  " << kind_name(s.kind) << "  " << (s.midi ? "midi" : scalar_name(s.type))
      << "  " << what << "\n";
  }
  // private words: the whole private region, the scratch words included (G4-A4 coordinator note).
  o << " * Module: pads " << lay.pads.size() << ", outputs " << lay.outs.size() << ", private words "
    << lay.priv_size + scratch_of.size() + mk.spill_words + m1 + k.local_words << "\n";
  if (!scratch_of.empty()) {
    o << " * Scratch words (G4-A4, MODULE-PACKAGING.md section 9: _priv + off right after the slot layout, .abi order),\n"
      << " * one per param that is loaded into a DAG register (Rk = DM(input<i>, I7); DM(_priv + off) = Rk;\n"
      << " * <dag> = DM(_priv + off); with Rk a dead data register):\n";
    for (auto& [arg, off] : scratch_of) o << " *   scratch " << abi.slots[arg].name << " " << off << "\n";
  }
  if (mk.spill_words)
    o << " * Spill words (IR-SUBSET-V13.md section 4: _priv + off after the slot layout and the scratch words,\n"
      << " * Type 14 only, each written before it is read in every sample; not state):\n"
      << " *   spill " << lay.spill_off << " " << mk.spill_words << "\n";
  if (m1)
    o << " * MODE1 save word (IR-SUBSET-V16.md section 3: _priv + off after the spill words, Type 14 only,\n"
      << " * written by DM(_priv + off) = MODE1 at the entry and read by MODE1 = DM(_priv + off) before the exit):\n"
      << " *   mode1save " << lay.mode1_off << "\n";
  if (k.local_words) {
    o << " * Local words (IR-SUBSET-V15.md section 3: _priv + off after the spill words; local arrays are\n"
      << " * written before they are read in every sample, not state):\n";
    for (const LocalArray& l : k.locals)
      o << " *   local " << l.name << " " << lay.local_off + l.off << " " << l.len << " " << scalar_name(l.type) << "\n";
    if (k.local_xfer >= 0) o << " *   index transfer word " << lay.local_off + static_cast<std::uint32_t>(k.local_xfer) << "\n";
  }
  if (mk.spills || mk.reloads || mk.remats) spill_note(o, mk);
  header_trailer(o, k, mk, 2u * static_cast<unsigned>(mc.routes.size()));
  o << ".SEGMENT /PM seg_sync;\n.EXTERN ret_sync";
  for (std::size_t i = 0; i < lay.pads.size(); ++i)
    if (used.count("input" + std::to_string(i))) o << ", input" << i;
  for (std::size_t j = 0; j < lay.outs.size(); ++j)
    if (used.count("_out" + std::to_string(j))) o << ", _out" << j;
  if (used.count("_priv")) o << ", _priv";
  o << ";\n.GLOBAL " << name << "_sync;\n" << name << "_sync:\n";
  emit_body(o, mk, &mc);
  return o.str();
}

std::optional<std::vector<LogicalInst>> logical_listing(const CheckedKernel& k, const MachineKernel& mk,
                                                        std::string& why_not) {
  std::vector<LogicalInst> out;
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    const MInst& m = mk.code[i];
    if (is_pseudo(m.op)) continue;
    LogicalInst l;
    l.pm = mk.pm[i];
    l.source = inst_text(m, mk);
    switch (m.op) {
      case MOp::load_sync:
        l.op = "dm_load"; l.rn = static_cast<unsigned>(m.d); l.ireg = 7; l.imm = m.imm; break;
      case MOp::store_sync:
        l.op = "dm_store"; l.rn = static_cast<unsigned>(m.a); l.ireg = 7; l.imm = m.imm; break;
      case MOp::fmul:
        l.op = "mul_f32"; l.rn = static_cast<unsigned>(m.d); l.rx = static_cast<unsigned>(m.a); l.ry = static_cast<unsigned>(m.b); break;
      case MOp::mul_ssfr:
        l.op = "mul_ssfr"; l.rn = static_cast<unsigned>(m.d); l.rx = static_cast<unsigned>(m.a); l.ry = static_cast<unsigned>(m.b); break;
      case MOp::jump_db:
        l.op = "jump"; l.imm = k.abi.ret_sync; l.delayed = true; break;
      default: {
        char t[8] = "T2";
        std::snprintf(t, sizeof t, "%s", type_of(m, mk.pcrel));
        why_not = "no contract v0.2 logical form for `" + inst_text(m, mk) + "` (" + t +
                  "); not emulator-verifiable until the lab contract grows";
        return std::nullopt;
      }
    }
    out.push_back(l);
  }
  return out;
}

std::string listing_tsv(const std::vector<LogicalInst>& l) {
  std::ostringstream o;
  o << "pm_addr\top\trn\trx\try\tireg\timm\tdelayed\tsource\n";
  char b[32];
  for (auto& x : l) {
    std::snprintf(b, sizeof b, "%06x", x.pm);
    o << b << '\t' << x.op << '\t';
    const bool mul = x.op == "mul_f32" || x.op == "mul_ssfr";
    const bool mem = x.op == "dm_load" || x.op == "dm_store";
    o << (x.op == "jump" ? "-" : std::to_string(x.rn)) << '\t';
    o << (mul ? std::to_string(x.rx) : "-") << '\t' << (mul ? std::to_string(x.ry) : "-") << '\t';
    o << (mem ? std::to_string(x.ireg) : "-") << '\t';
    std::snprintf(b, sizeof b, "%08x", x.imm);
    o << ((mem || x.op == "jump") ? std::string(b) : "-") << '\t' << (x.delayed ? 1 : 0) << '\t' << x.source << '\n';
  }
  return o.str();
}

// ------------------------------------------------------ contract v0.7 listing
static const char* cond7(Cond c) {
  switch (c) {
    case Cond::eq: return "eq";
    case Cond::ne: return "ne";
    case Cond::lt: return "lt";
    case Cond::ge: return "ge";
    case Cond::le: return "le";
    case Cond::gt: return "gt";
    case Cond::always: return "always";
    case Cond::sz: return "sz";          // lab::v16::Cond (contract_v16.hpp)
    case Cond::not_sz: return "not_sz";
  }
  return "?";
}

// Fills the compute fields of a Type 2 compute op exactly as contract_v7.hpp
// lists them for the standalone op (also used for cop).
static std::string compute7(const MInst& m, LogicalInst7& l) {
  auto u = [](int x) { return static_cast<unsigned>(x); };
  switch (m.op) {
    case MOp::fadd: l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); return "add_f32";
    case MOp::fsub: l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); return "sub_f32";
    case MOp::fmul: l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); return "mul_f32";
    case MOp::iadd: l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); return "add_i32";
    case MOp::mul_ssfr: l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); return "mul_ssfr";
    case MOp::fpass: case MOp::cond_fpass: l.rn = u(m.d); l.rx = u(m.a); return "pass_f32";
    case MOp::fcomp: l.rx = u(m.a); l.ry = u(m.b); return "comp_f32";
    case MOp::mf_mul_add:
    case MOp::mf_mul_sub:
      l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); l.ra = u(m.d2); l.rxa = u(m.a2); l.rya = u(m.b2);
      return m.op == MOp::mf_mul_add ? "mf_mul_add" : "mf_mul_sub";
    case MOp::addsub: l.ra = u(m.d2); l.rs = u(m.d3); l.rxa = u(m.a2); l.rya = u(m.b2); return "addsub_f32";
    case MOp::mf_mul_addsub:
      l.rn = u(m.d); l.rx = u(m.a); l.ry = u(m.b); l.ra = u(m.d2); l.rs = u(m.d3); l.rxa = u(m.a2); l.rya = u(m.b2);
      return "mf_mul_addsub";
    default: break;
  }
  // contract v0.8 (lab::v8::Op names and field usage, contract_v8.hpp)
  const bool one = m.op == MOp::ipass || m.op == MOp::inot || m.op == MOp::fneg || m.op == MOp::fabs ||
                   m.op == MOp::fix || m.op == MOp::trunc || m.op == MOp::ffloat;
  if (m.op == MOp::icomp) { l.rx = u(m.a); l.ry = u(m.b); return "comp_i32"; }
  if (is_v10_op(m.op)) {  // contract v0.10 (lab::v10::Op names, contract_v10.hpp field usage)
    l.rn = m.op == MOp::sh_btst ? 0u : u(m.d);  // btst: rn = 0
    l.rx = u(m.a);
    const bool reg = m.b >= 0;
    if (reg) l.ry = u(m.b);
    else l.imm = m.imm;
    std::string n;
    switch (m.op) {
      case MOp::sh_lshift: n = "lshift"; break;
      case MOp::sh_ashift: n = "ashift"; break;
      case MOp::sh_rot: n = "rot"; break;
      case MOp::sh_or_lshift: n = "or_lshift"; break;
      case MOp::sh_or_ashift: n = "or_ashift"; break;
      case MOp::sh_bset: n = "bset"; break;
      case MOp::sh_bclr: n = "bclr"; break;
      case MOp::sh_btgl: n = "btgl"; break;
      case MOp::sh_fext: n = "fext"; break;
      case MOp::sh_fext_se: n = "fext_se"; break;
      case MOp::sh_fdep: n = "fdep"; break;
      case MOp::sh_btst: n = "btst"; break;
      default: n = "or_fdep"; break;
    }
    return n + (reg ? "_r" : "_i");
  }
  if (!is_v8_op(m.op)) return "";
  l.rn = u(m.d);
  l.rx = u(m.a);
  if (!one) l.ry = u(m.b);
  switch (m.op) {
    case MOp::isub: return "sub_i32";
    case MOp::iadd_ci: return "add_ci_i32";
    case MOp::isub_ci: return "sub_ci_i32";
    case MOp::ipass: return "pass_i32";
    case MOp::iand: return "and_i32";
    case MOp::ior: return "or_i32";
    case MOp::ixor: return "xor_i32";
    case MOp::inot: return "not_i32";
    case MOp::imin: return "min_i32";
    case MOp::imax: return "max_i32";
    case MOp::iclip: return "clip_i32";
    case MOp::fneg: return "neg_f32";
    case MOp::fabs: return "abs_f32";
    case MOp::fmin: return "min_f32";
    case MOp::fmax: return "max_f32";
    case MOp::fix: return "fix_f32";
    case MOp::fix_by: return "fix_by_f32";
    case MOp::trunc: return "trunc_f32";
    case MOp::trunc_by: return "trunc_by_f32";
    case MOp::ffloat: return "float_i32";
    case MOp::ffloat_by: return "float_by_i32";
    default: return "";
  }
}

bool uses_v9(const MachineKernel& mk) {
  for (const MInst& m : mk.code)
    if (is_v9_op(m.op)) return true;
  return false;
}

bool uses_v10(const MachineKernel& mk) {
  for (const MInst& m : mk.code) {
    if (is_v10_op(m.op)) return true;
    for (const MInst& c : m.cop)
      if (is_v10_op(c.op)) return true;
  }
  return false;
}

static bool sz_cond(Cond c) { return c == Cond::sz || c == Cond::not_sz; }
static bool reads_sz(const MInst& m) {
  if (sz_cond(m.cond)) return true;
  for (const MInst& c : m.cop)
    if (sz_cond(c.cond)) return true;
  return false;
}
// Every shifter op writes SZ (DOMAIN_V10 §4); on contract v0.16 only BTST
// leaves it known (DOMAIN_V16 §3, rule F1).
static bool writes_sz(const MInst& m) {
  if (is_v10_op(m.op)) return true;
  for (const MInst& c : m.cop)
    if (is_v10_op(c.op)) return true;
  return false;
}

bool uses_v16(const MachineKernel& mk) {
  for (const MInst& m : mk.code)
    if (reads_sz(m)) return true;
  return false;
}

std::optional<std::string> sz_rule_violation(const std::vector<MInst>& code) {
  for (std::size_t i = 0; i < code.size(); ++i) {
    const MInst& m = code[i];
    if (m.op == MOp::do_loop && m.cond != Cond::always)
      return std::string("a DO loop terminates on a condition (") + cond_name(m.cond) +
             "): sharc-kc emits only DO UNTIL LCE, and the DO UNTIL termination never takes SZ (DOMAIN_V16 §2)";
    if (!reads_sz(m)) continue;
    if (writes_sz(m) || m.op == MOp::do_loop || is_pseudo(m.op))
      return "instruction " + std::to_string(i) + " reads SZ and is a shifter op, a DO or a pseudo op";
    bool found = false;
    for (std::size_t j = i; j-- > 0;) {
      const MInst& p = code[j];
      if (p.op == MOp::jump_db) continue;  // the exit JUMP (DB): its delay slots follow it, no flag written
      if (is_pseudo(p.op))
        return "instruction " + std::to_string(i) + " reads SZ after a label, loop end or entry: SZ is not known on every path";
      if (p.op == MOp::sh_btst && p.cond == Cond::always && p.cop.empty() && p.d < 0) { found = true; break; }
      if (writes_sz(p))
        return "instruction " + std::to_string(i) + " reads SZ, but the shifter op at " + std::to_string(j) +
               " writes SZ after the BTST (DOMAIN_V16 §3: sz is unknown after it)";
      if (reads_sz(p) && !is_branch(p.op) && p.op != MOp::do_loop) continue;  // another reader of the same BTST
      return "instruction " + std::to_string(i) + " reads SZ, but instruction " + std::to_string(j) + " before it is not its BTST";
    }
    if (!found) return "instruction " + std::to_string(i) + " reads SZ with no BTST before it";
  }
  return std::nullopt;
}

bool uses_v8(const MachineKernel& mk) {
  for (const MInst& m : mk.code) {
    if (is_v8_op(m.op)) return true;
    for (const MInst& c : m.cop)
      if (is_v8_op(c.op)) return true;
  }
  return false;
}

std::vector<LogicalInst7> logical_listing7(const CheckedKernel& k, const MachineKernel& mk) {
  std::vector<LogicalInst7> out;
  std::map<int, std::uint32_t> label_pm, loop_end_pm;
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    if (mk.code[i].op == MOp::label) label_pm[mk.code[i].label] = mk.pm[i];
    if (mk.code[i].op == MOp::loop_end) loop_end_pm[mk.code[i].label] = mk.pm[i] - 1;
  }
  for (std::size_t i = 0; i < mk.code.size(); ++i) {
    const MInst& m = mk.code[i];
    if (is_pseudo(m.op)) continue;
    LogicalInst7 l;
    l.pm = mk.pm[i];
    l.source = inst_text(m, mk);
    l.cond = cond7(m.cond);
    auto u = [](int x) { return static_cast<unsigned>(x); };
    auto rel = [&](std::uint32_t target, std::uint32_t mask) { return (target - l.pm) & mask; };
    switch (m.op) {
      case MOp::load_sync: l.op = "dm_load"; l.rn = u(m.d); l.ireg = 7; l.imm = m.imm; break;
      case MOp::store_sync: l.op = "dm_store"; l.rn = u(m.a); l.ireg = 7; l.imm = m.imm; break;
      case MOp::load_abs: l.op = "dm_load_abs"; l.rn = u(m.d); l.imm = m.imm; break;
      case MOp::store_abs: l.op = "dm_store_abs"; l.rn = u(m.a); l.imm = m.imm; break;
      case MOp::load_imm: l.op = "load_imm"; l.rn = u(m.d); l.imm = m.imm; break;
      case MOp::nop: l.op = "nop"; break;
      case MOp::jump_db: l.op = "jump"; l.imm = k.abi.ret_sync; l.delayed = true; break;
      case MOp::jump:
      case MOp::call: {
        const std::uint32_t target = label_pm.at(m.label);
        const bool j = m.op == MOp::jump;
        if (!mk.pcrel) {
          l.op = j ? "jump" : "call";
          l.imm = target;
        } else if (!m.cop.empty()) {
          l.op = j ? "jump_pc6" : "call_pc6";
          l.imm = rel(target, 0x3f);
        } else {
          l.op = j ? "jump_pc" : "call_pc";
          l.imm = rel(target, 0xffffff);
        }
        break;
      }
      case MOp::rts: l.op = "rts"; break;
      // contract v0.9 (lab::v9::Op names, contract_v9.hpp field usage)
      case MOp::load_pre: l.op = "dm_load"; l.rn = u(m.d); l.ireg = u(m.ireg); l.imm = m.imm; break;
      case MOp::store_pre: l.op = "dm_store"; l.rn = u(m.a); l.ireg = u(m.ireg); l.imm = m.imm; break;
      case MOp::load_post: l.op = "dm_load_post"; l.rn = u(m.d); l.ireg = u(m.ireg); l.mreg = u(m.mreg); break;
      case MOp::store_post: l.op = "dm_store_post"; l.rn = u(m.a); l.ireg = u(m.ireg); l.mreg = u(m.mreg); break;
      case MOp::load_mpre: l.op = "dm_load_pre"; l.rn = u(m.d); l.ireg = u(m.ireg); l.mreg = u(m.mreg); break;
      case MOp::store_mpre: l.op = "dm_store_pre"; l.rn = u(m.a); l.ireg = u(m.ireg); l.mreg = u(m.mreg); break;
      case MOp::load_post6: l.op = "dm_load_post6"; l.rn = u(m.d); l.ireg = u(m.ireg); l.imm = m.imm & 0x3fu; break;
      case MOp::store_post6: l.op = "dm_store_post6"; l.rn = u(m.a); l.ireg = u(m.ireg); l.imm = m.imm & 0x3fu; break;
      case MOp::dag_imm: case MOp::dag_load: case MOp::dag_store:
        l.op = m.op == MOp::dag_imm ? "dag_load_imm" : m.op == MOp::dag_load ? "dag_load_abs" : "dag_store_abs";
        l.dag = std::string(1, static_cast<char>(m.dag - 'A' + 'a'));
        l.ireg = u(m.ireg);
        l.imm = m.imm;
        break;
      // contract v0.17 (lab::v17::Op names; imm = address or mask)
      case MOp::mode1_save: l.op = "mode1_store_abs"; l.imm = m.imm; break;
      case MOp::mode1_restore: l.op = "mode1_load_abs"; l.imm = m.imm; break;
      case MOp::bit_set_mode1: l.op = "bit_set_mode1"; l.imm = m.imm; break;
      case MOp::do_loop:
        l.op = m.count_reg ? "do_lce_r" : "do_lce";
        l.imm = rel(loop_end_pm.at(m.label), 0xffffff);
        if (m.count_reg) l.rx = u(m.a);
        else l.count = m.imm;
        l.cond = "always";
        break;
      default:
        l.op = compute7(m, l);
        break;
    }
    if (!m.cop.empty()) {
      l.cop = compute7(m.cop[0], l);
      l.else_compute = m.else_compute;
    }
    out.push_back(l);
  }
  return out;
}

std::string listing7_tsv(const std::vector<LogicalInst7>& l) {
  std::ostringstream o;
  o << "pm_addr\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcount\tsource\n";
  char b[32];
  for (auto& x : l) {
    std::snprintf(b, sizeof b, "%06x", x.pm);
    o << b << '\t' << x.op << '\t' << x.cond << '\t' << x.rn << '\t' << x.rx << '\t' << x.ry << '\t' << x.ireg << '\t';
    std::snprintf(b, sizeof b, "%08x", x.imm);
    o << b << '\t' << (x.delayed ? 1 : 0) << '\t' << x.ra << '\t' << x.rs << '\t' << x.rxa << '\t' << x.rya << '\t' << x.cop
      << '\t' << (x.else_compute ? 1 : 0) << '\t';
    std::snprintf(b, sizeof b, "%08x", x.count);
    o << b << '\t' << x.source << '\n';
  }
  return o.str();
}

std::string listing9_tsv(const std::vector<LogicalInst7>& l) {
  std::ostringstream o;
  o << "pm_addr\top\tcond\trn\trx\try\tireg\timm\tdelayed\tra\trs\trxa\trya\tcop\telse\tcount\tmreg\tdag\tsource\n";
  char b[32];
  for (auto& x : l) {
    std::snprintf(b, sizeof b, "%06x", x.pm);
    o << b << '\t' << x.op << '\t' << x.cond << '\t' << x.rn << '\t' << x.rx << '\t' << x.ry << '\t' << x.ireg << '\t';
    std::snprintf(b, sizeof b, "%08x", x.imm);
    o << b << '\t' << (x.delayed ? 1 : 0) << '\t' << x.ra << '\t' << x.rs << '\t' << x.rxa << '\t' << x.rya << '\t' << x.cop
      << '\t' << (x.else_compute ? 1 : 0) << '\t';
    std::snprintf(b, sizeof b, "%08x", x.count);
    o << b << '\t' << x.mreg << '\t' << x.dag << '\t' << x.source << '\n';
  }
  return o.str();
}

}  // namespace sharc
