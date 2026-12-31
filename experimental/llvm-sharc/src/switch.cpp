// IR-SUBSET-V15.md §1-§2: `switch` and Clang's switch lookup tables, rewritten
// in the IR before the subset check into in-contract forms. Original code.
//
//  - A lookup table (`@switch.table.*`: a private constant global array read
//    by `load (getelementptr @t, 0, idx)`) becomes a `switch` on the i32 index
//    with one case block per distinct value and a phi of the constants
//    (outside counted loops), or a chain of `select (icmp eq x, k)` (inside a
//    loop body, which must stay straight-line). The default edge carries the
//    most frequent value: an index outside the table is undefined behaviour
//    in the IR (an out-of-bounds inbounds load), so any value refines it.
//  - A `switch i32` becomes compares and conditional branches: a chain
//    (clusters tested in ascending order) or a balanced tree of signed
//    compares (`icmp slt x, pivot`) with range leaves, whichever has fewer
//    tests on its longest path (then on the mean path; a tie keeps the
//    chain). Each new branch carries !sharc.switch, so the checker lowers it
//    with COMP (IR-SUBSET-V8.md §1), not as a range guard.
//  - Any other private constant global array of i32 or float that is only
//    read through getelementptr + load (Clang turns a never-written local
//    array with an initialiser into one) is converted the same way
//    (IR-SUBSET-V15.md §4).
//  - llvm.memset of a local array with a constant byte and length, and
//    llvm.memcpy into a local array from a constant global, become one store
//    of a constant per word (IR-SUBSET-V15.md §4).
// Every rewrite is exact: each input value reaches the same successor (or
// table value, or memory word) as in the original IR.
#include <algorithm>
#include <map>

#include <llvm/Analysis/LoopInfo.h>
#include <llvm/IR/Constants.h>
#include <llvm/IR/Dominators.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/IRBuilder.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/Module.h>
#include <llvm/Support/raw_ostream.h>

#include "sharc_kc.hpp"

namespace sharc {
namespace {

std::string text(const llvm::Value* v) {
  std::string s;
  llvm::raw_string_ostream os(s);
  v->print(os);
  std::size_t b = s.find_first_not_of(' ');
  return b == std::string::npos ? s : s.substr(b);
}

constexpr const char* kFlagHint =
    "compile with -fno-jump-tables (or -mllvm -switch-to-lookup=false) to keep the switch (IR-SUBSET-V15.md §2)";

// The i32 index behind a table GEP index (i32, or zext/sext of an i32 to i64).
llvm::Value* table_index(llvm::Value* v) {
  if (v->getType()->isIntegerTy(32)) return v;
  if (auto* c = llvm::dyn_cast<llvm::CastInst>(v);
      c && (c->getOpcode() == llvm::Instruction::ZExt || c->getOpcode() == llvm::Instruction::SExt) &&
      c->getOperand(0)->getType()->isIntegerTy(32) && c->getType()->isIntegerTy(64))
    return c->getOperand(0);
  return nullptr;
}

// Table elements as constants (i32 or float), or empty.
std::vector<llvm::Constant*> table_values(const llvm::GlobalVariable& g) {
  std::vector<llvm::Constant*> out;
  auto* at = llvm::dyn_cast<llvm::ArrayType>(g.getValueType());
  if (!at || !(at->getElementType()->isIntegerTy(32) || at->getElementType()->isFloatTy())) return out;
  const llvm::Constant* init = g.getInitializer();
  for (unsigned i = 0; i < at->getNumElements(); ++i) {
    llvm::Constant* e = init->getAggregateElement(i);
    if (!e || !(llvm::isa<llvm::ConstantInt>(e) || llvm::isa<llvm::ConstantFP>(e))) return {};
    out.push_back(e);
  }
  return out;
}

// The alloca behind a pointer and the constant byte offset, or nullptr.
llvm::AllocaInst* alloca_of(llvm::Value* p, std::int64_t& bytes) {
  bytes = 0;
  while (auto* g = llvm::dyn_cast<llvm::GetElementPtrInst>(p)) {
    llvm::APInt off(64, 0);
    if (!g->accumulateConstantOffset(g->getModule()->getDataLayout(), off)) return nullptr;
    bytes += off.getSExtValue();
    p = g->getPointerOperand();
  }
  return llvm::dyn_cast<llvm::AllocaInst>(p);
}

// llvm.memset / llvm.memcpy into local arrays -> one constant store per word.
void rewrite_mem_intrinsics(llvm::Module& m) {
  std::vector<llvm::CallInst*> calls;
  for (llvm::Function& f : m)
    for (llvm::BasicBlock& bb : f)
      for (llvm::Instruction& I : bb)
        if (auto* c = llvm::dyn_cast<llvm::CallInst>(&I); c && c->getCalledFunction() &&
            (c->getCalledFunction()->getIntrinsicID() == llvm::Intrinsic::memset ||
             c->getCalledFunction()->getIntrinsicID() == llvm::Intrinsic::memcpy))
          calls.push_back(c);
  for (llvm::CallInst* c : calls) {
    const bool set = c->getCalledFunction()->getIntrinsicID() == llvm::Intrinsic::memset;
    std::int64_t off = 0;
    llvm::AllocaInst* a = alloca_of(c->getArgOperand(0), off);
    auto* len = llvm::dyn_cast<llvm::ConstantInt>(c->getArgOperand(2));
    if (!a || !len || off % 4 != 0 || len->getZExtValue() % 4 != 0) continue;  // rejected as an escape later
    llvm::Type* et = a->getAllocatedType();
    if (et->isArrayTy()) et = et->getArrayElementType();
    if (!(et->isIntegerTy(32) || et->isFloatTy())) continue;
    const std::uint64_t n = len->getZExtValue() / 4;
    std::vector<llvm::Constant*> words;
    if (set) {
      auto* v = llvm::dyn_cast<llvm::ConstantInt>(c->getArgOperand(1));
      if (!v) continue;
      const std::uint32_t w = static_cast<std::uint32_t>(v->getZExtValue() & 0xffu) * 0x01010101u;
      llvm::Constant* k = et->isFloatTy()
                              ? static_cast<llvm::Constant*>(llvm::ConstantFP::get(m.getContext(), llvm::APFloat(llvm::APFloat::IEEEsingle(), llvm::APInt(32, w))))
                              : llvm::ConstantInt::get(et, w);
      words.assign(n, k);
    } else {
      auto* g = llvm::dyn_cast<llvm::GlobalVariable>(c->getArgOperand(1));
      if (!g || !g->isConstant() || !g->hasInitializer()) continue;
      const std::vector<llvm::Constant*> vals = table_values(*g);
      if (vals.size() < n || vals.empty() || vals[0]->getType() != et) continue;
      words.assign(vals.begin(), vals.begin() + static_cast<std::ptrdiff_t>(n));
    }
    llvm::IRBuilder<> b(c);
    llvm::Type* i8 = llvm::Type::getInt8Ty(m.getContext());
    for (std::uint64_t i = 0; i < n; ++i) {
      llvm::Value* p = b.CreateInBoundsGEP(i8, a, b.getInt64(static_cast<std::uint64_t>(off) + 4 * i), "init.p");
      b.CreateStore(words[i], p);
    }
    c->eraseFromParent();
  }
}

bool rewrite_tables(llvm::Module& m, std::vector<Diagnostic>& diags) {
  bool ok = true;
  std::vector<llvm::GlobalVariable*> done;
  for (llvm::GlobalVariable& g : m.globals()) {
    const bool is_sw = g.getName().starts_with("switch.table.");
    // Other constant arrays: only private/internal constants that are read only.
    if (!is_sw && (!g.isConstant() || !g.hasInitializer() || !g.hasLocalLinkage() || table_values(g).empty())) continue;
    auto bad = [&](const std::string& why) {
      diags.push_back({"error: " + std::string(is_sw ? "switch lookup table @" : "constant array @") + g.getName().str() + ": " +
                       why + "; " + (is_sw ? kFlagHint : "keep the array a local that is written in the kernel (IR-SUBSET-V15.md §4)")});
      ok = false;
    };
    if (!g.isConstant() || !g.hasInitializer() || !g.hasLocalLinkage()) { bad("not a private constant"); continue; }
    const std::vector<llvm::Constant*> vals = table_values(g);
    if (vals.empty()) { bad("only arrays of i32 or float constants are converted"); continue; }
    // Every use: getelementptr [N x T], @t, 0, idx (or T, @t, idx) read only by loads.
    struct Use { llvm::GetElementPtrInst* gep; llvm::Value* x; };
    std::vector<Use> uses;
    bool uses_ok = true;
    for (llvm::User* u : g.users()) {
      auto* gep = llvm::dyn_cast<llvm::GetElementPtrInst>(u);
      llvm::Value* idx = nullptr;
      if (gep && gep->getPointerOperand() == &g) {
        if (gep->getNumIndices() == 2 && gep->getSourceElementType() == g.getValueType()) {
          auto* z = llvm::dyn_cast<llvm::ConstantInt>(gep->getOperand(1));
          if (z && z->isZero()) idx = gep->getOperand(2);
        } else if (gep->getNumIndices() == 1 && gep->getSourceElementType() == g.getValueType()->getArrayElementType()) {
          idx = gep->getOperand(1);
        }
      }
      llvm::Value* x = idx ? (llvm::isa<llvm::ConstantInt>(idx) ? idx : table_index(idx)) : nullptr;
      if (!x) { uses_ok = false; break; }
      if (auto* ci = llvm::dyn_cast<llvm::ConstantInt>(x);
          ci && (ci->getSExtValue() < 0 || ci->getSExtValue() >= static_cast<std::int64_t>(vals.size()))) {
        uses_ok = false;
        break;
      }
      for (llvm::User* lu : gep->users()) {
        auto* ld = llvm::dyn_cast<llvm::LoadInst>(lu);
        if (!ld || ld->getType() != vals[0]->getType() || ld->isVolatile()) uses_ok = false;
      }
      uses.push_back({gep, x});
    }
    if (!uses_ok) { bad("an access other than `load (getelementptr @t, 0, <i32 index>)`"); continue; }
    // Group the indices by value; the largest group (lowest index on a tie) is the default.
    std::vector<std::pair<llvm::Constant*, std::vector<unsigned>>> groups;
    for (unsigned i = 0; i < vals.size(); ++i) {
      auto it = std::find_if(groups.begin(), groups.end(), [&](auto& p) { return p.first == vals[i]; });
      if (it == groups.end()) groups.push_back({vals[i], {i}});
      else it->second.push_back(i);
    }
    std::size_t def = 0;
    for (std::size_t i = 1; i < groups.size(); ++i)
      if (groups[i].second.size() > groups[def].second.size()) def = i;
    for (const Use& u : uses) {
      llvm::Function& F = *u.gep->getFunction();
      llvm::DominatorTree dt(F);
      llvm::LoopInfo li(dt);
      std::vector<llvm::LoadInst*> loads;
      for (llvm::User* lu : u.gep->users()) loads.push_back(llvm::cast<llvm::LoadInst>(lu));
      for (llvm::LoadInst* L : loads) {
        llvm::Value* x = u.x;
        llvm::Value* rep = nullptr;
        if (auto* ci = llvm::dyn_cast<llvm::ConstantInt>(x)) {
          rep = vals[static_cast<std::size_t>(ci->getSExtValue())];
        } else if (li.getLoopFor(L->getParent())) {
          // Inside a loop body: a straight-line chain of selects.
          llvm::IRBuilder<> b(L);
          rep = groups[def].first;
          for (std::size_t gi = 0; gi < groups.size(); ++gi) {
            if (gi == def) continue;
            for (unsigned k : groups[gi].second) {
              llvm::Value* c = b.CreateICmpEQ(x, b.getInt32(k), "swt.eq");
              rep = b.CreateSelect(c, groups[gi].first, rep, "swt.sel");
            }
          }
        } else {
          llvm::BasicBlock* B = L->getParent();
          llvm::BasicBlock* tail = B->splitBasicBlock(L, B->getName() + ".swt");
          B->getTerminator()->eraseFromParent();
          auto* sw = llvm::SwitchInst::Create(x, tail, static_cast<unsigned>(vals.size()), B);
          llvm::PHINode* phi = llvm::PHINode::Create(L->getType(), static_cast<unsigned>(groups.size()), "swt.val", &tail->front());
          phi->addIncoming(groups[def].first, B);
          for (std::size_t gi = 0; gi < groups.size(); ++gi) {
            if (gi == def) continue;
            llvm::BasicBlock* cb = llvm::BasicBlock::Create(m.getContext(), B->getName() + ".swt.c", &F, tail);
            llvm::BranchInst::Create(tail, cb);
            phi->addIncoming(groups[gi].first, cb);
            for (unsigned k : groups[gi].second)
              sw->addCase(llvm::ConstantInt::get(llvm::Type::getInt32Ty(m.getContext()), k), cb);
          }
          rep = phi;
        }
        L->replaceAllUsesWith(rep);
        L->eraseFromParent();
      }
      llvm::Value* idx = u.gep->getOperand(u.gep->getNumOperands() - 1);
      u.gep->eraseFromParent();
      if (auto* c = llvm::dyn_cast<llvm::Instruction>(idx); c && c != u.x && c->use_empty()) c->eraseFromParent();
    }
    done.push_back(&g);
  }
  for (llvm::GlobalVariable* g : done)
    if (g->use_empty()) g->eraseFromParent();
  return ok;
}

// ---- switch lowering
struct Cluster { std::int64_t lo, hi; llvm::BasicBlock* dest; };

// Tests on the path of each cluster and of the default (chain).
struct Cost { std::int64_t worst = 0, sum = 0; unsigned paths = 0; };

void chain_cost(const std::vector<Cluster>& cs, Cost& c) {
  std::int64_t t = 0;
  for (const Cluster& k : cs) {
    t += k.lo == k.hi ? 1 : 2;
    c.worst = std::max(c.worst, t);
    c.sum += t;
    ++c.paths;
  }
  c.worst = std::max(c.worst, t);  // the default: every test failed
  c.sum += t;
  ++c.paths;
}

// Tests of a leaf: cluster k inside the known interval [L, H].
int leaf_tests(const Cluster& k, std::int64_t L, std::int64_t H) {
  if (k.lo == k.hi) return (k.lo == L && k.hi == H) ? 0 : 1;  // eq
  return (k.lo > L ? 1 : 0) + (k.hi < H ? 1 : 0);
}

void tree_cost(const std::vector<Cluster>& cs, std::size_t i, std::size_t j, std::int64_t L, std::int64_t H, std::int64_t d,
               Cost& c) {
  auto path = [&](std::int64_t t) {
    c.worst = std::max(c.worst, t);
    c.sum += t;
    ++c.paths;
  };
  if (i == j) { path(d); return; }  // default
  if (j - i == 1) {
    const Cluster& k = cs[i];
    const int t = leaf_tests(k, L, H);
    path(d + t);
    if (k.lo > L || k.hi < H) path(d + t);  // the default from this leaf
    return;
  }
  const std::size_t mid = i + (j - i) / 2;
  tree_cost(cs, i, mid, L, cs[mid].lo - 1, d + 1, c);
  tree_cost(cs, mid, j, cs[mid].lo, H, d + 1, c);
}

struct Emitter {
  llvm::LLVMContext& ctx;
  llvm::Function& F;
  llvm::Value* x;
  llvm::BasicBlock* def;
  llvm::BasicBlock* before;
  std::map<llvm::BasicBlock*, std::vector<llvm::BasicBlock*>> preds;  // successor -> new predecessor blocks
  unsigned n = 0;
  llvm::MDNode* md;
  Emitter(llvm::Function& f, llvm::Value* v, llvm::BasicBlock* d, llvm::BasicBlock* b)
      : ctx(f.getContext()), F(f), x(v), def(d), before(b), md(llvm::MDNode::get(f.getContext(), {})) {}

  llvm::BasicBlock* block() { return llvm::BasicBlock::Create(ctx, "sw" + std::to_string(n++), &F, before); }
  void jump(llvm::BasicBlock* from, llvm::BasicBlock* to) {
    llvm::BranchInst::Create(to, from);
    preds[to].push_back(from);
  }
  // In block `at`: if (x pred c) goto t else goto f.
  void test(llvm::BasicBlock* at, llvm::CmpInst::Predicate p, std::int64_t c, llvm::BasicBlock* t, llvm::BasicBlock* f) {
    auto* ic = new llvm::ICmpInst(*at, p, x, llvm::ConstantInt::get(x->getType(), static_cast<std::uint64_t>(c), true), "sw.c");
    auto* br = llvm::BranchInst::Create(t, f, ic, at);
    br->setMetadata("sharc.switch", md);
    preds[t].push_back(at);  // t != f: cases to the default block are dropped first
    preds[f].push_back(at);
  }
  // Cluster k reached in `at` with x known in [L, H].
  void leaf(llvm::BasicBlock* at, const Cluster& k, std::int64_t L, std::int64_t H) {
    if (k.lo == L && k.hi == H) { jump(at, k.dest); return; }
    if (k.lo == k.hi) { test(at, llvm::CmpInst::ICMP_EQ, k.lo, k.dest, def); return; }
    if (k.lo > L && k.hi < H) {
      llvm::BasicBlock* nb = block();
      test(at, llvm::CmpInst::ICMP_SLT, k.lo, def, nb);
      test(nb, llvm::CmpInst::ICMP_SGT, k.hi, def, k.dest);
      return;
    }
    if (k.lo > L) test(at, llvm::CmpInst::ICMP_SLT, k.lo, def, k.dest);
    else test(at, llvm::CmpInst::ICMP_SGT, k.hi, def, k.dest);
  }
  void chain(llvm::BasicBlock* at, const std::vector<Cluster>& cs) {
    for (std::size_t i = 0; i < cs.size(); ++i) {
      const Cluster& k = cs[i];
      llvm::BasicBlock* next = i + 1 < cs.size() ? block() : def;
      if (k.lo == k.hi) {
        test(at, llvm::CmpInst::ICMP_EQ, k.lo, k.dest, next);
      } else {
        llvm::BasicBlock* nb = block();
        test(at, llvm::CmpInst::ICMP_SLT, k.lo, next, nb);
        test(nb, llvm::CmpInst::ICMP_SGT, k.hi, next, k.dest);
      }
      at = next;
    }
  }
  void tree(llvm::BasicBlock* at, const std::vector<Cluster>& cs, std::size_t i, std::size_t j, std::int64_t L, std::int64_t H) {
    if (i == j) { jump(at, def); return; }
    if (j - i == 1) { leaf(at, cs[i], L, H); return; }
    const std::size_t mid = i + (j - i) / 2;
    llvm::BasicBlock* lb = block();
    llvm::BasicBlock* rb = block();
    test(at, llvm::CmpInst::ICMP_SLT, cs[mid].lo, lb, rb);
    tree(lb, cs, i, mid, L, cs[mid].lo - 1);
    tree(rb, cs, mid, j, cs[mid].lo, H);
  }
};

bool lower_switches(llvm::Function& F, SwitchMode mode, std::vector<Diagnostic>& diags) {
  std::vector<llvm::SwitchInst*> sws;
  for (llvm::BasicBlock& bb : F)
    if (auto* s = llvm::dyn_cast<llvm::SwitchInst>(bb.getTerminator())) sws.push_back(s);
  bool ok = true;
  for (llvm::SwitchInst* sw : sws) {
    llvm::Value* x = sw->getCondition();
    if (!x->getType()->isIntegerTy(32)) {
      diags.push_back({"error: @" + F.getName().str() + ": `" + text(sw) + "`: only a switch on an i32 value is lowered (IR-SUBSET-V15.md §1)"});
      ok = false;
      continue;
    }
    if (llvm::isa<llvm::Constant>(x)) {
      diags.push_back({"error: @" + F.getName().str() + ": a switch on a constant should have been folded"});
      ok = false;
      continue;
    }
    llvm::BasicBlock* S = sw->getParent();
    llvm::BasicBlock* def = sw->getDefaultDest();
    std::vector<Cluster> cs;
    for (auto& c : sw->cases()) {
      const std::int64_t v = c.getCaseValue()->getSExtValue();
      if (c.getCaseSuccessor() != def) cs.push_back({v, v, c.getCaseSuccessor()});
    }
    std::sort(cs.begin(), cs.end(), [](const Cluster& a, const Cluster& b) { return a.lo < b.lo; });
    std::vector<Cluster> merged;
    for (const Cluster& c : cs) {
      if (!merged.empty() && merged.back().dest == c.dest && merged.back().hi + 1 == c.lo) merged.back().hi = c.hi;
      else merged.push_back(c);
    }
    // Every successor's phi values for S (one value per successor).
    std::map<llvm::BasicBlock*, std::vector<std::pair<llvm::PHINode*, llvm::Value*>>> phis;
    std::vector<llvm::BasicBlock*> succs{def};
    for (const Cluster& c : merged)
      if (std::find(succs.begin(), succs.end(), c.dest) == succs.end()) succs.push_back(c.dest);
    for (llvm::BasicBlock* d : succs)
      for (llvm::PHINode& p : d->phis()) phis[d].push_back({&p, p.getIncomingValueForBlock(S)});
    bool use_tree = false;
    if (mode == SwitchMode::tree) {
      use_tree = true;
    } else if (mode == SwitchMode::automatic) {
      Cost ch, tr;
      chain_cost(merged, ch);
      tree_cost(merged, 0, merged.size(), INT32_MIN, INT32_MAX, 0, tr);
      // Fewer tests on the longest path, then on the mean path (sum/paths).
      use_tree = tr.worst < ch.worst ||
                 (tr.worst == ch.worst && tr.sum * static_cast<std::int64_t>(ch.paths) < ch.sum * static_cast<std::int64_t>(tr.paths));
    }
    llvm::BasicBlock* before = S->getNextNode();
    Emitter e(F, x, def, before);
    sw->eraseFromParent();
    if (merged.empty()) {
      e.jump(S, def);
    } else if (use_tree) {
      e.tree(S, merged, 0, merged.size(), INT32_MIN, INT32_MAX);
    } else {
      e.chain(S, merged);
    }
    // Phi entries: S is replaced by every new block that branches to the successor.
    for (llvm::BasicBlock* d : succs) {
      for (auto& [p, v] : phis[d]) {
        while (p->getBasicBlockIndex(S) >= 0) p->removeIncomingValue(S, false);
        for (llvm::BasicBlock* nb : e.preds[d]) p->addIncoming(v, nb);
      }
    }
  }
  return ok;
}

}  // namespace

bool lower_switch_ir(llvm::Module& m, SwitchMode mode, std::vector<Diagnostic>& diags) {
  rewrite_mem_intrinsics(m);
  bool ok = rewrite_tables(m, diags);
  for (llvm::Function& f : m)
    if (!f.isDeclaration()) ok = lower_switches(f, mode, diags) && ok;
  return ok;
}

}  // namespace sharc
