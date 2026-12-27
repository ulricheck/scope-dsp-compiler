// Restricted IR subset checker (research/llvm/IR-SUBSET.md, extended by
// experimental/llvm-sharc/IR-SUBSET-V7.md for branches, loops and calls).
// Original code. Every rule here has a matching section in those files; anything not
// explicitly accepted is rejected with a diagnostic naming the instruction.
#include <algorithm>
#include <functional>
#include <set>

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

struct FunctionChecker {
  const Abi& abi;
  std::vector<Diagnostic>& diags;
  bool& uses_s2;
  bool& uses_cfg;
  FunctionChecker(const Abi& a, std::vector<Diagnostic>& d, bool& s2, bool& cfg)
      : abi(a), diags(d), uses_s2(s2), uses_cfg(cfg) {}

  void fail(const std::string& msg) { diags.push_back({"error: " + msg}); }

  std::optional<CheckedFunction> run(llvm::Function* fn, bool is_kernel, std::vector<llvm::Function*>& callees);
};

}  // namespace

std::optional<CheckedFunction> FunctionChecker::run(llvm::Function* fn, bool is_kernel,
                                                    std::vector<llvm::Function*>& callees) {
  const std::size_t diag0 = diags.size();
  const std::string fname = "@" + fn->getName().str();
  CheckedFunction cf;
  cf.fn = fn;
  cf.is_kernel = is_kernel;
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

  llvm::DominatorTree dt(*fn);
  llvm::LoopInfo li(dt);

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
        if (!init || !init->isZero() || phi->getIncomingValueForBlock(cl.latch) != nx) continue;
        iv = phi;
        next = nx;
        n = ic->getOperand(1 - side);
      }
    }
    if (!iv) {
      fail(where + ": the exit test must be `icmp eq (add iv, 1), N` with iv = phi [0, preheader] (a counted loop "
           "of N passes, IR-SUBSET-V7.md §3); other loops are rejected");
      continue;
    }
    if (!iv->hasOneUse() || next->getNumUses() != 2) {
      fail(where + ": the loop uses its induction variable; the hardware loop counter is not readable in contract v0.7 "
           "(IR-SUBSET-V7.md §3)");
      continue;
    }
    if (auto* nc = as_cint(n)) {
      const std::uint64_t v = nc->getZExtValue();
      if (v < 1 || v > kMaxCount) {
        fail(where + ": constant trip count " + std::to_string(v) + " is outside 1..65535 (DOMAIN_V7 LCNTR)");
        continue;
      }
      cl.const_count = static_cast<std::uint32_t>(v);
    } else {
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
    }
    cl.count = n;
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
               "' is not supported (only br and ret, IR-SUBSET.md §3)");
          continue;
        }
        if (!br->isConditional() || latch_branches.count(br) || guards.count(br)) continue;
        if (auto gw = guard_why.find(br); gw != guard_why.end()) {
          fail(fname + ": " + it + ": integer branch condition `" + text_of(br->getCondition()) + "`: " + gw->second +
               " (IR-SUBSET-V7.md §2: only range tests lo <= x <= hi on an i32 value with constants are lowered)");
          continue;
        }
        auto* fc = llvm::dyn_cast<llvm::FCmpInst>(br->getCondition());
        if (!fc || fc->getParent() != &bb || !fc->hasOneUse()) {
          fail(fname + ": " + it + ": a conditional branch needs an fcmp in the same block used only by the branch "
               "(IR-SUBSET-V7.md §1)");
          continue;
        }
        if (br->getSuccessor(0) == br->getSuccessor(1)) { fail(fname + ": " + it + ": both successors are equal"); continue; }
        uses_cfg = true;
        continue;
      }
      switch (I.getOpcode()) {
        case llvm::Instruction::PHI: {
          auto& P = llvm::cast<llvm::PHINode>(I);
          if (!P.getType()->isFloatTy()) {
            fail(fname + ": " + it + ": only float phi nodes are supported (an integer value would need a register "
                 "copy, which contract v0.7 lacks; counted-loop induction variables are lowered to LCNTR, IR-SUBSET-V7.md §1)");
            break;
          }
          for (unsigned i = 0; i < P.getNumIncomingValues(); ++i) check_operand(I, P.getIncomingValue(i));
          break;
        }
        case llvm::Instruction::Load: {
          auto& L = llvm::cast<llvm::LoadInst>(I);
          const Slot* s = slot_of(L.getPointerOperand());
          if (L.isVolatile() || L.isAtomic()) { fail(fname + ": " + it + ": volatile/atomic loads are not supported"); break; }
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
          if (!scalar_ok(S.getValueOperand()->getType(), s->type))
            fail(fname + ": " + it + ": slot '" + s->name + "' is declared " + scalar_name(s->type));
          check_operand(I, S.getValueOperand());
          if (llvm::isa<llvm::Constant>(S.getValueOperand()))
            fail(fname + ": " + it + ": storing a constant is not supported in this prototype (materialise it via arithmetic)");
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
        case llvm::Instruction::Add: {
          if (!I.getType()->isIntegerTy(32)) { fail(fname + ": " + it + ": only i32 add is supported"); break; }
          auto* ob = llvm::cast<llvm::OverflowingBinaryOperator>(&I);
          if (ob->hasNoSignedWrap() || ob->hasNoUnsignedWrap()) {
            fail(fname + ": " + it + ": nsw/nuw flags are not supported (SHARC add wraps with ALUSAT=0; write unsigned C "
                 "arithmetic, IR-SUBSET.md §4)");
            break;
          }
          check_operand(I, I.getOperand(0));
          check_operand(I, I.getOperand(1));
          break;
        }
        case llvm::Instruction::Call: {
          auto& C = llvm::cast<llvm::CallInst>(I);
          llvm::Function* callee = C.getCalledFunction();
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
          if (!callee || callee->getName() != kSsfrBuiltin) {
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
          if (!ft->getReturnType()->isIntegerTy(32) || ft->getNumParams() != 2 || !ft->getParamType(0)->isIntegerTy(32) ||
              !ft->getParamType(1)->isIntegerTy(32)) {
            fail(fname + ": " + it + ": " + kSsfrBuiltin + " must be declared i32(i32, i32)");
            break;
          }
          check_operand(I, C.getArgOperand(0));
          check_operand(I, C.getArgOperand(1));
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
          // §6: exactly one use, a select (COMP immediately before the
          // conditional move) or this block's conditional branch (§7).
          const bool sel = F.hasOneUse() && llvm::isa<llvm::SelectInst>(*F.user_begin()) &&
                           llvm::cast<llvm::SelectInst>(*F.user_begin())->getCondition() == &F;
          const bool brc = F.hasOneUse() && llvm::isa<llvm::BranchInst>(*F.user_begin()) &&
                           llvm::cast<llvm::BranchInst>(*F.user_begin())->getParent() == &bb;
          if (!sel && !brc) {
            fail(fname + ": " + it + ": a compare must have exactly one use, as the condition of a select (IR-SUBSET.md §6) "
                 "or of its block's branch (IR-SUBSET-V7.md §1)");
            break;
          }
          if (sel) uses_s2 = true;
          if (brc) cf.absorbed_list.push_back(&I);
          break;
        }
        case llvm::Instruction::Select: {
          auto& S = llvm::cast<llvm::SelectInst>(I);
          if (!S.getType()->isFloatTy()) { fail(fname + ": " + it + ": only float selects are supported (§6)"); break; }
          if (!fmf_ok(I)) break;
          if (!llvm::isa<llvm::FCmpInst>(S.getCondition())) {
            fail(fname + ": " + it + ": select condition must be an fcmp (§6)");
            break;
          }
          check_operand(I, S.getTrueValue());
          check_operand(I, S.getFalseValue());
          uses_s2 = true;
          break;
        }
        case llvm::Instruction::ICmp:
          fail(fname + ": " + it + ": integer compares are supported only as counted-loop exit tests and range tests "
               "used by a branch (IR-SUBSET-V7.md §1, §2, §3)");
          break;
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
  cf.guards = guards;
  return cf;
}

std::optional<CheckedKernel> check_kernel(llvm::Module& m, const Abi& abi, std::vector<Diagnostic>& diags) {
  auto fail = [&](const std::string& msg) { diags.push_back({"error: " + msg}); };
  {
    std::string vs;
    llvm::raw_string_ostream os(vs);
    if (llvm::verifyModule(m, &os)) {
      fail("module fails llvm::verifyModule: " + os.str());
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
