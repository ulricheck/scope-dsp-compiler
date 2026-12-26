// Restricted IR subset checker (research/llvm/IR-SUBSET.md). Original code.
// Every rule here has a matching section in IR-SUBSET.md; anything not
// explicitly accepted is rejected with a diagnostic naming the instruction.
#include <llvm/IR/Constants.h>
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
    if (f.isDeclaration()) {
      if (f.isIntrinsic()) continue;  // only reported if actually called
      if (f.getName() != kSsfrBuiltin) {
        // Unused declarations are harmless; called ones are rejected below.
        continue;
      }
      continue;
    }
    if (fn) {
      fail("more than one function definition (@" + fn->getName().str() + ", @" + f.getName().str() +
           "): link and inline a graph into one kernel first (IR-SUBSET.md §2)");
      return std::nullopt;
    }
    fn = &f;
  }
  if (!fn) { fail("no function definition in module"); return std::nullopt; }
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
  if (fn->size() != 1) {
    fail(fname + ": " + std::to_string(fn->size()) +
         " basic blocks; only a single straight-line block is supported (IR-SUBSET.md §3). Control flow, "
         "loops and phi nodes are rejected");
    return std::nullopt;
  }
  if (!diags.empty()) return std::nullopt;

  CheckedKernel k;
  k.fn = fn;
  k.abi = abi;
  std::vector<unsigned> stores_per_arg(abi.slots.size(), 0);
  auto& bb = fn->getEntryBlock();
  std::map<const llvm::Instruction*, unsigned> pos;
  unsigned idx = 0;
  for (auto& I : bb) pos[&I] = idx++;

  auto slot_of = [&](const llvm::Value* p) -> const Slot* {
    auto* a = llvm::dyn_cast<llvm::Argument>(p);
    if (!a || a->getArgNo() >= abi.slots.size()) return nullptr;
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

  for (auto& I : bb) {
    const std::string it = "`" + text_of(&I) + "`";
    if (I.isTerminator()) {
      auto* r = llvm::dyn_cast<llvm::ReturnInst>(&I);
      if (!r || r->getReturnValue()) fail(fname + ": " + it + ": only `ret void` terminates a kernel");
      continue;
    }
    switch (I.getOpcode()) {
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
        k.body.push_back(&I);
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
        if (s->kind == SlotKind::sync_in || s->kind == SlotKind::param)
          fail(fname + ": " + it + ": slot '" + s->name + "' is " + kind_name(s->kind) + " (read-only)");
        if (!scalar_ok(S.getValueOperand()->getType(), s->type))
          fail(fname + ": " + it + ": slot '" + s->name + "' is declared " + scalar_name(s->type));
        check_operand(I, S.getValueOperand());
        if (llvm::isa<llvm::Constant>(S.getValueOperand()))
          fail(fname + ": " + it + ": storing a constant is not supported in this prototype (materialise it via arithmetic)");
        stores_per_arg[llvm::cast<llvm::Argument>(S.getPointerOperand())->getArgNo()]++;
        k.body.push_back(&I);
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
        k.body.push_back(&I);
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
        k.body.push_back(&I);
        break;
      }
      case llvm::Instruction::Call: {
        auto& C = llvm::cast<llvm::CallInst>(I);
        llvm::Function* callee = C.getCalledFunction();
        if (!callee || callee->getName() != kSsfrBuiltin) {
          std::string what = callee ? ("@" + callee->getName().str()) : std::string("indirect call");
          if (callee && callee->isIntrinsic())
            fail(fname + ": " + it + ": intrinsic " + what + " is not supported (no fmuladd/fma/minnum/...; IR-SUBSET.md §4)");
          else
            fail(fname + ": " + it + ": call to " + what + " is not supported; only " + kSsfrBuiltin +
                 " is a recognised builtin. Inline callees first (GRAPH-COMPILATION.md)");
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
        k.body.push_back(&I);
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
        // §6: exactly one use, a select in this block that follows directly in
        // data flow (no intervening flag-setting op ordering issue: lowering
        // emits COMP immediately before the conditional move).
        if (!F.hasOneUse() || !llvm::isa<llvm::SelectInst>(*F.user_begin()) ||
            llvm::cast<llvm::SelectInst>(*F.user_begin())->getCondition() != &F) {
          fail(fname + ": " + it + ": a compare must have exactly one use, as the condition of a select (IR-SUBSET.md §6)");
          break;
        }
        k.uses_s2 = true;
        k.body.push_back(&I);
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
        k.uses_s2 = true;
        k.body.push_back(&I);
        break;
      }
      default:
        fail(fname + ": " + it + ": opcode '" + std::string(I.getOpcodeName()) +
             "' is outside the supported IR subset (IR-SUBSET.md §4)");
    }
  }
  for (unsigned a = 0; a < abi.slots.size(); ++a) {
    const Slot& s = abi.slots[a];
    if (s.kind == SlotKind::sync_out && stores_per_arg[a] != 1)
      fail(fname + ": sync_out slot '" + s.name + "' must be stored exactly once (found " +
           std::to_string(stores_per_arg[a]) + ")");
    if (s.kind == SlotKind::state && stores_per_arg[a] > 1)
      fail(fname + ": state slot '" + s.name + "' is stored more than once");
  }
  if (!diags.empty()) return std::nullopt;
  return k;
}

}  // namespace sharc
