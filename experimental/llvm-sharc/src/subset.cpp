// Restricted IR subset checker (research/llvm/IR-SUBSET.md, extended by
// experimental/llvm-sharc/IR-SUBSET-V7.md for branches, loops and calls).
// Original code. Every rule here has a matching section in those files; anything not
// explicitly accepted is rejected with a diagnostic naming the instruction.
#include <algorithm>
#include <cstdio>
#include <functional>
#include <set>
#include <tuple>

#include <llvm/ADT/PostOrderIterator.h>
#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/CFG.h>
#include <llvm/IR/Constants.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/IntrinsicInst.h>
#include <llvm/IR/Module.h>
#include <llvm/IR/Operator.h>
#include <llvm/IR/Verifier.h>
#include <llvm/IRReader/IRReader.h>
#include <llvm/Support/SourceMgr.h>
#include <llvm/Support/raw_ostream.h>

#include "sharc_kc.hpp"

namespace sharc {

std::unique_ptr<llvm::Module> load_ir_file(const std::string& path, llvm::LLVMContext& ctx, std::string& err) {
  llvm::SMDiagnostic d;
  auto m = llvm::parseIRFile(path, d, ctx);
  if (!m) {
    std::string s;
    llvm::raw_string_ostream os(s);
    d.print("sharc-kc", os);
    err = os.str();
  }
  return m;
}

static std::string text_of(const llvm::Value* v) {
  std::string s;
  llvm::raw_string_ostream os(s);
  v->print(os);
  std::string r = os.str();
  // Drop leading spaces and trailing metadata attachments for readability.
  auto b = r.find_first_not_of(' ');
  if (b != std::string::npos) r = r.substr(b);
  auto md = r.find(", !");
  if (md != std::string::npos) r = r.substr(0, md);
  return r;
}

static const char* kSsfrBuiltin = "__sharc_mul_ssfr";

// Contract v0.8: an icmp that COMP(Rx, Ry) expresses (IR-SUBSET-V8.md §1):
// i32 operands. COMP sets AZ = (x = y) and AN = (sx < sy) with AV = 0, so
// EQ/NE/LT/LE/GT/GE read it inside the D-020 condition domain. A signed or
// equality predicate compares the operands directly; an unsigned predicate
// (IR-SUBSET-V11.md §2) compares them after x xor 0x80000000, which maps the
// unsigned order onto the signed order.
static bool icmp_comp_ok(const llvm::ICmpInst* c, std::string& why) {
  if (!c->getOperand(0)->getType()->isIntegerTy(32)) { why = "only i32 compares are supported"; return false; }
  return true;
}

// IR-SUBSET-V11.md §1: an i1 value (a compare, an i1 and/or/xor, an i1
// select or phi) may steer a select or a branch, be an arm of an i1 select or
// an incoming value of an i1 phi, be an operand of i1 and/or/xor, or become an
// i32 by zext (0/1) or sext (0/-1). `bad` names the first other user.
static bool i1_users_ok(const llvm::Instruction& I, std::string& bad) {
  for (const llvm::User* u : I.users()) {
    auto* ui = llvm::dyn_cast<llvm::Instruction>(u);
    bool ok = false;
    if (auto* s = llvm::dyn_cast_or_null<llvm::SelectInst>(ui)) {
      ok = s->getCondition() == &I || s->getType()->isIntegerTy(1);
    } else if (ui && (llvm::isa<llvm::BranchInst>(ui) || llvm::isa<llvm::PHINode>(ui))) {
      ok = true;
    } else if (ui && (llvm::isa<llvm::ZExtInst>(ui) || llvm::isa<llvm::SExtInst>(ui))) {
      ok = ui->getType()->isIntegerTy(32);
    } else if (ui && (ui->getOpcode() == llvm::Instruction::And || ui->getOpcode() == llvm::Instruction::Or ||
                      ui->getOpcode() == llvm::Instruction::Xor)) {
      ok = ui->getType()->isIntegerTy(1);
    }
    if (!ok) {
      bad = text_of(u);
      return false;
    }
  }
  return true;
}
static std::string i1_use_msg(const std::string& bad) {
  return ": the i1 value is used by `" + bad + "`; an i1 value may only steer a select or a branch, be an i1 select "
         "arm or phi input, an operand of i1 and/or/xor, or become an i32 by zext/sext (IR-SUBSET-V11.md §1)";
}

// Signed value range of an i32 value, for the exactness proof of sitofp
// (IR-SUBSET-V8.md §3). Conservative: unknown values get the full range.
static std::pair<std::int64_t, std::int64_t> i32_range(const llvm::Value* v, int depth) {
  const std::pair<std::int64_t, std::int64_t> full{INT32_MIN, INT32_MAX};
  if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) return {c->getSExtValue(), c->getSExtValue()};
  if (depth > 16) return full;
  if (auto* ii = llvm::dyn_cast<llvm::IntrinsicInst>(v)) {
    const auto a = i32_range(ii->getArgOperand(0), depth + 1);
    if (ii->getIntrinsicID() == llvm::Intrinsic::smin) {
      const auto b = i32_range(ii->getArgOperand(1), depth + 1);
      return {std::min(a.first, b.first), std::min(a.second, b.second)};
    }
    if (ii->getIntrinsicID() == llvm::Intrinsic::smax) {
      const auto b = i32_range(ii->getArgOperand(1), depth + 1);
      return {std::max(a.first, b.first), std::max(a.second, b.second)};
    }
    return full;
  }
  if (auto* b = llvm::dyn_cast<llvm::BinaryOperator>(v); b && b->getOpcode() == llvm::Instruction::And) {
    for (int i = 0; i < 2; ++i)
      if (auto* m = llvm::dyn_cast<llvm::ConstantInt>(b->getOperand(i)); m && m->getSExtValue() >= 0)
        return {0, m->getSExtValue()};
    return full;
  }
  if (auto* sel = llvm::dyn_cast<llvm::SelectInst>(v)) {
    const auto a = i32_range(sel->getTrueValue(), depth + 1), b = i32_range(sel->getFalseValue(), depth + 1);
    return {std::min(a.first, b.first), std::max(a.second, b.second)};
  }
  return full;
}

std::pair<std::int64_t, std::int64_t> i32_value_range(const llvm::Value* v) { return i32_range(v, 0); }

// IR-SUBSET-V18.md §1: the signed range of an i32 array index, from its own
// definition (a separate function so that i32_range, which other proofs use,
// keeps its exact behaviour). Proof forms: a constant; `and` with a
// non-negative constant m ([0, m]); lshr by a constant k ([0, 2^(32-k) - 1]); smin/smax (both bounds); umin
// with a non-negative constant m ([0, m]); select (the union); zext of an
// iN, N < 32 ([0, 2^N - 1]); add, mul (0..65535) and shl (0..15) by a
// constant when the operand's range is bounded and the result cannot wrap.
static std::pair<std::int64_t, std::int64_t> idx_range(const llvm::Value* v, int depth) {
  const std::pair<std::int64_t, std::int64_t> full{INT32_MIN, INT32_MAX};
  if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) return {c->getSExtValue(), c->getSExtValue()};
  if (depth > 16) return full;
  if (auto* ii = llvm::dyn_cast<llvm::IntrinsicInst>(v)) {
    const auto id = ii->getIntrinsicID();
    if (id == llvm::Intrinsic::smin || id == llvm::Intrinsic::smax) {
      const auto a = idx_range(ii->getArgOperand(0), depth + 1), b = idx_range(ii->getArgOperand(1), depth + 1);
      return id == llvm::Intrinsic::smin ? std::pair{std::min(a.first, b.first), std::min(a.second, b.second)}
                                         : std::pair{std::max(a.first, b.first), std::max(a.second, b.second)};
    }
    if (id == llvm::Intrinsic::umin)
      for (int i = 0; i < 2; ++i)
        if (auto* m = llvm::dyn_cast<llvm::ConstantInt>(ii->getArgOperand(static_cast<unsigned>(i))); m && m->getSExtValue() >= 0)
          return {0, m->getSExtValue()};
    return full;
  }
  if (auto* b = llvm::dyn_cast<llvm::BinaryOperator>(v)) {
    auto* c1 = llvm::dyn_cast<llvm::ConstantInt>(b->getOperand(1));
    switch (b->getOpcode()) {
      case llvm::Instruction::And:
        for (int i = 0; i < 2; ++i)
          if (auto* m = llvm::dyn_cast<llvm::ConstantInt>(b->getOperand(static_cast<unsigned>(i))); m && m->getSExtValue() >= 0)
            return {0, m->getSExtValue()};
        return full;
      case llvm::Instruction::LShr:
        if (c1 && c1->getZExtValue() >= 1 && c1->getZExtValue() <= 31)
          return {0, (std::int64_t{1} << (32 - c1->getZExtValue())) - 1};
        return full;
      case llvm::Instruction::Add:
      case llvm::Instruction::Mul:
      case llvm::Instruction::Shl: {
        if (!c1) return full;
        const auto a = idx_range(b->getOperand(0), depth + 1);
        if (a.first <= INT32_MIN || a.second >= INT32_MAX) return full;
        const std::int64_t c = c1->getSExtValue();
        std::int64_t lo = 0, hi = 0;
        if (b->getOpcode() == llvm::Instruction::Add) { lo = a.first + c; hi = a.second + c; }
        else if (b->getOpcode() == llvm::Instruction::Mul) {
          if (c < 0 || c > 0xFFFF) return full;
          lo = a.first * c; hi = a.second * c;
        } else {
          if (c < 0 || c > 15) return full;
          lo = a.first * (std::int64_t{1} << c); hi = a.second * (std::int64_t{1} << c);
        }
        if (lo < INT32_MIN || hi > INT32_MAX) return full;  // may wrap: no proof
        return {lo, hi};
      }
      default: return full;
    }
  }
  if (auto* z = llvm::dyn_cast<llvm::ZExtInst>(v); z && z->getSrcTy()->isIntegerTy() && z->getSrcTy()->getIntegerBitWidth() < 32)
    return {0, (std::int64_t{1} << z->getSrcTy()->getIntegerBitWidth()) - 1};
  if (auto* sel = llvm::dyn_cast<llvm::SelectInst>(v)) {
    const auto a = idx_range(sel->getTrueValue(), depth + 1), b = idx_range(sel->getFalseValue(), depth + 1);
    return {std::min(a.first, b.first), std::max(a.second, b.second)};
  }
  return full;
}

// IR-SUBSET-V18.md §1: narrows [lo, hi] of x by every conditional branch on
// `icmp pred x, C` (or `icmp pred C, x`) whose taken edge dominates `at`.
static void branch_bounds(const llvm::Value* x, const llvm::Instruction& at, const llvm::DominatorTree& dt,
                          std::int64_t& lo, std::int64_t& hi) {
  const llvm::Function* fn = at.getFunction();
  for (const llvm::BasicBlock& bb : *fn) {
    auto* br = llvm::dyn_cast<llvm::BranchInst>(bb.getTerminator());
    if (!br || !br->isConditional() || br->getSuccessor(0) == br->getSuccessor(1)) continue;
    auto* ic = llvm::dyn_cast<llvm::ICmpInst>(br->getCondition());
    if (!ic) continue;
    llvm::CmpInst::Predicate pr = ic->getPredicate();
    const llvm::ConstantInt* c = nullptr;
    if (ic->getOperand(0) == x) c = llvm::dyn_cast<llvm::ConstantInt>(ic->getOperand(1));
    else if (ic->getOperand(1) == x) {
      c = llvm::dyn_cast<llvm::ConstantInt>(ic->getOperand(0));
      pr = llvm::CmpInst::getSwappedPredicate(pr);
    }
    if (!c || !c->getType()->isIntegerTy(32)) continue;
    for (unsigned e = 0; e < 2; ++e) {
      if (!dt.dominates(llvm::BasicBlockEdge(&bb, br->getSuccessor(e)), at.getParent())) continue;
      const llvm::CmpInst::Predicate p = e == 0 ? pr : llvm::CmpInst::getInversePredicate(pr);
      const std::int64_t k = c->getSExtValue();
      switch (p) {
        case llvm::CmpInst::ICMP_EQ: lo = std::max(lo, k); hi = std::min(hi, k); break;
        case llvm::CmpInst::ICMP_SLT: hi = std::min(hi, k - 1); break;
        case llvm::CmpInst::ICMP_SLE: hi = std::min(hi, k); break;
        case llvm::CmpInst::ICMP_SGT: lo = std::max(lo, k + 1); break;
        case llvm::CmpInst::ICMP_SGE: lo = std::max(lo, k); break;
        case llvm::CmpInst::ICMP_ULT:  // x <u k with 0 < k: 0 <= x < k
          if (k > 0) { lo = std::max<std::int64_t>(lo, 0); hi = std::min(hi, k - 1); }
          break;
        case llvm::CmpInst::ICMP_ULE:
          if (k >= 0) { lo = std::max<std::int64_t>(lo, 0); hi = std::min(hi, k); }
          break;
        default: break;  // ne, ugt, uge: no bound on the signed range
      }
    }
  }
}

bool CheckedFunction::absorbed(const llvm::Instruction* i) const {
  return std::find(absorbed_list.begin(), absorbed_list.end(), i) != absorbed_list.end();
}

int CheckedKernel::func_index(const llvm::Function* f) const {
  for (std::size_t i = 0; i < funcs.size(); ++i)
    if (funcs[i].fn == f) return static_cast<int>(i);
  return -1;
}

namespace {

constexpr std::uint32_t kMaxCount = 0xFFFFu;  // DOMAIN_V7: 1 <= n <= 0xFFFF
constexpr unsigned kMaxLoops = 6;             // DOMAIN_V7: loop stacks six deep
constexpr unsigned kMaxPcStack = 28;          // DOMAIN_V6/V7: PC stack entries in domain

const llvm::ConstantInt* as_cint(const llvm::Value* v) { return llvm::dyn_cast<llvm::ConstantInt>(v); }

// IR-SUBSET-V12.md §2: a stored constant is loaded as a 32-bit immediate
// (Type 17) and stored. Any i32 constant is accepted; a float constant must
// lie in the numeric domain N0 (finite normal or +0, IR-SUBSET.md §5), like
// every other float value. `why` is set for a constant that is refused.
static bool store_const_ok(const llvm::Value* v, std::string& why) {
  auto* c = llvm::dyn_cast<llvm::ConstantFP>(v);
  if (!c) return true;
  if (!c->getType()->isFloatTy()) { why = "only float (binary32) constants can be stored"; return false; }
  const std::uint32_t bits = c->getValueAPF().bitcastToAPInt().getZExtValue();
  if (f32_value_in_domain(bits)) return true;
  char b[16];
  std::snprintf(b, sizeof b, "0x%08X", bits);
  why = std::string("the float constant ") + b + " (NaN, an infinity, -0 or a subnormal) is outside the numeric domain "
        "N0 (finite normal values and +0, IR-SUBSET.md §5), so it is not stored (IR-SUBSET-V12.md §2)";
  return false;
}

// Range test recogniser (IR-SUBSET-V7.md §2). Returns false with `why`
// for an integer compare it cannot express as lo <= X <= hi.
bool match_guard(const llvm::BranchInst* br, RangeGuard& g, std::vector<const llvm::Instruction*>& parts,
                 std::string& why) {
  auto* ic = llvm::dyn_cast<llvm::ICmpInst>(br->getCondition());
  if (!ic) { why = "condition is not an icmp"; return false; }
  if (ic->getParent() != br->getParent() || !ic->hasOneUse()) {
    why = "the integer compare must be in the branch's block and used only by the branch";
    return false;
  }
  using P = llvm::CmpInst::Predicate;
  P pred = ic->getPredicate();
  const llvm::Value* lhs = ic->getOperand(0);
  const llvm::Value* rhs = ic->getOperand(1);
  if (as_cint(lhs) && !as_cint(rhs)) { std::swap(lhs, rhs); pred = llvm::CmpInst::getSwappedPredicate(pred); }
  const llvm::ConstantInt* c = as_cint(rhs);
  if (!c || !lhs->getType()->isIntegerTy(32)) { why = "only an i32 value compared with a constant is supported"; return false; }
  const std::int64_t C = c->getSExtValue();
  const std::uint64_t CU = c->getZExtValue();
  // Unsigned interval [ulo, uhi] of X (64-bit, uhi < 2^32) for which the compare is true,
  // or its complement when `negated`.
  bool negated = false;
  std::int64_t lo = 0, hi = -1;
  const llvm::Value* x = lhs;
  auto* add = llvm::dyn_cast<llvm::BinaryOperator>(lhs);
  std::uint64_t bias = 0;  // compare tests (X + bias) mod 2^32
  if (add && add->getOpcode() == llvm::Instruction::Add && as_cint(add->getOperand(1)) && add->hasOneUse() &&
      add->getParent() == br->getParent()) {
    x = add->getOperand(0);
    bias = as_cint(add->getOperand(1))->getZExtValue();
    parts.push_back(add);
  }
  auto unsigned_lt = [&](std::uint64_t bound, bool neg) -> bool {  // (X + bias) < bound, bound >= 1
    if (bound == 0) { why = "empty range"; return false; }
    const std::uint64_t ulo = (0x100000000ull - bias) & 0xffffffffull;
    const std::uint64_t uhi = ulo + bound - 1;
    if (uhi > 0xffffffffull) { why = "the tested interval wraps around 2^32"; return false; }
    lo = static_cast<std::int64_t>(ulo);
    hi = static_cast<std::int64_t>(uhi);
    negated = neg;
    return true;
  };
  bool ok = true;
  switch (pred) {
    case P::ICMP_ULT: ok = unsigned_lt(CU, false); break;
    case P::ICMP_ULE: ok = unsigned_lt(CU + 1, false); break;
    case P::ICMP_UGT: ok = unsigned_lt(CU + 1, true); break;
    case P::ICMP_UGE: ok = CU == 0 ? (why = "always true", false) : unsigned_lt(CU, true); break;
    default:
      if (bias != 0) { why = "a biased value may only be tested with an unsigned compare"; return false; }
      switch (pred) {
        case P::ICMP_SGT: lo = C + 1; hi = 0x7fffffff; break;
        case P::ICMP_SGE: lo = C; hi = 0x7fffffff; break;
        case P::ICMP_SLT: lo = C; hi = 0x7fffffff; negated = true; break;
        case P::ICMP_SLE: lo = C + 1; hi = 0x7fffffff; negated = true; break;
        case P::ICMP_EQ: lo = hi = C; break;
        case P::ICMP_NE: lo = hi = C; negated = true; break;
        default: why = "predicate not supported"; return false;
      }
  }
  if (!ok) return false;
  if (lo < 0 || hi > 0x7fffffff || lo > hi) {
    why = "the tested set is not an interval within 0..2147483647";
    return false;
  }
  g.x = x;
  g.lo = static_cast<std::uint32_t>(lo);
  g.hi = static_cast<std::uint32_t>(hi);
  g.in = br->getSuccessor(negated ? 1 : 0);
  g.out = br->getSuccessor(negated ? 0 : 1);
  if (g.in == g.out) { why = "both successors are the same block"; return false; }
  parts.push_back(ic);
  return true;
}

// Contract v0.9: an affine function s * iv + o of a loop's induction variable
// (s = 0 for loop-invariant constants), in elements or words.
struct Aff { std::int64_t s = 0, o = 0; };

// A contract v0.9 memory operation found by the scan, planned afterwards
// (IR-SUBSET-V9.md §2-§4).
struct Pending {
  const llvm::Instruction* I = nullptr;
  enum What { arr, circ_read, circ_write, circ_advance } what = arr;
  unsigned arg = 0;
  int loop = -1;                 // innermost loop of the block, -1 if none
  Aff a;                         // arr: element index
  bool is_store = false;
  bool kconst = false;           // circ read/advance: constant offset/step
  std::int64_t k = 0;
  const llvm::LoadInst* kload = nullptr;  // circ read/advance: i32 param load
  const llvm::BasicBlock* bb = nullptr;
  // IR-SUBSET-V15.md §3: a local array element at a data-dependent index.
  bool vidx = false;
  bool table = false;  // IR-SUBSET-V18.md: vidx into a param_array/state_array slot
  const llvm::Value* index = nullptr;
  std::int64_t voff = 0;
};

// IR-SUBSET-V15.md §4: one access to a local array, for the
// written-before-read check.
struct LocalAcc {
  unsigned li = 0;
  bool store = false;
  enum { konst, stream, vidx } kind = konst;
  Aff a;                       // konst: element a.o; stream: s * iv + o
  int loop = -1;               // stream: the loop
  const llvm::Value* index = nullptr;  // vidx
  std::int64_t off = 0;
};

struct FunctionChecker {
  const Abi& abi;
  std::vector<Diagnostic>& diags;
  bool& uses_s2;
  bool& uses_cfg;
  bool is_kernel_fn = false;
  const CheckedFunction* curf = nullptr;
  std::vector<Pending> pending;
  // IR-SUBSET-V15.md §3: the kernel's local arrays as pseudo array slots
  // (arg = abi.slots.size() + index, addr in the .abi local area).
  std::vector<Slot> lslots;
  std::vector<LocalArray> locals;
  std::map<const llvm::AllocaInst*, unsigned> lindex;
  std::map<const llvm::Instruction*, LocalAcc> lacc;
  std::map<const llvm::CallInst*, unsigned> lifetimes;  // lifetime.start/end -> local
  std::uint32_t local_words = 0;
  std::int64_t local_xfer = -1;
  const llvm::DominatorTree* domt = nullptr;  // IR-SUBSET-V18.md §1: dominating compares
  bool index_proven(const llvm::Value* x, std::int64_t off, std::int64_t n, const llvm::Instruction& at,
                    std::string& why) const;
  FunctionChecker(const Abi& a, std::vector<Diagnostic>& d, bool& s2, bool& cfg)
      : abi(a), diags(d), uses_s2(s2), uses_cfg(cfg) {}

  void fail(const std::string& msg) { diags.push_back({"error: " + msg}); }

  std::optional<CheckedFunction> run(llvm::Function* fn, bool is_kernel, std::vector<llvm::Function*>& callees);

  // ---- contract v0.9 (IR-SUBSET-V9.md)
  const Slot* arg_slot(const llvm::Value* p) const {
    auto* a = llvm::dyn_cast<llvm::Argument>(p);
    if (!is_kernel_fn || !a || a->getArgNo() >= abi.slots.size()) return nullptr;
    return &abi.slots[a->getArgNo()];
  }
  // A slot argument or a local array (IR-SUBSET-V15.md §3).
  const Slot* mem_slot(const llvm::Value* p) const {
    if (auto* al = llvm::dyn_cast<llvm::AllocaInst>(p)) {
      auto f = lindex.find(al);
      return f == lindex.end() ? nullptr : &lslots[f->second];
    }
    return arg_slot(p);
  }
  bool is_local(const Slot* s) const { return s && s->arg >= abi.slots.size(); }
  // The array slot (or local array) a pointer is derived from through GEPs, or nullptr.
  const Slot* array_base(const llvm::Value* p) const {
    while (auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(p)) p = g->getPointerOperand();
    const Slot* s = mem_slot(p);
    return s && is_array(s->kind) ? s : nullptr;
  }
  bool local_index(const llvm::Value* p, const llvm::Value*& index, std::int64_t& off, std::string& why) const;
  void scan_locals(llvm::Function* fn, bool is_kernel, const std::string& fname);
  void check_local_init(const CheckedFunction& cf, const std::string& fname);
  bool iv_index_only(const llvm::PHINode* iv, const llvm::Instruction* next, const llvm::ICmpInst* ic,
                     std::vector<const llvm::Instruction*>& absorbed);
  bool value_affine(const llvm::Value* v, int loop, Aff& r, std::string& why, int depth);
  bool ptr_affine(const llvm::Value* p, int loop, Aff& r, std::string& why, int depth);
  bool v9_access(const llvm::Instruction& I, const llvm::Value* ptr, bool is_store, const std::string& fname,
                 const std::string& it, int loop);
  void v9_circ_call(const llvm::CallInst& C, Circ co, const std::string& fname, const std::string& it, int loop);
  void plan_dag(CheckedFunction& cf, const std::string& fname);
};

// The loop's induction variable (and iv + 1) may feed only index arithmetic
// (zext, sext, add, sub, mul, and, or, xor, shl) that ends in GEP indices of
// array slots; value_affine then requires each index to be affine. The arithmetic is absorbed (never lowered);
// the GEPs are checked with the instructions.
bool FunctionChecker::iv_index_only(const llvm::PHINode* iv, const llvm::Instruction* next, const llvm::ICmpInst* ic,
                                    std::vector<const llvm::Instruction*>& absorbed) {
  std::vector<const llvm::Instruction*> chain;
  std::set<const llvm::Value*> seen;
  std::function<bool(const llvm::Value*)> users_ok = [&](const llvm::Value* v) -> bool {
    for (const llvm::User* u : v->users()) {
      if (v == iv && u == next) continue;
      if (v == next && (u == iv || u == ic)) continue;
      auto* ui = llvm::dyn_cast<llvm::Instruction>(u);
      if (!ui) return false;
      if (auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(ui)) {
        if (g->getPointerOperand() == v || !array_base(g)) return false;
        continue;
      }
      switch (ui->getOpcode()) {
        case llvm::Instruction::ZExt: case llvm::Instruction::SExt: break;
        case llvm::Instruction::Add: case llvm::Instruction::Sub: case llvm::Instruction::Mul:
        case llvm::Instruction::And: case llvm::Instruction::Or: case llvm::Instruction::Xor:
        case llvm::Instruction::Shl:
          // Any operands: whether the index is affine (and in bounds) is
          // decided per access by value_affine, with a precise diagnostic.
          break;
        default: return false;
      }
      if (!seen.insert(ui).second) continue;
      chain.push_back(ui);
      if (!users_ok(ui)) return false;
    }
    return true;
  };
  if (!users_ok(iv) || !users_ok(next)) return false;
  absorbed.insert(absorbed.end(), chain.begin(), chain.end());
  return true;
}

// v as s * iv + o of loop `loop` (exact over the loop's iv range); every
// intermediate value must stay inside its type's signed range, and a zext
// operand must be nonnegative, so the IR value equals the affine value.
bool FunctionChecker::value_affine(const llvm::Value* v, int loop, Aff& r, std::string& why, int depth) {
  constexpr std::int64_t kCap = std::int64_t{1} << 40;
  auto txt = [&]() { return "`" + text_of(v) + "`"; };
  if (depth > 16) { why = "index expression too deep"; return false; }
  if (auto* c = as_cint(v)) {
    if (c->getBitWidth() > 64) { why = "index wider than 64 bits"; return false; }
    r = {0, c->getSExtValue()};
    return true;
  }
  const CountedLoop* L = loop >= 0 ? &curf->loops[static_cast<std::size_t>(loop)] : nullptr;
  if (L && v == L->iv) { r = {1, 0}; return true; }
  if (L && v == L->next) { r = {1, 1}; return true; }
  for (const CountedLoop& o : curf->loops)
    if (v == o.iv || v == o.next) {
      why = "the index uses the induction variable of an enclosing or another loop; only the innermost loop's "
            "induction variable can drive an address stream";
      return false;
    }
  auto* I = llvm::dyn_cast<llvm::Instruction>(v);
  if (!I || !(I->getType()->isIntegerTy(32) || I->getType()->isIntegerTy(64))) { why = "index " + txt() + " is not an affine function of the loop's induction variable"; return false; }
  const std::int64_t xl = L ? L->init : 0, xh = L ? std::int64_t{L->init} + L->max_count - 1 : 0;
  auto lo = [&](const Aff& a) { return std::min(a.s * xl, a.s * xh) + a.o; };
  auto hi = [&](const Aff& a) { return std::max(a.s * xl, a.s * xh) + a.o; };
  Aff a, b;
  switch (I->getOpcode()) {
    case llvm::Instruction::ZExt:
      if (!value_affine(I->getOperand(0), loop, a, why, depth + 1)) return false;
      if (lo(a) < 0) { why = "zext of an index that may be negative (" + txt() + ")"; return false; }
      r = a;
      break;
    case llvm::Instruction::SExt:
      if (!value_affine(I->getOperand(0), loop, a, why, depth + 1)) return false;
      r = a;
      break;
    case llvm::Instruction::Add: case llvm::Instruction::Sub:
      if (!value_affine(I->getOperand(0), loop, a, why, depth + 1) || !value_affine(I->getOperand(1), loop, b, why, depth + 1))
        return false;
      r = I->getOpcode() == llvm::Instruction::Add ? Aff{a.s + b.s, a.o + b.o} : Aff{a.s - b.s, a.o - b.o};
      break;
    case llvm::Instruction::Mul:
      if (!value_affine(I->getOperand(0), loop, a, why, depth + 1) || !value_affine(I->getOperand(1), loop, b, why, depth + 1))
        return false;
      if (a.s != 0 && b.s != 0) { why = "index " + txt() + " multiplies two induction-variable terms (not affine)"; return false; }
      r = a.s != 0 ? Aff{a.s * b.o, a.o * b.o} : Aff{b.s * a.o, b.o * a.o};
      break;
    case llvm::Instruction::Shl: {
      auto* c = as_cint(I->getOperand(1));
      if (!c || c->getZExtValue() > 30) { why = "index " + txt() + " shifts by a non-constant or large amount"; return false; }
      if (!value_affine(I->getOperand(0), loop, a, why, depth + 1)) return false;
      r = {a.s << c->getZExtValue(), a.o * (std::int64_t{1} << c->getZExtValue())};
      break;
    }
    case llvm::Instruction::And: case llvm::Instruction::Or: case llvm::Instruction::Xor: {
      // Bit operations with a constant that are provably affine on the
      // operand's range (clang canonicalises 15 - k to k ^ 15, 32 r + 3 to
      // (r << 5) | 3, and masks widened indices with 0xFFFFFFFF):
      //   x & C = x      if 0 <= x <= C and C = 2^n - 1
      //   x ^ C = C - x  if 0 <= x <= C and C = 2^n - 1
      //   x | C = x + C  if 0 <= C < 2^m and x = s iv + o with s, o multiples of 2^m, x >= 0
      const int ci = as_cint(I->getOperand(1)) ? 1 : as_cint(I->getOperand(0)) ? 0 : -1;
      if (ci < 0) { why = "index " + txt() + " is a bit operation of two variables (not affine)"; return false; }
      const std::int64_t C = as_cint(I->getOperand(static_cast<unsigned>(ci)))->getSExtValue();
      if (!value_affine(I->getOperand(static_cast<unsigned>(1 - ci)), loop, a, why, depth + 1)) return false;
      const bool ones = C >= 0 && ((C + 1) & C) == 0;
      if (I->getOpcode() == llvm::Instruction::Or) {
        std::int64_t m = 1;
        while (m <= C) m <<= 1;
        if (C < 0 || a.s % m != 0 || a.o % m != 0 || lo(a) < 0) {
          why = "index " + txt() + ": cannot prove the or is an add (operand bits may overlap the constant)";
          return false;
        }
        r = {a.s, a.o + C};
      } else {
        if (!ones || lo(a) < 0 || hi(a) > C) {
          why = "index " + txt() + ": the bit operation is not provably affine on the operand range [" +
                std::to_string(lo(a)) + ", " + std::to_string(hi(a)) + "]";
          return false;
        }
        r = I->getOpcode() == llvm::Instruction::And ? a : Aff{-a.s, C - a.o};
      }
      break;
    }
    default:
      why = "index " + txt() + " is not an affine function of the loop's induction variable (only constants, the "
            "induction variable, zext/sext, add/sub, mul and shl by constants, and provably affine and/or/xor)";
      return false;
  }
  if (r.s > kCap || r.s < -kCap || r.o > kCap || r.o < -kCap) { why = "index arithmetic too large (" + txt() + ")"; return false; }
  const unsigned w = I->getType()->getIntegerBitWidth();
  const std::int64_t tmin = w >= 64 ? INT64_MIN : -(std::int64_t{1} << (w - 1)), tmax = w >= 64 ? INT64_MAX : (std::int64_t{1} << (w - 1)) - 1;
  if (lo(r) < tmin || hi(r) > tmax) { why = "index arithmetic " + txt() + " may wrap around its type"; return false; }
  return true;
}

// p as array element (in words) relative to its array slot.
bool FunctionChecker::ptr_affine(const llvm::Value* p, int loop, Aff& r, std::string& why, int depth) {
  if (mem_slot(p)) { r = {0, 0}; return true; }
  auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(p);
  if (!g || depth > 8) { why = "the address is not an element of an array slot"; return false; }
  // IR-SUBSET-V15.md §3: also getelementptr [N x T], p, 0, i (local arrays).
  const llvm::Value* ix = g->getOperand(1);
  llvm::Type* et = g->getSourceElementType();
  if (g->getNumIndices() == 2 && llvm::isa<llvm::ArrayType>(et) && as_cint(g->getOperand(1)) &&
      as_cint(g->getOperand(1))->isZero()) {
    ix = g->getOperand(2);
    et = et->getArrayElementType();
  } else if (g->getNumIndices() != 1) {
    why = "only single-index getelementptr (or [N x T], p, 0, i) is supported for array slots";
    return false;
  }
  const std::uint64_t size = g->getModule()->getDataLayout().getTypeAllocSize(et).getFixedValue();
  if (size != 4 && size != 1) { why = "getelementptr over a " + std::to_string(size) + "-byte element type (only 4-byte words or i8 byte offsets)"; return false; }
  Aff idx, base;
  if (!value_affine(ix, loop, idx, why, 0)) return false;
  if (size == 1) {
    if (idx.s % 4 != 0 || idx.o % 4 != 0) {
      why = "byte offset " + std::to_string(idx.o) + (idx.s ? " + " + std::to_string(idx.s) + " * iv" : std::string()) +
            " is not a multiple of 4: SHARC DM is word addressed (MEMORY-MODEL.md §3.1)";
      return false;
    }
    idx = {idx.s / 4, idx.o / 4};
  }
  if (!ptr_affine(g->getPointerOperand(), loop, base, why, depth + 1)) return false;
  r = {base.s + idx.s, base.o + idx.o};
  return true;
}

// Loads and stores through array or circular slots. Returns false if the
// pointer is not derived from such a slot (the scalar rules then apply).
bool FunctionChecker::v9_access(const llvm::Instruction& I, const llvm::Value* ptr, bool is_store, const std::string& fname,
                                const std::string& it, int loop) {
  const llvm::Value* base = ptr;
  while (auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(base)) base = g->getPointerOperand();
  const Slot* s = mem_slot(base);
  if (!s) return false;
  if (s->kind == SlotKind::circ) {
    fail(fname + ": " + it + ": slot '" + s->name + "' is a circular buffer; access it only through the __sharc_circ_* "
         "builtins (IR-SUBSET-V9.md §3)");
    return true;
  }
  if (!is_array(s->kind)) return false;
  llvm::Type* t = is_store ? llvm::cast<llvm::StoreInst>(I).getValueOperand()->getType() : I.getType();
  if (!((s->type == Scalar::f32 && t->isFloatTy()) || (s->type == Scalar::i32 && t->isIntegerTy(32)))) {
    fail(fname + ": " + it + ": slot '" + s->name + "' is declared " + scalar_name(s->type));
    return true;
  }
  if (is_store && s->kind == SlotKind::param_array) {
    fail(fname + ": " + it + ": slot '" + s->name + "' is param_array (read-only)");
    return true;
  }
  if (std::string why; is_store && !store_const_ok(llvm::cast<llvm::StoreInst>(I).getValueOperand(), why)) {
    fail(fname + ": " + it + ": " + why);
    return true;
  }
  Aff a;
  std::string why;
  if (!ptr_affine(ptr, loop, a, why, 0)) {
    // IR-SUBSET-V15.md §3: a local array element at a data-dependent index;
    // IR-SUBSET-V18.md §1: also a param_array/state_array element, and (both)
    // only with a proven index range.
    const llvm::Value* index = nullptr;
    std::int64_t off = 0;
    std::string why2, why3;
    const bool table = !is_local(s);
    const bool form = local_index(ptr, index, off, why2);
    if (form && !index_proven(index, off, s->len, I, why3)) {
      fail(fname + ": " + it + (table ? ": array slot '" : ": local array '") + s->name + "': " + why +
           (table ? " (IR-SUBSET-V9.md §2)" : "") + "; nor a proven data-dependent index: " + why3 +
           " (IR-SUBSET-V18.md §1)");
      return true;
    }
    if (form) {
      Pending p;
      p.I = &I;
      p.what = Pending::arr;
      p.arg = s->arg;
      p.is_store = is_store;
      p.bb = I.getParent();
      p.vidx = true;
      p.table = table;
      p.index = index;
      p.voff = off;
      pending.push_back(p);
      if (table) return true;
      LocalAcc la;
      la.li = s->arg - static_cast<unsigned>(abi.slots.size());
      la.store = is_store;
      la.kind = LocalAcc::vidx;
      la.index = index;
      la.off = off;
      lacc[&I] = la;
      return true;
    }
    fail(fname + ": " + it + (is_local(s) ? ": local array '" : ": array slot '") + s->name + "': " + why +
         (is_local(s) ? "; nor a data-dependent index: " + why2 + " (IR-SUBSET-V15.md §3)" : " (IR-SUBSET-V9.md §2)"));
    return true;
  }
  const CountedLoop* L = loop >= 0 && a.s != 0 ? &curf->loops[static_cast<std::size_t>(loop)] : nullptr;
  const std::int64_t xl = L ? L->init : 0, xh = L ? std::int64_t{L->init} + L->max_count - 1 : 0;
  const std::int64_t emin = std::min(a.s * xl, a.s * xh) + a.o, emax = std::max(a.s * xl, a.s * xh) + a.o;
  if (emin < 0 || emax >= static_cast<std::int64_t>(s->len)) {
    fail(fname + ": " + it + ": array slot '" + s->name + "': element index " +
         (a.s ? std::to_string(a.s) + " * iv + " + std::to_string(a.o) + " for iv in [" + std::to_string(xl) + ", " +
                    std::to_string(xh) + "] spans [" + std::to_string(emin) + ", " + std::to_string(emax) + "]"
              : std::to_string(a.o)) +
         ", which is not provably inside [0, " + std::to_string(s->len) + ") (IR-SUBSET-V9.md §2)");
    return true;
  }
  Pending p;
  p.I = &I;
  p.what = Pending::arr;
  p.arg = s->arg;
  p.loop = a.s != 0 ? loop : -1;
  p.a = a;
  p.is_store = is_store;
  p.bb = I.getParent();
  pending.push_back(p);
  if (is_local(s)) {
    LocalAcc la;
    la.li = s->arg - static_cast<unsigned>(abi.slots.size());
    la.store = is_store;
    la.kind = a.s != 0 ? LocalAcc::stream : LocalAcc::konst;
    la.a = a;
    la.loop = p.loop;
    lacc[&I] = la;
  }
  return true;
}

// IR-SUBSET-V15.md §3: p = &local[x + off] with x an i32 value (or its
// zext/sext to i64) in exactly one getelementptr index over 4-byte elements,
// every other index constant.
bool FunctionChecker::local_index(const llvm::Value* p, const llvm::Value*& index, std::int64_t& off,
                                  std::string& why) const {
  std::int64_t bytes = 0;
  index = nullptr;
  int depth = 0;
  while (auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(p)) {
    if (++depth > 8) { why = "address chain too deep"; return false; }
    llvm::Type* t = g->getSourceElementType();
    const auto& dl = g->getModule()->getDataLayout();
    for (unsigned i = 0; i < g->getNumIndices(); ++i) {
      if (i > 0) {
        if (!llvm::isa<llvm::ArrayType>(t)) { why = "a getelementptr into a non-array type"; return false; }
        t = t->getArrayElementType();
      }
      const std::int64_t size = static_cast<std::int64_t>(dl.getTypeAllocSize(t).getFixedValue());
      const llvm::Value* ix = g->getOperand(i + 1);
      if (auto* c = as_cint(ix)) { bytes += c->getSExtValue() * size; continue; }
      if (index) { why = "two variable index terms"; return false; }
      if (size != 4) { why = "a variable index over a " + std::to_string(size) + "-byte element type (only 4-byte words)"; return false; }
      const llvm::Value* x = ix;
      if (auto* ce = llvm::dyn_cast<llvm::CastInst>(ix);
          ce && (ce->getOpcode() == llvm::Instruction::ZExt || ce->getOpcode() == llvm::Instruction::SExt) &&
          ce->getType()->isIntegerTy(64) && ce->getOperand(0)->getType()->isIntegerTy(32))
        x = ce->getOperand(0);
      if (!x->getType()->isIntegerTy(32) || llvm::isa<llvm::Constant>(x)) {
        why = "the variable index `" + text_of(ix) + "` is not an i32 value or its zext/sext to i64";
        return false;
      }
      index = x;
    }
    p = g->getPointerOperand();
  }
  if (!(llvm::isa<llvm::AllocaInst>(p) || arg_slot(p)) || !index) { why = "not a local array element with one variable index"; return false; }
  if (bytes % 4 != 0) { why = "byte offset " + std::to_string(bytes) + " is not a multiple of 4"; return false; }
  off = bytes / 4;
  return true;
}

// IR-SUBSET-V18.md §1: true if 0 <= x + off < n is proven from the IR;
// otherwise `why` names the missing bound.
bool FunctionChecker::index_proven(const llvm::Value* x, std::int64_t off, std::int64_t n, const llvm::Instruction& at,
                                   std::string& why) const {
  auto [lo, hi] = idx_range(x, 0);
  if (domt) branch_bounds(x, at, *domt, lo, hi);
  lo += off;
  hi += off;
  const std::string ix = "`" + text_of(x) + "`" + (off ? (off > 0 ? " + " : " - ") + std::to_string(off < 0 ? -off : off) : "");
  auto shown = [](std::int64_t v) {
    return v <= INT32_MIN ? std::string("unbounded") : v >= INT32_MAX ? std::string("unbounded") : std::to_string(v);
  };
  if (lo >= 0 && hi < n) return true;
  why = "the index " + ix + " has the proven range [" + shown(lo) + ", " + shown(hi) + "], not inside [0, " +
        std::to_string(n) + ")";
  if (hi >= n)
    why += hi >= INT32_MAX ? "; missing upper bound: no mask, clamp, shift or dominating compare bounds it below " + std::to_string(n)
                           : "; the upper bound " + std::to_string(hi) + " is >= N = " + std::to_string(n) +
                                 " (a mask needs 2^k <= N, a compare or clamp N - 1)";
  if (lo < 0)
    why += lo <= INT32_MIN ? "; missing lower bound: a signed index needs i >= 0 (a mask, an unsigned compare, a clamp "
                             "at 0 or a dominating i >= 0)"
                           : "; the lower bound " + std::to_string(lo) + " is below 0";
  return false;
}

// IR-SUBSET-V15.md §3: every alloca of the kernel becomes a local array.
void FunctionChecker::scan_locals(llvm::Function* fn, bool is_kernel, const std::string& fname) {
  lslots.clear();
  locals.clear();
  lindex.clear();
  lacc.clear();
  lifetimes.clear();
  local_words = 0;
  local_xfer = -1;
  for (llvm::BasicBlock& bb : *fn) {
    for (llvm::Instruction& I : bb) {
      auto* A = llvm::dyn_cast<llvm::AllocaInst>(&I);
      if (!A) continue;
      const std::string it = "`" + text_of(A) + "`";
      if (!is_kernel) {
        fail(fname + ": " + it + ": a local array in an internal function; helpers take and return float registers "
             "only (IR-SUBSET-V7.md §4), local arrays live in the kernel (IR-SUBSET-V15.md §3)");
        continue;
      }
      if (!A->isStaticAlloca() || &bb != &fn->getEntryBlock()) {
        fail(fname + ": " + it + ": a dynamic-size alloca (a variable length or an alloca outside the entry block); "
             "local arrays must have a fixed size (IR-SUBSET-V15.md §3)");
        continue;
      }
      llvm::Type* t = A->getAllocatedType();
      std::uint64_t n = 1;
      if (auto* at = llvm::dyn_cast<llvm::ArrayType>(t)) {
        n = at->getNumElements();
        t = at->getElementType();
      }
      const std::uint64_t cnt = llvm::cast<llvm::ConstantInt>(A->getArraySize())->getZExtValue();
      n *= cnt;
      if (!(t->isIntegerTy(32) || t->isFloatTy())) {
        std::string ts;
        llvm::raw_string_ostream os(ts);
        A->getAllocatedType()->print(os);
        fail(fname + ": " + it + ": local of type " + os.str() + "; only i32, float and one-dimensional arrays of them "
             "are local arrays (a bool or char array is i8: use int, IR-SUBSET-V15.md §3)");
        continue;
      }
      if (n < 1 || n > kMaxLocal) { fail(fname + ": " + it + ": local array of " + std::to_string(n) + " words"); continue; }
      // Escape: only getelementptr, load and store addresses and lifetime markers.
      std::string esc;
      std::function<void(const llvm::Value*, int)> users = [&](const llvm::Value* v, int depth) {
        for (const llvm::User* u : v->users()) {
          if (!esc.empty()) return;
          if (auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(u); g && g->getPointerOperand() == v && depth < 8) {
            users(g, depth + 1);
            continue;
          }
          if (auto* ld = llvm::dyn_cast<llvm::LoadInst>(u); ld && ld->getPointerOperand() == v && !ld->isVolatile()) continue;
          if (auto* st = llvm::dyn_cast<llvm::StoreInst>(u);
              st && st->getPointerOperand() == v && st->getValueOperand() != v && !st->isVolatile())
            continue;
          if (auto* c = llvm::dyn_cast<llvm::CallInst>(u)) {
            const auto id = c->getCalledFunction() ? c->getCalledFunction()->getIntrinsicID() : llvm::Intrinsic::not_intrinsic;
            if ((id == llvm::Intrinsic::lifetime_start || id == llvm::Intrinsic::lifetime_end) && v == A) continue;
            esc = "is passed to a call (`" + text_of(c) + "`)";
            if (id == llvm::Intrinsic::memset || id == llvm::Intrinsic::memcpy || id == llvm::Intrinsic::memmove)
              esc += "; a memset/memcpy that the IR rewrite could not turn into stores (constant size and value or a "
                     "constant source are needed)";
            return;
          }
          esc = "is used by `" + text_of(u) + "` (stored, compared, converted or selected)";
          return;
        }
      };
      users(A, 0);
      if (!esc.empty()) {
        fail(fname + ": " + it + ": the address of the local array escapes: it " + esc +
             "; only loads, stores and getelementptr may use it (IR-SUBSET-V15.md §3)");
        continue;
      }
      LocalArray la;
      la.alloca = A;
      la.name = A->hasName() ? A->getName().str() : "local" + std::to_string(locals.size());
      la.type = t->isFloatTy() ? Scalar::f32 : Scalar::i32;
      la.len = static_cast<std::uint32_t>(n);
      la.off = local_words;
      local_words += la.len;
      Slot s;
      s.arg = static_cast<unsigned>(abi.slots.size() + locals.size());
      s.name = la.name;
      s.kind = SlotKind::state_array;
      s.type = la.type;
      s.addr = abi.local_addr + la.off;
      s.len = la.len;
      lindex[A] = static_cast<unsigned>(locals.size());
      locals.push_back(la);
      lslots.push_back(s);
    }
  }
  if (!locals.empty() && abi.local_len == 0)
    fail(fname + ": the kernel has local arrays (" + std::to_string(local_words) + " words); the .abi must declare a "
         "local area `local <addr> <N>` (IR-SUBSET-V15.md §3)");
  else if (local_words > abi.local_len)
    fail(fname + ": the local arrays need " + std::to_string(local_words) + " words, but the .abi local area has " +
         std::to_string(abi.local_len) + " (IR-SUBSET-V15.md §3)");
}

// IR-SUBSET-V15.md §4: every local element read is written earlier in the
// same sample on every path. Forward over the layout (reverse post-order);
// back edges are ignored, which is sound because writes only add elements
// and the first pass of a loop sees the fewest. A constant-count loop adds,
// at its exit, the elements its address-stream stores wrote (every pass,
// one block that dominates the latch: the stream rule). lifetime.start and
// lifetime.end make the local unwritten again.
void FunctionChecker::check_local_init(const CheckedFunction& cf, const std::string& fname) {
  if (locals.empty()) return;
  using State = std::vector<std::vector<char>>;
  State empty;
  for (const LocalArray& l : locals) empty.push_back(std::vector<char>(l.len, 0));
  std::map<const llvm::BasicBlock*, State> out;
  auto range_of = [&](const CountedLoop& L, const Aff& a, std::int64_t& lo, std::int64_t& hi) {
    const std::int64_t x0 = L.init, x1 = std::int64_t{L.init} + L.max_count - 1;
    lo = std::min(a.s * x0, a.s * x1) + a.o;
    hi = std::max(a.s * x0, a.s * x1) + a.o;
  };
  for (const llvm::BasicBlock* bb : cf.layout) {
    State in;
    bool first = true;
    for (const llvm::BasicBlock* p : llvm::predecessors(bb)) {
      auto it = out.find(p);
      if (it == out.end()) continue;  // back edge
      State s = it->second;
      for (std::size_t l = 0; l < cf.loops.size(); ++l) {
        const CountedLoop& L = cf.loops[l];
        if (L.latch != p || L.exit != bb || !L.const_count) continue;
        for (auto& [I, a] : lacc) {
          if (!a.store || a.kind != LocalAcc::stream || a.loop != static_cast<int>(l)) continue;
          for (std::int64_t x = L.init; x < std::int64_t{L.init} + L.const_count; ++x) {
            const std::int64_t e = a.a.s * x + a.a.o;
            if (e >= 0 && e < static_cast<std::int64_t>(locals[a.li].len)) s[a.li][static_cast<std::size_t>(e)] = 1;
          }
        }
      }
      if (first) {
        in = s;
        first = false;
      } else {
        for (std::size_t l = 0; l < in.size(); ++l)
          for (std::size_t e = 0; e < in[l].size(); ++e) in[l][e] = in[l][e] && s[l][e];
      }
    }
    if (first) in = empty;
    std::set<std::tuple<unsigned, std::int64_t, std::int64_t>> pass;  // streams stored earlier in this block
    for (const llvm::Instruction& I : *bb) {
      if (auto* c = llvm::dyn_cast<llvm::CallInst>(&I); c && lifetimes.count(c)) {
        std::fill(in[lifetimes.at(c)].begin(), in[lifetimes.at(c)].end(), 0);
        continue;
      }
      auto f = lacc.find(&I);
      if (f == lacc.end()) continue;
      const LocalAcc& a = f->second;
      std::vector<char>& w = in[a.li];
      const std::int64_t n = static_cast<std::int64_t>(w.size());
      if (a.store) {
        if (a.kind == LocalAcc::konst) w[static_cast<std::size_t>(a.a.o)] = 1;
        if (a.kind == LocalAcc::stream) pass.insert({a.li, a.a.s, a.a.o});
        continue;
      }
      std::int64_t lo = 0, hi = n - 1;
      if (a.kind == LocalAcc::konst) {
        lo = hi = a.a.o;
      } else if (a.kind == LocalAcc::stream) {
        if (pass.count({a.li, a.a.s, a.a.o})) continue;
        range_of(cf.loops[static_cast<std::size_t>(a.loop)], a.a, lo, hi);
      } else {
        const auto r = i32_range(a.index, 0);
        lo = std::max<std::int64_t>(0, r.first + a.off);
        hi = std::min<std::int64_t>(n - 1, r.second + a.off);
      }
      std::vector<std::int64_t> miss;
      for (std::int64_t e = std::max<std::int64_t>(lo, 0); e <= std::min(hi, n - 1); ++e)
        if (!w[static_cast<std::size_t>(e)]) miss.push_back(e);
      if (!miss.empty()) {
        std::string els = std::to_string(miss.front());
        if (miss.size() > 1) els += (miss.size() == 2 ? ", " : " .. ") + std::to_string(miss.back());
        fail(fname + ": `" + text_of(&I) + "`: local array '" + locals[a.li].name + "' may be read before it is written "
             "in this sample (element" + (miss.size() > 1 ? "s " : " ") + els + " not written on every path to this "
             "load). A local array is not state: write every element the load can read first (constant indices, a "
             "memset, or a counted loop with a constant trip count), IR-SUBSET-V15.md §4");
        return;
      }
    }
    out[bb] = in;
  }
}

void FunctionChecker::v9_circ_call(const llvm::CallInst& C, Circ co, const std::string& fname, const std::string& it,
                                   int loop) {
  const llvm::Function* callee = C.getCalledFunction();
  auto* ft = callee->getFunctionType();
  llvm::LLVMContext& cx = C.getContext();
  llvm::Type* ret = co == Circ::read ? llvm::Type::getFloatTy(cx) : llvm::Type::getVoidTy(cx);
  llvm::Type* a1 = co == Circ::write ? llvm::Type::getFloatTy(cx) : llvm::Type::getInt32Ty(cx);
  if (ft->getReturnType() != ret || ft->isVarArg() || ft->getNumParams() != 2 || !ft->getParamType(0)->isPointerTy() ||
      ft->getParamType(1) != a1) {
    const char* want = co == Circ::read ? "float(ptr, i32)" : co == Circ::write ? "void(ptr, float)" : "void(ptr, i32)";
    fail(fname + ": " + it + ": @" + callee->getName().str() + " must be declared " + want +
         " (kernels/sharc_kernel.h, IR-SUBSET-V9.md §3)");
    return;
  }
  const Slot* s = arg_slot(C.getArgOperand(0));
  if (!s || s->kind != SlotKind::circ) {
    fail(fname + ": " + it + ": the first argument of @" + callee->getName().str() +
         " must be a circular buffer slot (kind circ) itself (IR-SUBSET-V9.md §3)");
    return;
  }
  Pending p;
  p.I = &C;
  p.what = co == Circ::read ? Pending::circ_read : co == Circ::write ? Pending::circ_write : Pending::circ_advance;
  p.arg = s->arg;
  p.loop = loop;
  p.bb = C.getParent();
  const llvm::Value* v = C.getArgOperand(1);
  if (co == Circ::write) {
    if (std::string why; !store_const_ok(v, why)) {
      fail(fname + ": " + it + ": " + why);
      return;
    }
    if (!llvm::isa<llvm::Instruction>(v) && !llvm::isa<llvm::ConstantInt>(v) && !llvm::isa<llvm::ConstantFP>(v)) {
      fail(fname + ": " + it + ": unsupported operand `" + text_of(v) + "`");
      return;
    }
  } else if (auto* c = as_cint(v)) {
    p.kconst = true;
    p.k = c->getSExtValue();
  } else if (auto* L = llvm::dyn_cast<llvm::LoadInst>(v); L && arg_slot(L->getPointerOperand()) &&
                                                         arg_slot(L->getPointerOperand())->kind == SlotKind::param &&
                                                         arg_slot(L->getPointerOperand())->type == Scalar::i32) {
    p.kload = L;
  } else {
    fail(fname + ": " + it + ": the " + (co == Circ::read ? "offset" : "step") + " of @" + callee->getName().str() +
         " must be a constant or a load of an i32 param slot: an M register is loaded only with Type 17 (constant) "
         "or Type 14 (from DM); R-to-M register moves are outside contract v0.9 (IR-SUBSET-V9.md §3)");
    return;
  }
  pending.push_back(p);
}

// Assigns DAG1 registers (I0-I6, M0-M7; I7 stays the sync double-buffer
// select) and the lowering form of every v0.9 memory operation.
void FunctionChecker::plan_dag(CheckedFunction& cf, const std::string& fname) {
  const std::size_t diag0 = diags.size();
  auto slot = [&](unsigned a) -> const Slot& {
    return a < abi.slots.size() ? abi.slots[a] : lslots[a - abi.slots.size()];
  };
  // ---- I registers: circular buffers (and their cursors) first.
  std::map<unsigned, int> ireg, creg;
  std::map<unsigned, bool> cursor, advances;
  for (const Pending& p : pending) {
    if (p.what == Pending::arr) continue;
    ireg[p.arg] = -1;
    if (p.what == Pending::circ_read && !(p.kconst && p.k == 0)) cursor[p.arg] = true;
    if (p.what == Pending::circ_advance) advances[p.arg] = true;
  }
  int next_i = 0;
  auto take_i = [&](const std::string& what) {
    if (next_i >= 7) {
      fail(fname + ": " + what + " needs an eighth DAG1 index register; I7 is reserved for the sync double-buffer "
           "select (I7 = wclk & 1) and is never postmodified (DOMAIN_V9 §3, IR-SUBSET-V9.md §4)");
      return -1;
    }
    return next_i++;
  };
  for (auto& [a, r] : ireg) {
    r = take_i("circular buffer '" + slot(a).name + "'");
    if (cursor.count(a)) creg[a] = take_i("the read cursor of circular buffer '" + slot(a).name + "'");
  }
  // IR-SUBSET-V15.md §3: one I register per local array with a data-dependent
  // index (B = I = its base for the whole sample; premodify leaves I unchanged).
  std::map<unsigned, int> vreg_i;
  for (const Pending& p : pending)
    if (p.vidx && !vreg_i.count(p.arg))
      vreg_i[p.arg] = take_i(std::string("the data-dependent index of ") + (p.table ? "array slot '" : "local array '") +
                             slot(p.arg).name + "'");
  // ---- M registers: constants (deduplicated) and param loads, in scan order.
  std::map<std::int64_t, int> mconst;
  std::vector<std::pair<int, std::int64_t>> mval;  // (M index, constant)
  std::map<const llvm::LoadInst*, int> mload;
  int next_m = 0;
  auto take_m = [&](const std::string& what) {
    if (next_m >= 8) {
      fail(fname + ": " + what + " needs a ninth DAG1 modify register (M0-M7, IR-SUBSET-V9.md §4)");
      return -1;
    }
    return next_m++;
  };
  auto mc = [&](std::int64_t v) {
    auto f = mconst.find(v);
    if (f != mconst.end()) return f->second;
    const int m = take_m("the modify value " + std::to_string(v));
    mconst[v] = m;
    if (m >= 0) mval.push_back({m, v});
    return m;
  };
  auto ml = [&](const llvm::LoadInst* L) {
    auto f = mload.find(L);
    if (f != mload.end()) return f->second;
    const int m = take_m("the param modify `" + text_of(L) + "`");
    mload[L] = m;
    return m;
  };
  // ---- local arrays at a data-dependent index (IR-SUBSET-V15.md §3): one shared
  // M register, loaded from the transfer word right before each access.
  if (!vreg_i.empty()) {
    const int mv = take_m("the data-dependent index of a local array");
    bool tables = false;
    for (const Pending& p : pending) tables = tables || (p.vidx && p.table);
    if (tables && abi.local_len == 0)
      fail(fname + ": a data-dependent index into an array slot reaches M through the index transfer word, a private "
           "word of the .abi local area: add `local <DM address> 1` (IR-SUBSET-V18.md §2)");
    if (local_xfer < 0) local_xfer = local_words++;
    for (const Pending& p : pending) {
      if (!p.vidx) continue;
      MemAccess m;
      m.kind = Acc::vidx;
      m.table = p.table;
      m.ireg = vreg_i[p.arg];
      m.mreg = mv;
      m.addr = abi.local_addr + static_cast<std::uint32_t>(local_xfer);
      m.index = p.index;
      m.off = p.voff;
      m.what = slot(p.arg).name + "[x" + (p.voff ? (p.voff > 0 ? " + " : " - ") + std::to_string(p.voff < 0 ? -p.voff : p.voff) : std::string()) + "]";
      cf.mem[p.I] = m;
    }
    if (local_words > abi.local_len)
      fail(fname + ": the local arrays and the index transfer word need " + std::to_string(local_words) +
           " words, but the .abi local area has " + std::to_string(abi.local_len) + " (IR-SUBSET-V15.md §3)");
  }
  // ---- circular operations
  std::set<std::size_t> fused;
  for (std::size_t i = 0; i < pending.size(); ++i) {
    const Pending& p = pending[i];
    if (p.what == Pending::arr || fused.count(i)) continue;
    const Slot& s = slot(p.arg);
    const std::string it = "`" + text_of(p.I) + "`";
    const std::int64_t L = s.len;
    auto in_range = [&](std::int64_t k, const char* what) {
      if (k <= -L || k >= L) {
        fail(fname + ": " + it + ": constant " + what + " " + std::to_string(k) + " on circular buffer '" + s.name +
             "' must satisfy |" + what + "| < L = " + std::to_string(L) + " (UM 4-11, DOMAIN_V9 §3)");
        return false;
      }
      return true;
    };
    MemAccess m;
    m.ireg = ireg[p.arg];
    if ((p.what == Pending::circ_read && p.kconst && p.k == 0) || p.what == Pending::circ_write) {
      std::size_t j = i + 1;
      while (j < pending.size() && (pending[j].what == Pending::arr || pending[j].arg != p.arg)) ++j;
      if (j < pending.size() && pending[j].what == Pending::circ_advance && pending[j].bb == p.bb && pending[j].kconst) {
        if (!in_range(pending[j].k, "step")) continue;
        m.mreg = mc(pending[j].k);
        fused.insert(j);
        cf.absorbed_list.push_back(pending[j].I);
        m.what = (p.what == Pending::circ_write ? "circ write + advance " : "circ read + advance ") + std::to_string(pending[j].k);
      } else {
        m.mreg = mc(0);
        m.what = p.what == Pending::circ_write ? "circ write (M = 0 checks B <= I < B + L)" : "circ read (M = 0 checks B <= I < B + L)";
      }
      m.kind = Acc::circ;
    } else if (p.what == Pending::circ_read) {
      if (p.kconst && !in_range(p.k, "offset")) continue;
      m.kind = Acc::cursor;
      m.creg = creg[p.arg];
      m.mreg = p.kconst ? mc(p.k) : ml(p.kload);
      m.addr = s.ptr;
      m.sync_ptr = advances.count(p.arg) != 0;
      m.what = "circ read at offset " + (p.kconst ? std::to_string(p.k) : std::string("from a param"));
    } else {
      if (p.kconst && !in_range(p.k, "step")) continue;
      m.kind = Acc::advance;
      m.mreg = p.kconst ? mc(p.k) : ml(p.kload);
      m.what = "circ advance " + (p.kconst ? std::to_string(p.k) : std::string("by a param")) + " (dummy read)";
    }
    cf.mem[p.I] = m;
  }
  for (auto& [L, m] : mload) {
    for (const llvm::User* u : L->users()) {
      auto* c = llvm::dyn_cast<llvm::CallInst>(u);
      const Circ co = c && c->getCalledFunction() ? circ_builtin_of(c->getCalledFunction()->getName().str()) : Circ::none;
      if (co == Circ::none || co == Circ::write || c->getArgOperand(1) != L || c->getArgOperand(0) == L) {
        fail(fname + ": `" + text_of(L) + "`: a param used as a circular offset or step is loaded into an M register "
             "(Type 14), so it may have no other use (a second load of an asynchronous param could differ, "
             "IR-SUBSET-V9.md §3)");
        break;
      }
    }
    MemAccess a;
    a.kind = Acc::mload;
    a.mreg = m;
    a.addr = arg_slot(L->getPointerOperand())->addr;
    a.what = "param " + arg_slot(L->getPointerOperand())->name + " into an M register";
    cf.mem[L] = a;
  }
  // ---- linear array streams
  struct Key { int loop; unsigned arg; std::int64_t s, o; bool operator<(const Key& k) const { return std::tie(loop, arg, s, o) < std::tie(k.loop, k.arg, k.s, k.o); } };
  std::vector<Key> keys;
  std::map<Key, std::vector<std::size_t>> acc;
  for (std::size_t i = 0; i < pending.size(); ++i) {
    const Pending& p = pending[i];
    if (p.what != Pending::arr || p.vidx) continue;
    const Slot& s = slot(p.arg);
    if (p.a.s == 0) {
      MemAccess m;
      m.kind = Acc::abs;
      m.addr = s.addr + static_cast<std::uint32_t>(p.a.o);
      m.what = s.name + "[" + std::to_string(p.a.o) + "]";
      cf.mem[p.I] = m;
      continue;
    }
    const Key k{p.loop, p.arg, p.a.s, p.a.o};
    if (!acc.count(k)) keys.push_back(k);
    acc[k].push_back(i);
  }
  std::map<int, int> count, base;
  for (const Key& k : keys) ++count[k.loop];
  const int circ_end = next_i;
  for (std::size_t l = 0; l < cf.loops.size(); ++l) {
    const int par = cf.loops[l].parent;
    base[static_cast<int>(l)] = par >= 0 ? base[par] + count[par] : circ_end;
  }
  std::map<int, int> used;
  std::set<int> linear;
  std::optional<llvm::DominatorTree> dt;
  if (!keys.empty()) dt.emplace(const_cast<llvm::Function&>(*pending[0].I->getFunction()));
  for (const Key& k : keys) {
    const Slot& s = slot(k.arg);
    const CountedLoop& L = cf.loops[static_cast<std::size_t>(k.loop)];
    // A stream register moves once per pass, at its last access: every access
    // of the stream must run exactly once per pass, in a fixed order (one
    // block that dominates the latch, so no conditional or skipped access).
    const llvm::BasicBlock* bb = pending[acc[k].front()].bb;
    bool once = dt->dominates(bb, L.latch);
    for (std::size_t i : acc[k]) once = once && pending[i].bb == bb;
    if (!once) {
      fail(fname + ": `" + text_of(pending[acc[k].back()].I) + "`: the address stream " + s.name + "[" +
           std::to_string(k.s) + " * iv + " + std::to_string(k.o) + "] is accessed conditionally or from several "
           "blocks of the loop; a postmodify stream needs every access once per pass in one block that dominates the "
           "latch (moves are unconditional, IR-SUBSET-V9.md §2)");
      continue;
    }
    const int r = base[k.loop] + used[k.loop]++;
    const std::string what = "the address stream " + s.name + "[" + std::to_string(k.s) + " * iv + " + std::to_string(k.o) + "]";
    if (r >= 7) {
      fail(fname + ": " + what + " needs an eighth DAG1 index register; I7 is reserved for the sync double-buffer "
           "select (I7 = wclk & 1) and is never postmodified (DOMAIN_V9 §3, IR-SUBSET-V9.md §4)");
      continue;
    }
    linear.insert(r);
    const std::uint32_t start = s.addr + static_cast<std::uint32_t>(k.s * L.init + k.o);
    DagOp d;
    // B and I both set by one B write (DOMAIN_V9 §2: a B write also sets I):
    // with L = 0 B is never read, but no DAG1 register is left undefined.
    d.reg = 'B';
    d.index = r;
    d.value = start;
    d.comment = what + " starts at " + s.name + "[" + std::to_string(k.s * L.init + k.o) + "] (B write also sets I)";
    cf.loop_setup[k.loop].push_back(d);
    const std::vector<std::size_t>& v = acc[k];
    for (std::size_t n = 0; n < v.size(); ++n) {
      MemAccess m;
      m.ireg = r;
      if (n + 1 < v.size()) {
        m.kind = Acc::pre;
        m.what = s.name + " stream, element of this pass (no update)";
      } else {
        m.kind = Acc::post;
        if (k.s >= -32 && k.s <= 31) {
          m.step = static_cast<std::int32_t>(k.s);
        } else {
          m.mreg = mc(k.s);
        }
        m.what = s.name + " stream, then I += " + std::to_string(k.s);
      }
      cf.mem[pending[v[n]].I] = m;
    }
  }
  // IR-SUBSET-V18.md §2: a table access at x + off (0 < off < N) uses its own
  // I register based at element off, so it shares M (= x) with the access at
  // x; only while DAG1 index registers are left over (else x + off is added).
  std::map<std::pair<unsigned, std::int64_t>, int> fold_i;
  {
    int top = next_i;
    for (int r : linear) top = std::max(top, r + 1);
    for (const Pending& p : pending) {
      if (!p.vidx || !p.table || p.voff <= 0 || p.voff >= static_cast<std::int64_t>(slot(p.arg).len)) continue;
      const auto key = std::make_pair(p.arg, p.voff);
      if (!fold_i.count(key)) {
        if (top >= 7) continue;
        fold_i[key] = top++;
      }
      MemAccess& m = cf.mem[p.I];
      m.ireg = fold_i[key];
      m.off = 0;
      m.what = slot(p.arg).name + "[x + " + std::to_string(p.voff) + "] (I based at element " + std::to_string(p.voff) + ")";
    }
  }
  if (diags.size() != diag0) return;
  // ---- prologue: B before I (a B write also sets I), then L, then I from the
  // pointer word; L = 0 for every linear stream register; M constants.
  for (auto& [a, r] : ireg) {
    const Slot& s = slot(a);
    cf.prologue.push_back({'B', r, DagOp::imm, s.addr, "circular buffer " + s.name + ": base (also sets I)"});
    cf.prologue.push_back({'L', r, DagOp::imm, s.len, "circular buffer " + s.name + ": length"});
    cf.prologue.push_back({'I', r, DagOp::load, s.ptr, "circular buffer " + s.name + ": saved index pointer (B <= p < B + L)"});
    if (creg.count(a)) {
      cf.prologue.push_back({'B', creg[a], DagOp::imm, s.addr, "read cursor of " + s.name + ": base"});
      cf.prologue.push_back({'L', creg[a], DagOp::imm, s.len, "read cursor of " + s.name + ": length"});
    }
  }
  for (auto& [a, r] : vreg_i)
    cf.prologue.push_back({'B', r, DagOp::imm, slot(a).addr,
                           (a < abi.slots.size() ? "array slot " : "local array ") + slot(a).name +
                               ": base (also sets I; premodify ignores L)"});
  for (auto& [key, r] : fold_i)
    cf.prologue.push_back({'B', r, DagOp::imm, slot(key.first).addr + static_cast<std::uint32_t>(key.second),
                           "array slot " + slot(key.first).name + ": element " + std::to_string(key.second) +
                               " (also sets I; premodify ignores L)"});
  for (int r : linear) cf.prologue.push_back({'L', r, DagOp::imm, 0u, "linear address stream (L = 0)"});
  for (auto& [m, v] : mval)
    cf.prologue.push_back({'M', m, DagOp::imm, static_cast<std::uint32_t>(v), "modify " + std::to_string(v)});
  // ---- epilogue: save the index pointers, restore L = 0 (the sync ABI preset).
  for (auto& [a, r] : ireg) {
    const Slot& s = slot(a);
    cf.epilogue.push_back({'I', r, DagOp::store, s.ptr, "save the index pointer of " + s.name});
  }
  for (auto& [a, r] : ireg) {
    cf.epilogue.push_back({'L', r, DagOp::imm, 0u, "restore L = 0 (sync ABI preset)"});
    if (creg.count(a)) cf.epilogue.push_back({'L', creg[a], DagOp::imm, 0u, "restore L = 0 (sync ABI preset)"});
  }
}

}  // namespace

std::optional<CheckedFunction> FunctionChecker::run(llvm::Function* fn, bool is_kernel,
                                                    std::vector<llvm::Function*>& callees) {
  const std::size_t diag0 = diags.size();
  const std::string fname = "@" + fn->getName().str();
  CheckedFunction cf;
  cf.fn = fn;
  cf.is_kernel = is_kernel;
  is_kernel_fn = is_kernel;
  curf = &cf;
  pending.clear();
  // Function attributes that change FP semantics.
  for (const char* attr : {"denormal-fp-math", "denormal-fp-math-f32"}) {
    if (fn->hasFnAttribute(attr)) {
      auto v = fn->getFnAttribute(attr).getValueAsString();
      if (v != "ieee,ieee" && v != "ieee")
        fail(fname + ": attribute " + attr + "=\"" + v.str() +
             "\" is not supported (the checker assumes IEEE IR semantics restricted to the domain, §5)");
    }
  }
  for (const char* attr : {"unsafe-fp-math", "no-nans-fp-math", "no-infs-fp-math", "no-signed-zeros-fp-math",
                           "approx-func-fp-math"}) {
    if (fn->hasFnAttribute(attr) && fn->getFnAttribute(attr).getValueAsString() == "true")
      fail(fname + ": function attribute " + attr + "=true is not supported (no fast-math, §4)");
  }
  if (!is_kernel) {
    // §9 internal helpers: float in, float out, no memory.
    if (!fn->getReturnType()->isFloatTy())
      fail(fname + ": an internal function must return float; its result comes back in a register (IR-SUBSET-V7.md §4)");
    if (fn->isVarArg()) fail(fname + ": varargs not supported");
    for (auto& a : fn->args())
      if (!a.getType()->isFloatTy())
        fail(fname + ": argument " + std::to_string(a.getArgNo()) +
             " is not float; internal call arguments are passed in F registers through PASS copies, and contract "
             "v0.7 has no integer register copy (IR-SUBSET-V7.md §4)");
  }
  if (diags.size() != diag0) return std::nullopt;
  if (fn->size() > 1) uses_cfg = true;
  scan_locals(fn, is_kernel, fname);  // IR-SUBSET-V15.md §3
  if (diags.size() != diag0) return std::nullopt;

  llvm::DominatorTree dt(*fn);
  llvm::LoopInfo li(dt);
  domt = &dt;

  // ---- §8 counted loops
  std::map<const llvm::Loop*, int> loop_index;
  std::vector<const llvm::Loop*> order;
  for (const llvm::Loop* top : li) {
    std::vector<const llvm::Loop*> st{top};
    while (!st.empty()) {  // preorder: outer before inner
      const llvm::Loop* l = st.back();
      st.pop_back();
      order.push_back(l);
      for (auto it = l->getSubLoops().rbegin(); it != l->getSubLoops().rend(); ++it) st.push_back(*it);
    }
  }
  std::map<const llvm::BranchInst*, RangeGuard> guards;
  std::map<const llvm::BranchInst*, std::string> guard_why;
  for (auto& bb : *fn) {
    auto* br = llvm::dyn_cast<llvm::BranchInst>(bb.getTerminator());
    if (!br || !br->isConditional() || !llvm::isa<llvm::ICmpInst>(br->getCondition())) continue;
    // IR-SUBSET-V15.md §1: a switch compare is a COMP(Rx, Ry) branch, never a range guard.
    if (br->getMetadata("sharc.switch")) continue;
    RangeGuard g;
    std::vector<const llvm::Instruction*> parts;
    std::string why;
    if (match_guard(br, g, parts, why)) {
      guards[br] = g;
      cf.absorbed_list.insert(cf.absorbed_list.end(), parts.begin(), parts.end());
    } else {
      guard_why[br] = why;
    }
  }
  std::set<const llvm::BranchInst*> latch_branches;
  for (const llvm::Loop* l : order) {
    uses_cfg = true;
    CountedLoop cl;
    cl.header = l->getHeader();
    cl.latch = l->getLoopLatch();
    cl.preheader = l->getLoopPreheader();
    cl.exit = l->getExitBlock();
    cl.depth = l->getLoopDepth();
    // A rejected parent has no index; the function is rejected anyway.
    cl.parent = l->getParentLoop() && loop_index.count(l->getParentLoop()) ? loop_index.at(l->getParentLoop()) : -1;
    std::string hdr;
    {
      llvm::raw_string_ostream os(hdr);
      cl.header->printAsOperand(os, false);
    }
    const std::string where = fname + ": loop with header " + hdr;
    if (cl.depth > kMaxLoops) {
      if (cl.depth == kMaxLoops + 1)
        fail(where + ": nesting depth " + std::to_string(cl.depth) + " exceeds the six loop stack levels (DOMAIN_V7 §2)");
      continue;
    }
    if (!cl.latch || !cl.preheader || !cl.exit || l->getExitingBlock() != cl.latch) {
      fail(where + ": only counted loops with one preheader, one latch that is the only exit, and one exit block are "
           "supported (DO UNTIL LCE, IR-SUBSET-V7.md §3)");
      continue;
    }
    auto* br = llvm::dyn_cast<llvm::BranchInst>(cl.latch->getTerminator());
    auto* ic = br && br->isConditional() ? llvm::dyn_cast<llvm::ICmpInst>(br->getCondition()) : nullptr;
    const llvm::PHINode* iv = nullptr;
    const llvm::Instruction* next = nullptr;
    const llvm::Value* n = nullptr;
    if (ic && ic->hasOneUse() && ic->getParent() == cl.latch &&
        (ic->getPredicate() == llvm::CmpInst::ICMP_EQ || ic->getPredicate() == llvm::CmpInst::ICMP_NE)) {
      const bool exit_on_true = br->getSuccessor(0) == cl.exit;
      const bool pred_ok = (ic->getPredicate() == llvm::CmpInst::ICMP_EQ) == exit_on_true;
      for (int side = 0; side < 2 && pred_ok && !iv; ++side) {
        auto* nx = llvm::dyn_cast<llvm::BinaryOperator>(ic->getOperand(side));
        if (!nx || nx->getOpcode() != llvm::Instruction::Add || !as_cint(nx->getOperand(1)) ||
            !as_cint(nx->getOperand(1))->isOne())
          continue;
        auto* phi = llvm::dyn_cast<llvm::PHINode>(nx->getOperand(0));
        if (!phi || phi->getParent() != cl.header || phi->getNumIncomingValues() != 2) continue;
        auto* init = as_cint(phi->getIncomingValueForBlock(cl.preheader));
        // Contract v0.9: a nonnegative constant start (IR-SUBSET-V9.md §2);
        // a start other than 0 needs a constant trip count (checked below).
        if (!init || init->isNegative() || init->getZExtValue() > kMaxCount || phi->getIncomingValueForBlock(cl.latch) != nx)
          continue;
        iv = phi;
        next = nx;
        n = ic->getOperand(1 - side);
        cl.init = static_cast<std::uint32_t>(init->getZExtValue());
      }
    }
    if (!iv) {
      fail(where + ": the exit test must be `icmp eq (add iv, 1), N` with iv = phi [0, preheader] (a counted loop "
           "of N passes, IR-SUBSET-V7.md §3); other loops are rejected");
      continue;
    }
    // Contract v0.9: the induction variable may be used, but only as an
    // affine index of array slots (IR-SUBSET-V9.md §2); the address stream
    // then lives in an I register and the counter itself is never read.
    if (!iv_index_only(iv, next, ic, cf.absorbed_list)) {
      fail(where + ": the loop uses its induction variable; the hardware loop counter is not readable in contract v0.7 "
           "(IR-SUBSET-V7.md §3)");
      continue;
    }
    if (auto* nc = as_cint(n)) {
      const std::uint64_t v0 = nc->getZExtValue();
      const std::uint64_t v = v0 >= cl.init ? v0 - cl.init : 0;  // passes from init to N - 1
      if (v < 1 || v > kMaxCount) {
        fail(where + ": constant trip count " + std::to_string(v) + " is outside 1..65535 (DOMAIN_V7 LCNTR)");
        continue;
      }
      cl.const_count = static_cast<std::uint32_t>(v);
      cl.max_count = cl.const_count;
    } else {
      if (cl.init != 0) {
        fail(where + ": a loop with a register trip count must start its induction variable at 0 (IR-SUBSET-V9.md §2)");
        continue;
      }
      if (auto* ni = llvm::dyn_cast<llvm::Instruction>(n); ni && l->contains(ni)) {
        fail(where + ": the trip count is computed inside the loop");
        continue;
      }
      // Find a range guard on n whose in-range edge reaches the preheader through single-predecessor blocks.
      const RangeGuard* found = nullptr;
      const llvm::BasicBlock* cur = cl.preheader;
      while (cur && !found) {
        const llvm::BasicBlock* p = cur->getSinglePredecessor();
        if (!p) break;
        auto* pbr = llvm::dyn_cast<llvm::BranchInst>(p->getTerminator());
        if (pbr) {
          auto it = guards.find(pbr);
          if (it != guards.end() && it->second.x == n && it->second.in == cur) found = &it->second;
        }
        cur = p;
      }
      std::string nt;
      {
        llvm::raw_string_ostream os(nt);
        n->printAsOperand(os, false);
      }
      if (!found) {
        fail(where + ": the trip count " + nt + " is not guarded to 1..65535 by a dominating range test (DOMAIN_V7 "
             "LCNTR; write `if (n >= 1 && n <= 65535)` around the loop, IR-SUBSET-V7.md §3)");
        continue;
      }
      if (found->lo < 1 || found->hi > kMaxCount) {
        fail(where + ": the trip count " + nt + " is only known to lie in [" + std::to_string(found->lo) + ", " +
             std::to_string(found->hi) + "]; DOMAIN_V7 needs 1..65535 (IR-SUBSET-V7.md §3)");
        continue;
      }
      cl.max_count = found->hi;
    }
    cl.count = n;
    cl.iv = iv;
    cl.next = next;
    latch_branches.insert(br);
    cf.absorbed_list.push_back(iv);
    cf.absorbed_list.push_back(next);
    cf.absorbed_list.push_back(ic);
    loop_index[l] = static_cast<int>(cf.loops.size());
    cf.loops.push_back(cl);
  }
  if (diags.size() != diag0) return std::nullopt;
  for (const llvm::BranchInst* lb : latch_branches) guards.erase(lb);

  // ---- layout: reverse post-order, the ret block last; loops must be contiguous.
  llvm::ReversePostOrderTraversal<llvm::Function*> rpot(fn);
  llvm::BasicBlock* ret_block = nullptr;
  for (llvm::BasicBlock* bb : rpot) {
    if (llvm::isa<llvm::ReturnInst>(bb->getTerminator())) {
      if (ret_block) { fail(fname + ": more than one return; merge the exits into one block (IR-SUBSET.md §3)"); return std::nullopt; }
      ret_block = bb;
      continue;
    }
    cf.layout.push_back(bb);
  }
  if (!ret_block) { fail(fname + ": no reachable return"); return std::nullopt; }
  cf.layout.push_back(ret_block);
  if (cf.layout.size() != fn->size()) { fail(fname + ": unreachable basic blocks"); return std::nullopt; }
  std::map<const llvm::BasicBlock*, std::size_t> lpos;
  for (std::size_t i = 0; i < cf.layout.size(); ++i) lpos[cf.layout[i]] = i;
  for (std::size_t li_i = 0; li_i < order.size(); ++li_i) {
    const llvm::Loop* l = order[li_i];
    CountedLoop& cl = cf.loops[static_cast<std::size_t>(loop_index.at(l))];
    const std::size_t h = lpos.at(cl.header), t = lpos.at(cl.latch);
    if (t < h || t - h + 1 != l->getNumBlocks()) {
      fail(fname + ": loop blocks are not contiguous in reverse post-order");
      return std::nullopt;
    }
    for (std::size_t i = h; i <= t; ++i) {
      cl.blocks.push_back(cf.layout[i]);
      cf.innermost[cf.layout[i]] = loop_index.at(l);  // inner loops come later in `order` and overwrite
    }
  }
  // Loop body control flow: only fall-through edges and the latches of this loop and its sub-loops.
  for (const CountedLoop& cl : cf.loops) {
    for (const llvm::BasicBlock* bb : cl.blocks) {
      auto* br = llvm::dyn_cast<llvm::BranchInst>(bb->getTerminator());
      if (!br) continue;
      if (br->isConditional() && !latch_branches.count(br)) {
        fail(fname + ": a conditional branch inside a counted loop body; contract v0.7 keeps loop bodies "
             "straight-line (DOMAIN_V7 §3, branches while a loop is active are unsupported_state). Use a select");
        return std::nullopt;
      }
      if (!br->isConditional() && lpos.at(br->getSuccessor(0)) != lpos.at(bb) + 1) {
        fail(fname + ": a loop body block does not fall through to its successor (a jump inside the loop would be "
             "needed, DOMAIN_V7 §3)");
        return std::nullopt;
      }
    }
    if (lpos.at(cl.header) != lpos.at(cl.preheader) + 1) {
      fail(fname + ": the loop preheader must directly precede the header");
      return std::nullopt;
    }
  }

  // ---- instructions
  std::map<const llvm::BasicBlock*, std::vector<std::pair<unsigned, unsigned>>> store_range;  // per block, per arg [min,max]
  auto slot_of = [&](const llvm::Value* p) -> const Slot* {
    auto* a = llvm::dyn_cast<llvm::Argument>(p);
    if (!is_kernel || !a || a->getArgNo() >= abi.slots.size()) return nullptr;
    return &abi.slots[a->getArgNo()];
  };
  auto scalar_ok = [&](llvm::Type* t, Scalar s) {
    return (s == Scalar::f32 && t->isFloatTy()) || (s == Scalar::i32 && t->isIntegerTy(32));
  };
  auto check_operand = [&](const llvm::Instruction& I, const llvm::Value* v) {
    if (llvm::isa<llvm::UndefValue>(v)) {  // includes poison
      fail(fname + ": `" + text_of(&I) + "`: undef/poison operands are not supported");
      return;
    }
    if (llvm::isa<llvm::Instruction>(v) || llvm::isa<llvm::ConstantFP>(v) || llvm::isa<llvm::ConstantInt>(v)) return;
    if (llvm::isa<llvm::Argument>(v)) {
      if (!is_kernel) return;  // helper parameters are float registers
      fail(fname + ": `" + text_of(&I) + "`: pointer arguments may only be used as load/store addresses");
      return;
    }
    fail(fname + ": `" + text_of(&I) + "`: unsupported operand `" + text_of(v) + "`");
  };
  // IR-SUBSET-V12.md §1: a pointer select or phi may only be (part of) the
  // address of loads: every user is a load through it, or another pointer
  // select (as an arm) or pointer phi with the same property.
  std::function<bool(const llvm::Value*, int)> ptr_users_loads = [&](const llvm::Value* v, int depth) -> bool {
    if (depth > 8) return false;
    for (const llvm::User* u : v->users()) {
      if (auto* ld = llvm::dyn_cast<llvm::LoadInst>(u); ld && ld->getPointerOperand() == v) continue;
      if (auto* sel = llvm::dyn_cast<llvm::SelectInst>(u);
          sel && sel->getType()->isPointerTy() && sel->getCondition() != v && ptr_users_loads(sel, depth + 1))
        continue;
      if (auto* ph = llvm::dyn_cast<llvm::PHINode>(u); ph && ph->getType()->isPointerTy() && ptr_users_loads(ph, depth + 1))
        continue;
      return false;
    }
    return true;
  };
  constexpr unsigned kMaxCandidates = 8;
  // IR-SUBSET-V12.md §1: the address of load L is a tree of pointer selects
  // (and, at the root only, one pointer phi in L's block) whose every leaf is a
  // readable scalar slot argument of L's type. `leaves` collects the leaf slots.
  std::function<bool(const llvm::LoadInst&, const llvm::Value*, bool, std::set<unsigned>&, unsigned&, std::string&)>
      chosen_ok = [&](const llvm::LoadInst& L, const llvm::Value* p, bool root, std::set<unsigned>& leaves, unsigned& n,
                      std::string& why) -> bool {
    if (auto* a = llvm::dyn_cast<llvm::Argument>(p)) {
      const Slot* s = slot_of(a);
      if (!s) { why = "candidate `" + text_of(p) + "` is not a kernel slot argument"; return false; }
      if (!(s->kind == SlotKind::sync_in || s->kind == SlotKind::param || s->kind == SlotKind::state)) {
        why = "candidate slot '" + s->name + "' is " + kind_name(s->kind) +
              "; only sync_in, param and state slots (one word each, always readable) can be chosen";
        return false;
      }
      if (!scalar_ok(L.getType(), s->type)) {
        why = "candidate slot '" + s->name + "' is declared " + scalar_name(s->type);
        return false;
      }
      leaves.insert(a->getArgNo());
      if (++n > kMaxCandidates) {
        why = "more than " + std::to_string(kMaxCandidates) + " candidate pointers";
        return false;
      }
      return true;
    }
    if (auto* sel = llvm::dyn_cast<llvm::SelectInst>(p); sel && sel->getType()->isPointerTy()) {
      if (llvm::isa<llvm::UndefValue>(sel->getCondition())) { why = "an undef/poison select condition"; return false; }
      return chosen_ok(L, sel->getTrueValue(), false, leaves, n, why) && chosen_ok(L, sel->getFalseValue(), false, leaves, n, why);
    }
    if (auto* ph = llvm::dyn_cast<llvm::PHINode>(p); ph && ph->getType()->isPointerTy()) {
      if (!root || ph->getParent() != L.getParent()) {
        why = "a pointer phi is accepted only as the address of a load in its own block (not inside a select of pointers)";
        return false;
      }
      if (cf.innermost.count(ph->getParent())) { why = "a pointer phi inside a counted loop"; return false; }
      for (const llvm::BasicBlock* pb : ph->blocks())
        if (!store_range.count(pb)) { why = "a pointer phi with an incoming back edge"; return false; }
      for (unsigned i = 0; i < ph->getNumIncomingValues(); ++i)
        if (!chosen_ok(L, ph->getIncomingValue(i), false, leaves, n, why)) return false;
      return true;
    }
    why = "candidate `" + text_of(p) + "` is not a kernel slot argument (a GEP, an array element or another pointer)";
    return false;
  };
  auto fmf_ok = [&](const llvm::Instruction& I) {
    if (auto* fp = llvm::dyn_cast<llvm::FPMathOperator>(&I)) {
      llvm::FastMathFlags f = fp->getFastMathFlags();
      if (f.any()) {
        std::string s;
        if (f.allowReassoc()) s += " reassoc";
        if (f.noNaNs()) s += " nnan";
        if (f.noInfs()) s += " ninf";
        if (f.noSignedZeros()) s += " nsz";
        if (f.allowReciprocal()) s += " arcp";
        if (f.allowContract()) s += " contract";
        if (f.approxFunc()) s += " afn";
        fail(fname + ": `" + text_of(&I) + "`: fast-math flags {" + s +
             " } are not supported (IR-SUBSET.md §4: FP contraction and fast-math are disabled)");
        return false;
      }
    }
    return true;
  };

  std::vector<std::pair<unsigned, unsigned>> at_ret;
  for (llvm::BasicBlock* bbp : cf.layout) {
    llvm::BasicBlock& bb = *bbp;
    const bool in_loop = cf.innermost.count(&bb) != 0;
    // Store counts on entry: min/max over forward predecessors (stores never occur in loops).
    std::vector<std::pair<unsigned, unsigned>> cnt(abi.slots.size(), {0u, 0u});
    bool first_pred = true;
    for (const llvm::BasicBlock* p : llvm::predecessors(&bb)) {
      auto it = store_range.find(p);
      if (it == store_range.end()) continue;  // back edge
      for (std::size_t a = 0; a < cnt.size(); ++a) {
        if (first_pred) cnt[a] = it->second[a];
        else cnt[a] = {std::min(cnt[a].first, it->second[a].first), std::max(cnt[a].second, it->second[a].second)};
      }
      first_pred = false;
    }
    const int loop_here = in_loop ? cf.innermost.at(&bb) : -1;
    for (auto& I : bb) {
      const std::string it = "`" + text_of(&I) + "`";
      if (cf.absorbed(&I)) continue;
      if (I.isTerminator()) {
        if (auto* r = llvm::dyn_cast<llvm::ReturnInst>(&I)) {
          if (is_kernel && r->getReturnValue()) fail(fname + ": " + it + ": only `ret void` terminates a kernel");
          if (!is_kernel) {
            if (!r->getReturnValue()) fail(fname + ": " + it + ": an internal function returns a float");
            else check_operand(I, r->getReturnValue());
          }
          continue;
        }
        auto* br = llvm::dyn_cast<llvm::BranchInst>(&I);
        if (!br) {
          fail(fname + ": " + it + ": terminator '" + std::string(I.getOpcodeName()) +
               "' is not supported (only br and ret, IR-SUBSET.md §3; switch: IR-SUBSET-V15.md §1)");
          continue;
        }
        if (!br->isConditional() || latch_branches.count(br) || guards.count(br)) continue;
        if (auto gw = guard_why.find(br); gw != guard_why.end()) {
          auto* ic = llvm::cast<llvm::ICmpInst>(br->getCondition());
          std::string cwhy;
          if (icmp_comp_ok(ic, cwhy)) {
            // Contract v0.8: COMP(Rx, Ry); IF cond JUMP (IR-SUBSET-V8.md §1), for
            // a compare with any uses in any dominating block (IR-SUBSET-V11.md §1).
            if (br->getSuccessor(0) == br->getSuccessor(1)) { fail(fname + ": " + it + ": both successors are equal"); continue; }
            uses_cfg = true;
            continue;
          }
          fail(fname + ": " + it + ": integer branch condition `" + text_of(br->getCondition()) + "`: " + gw->second +
               " (IR-SUBSET-V7.md §2: only range tests lo <= x <= hi on an i32 value with constants are lowered)" +
               (cwhy.empty() ? "" : "; not a COMP(Rx, Ry) compare either: " + cwhy + " (IR-SUBSET-V8.md §1)"));
          continue;
        }
        // An fcmp (IR-SUBSET-V7.md §1) or any other i1 value (IR-SUBSET-V11.md §1);
        // the condition itself is checked as an instruction.
        if (br->getSuccessor(0) == br->getSuccessor(1)) { fail(fname + ": " + it + ": both successors are equal"); continue; }
        uses_cfg = true;
        continue;
      }
      switch (I.getOpcode()) {
        case llvm::Instruction::PHI: {
          auto& P = llvm::cast<llvm::PHINode>(I);
          if (P.getType()->isPointerTy()) {
            // IR-SUBSET-V12.md §1: only as the address of loads, checked with each load.
            if (!ptr_users_loads(&P, 0)) {
              fail(fname + ": " + it + ": a pointer phi may only be the address of loads (a load through a chosen "
                   "slot pointer, IR-SUBSET-V12.md §1); stores through it and other uses are outside the slot model");
              break;
            }
            cf.absorbed_list.push_back(&I);
            break;
          }
          // float (IR-SUBSET-V7.md §1); i32 and i1 with the v0.8 integer copy
          // `Rn = PASS Rx` (IR-SUBSET-V11.md §1). Counted-loop induction
          // variables are lowered to LCNTR and never reach this point.
          if (!P.getType()->isFloatTy() && !P.getType()->isIntegerTy(32) && !P.getType()->isIntegerTy(1)) {
            fail(fname + ": " + it + ": only float, i32 and i1 phi nodes are supported (IR-SUBSET-V7.md §1, "
                 "IR-SUBSET-V11.md §1)");
            break;
          }
          if (std::string bad; P.getType()->isIntegerTy(1) && !i1_users_ok(P, bad)) {
            fail(fname + ": " + it + i1_use_msg(bad));
            break;
          }
          for (unsigned i = 0; i < P.getNumIncomingValues(); ++i) check_operand(I, P.getIncomingValue(i));
          break;
        }
        case llvm::Instruction::Load: {
          auto& L = llvm::cast<llvm::LoadInst>(I);
          if (!L.isVolatile() && !L.isAtomic() && v9_access(I, L.getPointerOperand(), false, fname, it, loop_here)) break;
          const Slot* s = slot_of(L.getPointerOperand());
          if (L.isVolatile() || L.isAtomic()) { fail(fname + ": " + it + ": volatile/atomic loads are not supported"); break; }
          if (!s && (llvm::isa<llvm::SelectInst>(L.getPointerOperand()) || llvm::isa<llvm::PHINode>(L.getPointerOperand()))) {
            // IR-SUBSET-V12.md §1: a load through a chosen slot pointer is the
            // loads of every candidate and a select/phi of the values.
            std::set<unsigned> leaves;
            unsigned n = 0;
            std::string why;
            if (!chosen_ok(L, L.getPointerOperand(), true, leaves, n, why)) {
              fail(fname + ": " + it + ": a load through a chosen pointer: " + why + " (IR-SUBSET-V12.md §1)");
              break;
            }
            if (auto* ph = llvm::dyn_cast<llvm::PHINode>(L.getPointerOperand())) {
              // The candidates are loaded at the end of each predecessor: no
              // store to any of them may come between the block start and L.
              for (const llvm::Instruction& J : bb) {
                if (&J == &L) break;
                auto* st = llvm::dyn_cast<llvm::StoreInst>(&J);
                auto* a = st ? llvm::dyn_cast<llvm::Argument>(st->getPointerOperand()) : nullptr;
                if (a && leaves.count(a->getArgNo())) {
                  fail(fname + ": " + it + ": a load through a pointer phi after a store to its candidate slot '" +
                       abi.slots[a->getArgNo()].name + "' in the same block; the candidates are loaded in the "
                       "predecessors (IR-SUBSET-V12.md §1)");
                  break;
                }
              }
              (void)ph;
            }
            uses_s2 = true;
            break;
          }
          if (!s) {
            fail(fname + ": " + it + ": load address must be a kernel argument (slot) itself; pointer arithmetic, "
                 "GEPs and other pointers are outside the slot model (MEMORY-MODEL.md §3)");
            break;
          }
          if (s->kind == SlotKind::sync_out)
            fail(fname + ": " + it + ": slot '" + s->name + "' is sync_out (write-only)");
          if (!scalar_ok(L.getType(), s->type))
            fail(fname + ": " + it + ": slot '" + s->name + "' is declared " + scalar_name(s->type));
          break;
        }
        case llvm::Instruction::Store: {
          auto& S = llvm::cast<llvm::StoreInst>(I);
          if (!S.isVolatile() && !S.isAtomic() && v9_access(I, S.getPointerOperand(), true, fname, it, loop_here)) {
            check_operand(I, S.getValueOperand());
            break;
          }
          const Slot* s = slot_of(S.getPointerOperand());
          if (S.isVolatile() || S.isAtomic()) { fail(fname + ": " + it + ": volatile/atomic stores are not supported"); break; }
          if (!s) {
            fail(fname + ": " + it + ": store address must be a kernel argument (slot) itself (MEMORY-MODEL.md §3)");
            break;
          }
          if (in_loop) {
            fail(fname + ": " + it + ": a store inside a counted loop; slot writes happen once per sample "
                 "(IR-SUBSET-V7.md §3)");
            break;
          }
          if (s->kind == SlotKind::sync_in || s->kind == SlotKind::param)
            fail(fname + ": " + it + ": slot '" + s->name + "' is " + kind_name(s->kind) + " (read-only)");
          if (s->kind == SlotKind::async_in)
            fail(fname + ": " + it + ": slot '" + s->name + "' is async_in (read-only; writing an async pad is "
                 "async_out, phase 2, IR-SUBSET-V17.md §3)");
          if (!scalar_ok(S.getValueOperand()->getType(), s->type))
            fail(fname + ": " + it + ": slot '" + s->name + "' is declared " + scalar_name(s->type));
          check_operand(I, S.getValueOperand());
          if (std::string why; !store_const_ok(S.getValueOperand(), why)) fail(fname + ": " + it + ": " + why);
          const unsigned a = llvm::cast<llvm::Argument>(S.getPointerOperand())->getArgNo();
          cnt[a].first++;
          cnt[a].second++;
          break;
        }
        case llvm::Instruction::FAdd:
        case llvm::Instruction::FSub:
        case llvm::Instruction::FMul: {
          if (!I.getType()->isFloatTy()) { fail(fname + ": " + it + ": only `float` (binary32) arithmetic is supported"); break; }
          if (!fmf_ok(I)) break;
          check_operand(I, I.getOperand(0));
          check_operand(I, I.getOperand(1));
          if (llvm::isa<llvm::Constant>(I.getOperand(0)) && llvm::isa<llvm::Constant>(I.getOperand(1)))
            fail(fname + ": " + it + ": constant expression should have been folded");
          break;
        }
        case llvm::Instruction::Add:
        case llvm::Instruction::Sub: {
          const bool sub = I.getOpcode() == llvm::Instruction::Sub;
          if (!I.getType()->isIntegerTy(32) && !I.getType()->isIntegerTy(64)) {
            fail(fname + ": " + it + (sub ? ": only i32 and i64 sub are supported (IR-SUBSET-V8.md §2)"
                                          : ": only i32 add is supported (i64 add: IR-SUBSET-V8.md §2)"));
            break;
          }
          // IR-SUBSET-V11.md §2: nsw/nuw on i32 only add poison cases, which the
          // interpreter marks out of domain; the emitted add/sub wraps.
          auto* ob = llvm::cast<llvm::OverflowingBinaryOperator>(&I);
          if ((ob->hasNoSignedWrap() || ob->hasNoUnsignedWrap()) && I.getType()->isIntegerTy(64)) {
            fail(fname + ": " + it + ": nsw/nuw flags on an i64 add/sub are not supported (the carry chain wraps; "
                 "IR-SUBSET-V8.md §2, IR-SUBSET-V11.md §2)");
            break;
          }
          check_operand(I, I.getOperand(0));
          check_operand(I, I.getOperand(1));
          break;
        }
        case llvm::Instruction::Mul: {
          // IR-SUBSET-V12.md §3: i32 mul by a constant, expanded into v0.10
          // LSHIFT by immediate counts and v0.8 add/sub (no multiply form).
          if (!I.getType()->isIntegerTy(32)) {
            fail(fname + ": " + it + ": opcode 'mul' is outside the supported IR subset (IR-SUBSET.md §4; "
                 "IR-SUBSET-V12.md §3 lowers only i32 mul by a constant)");
            break;
          }
          const bool c0 = llvm::isa<llvm::ConstantInt>(I.getOperand(0)), c1 = llvm::isa<llvm::ConstantInt>(I.getOperand(1));
          if (c0 && c1) { fail(fname + ": " + it + ": constant expression should have been folded"); break; }
          if (!c0 && !c1) {
            fail(fname + ": " + it + ": mul of two non-constant i32 values: no contract has an integer multiply, and "
                 "only mul by a constant is lowered (shifts and adds, IR-SUBSET-V12.md §3)");
            break;
          }
          check_operand(I, I.getOperand(0));
          check_operand(I, I.getOperand(1));
          break;
        }
        case llvm::Instruction::And:
        case llvm::Instruction::Or:
        case llvm::Instruction::Xor:
          // Contract v0.8 logic ops; i64 operates on the two 32-bit halves
          // (IR-SUBSET-V8.md §2). `or disjoint` is checked by the interpreter.
          if (!I.getType()->isIntegerTy(32) && !I.getType()->isIntegerTy(64) && !I.getType()->isIntegerTy(1)) {
            fail(fname + ": " + it + ": only i32 and i64 logic ops are supported (IR-SUBSET-V8.md §2), and i1 logic "
                 "(IR-SUBSET-V11.md §1)");
            break;
          }
          if (std::string bad; I.getType()->isIntegerTy(1) && !i1_users_ok(I, bad)) {
            fail(fname + ": " + it + i1_use_msg(bad));
            break;
          }
          check_operand(I, I.getOperand(0));
          check_operand(I, I.getOperand(1));
          break;
        case llvm::Instruction::Shl:
        case llvm::Instruction::LShr:
        case llvm::Instruction::AShr: {
          auto* amt = as_cint(I.getOperand(1));
          if (I.getType()->isIntegerTy(64) && I.getOpcode() != llvm::Instruction::AShr && amt && amt->getZExtValue() == 32) {
            check_operand(I, I.getOperand(0));
            break;
          }
          if (!I.getType()->isIntegerTy(32)) {
            fail(fname + ": " + it + ": shifts are supported only as i64 shl/lshr by exactly 32, which move a 32-bit "
                 "half (IR-SUBSET-V8.md §2), or as i32 shl/lshr/ashr on the contract v0.10 shifter (IR-SUBSET-V10.md §1)");
            break;
          }
          // Contract v0.10 (IR-SUBSET-V10.md §1-§2). nuw/nsw/exact only add
          // poison cases, which the interpreter marks out of domain.
          if (amt && llvm::isa<llvm::ConstantInt>(I.getOperand(0))) {
            fail(fname + ": " + it + ": constant expression should have been folded");
            break;
          }
          if (amt && amt->getZExtValue() >= 32) {
            fail(fname + ": " + it + ": shift amount " + std::to_string(amt->getZExtValue()) +
                 " is >= 32, which is poison in LLVM IR (IR-SUBSET-V10.md §1)");
            break;
          }
          check_operand(I, I.getOperand(0));
          check_operand(I, I.getOperand(1));
          break;
        }
        case llvm::Instruction::ZExt:
        case llvm::Instruction::SExt:
        case llvm::Instruction::Trunc: {
          const bool z = I.getOpcode() == llvm::Instruction::ZExt;
          if (I.getOpcode() != llvm::Instruction::Trunc && I.getType()->isIntegerTy(64) &&
              I.getOperand(0)->getType()->isIntegerTy(32) && !I.use_empty()) {
            // IR-SUBSET-V15.md §3: the widened index of a local array element; no code.
            bool idx_only = true;
            for (const llvm::User* u : I.users()) {
              auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(u);
              const Slot* s = g ? array_base(g) : nullptr;
              if (!g || g->getPointerOperand() == &I || !s) idx_only = false;  // local or array slot (V18)
            }
            if (idx_only) {
              check_operand(I, I.getOperand(0));
              cf.absorbed_list.push_back(&I);
              break;
            }
          }
          llvm::Type* from = I.getOperand(0)->getType();
          // Contract v0.10 bit fields (IR-SUBSET-V10.md §3): trunc i32 to iN
          // (1 <= N <= 31) feeding only sext/zext back to i32. The trunc
          // emits nothing; each extension becomes FEXT x BY 0:N [(SE)].
          const unsigned fw = from->isIntegerTy() ? from->getIntegerBitWidth() : 0;
          if (I.getOpcode() == llvm::Instruction::Trunc && from->isIntegerTy(32) && I.getType()->getIntegerBitWidth() < 32) {
            bool ok = true;
            for (const llvm::User* u : I.users()) {
              auto* e = llvm::dyn_cast<llvm::CastInst>(u);
              if (!e || !(e->getOpcode() == llvm::Instruction::SExt || e->getOpcode() == llvm::Instruction::ZExt) ||
                  !e->getType()->isIntegerTy(32))
                ok = false;
            }
            if (!ok) {
              fail(fname + ": " + it + ": a trunc of an i32 to i" + std::to_string(I.getType()->getIntegerBitWidth()) +
                   " may only feed sext/zext back to i32 (a bit field, FEXT, IR-SUBSET-V10.md §3)");
              break;
            }
            check_operand(I, I.getOperand(0));
            cf.absorbed_list.push_back(&I);
            break;
          }
          if (I.getOpcode() != llvm::Instruction::Trunc && I.getType()->isIntegerTy(32) && fw == 1 &&
              !llvm::isa<llvm::TruncInst>(I.getOperand(0))) {
            // IR-SUBSET-V11.md §1: an i1 value as 0/1 (zext) or 0/-1 (sext).
            check_operand(I, I.getOperand(0));
            break;
          }
          if (I.getOpcode() != llvm::Instruction::Trunc && I.getType()->isIntegerTy(32) && fw >= 1 && fw < 32) {
            auto* t = llvm::dyn_cast<llvm::TruncInst>(I.getOperand(0));
            if (!t || !t->getOperand(0)->getType()->isIntegerTy(32)) {
              fail(fname + ": " + it + ": sext/zext to i32 is supported only of a trunc of an i32 value (FEXT, "
                   "IR-SUBSET-V10.md §3)");
              break;
            }
            break;
          }
          if (I.getOpcode() == llvm::Instruction::SExt) {
            fail(fname + ": " + it + ": opcode 'sext' is outside the supported IR subset (IR-SUBSET.md §4; contract "
                 "v0.10 accepts only sext of a trunc i32 to iN back to i32, IR-SUBSET-V10.md §3)");
            break;
          }
          if (!(z ? (from->isIntegerTy(32) && I.getType()->isIntegerTy(64))
                  : (from->isIntegerTy(64) && I.getType()->isIntegerTy(32)))) {
            fail(fname + ": " + it + (z ? ": only zext i32 to i64 is supported (IR-SUBSET-V8.md §2)"
                                        : ": only trunc i64 to i32 is supported (IR-SUBSET-V8.md §2)"));
            break;
          }
          check_operand(I, I.getOperand(0));
          break;
        }
        case llvm::Instruction::FNeg:
          if (!I.getType()->isFloatTy()) { fail(fname + ": " + it + ": only `float` (binary32) arithmetic is supported"); break; }
          if (!fmf_ok(I)) break;
          check_operand(I, I.getOperand(0));
          break;
        case llvm::Instruction::FPToSI:
          if (!I.getOperand(0)->getType()->isFloatTy() || !I.getType()->isIntegerTy(32)) {
            fail(fname + ": " + it + ": only fptosi float to i32 (TRUNC Fx) is supported (IR-SUBSET-V8.md §3)");
            break;
          }
          check_operand(I, I.getOperand(0));
          break;
        case llvm::Instruction::SIToFP: {
          if (!I.getOperand(0)->getType()->isIntegerTy(32) || !I.getType()->isFloatTy()) {
            fail(fname + ": " + it + ": only sitofp i32 to float is supported (IR-SUBSET-V8.md §3)");
            break;
          }
          const auto r = i32_range(I.getOperand(0), 0);
          if (r.first < -(1ll << 24) || r.second > (1ll << 24)) {
            fail(fname + ": " + it + ": the operand is not provably within [-2^24, 2^24] (known range [" +
                 std::to_string(r.first) + ", " + std::to_string(r.second) +
                 "]); FLOAT Rx rounds toward zero while sitofp rounds to nearest, so they agree only on exact values. "
                 "Clamp the value first, or call __sharc_float (IR-SUBSET-V8.md §3)");
            break;
          }
          check_operand(I, I.getOperand(0));
          break;
        }
        case llvm::Instruction::Alloca:
          // IR-SUBSET-V15.md §3: checked by scan_locals; no code.
          cf.absorbed_list.push_back(&I);
          break;
        case llvm::Instruction::Call: {
          auto& C = llvm::cast<llvm::CallInst>(I);
          llvm::Function* callee = C.getCalledFunction();
          if (callee && (callee->getIntrinsicID() == llvm::Intrinsic::lifetime_start ||
                         callee->getIntrinsicID() == llvm::Intrinsic::lifetime_end)) {
            // IR-SUBSET-V15.md §4: no code; the local is unwritten again after it.
            auto* al = llvm::dyn_cast<llvm::AllocaInst>(C.getArgOperand(1));
            if (!al || !lindex.count(al)) {
              fail(fname + ": " + it + ": a lifetime marker of something other than a local array");
              break;
            }
            lifetimes[&C] = lindex.at(al);
            cf.absorbed_list.push_back(&I);
            break;
          }
          if (callee && !callee->isDeclaration() && callee->hasLocalLinkage()) {
            if (in_loop) {
              fail(fname + ": " + it + ": a call inside a counted loop body; CALL is a branch, and branches while a loop "
                   "is active are unsupported_state (DOMAIN_V7 §3)");
              break;
            }
            for (unsigned i = 0; i < C.arg_size(); ++i) check_operand(I, C.getArgOperand(i));
            if (std::find(callees.begin(), callees.end(), callee) == callees.end()) callees.push_back(callee);
            uses_cfg = true;
            break;
          }
          if (const Circ co = callee && callee->isDeclaration() ? circ_builtin_of(callee->getName().str()) : Circ::none;
              co != Circ::none) {
            v9_circ_call(C, co, fname, it, loop_here);  // contract v0.9 (IR-SUBSET-V9.md §3)
            break;
          }
          if (callee && callee->isIntrinsic()) {
            const auto id = callee->getIntrinsicID();
            if (id == llvm::Intrinsic::fshl || id == llvm::Intrinsic::fshr) {
              // Contract v0.10 rotates: fsh(x, x, c) = ROT (IR-SUBSET-V10.md §2).
              if (!C.getType()->isIntegerTy(32)) {
                fail(fname + ": " + it + ": only i32 funnel shifts (rotates) are supported (IR-SUBSET-V10.md §2)");
                break;
              }
              if (C.getArgOperand(0) != C.getArgOperand(1)) {
                fail(fname + ": " + it + ": a funnel shift of two different values; only rotates @llvm.fshl/fshr.i32(x, "
                     "x, c) map to ROT (IR-SUBSET-V10.md §2)");
                break;
              }
              if (llvm::isa<llvm::ConstantInt>(C.getArgOperand(0)) && llvm::isa<llvm::ConstantInt>(C.getArgOperand(2))) {
                fail(fname + ": " + it + ": constant expression should have been folded");
                break;
              }
              check_operand(I, C.getArgOperand(0));
              check_operand(I, C.getArgOperand(2));
              break;
            }
            // Contract v0.8 intrinsics (IR-SUBSET-V8.md §1).
            const bool f = id == llvm::Intrinsic::fabs || id == llvm::Intrinsic::minnum || id == llvm::Intrinsic::maxnum;
            // umin/umax: IR-SUBSET-V11.md §2 (sign bias, MIN/MAX, unbias).
            const bool i = id == llvm::Intrinsic::smin || id == llvm::Intrinsic::smax || id == llvm::Intrinsic::abs ||
                           id == llvm::Intrinsic::umin || id == llvm::Intrinsic::umax;
            if ((f && C.getType()->isFloatTy()) || (i && C.getType()->isIntegerTy(32))) {
              if (f && !fmf_ok(I)) break;
              const unsigned n = id == llvm::Intrinsic::fabs || id == llvm::Intrinsic::abs ? 1u : 2u;
              for (unsigned a = 0; a < n; ++a) check_operand(I, C.getArgOperand(a));
              break;
            }
          }
          const Builtin bk = callee ? builtin_of(callee->getName().str()) : Builtin::none;
          if (bk == Builtin::none) {
            std::string what = callee ? ("@" + callee->getName().str()) : std::string("indirect call");
            if (callee && callee->isIntrinsic())
              fail(fname + ": " + it + ": intrinsic " + what + " is not supported (no fmuladd/fma/minnum/...; IR-SUBSET.md §4)");
            else
              fail(fname + ": " + it + ": call to " + what + " is not supported; only " + kSsfrBuiltin +
                   " is a recognised builtin, and only internal (static) functions defined in the module can be called "
                   "(IR-SUBSET-V7.md §4). Inline other callees first (GRAPH-COMPILATION.md)");
            break;
          }
          auto* ft = callee->getFunctionType();
          if (bk == Builtin::mul_ssfr) {
            if (!ft->getReturnType()->isIntegerTy(32) || ft->getNumParams() != 2 || !ft->getParamType(0)->isIntegerTy(32) ||
                !ft->getParamType(1)->isIntegerTy(32)) {
              fail(fname + ": " + it + ": " + kSsfrBuiltin + " must be declared i32(i32, i32)");
              break;
            }
          } else {
            // Contract v0.8 builtins of kernels/sharc_kernel.h (IR-SUBSET-V8.md §4).
            const bool to_f = bk == Builtin::float_q31 || bk == Builtin::float_ || bk == Builtin::float_by;
            const bool clip = bk == Builtin::clip;
            const bool by = bk == Builtin::float_by || bk == Builtin::fix_by || bk == Builtin::trunc_by || clip;
            llvm::Type* ret = to_f ? llvm::Type::getFloatTy(C.getContext()) : llvm::Type::getInt32Ty(C.getContext());
            llvm::Type* a0 = to_f || clip ? llvm::Type::getInt32Ty(C.getContext()) : llvm::Type::getFloatTy(C.getContext());
            const bool sig = ft->getReturnType() == ret && ft->getNumParams() == (by ? 2u : 1u) && !ft->isVarArg() &&
                             ft->getParamType(0) == a0 && (!by || ft->getParamType(1)->isIntegerTy(32));
            if (!sig) {
              std::string want;
              llvm::raw_string_ostream os(want);
              ret->print(os);
              os << "(";
              a0->print(os);
              os << (by ? ", i32)" : ")");
              fail(fname + ": " + it + ": @" + callee->getName().str() + " must be declared " + os.str() +
                   " (kernels/sharc_kernel.h, IR-SUBSET-V8.md §4)");
              break;
            }
          }
          for (unsigned a = 0; a < C.arg_size(); ++a) check_operand(I, C.getArgOperand(a));
          break;
        }
        case llvm::Instruction::FCmp: {
          auto& F = llvm::cast<llvm::FCmpInst>(I);
          if (!F.getOperand(0)->getType()->isFloatTy()) { fail(fname + ": " + it + ": only float compares"); break; }
          if (!fmf_ok(I)) break;
          auto p = F.getPredicate();
          if (p == llvm::CmpInst::FCMP_FALSE || p == llvm::CmpInst::FCMP_TRUE || p == llvm::CmpInst::FCMP_ORD ||
              p == llvm::CmpInst::FCMP_UNO) {
            fail(fname + ": " + it + ": predicate tests NaN-ness/constant; NaN is outside the domain (§5)");
            break;
          }
          check_operand(I, F.getOperand(0));
          check_operand(I, F.getOperand(1));
          // A single use as this block's branch condition is lowered with the
          // branch (IR-SUBSET-V7.md §1). Otherwise the compare is a value with
          // any uses (IR-SUBSET-V11.md §1): COMP is emitted directly before each
          // conditional reader, and a 0/1 register is made for value uses.
          const bool brc = F.hasOneUse() && llvm::isa<llvm::BranchInst>(*F.user_begin()) &&
                           llvm::cast<llvm::BranchInst>(*F.user_begin())->getParent() == &bb;
          if (brc) { cf.absorbed_list.push_back(&I); break; }
          if (std::string bad; !i1_users_ok(F, bad)) {
            fail(fname + ": " + it + i1_use_msg(bad));
            break;
          }
          uses_s2 = true;
          break;
        }
        case llvm::Instruction::Select: {
          auto& S = llvm::cast<llvm::SelectInst>(I);
          if (S.getType()->isPointerTy() && ptr_users_loads(&S, 0)) {
            // IR-SUBSET-V12.md §1: checked with each load through it.
            cf.absorbed_list.push_back(&I);
            break;
          }
          if (S.getType()->isPointerTy()) {
            fail(fname + ": " + it + ": a select of pointers is a conditional address (a conditional store or load): "
                 "an IF condition on a Type 3/4 move is outside contract v0.9 (DOMAIN_V9 A9-6), and an address must be "
                 "an affine array element (IR-SUBSET-V9.md §2)");
            break;
          }
          if (!S.getType()->isFloatTy() && !S.getType()->isIntegerTy(32) && !S.getType()->isIntegerTy(1)) {
            fail(fname + ": " + it + ": only float and i32 selects are supported (§6, IR-SUBSET-V8.md §1), and i1 "
                 "selects (IR-SUBSET-V11.md §1)");
            break;
          }
          if (!fmf_ok(I)) break;
          // The condition may be any i1 value (IR-SUBSET-V11.md §1); it is
          // checked as an instruction (or is a constant).
          if (std::string bad; S.getType()->isIntegerTy(1) && !i1_users_ok(S, bad)) {
            fail(fname + ": " + it + i1_use_msg(bad));
            break;
          }
          check_operand(I, S.getCondition());
          check_operand(I, S.getTrueValue());
          check_operand(I, S.getFalseValue());
          uses_s2 = true;
          break;
        }
        case llvm::Instruction::ICmp: {
          // Contract v0.8: COMP(Rx, Ry). A single use as this block's branch
          // condition is checked with its branch (guard or COMP). Otherwise the
          // compare is a value with any uses (IR-SUBSET-V11.md §1).
          auto& C = llvm::cast<llvm::ICmpInst>(I);
          const bool brc = C.hasOneUse() && llvm::isa<llvm::BranchInst>(*C.user_begin()) &&
                           llvm::cast<llvm::BranchInst>(*C.user_begin())->getParent() == &bb;
          if (brc) break;
          std::string why;
          if (!icmp_comp_ok(&C, why)) { fail(fname + ": " + it + ": " + why + " (IR-SUBSET-V8.md §1)"); break; }
          if (std::string bad; !i1_users_ok(C, bad)) {
            fail(fname + ": " + it + i1_use_msg(bad));
            break;
          }
          check_operand(I, C.getOperand(0));
          check_operand(I, C.getOperand(1));
          break;
        }
        case llvm::Instruction::GetElementPtr: {
          // Contract v0.9: element pointers of array slots (IR-SUBSET-V9.md §2),
          // used only as load/store addresses; checked with each access.
          auto& G = llvm::cast<llvm::GetElementPtrInst>(I);
          if (!array_base(&G)) {
            fail(fname + ": " + it + ": opcode '" + std::string(I.getOpcodeName()) +
                 "' is outside the supported IR subset (IR-SUBSET.md §4)");
            break;
          }
          bool ok = true;
          for (const llvm::User* u : G.users()) {
            auto* ld = llvm::dyn_cast<llvm::LoadInst>(u);
            auto* st = llvm::dyn_cast<llvm::StoreInst>(u);
            auto* g2 = llvm::dyn_cast<llvm::GetElementPtrInst>(u);
            if (!(ld || (st && st->getPointerOperand() == &G && st->getValueOperand() != &G) ||
                  (g2 && g2->getPointerOperand() == &G)))
              ok = false;
          }
          if (!ok) {
            fail(fname + ": " + it + ": an array element pointer may only be used as a load or store address (it may "
                 "not escape, be compared or be stored; IR-SUBSET-V9.md §2)");
            break;
          }
          cf.absorbed_list.push_back(&I);
          break;
        }
        default:
          fail(fname + ": " + it + ": opcode '" + std::string(I.getOpcodeName()) +
               "' is outside the supported IR subset (IR-SUBSET.md §4)");
      }
    }
    store_range[&bb] = cnt;
    if (&bb == ret_block) at_ret = cnt;
  }
  if (is_kernel && diags.size() == diag0) {
    for (unsigned a = 0; a < abi.slots.size(); ++a) {
      const Slot& s = abi.slots[a];
      const auto [mn, mx] = at_ret[a];
      if (s.kind == SlotKind::sync_out && (mn != 1 || mx != 1))
        fail(fname + ": sync_out slot '" + s.name + "' must be stored exactly once (found " +
             (mn == mx ? std::to_string(mn) : std::to_string(mn) + ".." + std::to_string(mx)) +
             (mn == mx ? "" : " on different paths") + ")");
      if (s.kind == SlotKind::state && mx > 1)
        fail(fname + ": state slot '" + s.name + "' is stored more than once");
    }
  }
  if (diags.size() != diag0) return std::nullopt;
  if (is_kernel && !pending.empty()) {
    plan_dag(cf, fname);
    if (diags.size() != diag0) return std::nullopt;
  }
  if (is_kernel) {
    check_local_init(cf, fname);  // IR-SUBSET-V15.md §4
    if (diags.size() != diag0) return std::nullopt;
  }
  cf.guards = guards;
  return cf;
}

// IR-SUBSET-V17.md §2: an async_in word can change at any instruction (the
// host's DMA or another module writes it), so two loads in one sample may give
// two values. The kernel argument of an async_in slot may only be the address
// of plain loads of the declared type. All of them are replaced by one load at
// the start of the entry block, so the kernel uses one value per sample. This
// keeps the meaning: the kernel never writes the slot (a store is refused) and
// slots do not alias (MEMORY-MODEL.md §3), so a second load in the IR exists
// only because C must assume a store may alias (asyncgain).
static bool hoist_async_loads(llvm::Function& fn, const Abi& abi, std::vector<Diagnostic>& diags) {
  const std::size_t d0 = diags.size();
  const std::string fname = "@" + fn.getName().str();
  for (llvm::Argument& a : fn.args()) {
    if (a.getArgNo() >= abi.slots.size()) continue;
    const Slot& s = abi.slots[a.getArgNo()];
    if (s.kind != SlotKind::async_in) continue;
    std::vector<llvm::LoadInst*> loads;
    llvm::Type* ty = nullptr;
    bool ok = true;
    for (llvm::User* u : a.users()) {
      auto* L = llvm::dyn_cast<llvm::LoadInst>(u);
      std::string what;
      if (auto* St = llvm::dyn_cast<llvm::StoreInst>(u); St && St->getPointerOperand() == &a)
        what = "is stored (async_in is read-only; writing an async pad is async_out, phase 2, IR-SUBSET-V17.md §3)";
      else if (!L)
        what = "is used other than as the address of a load (`" + std::string(llvm::cast<llvm::Instruction>(u)->getOpcodeName()) +
               "`); an async_in slot is read only by direct loads, one per sample (IR-SUBSET-V17.md §2)";
      else if (L->isVolatile() || L->isAtomic())
        what = "has a volatile or atomic load; an async_in load is a plain load (IR-SUBSET-V17.md §2)";
      else if (ty && L->getType() != ty)
        what = "is loaded with two types; an async_in slot has one (IR-SUBSET-V17.md §2)";
      if (!what.empty()) {
        diags.push_back({"error: " + fname + ": async_in slot '" + s.name + "' " + what});
        ok = false;
        break;
      }
      ty = L->getType();
      loads.push_back(L);
    }
    if (!ok || loads.empty()) continue;
    llvm::BasicBlock& entry = fn.getEntryBlock();
    auto* one = new llvm::LoadInst(ty, &a, s.name + ".async", false, loads.front()->getAlign());
    one->insertBefore(&*entry.getFirstInsertionPt());
    for (llvm::LoadInst* L : loads) {
      L->replaceAllUsesWith(one);
      L->eraseFromParent();
    }
  }
  return diags.size() == d0;
}

std::optional<CheckedKernel> check_kernel(llvm::Module& m, const Abi& abi, std::vector<Diagnostic>& diags, SwitchMode sw) {
  auto fail = [&](const std::string& msg) { diags.push_back({"error: " + msg}); };
  {
    std::string vs;
    llvm::raw_string_ostream os(vs);
    if (llvm::verifyModule(m, &os)) {
      fail("module fails llvm::verifyModule: " + os.str());
      return std::nullopt;
    }
  }
  // IR-SUBSET-V15.md §1-§2: switch and switch lookup tables.
  if (!lower_switch_ir(m, sw, diags)) return std::nullopt;
  {
    std::string vs;
    llvm::raw_string_ostream os(vs);
    if (llvm::verifyModule(m, &os)) {
      fail("internal error: the switch rewrite fails llvm::verifyModule: " + os.str());
      return std::nullopt;
    }
  }
  // §2 module level
  if (!m.global_empty()) fail("global variables are not supported (IR-SUBSET.md §2): state lives in ABI slots");
  llvm::Function* fn = nullptr;
  for (auto& f : m) {
    if (f.isDeclaration()) continue;  // only reported if actually called
    if (f.hasLocalLinkage()) continue;  // internal helpers, checked when called (§9)
    if (fn) {
      fail("more than one function definition (@" + fn->getName().str() + ", @" + f.getName().str() +
           ") is externally visible: link and inline a graph into one kernel first, or make helpers static "
           "(internal) (IR-SUBSET.md §2, IR-SUBSET-V7.md §4)");
      return std::nullopt;
    }
    fn = &f;
  }
  if (!fn) { fail("no externally visible function definition in module"); return std::nullopt; }
  const std::string fname = "@" + fn->getName().str();
  if (fn->getName() != abi.kernel)
    fail(fname + ": manifest names kernel '" + abi.kernel + "'");
  // §3 function signature
  if (!fn->getReturnType()->isVoidTy()) fail(fname + ": return type must be void (outputs go to slots)");
  if (fn->isVarArg()) fail(fname + ": varargs not supported");
  if (fn->arg_size() != abi.slots.size())
    fail(fname + ": " + std::to_string(fn->arg_size()) + " arguments but manifest declares " +
         std::to_string(abi.slots.size()) + " slots");
  for (auto& a : fn->args()) {
    auto* pt = llvm::dyn_cast<llvm::PointerType>(a.getType());
    if (!pt) { fail(fname + ": argument " + std::to_string(a.getArgNo()) + " is not a pointer"); continue; }
    if (pt->getAddressSpace() != 0)
      fail(fname + ": argument " + std::to_string(a.getArgNo()) + " in addrspace(" +
           std::to_string(pt->getAddressSpace()) + "): only addrspace(0) slot pointers are supported");
  }
  if (!diags.empty()) return std::nullopt;
  // IR-SUBSET-V17.md §2: one load per sample of each async_in slot.
  if (!hoist_async_loads(*fn, abi, diags)) return std::nullopt;

  CheckedKernel k;
  k.fn = fn;
  k.abi = abi;
  FunctionChecker fc(abi, diags, k.uses_s2, k.uses_cfg);
  // Kernel first, then helpers in discovery order; recursion is rejected (no stack).
  std::vector<llvm::Function*> work{fn};
  std::map<llvm::Function*, std::vector<llvm::Function*>> calls;
  for (std::size_t i = 0; i < work.size(); ++i) {
    std::vector<llvm::Function*> callees;
    auto cf = fc.run(work[i], i == 0, callees);
    if (!cf) return std::nullopt;
    if (i == 0) {
      k.uses_dag = !cf->prologue.empty();
      k.locals = fc.locals;  // IR-SUBSET-V15.md §3
      k.local_words = fc.local_words;
      k.local_xfer = fc.local_xfer;
    }
    k.funcs.push_back(*cf);
    calls[work[i]] = callees;
    for (llvm::Function* c : callees)
      if (std::find(work.begin(), work.end(), c) == work.end()) work.push_back(c);
  }
  for (std::size_t i = 0; i < k.funcs.size(); ++i)
    for (llvm::Function* c : calls[k.funcs[i].fn]) k.funcs[i].callees.push_back(k.func_index(c));
  // Recursion and PC stack depth: usage(f) = max(loop depth in f, 1 + usage(callee)).
  std::map<int, unsigned> usage;
  std::vector<int> stack;
  std::function<bool(int)> visit = [&](int f) -> bool {
    if (std::find(stack.begin(), stack.end(), f) != stack.end()) {
      fail("@" + k.funcs[static_cast<std::size_t>(f)].fn->getName().str() +
           ": recursive call; sync kernels have no stack, so the call graph must be acyclic (IR-SUBSET-V7.md §4)");
      return false;
    }
    if (usage.count(f)) return true;
    stack.push_back(f);
    unsigned u = 0;
    for (const CountedLoop& l : k.funcs[static_cast<std::size_t>(f)].loops) u = std::max(u, l.depth);
    for (int c : k.funcs[static_cast<std::size_t>(f)].callees) {
      if (!visit(c)) return false;
      u = std::max(u, 1 + usage[c]);
    }
    stack.pop_back();
    usage[f] = u;
    return true;
  };
  if (!visit(0)) return std::nullopt;
  if (usage[0] > kMaxPcStack) {
    fail(fname + ": calls and loops need " + std::to_string(usage[0]) +
         " PC stack entries; the contract domain allows 28 (DOMAIN_V6/V7)");
    return std::nullopt;
  }
  return k;
}

}  // namespace sharc
