// Golden-model interpreter over the validated LLVM IR subset. Original code.
// Independent of the code generator: it walks llvm::Instruction objects and
// uses host IEEE binary32 (SSE, round-to-nearest-even, no contraction: this
// file is compiled with -ffp-contract=off) plus explicit domain checks.
#include <bit>
#include <cmath>
#include <cstring>

#include <llvm/IR/Constants.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instructions.h>
#include <llvm/IR/IntrinsicInst.h>
#include <llvm/IR/Operator.h>

#include "sharc_kc.hpp"

namespace sharc {

static float as_f(std::uint32_t b) { return std::bit_cast<float>(b); }
static std::uint32_t as_u(float f) { return std::bit_cast<std::uint32_t>(f); }

bool f32_value_in_domain(std::uint32_t bits) {
  // Finite, not subnormal, not negative zero (IR-SUBSET.md §5).
  const std::uint32_t exp = (bits >> 23) & 0xffu;
  if (exp == 0xffu) return false;              // inf / NaN
  if (exp == 0u) return bits == 0u;            // only +0 among zero/subnormal
  return true;
}

std::optional<std::int32_t> ssfr_mul(std::int32_t x, std::int32_t y) {
  // include/lab/DOMAIN_V2.md, mul_ssfr steps 1-4.
  if (x == INT32_MIN && y == INT32_MIN) return std::nullopt;            // (a)
  // |x*y| < 2^62 outside (a), so M = 2*x*y fits in int64. C++20 defines >>
  // on negative values as arithmetic shift, i.e. floor division by 2^32.
  const std::int64_t M = 2 * (static_cast<std::int64_t>(x) * y);
  const std::int64_t T = M >> 32;
  const std::uint64_t F = static_cast<std::uint64_t>(M) & 0xffffffffull;
  if (F == 0x80000000ull) return std::nullopt;                          // (b) tie
  if ((T == 0 || T == -1) && F != 0) return std::nullopt;               // (c) MU region
  return static_cast<std::int32_t>(T + (F > 0x80000000ull ? 1 : 0));
}

namespace {

constexpr std::uint64_t kStepLimit = 1ull << 26;

struct Interp {
  const CheckedKernel& k;
  std::vector<std::uint32_t>& slot;
  ExecResult res;
  Interp(const CheckedKernel& kk, std::vector<std::uint32_t>& s) : k(kk), slot(s) {}

  void out_of_domain(const llvm::Instruction* I, const std::string& why) {
    if (res.in_domain) {
      res.in_domain = false;
      res.why = std::string(I->getOpcodeName()) + ": " + why;
    }
  }

  // Contract v0.8 intrinsics (IR-SUBSET-V8.md §1). Float operands must lie
  // in N0 (no NaN, no -0), where minnum/maxnum/fabs are exact selections.
  template <class Get>
  std::uint32_t intrinsic(const llvm::CallInst* C, Get& get) {
    const auto id = C->getCalledFunction()->getIntrinsicID();
    const std::uint32_t a = get(C->getArgOperand(0));
    if (id == llvm::Intrinsic::fabs) {
      if (!f32_value_in_domain(a)) out_of_domain(C, "operand outside domain");
      return a & 0x7fffffffu;
    }
    if (id == llvm::Intrinsic::abs) {
      const std::int32_t x = static_cast<std::int32_t>(a);
      if (x == INT32_MIN && llvm::cast<llvm::ConstantInt>(C->getArgOperand(1))->isOne())
        out_of_domain(C, "llvm.abs of INT_MIN with is_int_min_poison is poison");
      return x == INT32_MIN ? a : static_cast<std::uint32_t>(x < 0 ? -x : x);
    }
    const std::uint32_t b = get(C->getArgOperand(1));
    if (id == llvm::Intrinsic::minnum || id == llvm::Intrinsic::maxnum) {
      if (!f32_value_in_domain(a) || !f32_value_in_domain(b)) out_of_domain(C, "operand outside domain");
      const bool lt = as_f(a) < as_f(b);
      return (id == llvm::Intrinsic::minnum) == lt ? a : b;
    }
    const std::int32_t x = static_cast<std::int32_t>(a), y = static_cast<std::int32_t>(b);
    if (id == llvm::Intrinsic::smin) return static_cast<std::uint32_t>(x < y ? x : y);
    if (id == llvm::Intrinsic::smax) return static_cast<std::uint32_t>(x > y ? x : y);
    out_of_domain(C, "unexpected intrinsic (checker bug)");
    return 0;
  }

  // Runs one function; args are the incoming register values (helpers only).
  std::uint32_t run(const llvm::Function* fn, const std::vector<std::uint32_t>& args) {
    // Values are held as 64-bit words: i64 (contract v0.8 carry chains) uses
    // all of them, every other type the low 32 bits.
    std::map<const llvm::Value*, std::uint64_t> val;
    for (auto& a : fn->args())
      if (!a.getType()->isPointerTy()) val[&a] = args.at(a.getArgNo());
    auto get64 = [&](const llvm::Value* v) -> std::uint64_t {
      if (auto* c = llvm::dyn_cast<llvm::ConstantFP>(v)) return as_u(c->getValueAPF().convertToFloat());
      if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) return c->getZExtValue();
      return val.at(v);
    };
    auto get = [&](const llvm::Value* v) -> std::uint32_t { return static_cast<std::uint32_t>(get64(v)); };
    auto argno = [](const llvm::Value* p) { return llvm::cast<llvm::Argument>(p)->getArgNo(); };
    const llvm::BasicBlock* prev = nullptr;
    const llvm::BasicBlock* bb = &fn->getEntryBlock();
    while (true) {
      // Phi nodes read their incoming values in parallel. A float value that
      // flows through a phi may be copied with PASS, so it must lie in N0.
      std::vector<std::pair<const llvm::Value*, std::uint64_t>> phis;
      for (auto& I : *bb) {
        auto* P = llvm::dyn_cast<llvm::PHINode>(&I);
        if (!P) break;
        const std::uint64_t v = get64(P->getIncomingValueForBlock(prev));
        if (P->getType()->isFloatTy() && !f32_value_in_domain(static_cast<std::uint32_t>(v))) out_of_domain(P, "value outside domain flows through a phi");
        phis.push_back({P, v});
      }
      for (auto& [p, v] : phis) val[p] = v;
      const llvm::BasicBlock* next = nullptr;
      for (auto& Iref : *bb) {
        const llvm::Instruction* I = &Iref;
        if (llvm::isa<llvm::PHINode>(I)) continue;
        if (++res.steps > kStepLimit) { out_of_domain(I, "interpreter step limit"); return 0; }
        switch (I->getOpcode()) {
          case llvm::Instruction::Load: {
            auto* L = llvm::cast<llvm::LoadInst>(I);
            std::uint32_t w = slot.at(argno(L->getPointerOperand()));
            if (L->getType()->isFloatTy() && !f32_value_in_domain(w)) out_of_domain(I, "operand outside domain");
            val[I] = w;
            break;
          }
          case llvm::Instruction::Store: {
            auto* S = llvm::cast<llvm::StoreInst>(I);
            slot.at(argno(S->getPointerOperand())) = get(S->getValueOperand());
            break;
          }
          case llvm::Instruction::FAdd:
          case llvm::Instruction::FSub:
          case llvm::Instruction::FMul: {
            const std::uint32_t ab = get(I->getOperand(0)), bb2 = get(I->getOperand(1));
            if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb2)) out_of_domain(I, "operand outside domain");
            const float a = as_f(ab), b = as_f(bb2);
            float r;
            if (I->getOpcode() == llvm::Instruction::FAdd) r = a + b;
            else if (I->getOpcode() == llvm::Instruction::FSub) r = a - b;
            else r = a * b;
            const std::uint32_t rb = as_u(r);
            if (!f32_value_in_domain(rb)) out_of_domain(I, "result outside domain (inf/NaN/subnormal/-0)");
            if (I->getOpcode() != llvm::Instruction::FMul && r == 0.0f)
              out_of_domain(I, "exact-zero sum: sign of zero not documented for the SHARC ALU");
            if (I->getOpcode() == llvm::Instruction::FMul && r == 0.0f && a != 0.0f && b != 0.0f)
              out_of_domain(I, "product underflow");
            val[I] = rb;
            break;
          }
          case llvm::Instruction::Add:
          case llvm::Instruction::Sub:
          case llvm::Instruction::And:
          case llvm::Instruction::Or:
          case llvm::Instruction::Xor: {
            // mod 2^32 for i32, mod 2^64 for i64 (IR-SUBSET-V8.md §2)
            const std::uint64_t a = get64(I->getOperand(0)), b = get64(I->getOperand(1));
            const std::uint64_t mask = I->getType()->isIntegerTy(64) ? ~0ull : 0xffffffffull;
            std::uint64_t r = 0;
            switch (I->getOpcode()) {
              case llvm::Instruction::Add: r = a + b; break;
              case llvm::Instruction::Sub: r = a - b; break;
              case llvm::Instruction::And: r = a & b; break;
              case llvm::Instruction::Or:
                r = a | b;
                if (llvm::cast<llvm::PossiblyDisjointInst>(I)->isDisjoint() && (a & b))
                  out_of_domain(I, "or disjoint with common bits is poison");
                break;
              default: r = a ^ b; break;
            }
            val[I] = r & mask;
            break;
          }
          case llvm::Instruction::Shl:
          case llvm::Instruction::LShr: {  // i64 by 32 only (checked)
            const std::uint64_t a = get64(I->getOperand(0));
            if (I->getOpcode() == llvm::Instruction::Shl) {
              auto* ob = llvm::cast<llvm::OverflowingBinaryOperator>(I);
              if ((ob->hasNoUnsignedWrap() && (a >> 32)) ||
                  (ob->hasNoSignedWrap() && (static_cast<std::int64_t>(a << 32) >> 32) != static_cast<std::int64_t>(a)))
                out_of_domain(I, "shl nuw/nsw overflow is poison");
              val[I] = a << 32;
            } else {
              if (llvm::cast<llvm::PossiblyExactOperator>(I)->isExact() && (a & 0xffffffffull))
                out_of_domain(I, "lshr exact with nonzero shifted-out bits is poison");
              val[I] = a >> 32;
            }
            break;
          }
          case llvm::Instruction::ZExt:
            val[I] = get(I->getOperand(0));
            break;
          case llvm::Instruction::Trunc:
            val[I] = get64(I->getOperand(0)) & 0xffffffffull;
            break;
          case llvm::Instruction::FNeg: {
            // -x is exact; x = +0 would give -0, outside N0 (DOMAIN_V8 §3:
            // neg_f32 of +0 is unsupported_number).
            const std::uint32_t a = get(I->getOperand(0));
            if (!f32_value_in_domain(a) || a == 0u) out_of_domain(I, "operand outside domain (fneg of +0 gives -0)");
            val[I] = a ^ 0x80000000u;
            break;
          }
          case llvm::Instruction::FPToSI: {
            // IR: round toward zero, poison outside int32. Domain (DOMAIN_V8
            // §4 TRUNC): |v| < 2^31, and -1 < v < 0 excluded (HV-truncneg).
            const std::uint32_t a = get(I->getOperand(0));
            if (!f32_value_in_domain(a)) { out_of_domain(I, "operand outside domain"); val[I] = 0; break; }
            const float x = as_f(a);
            if (!(x > -2147483648.0f && x < 2147483648.0f)) { out_of_domain(I, "|v| >= 2^31 (TRUNC domain)"); val[I] = 0; break; }
            if (x < 0.0f && x > -1.0f) { out_of_domain(I, "-1 < v < 0 (TRUNC domain, HV-truncneg)"); val[I] = 0; break; }
            val[I] = static_cast<std::uint32_t>(static_cast<std::int32_t>(x));
            break;
          }
          case llvm::Instruction::SIToFP: {
            // IR: round to nearest (host binary32 conversion). The checker
            // proved |x| <= 2^24, where the conversion is exact.
            const std::int32_t x = static_cast<std::int32_t>(get(I->getOperand(0)));
            val[I] = as_u(static_cast<float>(x));
            break;
          }
          case llvm::Instruction::ICmp: {
            auto* C = llvm::cast<llvm::ICmpInst>(I);
            const std::uint32_t a = get(C->getOperand(0)), b = get(C->getOperand(1));  // i32 only (checked)
            const std::int32_t sa = static_cast<std::int32_t>(a), sb = static_cast<std::int32_t>(b);
            bool r = false;
            using P = llvm::CmpInst::Predicate;
            switch (C->getPredicate()) {
              case P::ICMP_EQ: r = a == b; break;
              case P::ICMP_NE: r = a != b; break;
              case P::ICMP_ULT: r = a < b; break;
              case P::ICMP_ULE: r = a <= b; break;
              case P::ICMP_UGT: r = a > b; break;
              case P::ICMP_UGE: r = a >= b; break;
              case P::ICMP_SLT: r = sa < sb; break;
              case P::ICMP_SLE: r = sa <= sb; break;
              case P::ICMP_SGT: r = sa > sb; break;
              case P::ICMP_SGE: r = sa >= sb; break;
              default: out_of_domain(I, "predicate");
            }
            val[I] = r ? 1u : 0u;
            break;
          }
          case llvm::Instruction::Call: {
            auto* C = llvm::cast<llvm::CallInst>(I);
            const llvm::Function* callee = C->getCalledFunction();
            if (callee && !callee->isDeclaration()) {
              std::vector<std::uint32_t> a;
              for (unsigned i = 0; i < C->arg_size(); ++i) {
                a.push_back(get(C->getArgOperand(i)));
                // Arguments may be copied into the callee's registers with PASS.
                if (!f32_value_in_domain(a.back())) out_of_domain(I, "argument outside domain");
              }
              val[I] = run(callee, a);
              break;
            }
            if (callee && callee->isIntrinsic()) {
              val[I] = intrinsic(C, get);
              break;
            }
            const std::uint32_t x = get(C->getArgOperand(0));
            const std::int32_t sy = C->arg_size() > 1 ? static_cast<std::int32_t>(get(C->getArgOperand(1))) : 0;
            const std::int32_t sx = static_cast<std::int32_t>(x);
            std::optional<std::int32_t> ri;
            std::optional<std::uint32_t> rf;
            const Builtin bk = builtin_of(callee->getName().str());
            if (bk == Builtin::mul_ssfr) {
              ri = ssfr_mul(sx, sy);
              if (!ri) { out_of_domain(I, "SSFR excluded case (DOMAIN_V2 a/b/c)"); val[I] = 0; }
              else val[I] = static_cast<std::uint32_t>(*ri);
              break;
            }
            switch (bk) {
              case Builtin::mul_ssfr: break;
              case Builtin::float_q31: rf = v8_float(sx, -31); break;
              case Builtin::float_: rf = v8_float(sx, 0); break;
              case Builtin::float_by: rf = v8_float(sx, sy); break;
              case Builtin::fix_q31: ri = v8_fix(x, 31, false); break;
              case Builtin::fix: ri = v8_fix(x, 0, false); break;
              case Builtin::fix_by: ri = v8_fix(x, sy, false); break;
              case Builtin::trunc_by: ri = v8_fix(x, sy, true); break;
              case Builtin::clip: ri = v8_clip(sx, sy); break;
              case Builtin::none: out_of_domain(I, "unknown builtin (checker bug)"); return 0;
            }
            if (!ri && !rf) {
              out_of_domain(I, "@" + callee->getName().str() + " input outside DOMAIN_V8 §2/§4");
              val[I] = 0;
              break;
            }
            val[I] = rf ? *rf : static_cast<std::uint32_t>(*ri);
            break;
          }
          case llvm::Instruction::FCmp: {
            auto* F = llvm::cast<llvm::FCmpInst>(I);
            const std::uint32_t ab = get(F->getOperand(0)), bb2 = get(F->getOperand(1));
            if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb2)) out_of_domain(I, "operand outside domain");
            const float a = as_f(ab), b = as_f(bb2);
            const bool uno = std::isnan(a) || std::isnan(b);
            bool r = false;
            using P = llvm::CmpInst::Predicate;
            switch (F->getPredicate()) {
              case P::FCMP_OEQ: r = !uno && a == b; break;
              case P::FCMP_UEQ: r = uno || a == b; break;
              case P::FCMP_ONE: r = !uno && a != b; break;
              case P::FCMP_UNE: r = uno || a != b; break;
              case P::FCMP_OLT: r = !uno && a < b; break;
              case P::FCMP_ULT: r = uno || a < b; break;
              case P::FCMP_OLE: r = !uno && a <= b; break;
              case P::FCMP_ULE: r = uno || a <= b; break;
              case P::FCMP_OGT: r = !uno && a > b; break;
              case P::FCMP_UGT: r = uno || a > b; break;
              case P::FCMP_OGE: r = !uno && a >= b; break;
              case P::FCMP_UGE: r = uno || a >= b; break;
              default: out_of_domain(I, "predicate");
            }
            val[I] = r ? 1u : 0u;
            break;
          }
          case llvm::Instruction::Select: {
            auto* S = llvm::cast<llvm::SelectInst>(I);
            val[I] = get(S->getCondition()) ? get64(S->getTrueValue()) : get64(S->getFalseValue());
            break;
          }
          case llvm::Instruction::Br: {
            auto* B = llvm::cast<llvm::BranchInst>(I);
            next = B->isConditional() ? B->getSuccessor(get(B->getCondition()) ? 0 : 1) : B->getSuccessor(0);
            break;
          }
          case llvm::Instruction::Ret: {
            auto* R = llvm::cast<llvm::ReturnInst>(I);
            return R->getReturnValue() ? get(R->getReturnValue()) : 0u;
          }
          default:
            out_of_domain(I, "unexpected opcode (checker bug)");
            return 0;
        }
      }
      if (!next) return 0;
      prev = bb;
      bb = next;
    }
  }
};

}  // namespace

ExecResult interpret(const CheckedKernel& k, std::vector<std::uint32_t>& slot) {
  Interp in(k, slot);
  in.run(k.fn, {});
  return in.res;
}

}  // namespace sharc
