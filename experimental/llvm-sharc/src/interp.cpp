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

ExecResult interpret(const CheckedKernel& k, std::vector<std::uint32_t>& slot) {
  ExecResult res;
  std::map<const llvm::Value*, std::uint32_t> val;
  auto out_of_domain = [&](const llvm::Instruction* I, const std::string& why) {
    if (res.in_domain) {
      res.in_domain = false;
      res.why = std::string(I->getOpcodeName()) + ": " + why;
    }
  };
  auto get = [&](const llvm::Value* v) -> std::uint32_t {
    if (auto* c = llvm::dyn_cast<llvm::ConstantFP>(v)) return as_u(c->getValueAPF().convertToFloat());
    if (auto* c = llvm::dyn_cast<llvm::ConstantInt>(v)) return static_cast<std::uint32_t>(c->getZExtValue());
    return val.at(v);
  };
  auto argno = [](const llvm::Value* p) { return llvm::cast<llvm::Argument>(p)->getArgNo(); };
  for (const llvm::Instruction* I : k.body) {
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
        const std::uint32_t ab = get(I->getOperand(0)), bb = get(I->getOperand(1));
        if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb)) out_of_domain(I, "operand outside domain");
        const float a = as_f(ab), b = as_f(bb);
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
        val[I] = get(I->getOperand(0)) + get(I->getOperand(1));  // mod 2^32
        break;
      case llvm::Instruction::Call: {
        auto* C = llvm::cast<llvm::CallInst>(I);
        auto r = ssfr_mul(static_cast<std::int32_t>(get(C->getArgOperand(0))),
                          static_cast<std::int32_t>(get(C->getArgOperand(1))));
        if (!r) { out_of_domain(I, "SSFR excluded case (DOMAIN_V2 a/b/c)"); val[I] = 0; }
        else val[I] = static_cast<std::uint32_t>(*r);
        break;
      }
      case llvm::Instruction::FCmp: {
        auto* F = llvm::cast<llvm::FCmpInst>(I);
        const std::uint32_t ab = get(F->getOperand(0)), bb = get(F->getOperand(1));
        if (!f32_value_in_domain(ab) || !f32_value_in_domain(bb)) out_of_domain(I, "operand outside domain");
        const float a = as_f(ab), b = as_f(bb);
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
        val[I] = get(S->getCondition()) ? get(S->getTrueValue()) : get(S->getFalseValue());
        break;
      }
      default:
        out_of_domain(I, "unexpected opcode (checker bug)");
    }
  }
  return res;
}

}  // namespace sharc
