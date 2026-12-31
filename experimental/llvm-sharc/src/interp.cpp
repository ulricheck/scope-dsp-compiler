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
#include <llvm/IR/Module.h>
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
  // IR-SUBSET-V15.md §3-§4: local arrays (pseudo argument abi.slots.size() + i),
  // fresh and unwritten in every sample; reading an unwritten word is out of
  // the domain (the checker proves it cannot happen).
  std::vector<std::vector<std::uint32_t>> lmem;
  std::vector<std::vector<char>> lset;
  Interp(const CheckedKernel& kk, std::vector<std::uint32_t>& s) : k(kk), slot(s) {
    for (const LocalArray& l : k.locals) {
      lmem.push_back(std::vector<std::uint32_t>(l.len, 0));
      lset.push_back(std::vector<char>(l.len, 0));
    }
  }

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
    if (id == llvm::Intrinsic::umin) return a < b ? a : b;  // IR-SUBSET-V11.md §2
    if (id == llvm::Intrinsic::umax) return a > b ? a : b;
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
    // Contract v0.9 pointers: (argument, byte offset). An argument is offset 0.
    std::map<const llvm::Value*, std::pair<unsigned, std::int64_t>> ptrs;
    auto ptr_of = [&](const llvm::Value* p) -> std::pair<unsigned, std::int64_t> {
      if (auto* a = llvm::dyn_cast<llvm::Argument>(p)) return {a->getArgNo(), 0};
      return ptrs.at(p);
    };
    // The flat word of a load/store address (Abi::flat layout). A scalar
    // slot is offset 0; an array element must lie inside the array.
    const unsigned nslots = static_cast<unsigned>(k.abi.slots.size());
    // A local array word: (local, element) or ok = false.
    auto local_of = [&](const llvm::Instruction* I, const llvm::Value* p, bool& ok) -> std::pair<std::size_t, std::size_t> {
      const auto [a, off] = ptr_of(p);
      const std::size_t li = a - nslots;
      ok = off % 4 == 0 && off >= 0 && off / 4 < static_cast<std::int64_t>(lmem.at(li).size());
      if (!ok) { out_of_domain(I, "local array access out of bounds (undefined behaviour)"); return {li, 0}; }
      return {li, static_cast<std::size_t>(off / 4)};
    };
    auto word_of = [&](const llvm::Instruction* I, const llvm::Value* p, bool& ok) -> std::size_t {
      const auto [a, off] = ptr_of(p);
      const Slot& s = k.abi.slots.at(a);
      const std::int64_t n = is_array(s.kind) ? s.len : 1;
      ok = off % 4 == 0 && off >= 0 && off / 4 < n;
      if (!ok) { out_of_domain(I, "array access out of bounds or misaligned (checker bug)"); return k.abi.flat(a); }
      return k.abi.flat(a) + static_cast<std::size_t>(off / 4);
    };
    auto sext_of = [&](const llvm::Value* v) -> std::int64_t {
      const unsigned w = v->getType()->getIntegerBitWidth();
      const std::uint64_t x = get64(v);
      return w >= 64 ? static_cast<std::int64_t>(x) : static_cast<std::int64_t>(x << (64 - w)) >> (64 - w);
    };
    const llvm::BasicBlock* prev = nullptr;
    const llvm::BasicBlock* bb = &fn->getEntryBlock();
    while (true) {
      // Phi nodes read their incoming values in parallel. A float value that
      // flows through a phi may be copied with PASS, so it must lie in N0.
      std::vector<std::pair<const llvm::Value*, std::uint64_t>> phis;
      std::vector<std::pair<const llvm::Value*, std::pair<unsigned, std::int64_t>>> pphis;
      for (auto& I : *bb) {
        auto* P = llvm::dyn_cast<llvm::PHINode>(&I);
        if (!P) break;
        if (P->getType()->isPointerTy()) {  // IR-SUBSET-V12.md §1 (read before any phi is written)
          pphis.push_back({P, ptr_of(P->getIncomingValueForBlock(prev))});
          continue;
        }
        const std::uint64_t v = get64(P->getIncomingValueForBlock(prev));
        if (P->getType()->isFloatTy() && !f32_value_in_domain(static_cast<std::uint32_t>(v))) out_of_domain(P, "value outside domain flows through a phi");
        phis.push_back({P, v});
      }
      for (auto& [p, v] : phis) val[p] = v;
      for (auto& [p, v] : pphis) ptrs[p] = v;
      const llvm::BasicBlock* next = nullptr;
      for (auto& Iref : *bb) {
        const llvm::Instruction* I = &Iref;
        if (llvm::isa<llvm::PHINode>(I)) continue;
        if (++res.steps > kStepLimit) { out_of_domain(I, "interpreter step limit"); return 0; }
        switch (I->getOpcode()) {
          case llvm::Instruction::Load: {
            auto* L = llvm::cast<llvm::LoadInst>(I);
            bool ok = true;
            if (ptr_of(L->getPointerOperand()).first >= nslots) {
              const auto [li, e] = local_of(I, L->getPointerOperand(), ok);
              if (!ok) return 0;
              if (!lset[li][e]) { out_of_domain(I, "read of an unwritten local array word (checker bug)"); return 0; }
              const std::uint32_t lw = lmem[li][e];
              if (L->getType()->isFloatTy() && !f32_value_in_domain(lw)) out_of_domain(I, "operand outside domain");
              val[I] = lw;
              break;
            }
            std::uint32_t w = slot.at(word_of(I, L->getPointerOperand(), ok));
            if (L->getType()->isFloatTy() && !f32_value_in_domain(w)) out_of_domain(I, "operand outside domain");
            val[I] = w;
            break;
          }
          case llvm::Instruction::Store: {
            auto* S = llvm::cast<llvm::StoreInst>(I);
            bool ok = true;
            if (ptr_of(S->getPointerOperand()).first >= nslots) {
              const auto [li, e] = local_of(I, S->getPointerOperand(), ok);
              if (!ok) return 0;
              lmem[li][e] = get(S->getValueOperand());
              lset[li][e] = 1;
              break;
            }
            const std::size_t at = word_of(I, S->getPointerOperand(), ok);
            if (ok) slot.at(at) = get(S->getValueOperand());
            break;
          }
          case llvm::Instruction::GetElementPtr: {
            // Single index (checked): base + index * alloc size, the index
            // sign-extended as GEP semantics require.
            // IR-SUBSET-V15.md §3: further indices step into array types.
            auto* G = llvm::cast<llvm::GetElementPtrInst>(I);
            const auto& dl = G->getModule()->getDataLayout();
            llvm::Type* et = G->getSourceElementType();
            auto b = ptr_of(G->getPointerOperand());
            for (unsigned ix = 0; ix < G->getNumIndices(); ++ix) {
              if (ix > 0) et = et->getArrayElementType();
              b.second += sext_of(G->getOperand(ix + 1)) * static_cast<std::int64_t>(dl.getTypeAllocSize(et).getFixedValue());
            }
            ptrs[I] = b;
            break;
          }
          case llvm::Instruction::Alloca: {
            for (std::size_t li = 0; li < k.locals.size(); ++li)
              if (k.locals[li].alloca == I) ptrs[I] = {nslots + static_cast<unsigned>(li), 0};
            if (!ptrs.count(I)) { out_of_domain(I, "unknown alloca (checker bug)"); return 0; }
            break;
          }
          case llvm::Instruction::SExt: {
            const unsigned w = I->getType()->getIntegerBitWidth();
            const std::uint64_t mask = w >= 64 ? ~0ull : (1ull << w) - 1;
            val[I] = static_cast<std::uint64_t>(sext_of(I->getOperand(0))) & mask;
            break;
          }
          case llvm::Instruction::Mul: {  // index arithmetic (checked), or i32 mul by a constant (IR-SUBSET-V12.md §3)
            const std::uint64_t mask = I->getType()->getIntegerBitWidth() >= 64 ? ~0ull : (1ull << I->getType()->getIntegerBitWidth()) - 1;
            val[I] = (get64(I->getOperand(0)) * get64(I->getOperand(1))) & mask;
            if (I->getType()->isIntegerTy(32)) {
              // nsw/nuw: a product outside the signed / unsigned 32-bit range is poison.
              auto* ob = llvm::cast<llvm::OverflowingBinaryOperator>(I);
              const std::uint64_t ua = get(I->getOperand(0)), ub = get(I->getOperand(1));
              const std::int64_t sa = static_cast<std::int32_t>(static_cast<std::uint32_t>(ua));
              const std::int64_t sb = static_cast<std::int32_t>(static_cast<std::uint32_t>(ub));
              const std::int64_t sp = sa * sb;  // |sp| <= 2^62
              if (ob->hasNoSignedWrap() && (sp < INT32_MIN || sp > INT32_MAX)) out_of_domain(I, "mul nsw overflows (poison)");
              if (ob->hasNoUnsignedWrap() && (ub != 0 && ua > 0xFFFFFFFFull / ub)) out_of_domain(I, "mul nuw wraps (poison)");
            }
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
            if ((I->getOpcode() == llvm::Instruction::Add || I->getOpcode() == llvm::Instruction::Sub) &&
                I->getType()->isIntegerTy(32)) {
              // IR-SUBSET-V11.md §2: nsw/nuw overflow is poison (kernel input
              // domain); the emitted add/sub wraps.
              auto* ob = llvm::cast<llvm::OverflowingBinaryOperator>(I);
              const bool add = I->getOpcode() == llvm::Instruction::Add;
              const std::int64_t sa = static_cast<std::int32_t>(static_cast<std::uint32_t>(a));
              const std::int64_t sb = static_cast<std::int32_t>(static_cast<std::uint32_t>(b));
              const std::int64_t sr = add ? sa + sb : sa - sb;
              if (ob->hasNoSignedWrap() && (sr < INT32_MIN || sr > INT32_MAX))
                out_of_domain(I, std::string(add ? "add" : "sub") + " nsw overflows (poison)");
              if (ob->hasNoUnsignedWrap() && (add ? a + b > 0xffffffffull : a < b))
                out_of_domain(I, std::string(add ? "add" : "sub") + " nuw wraps (poison)");
            }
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
          case llvm::Instruction::AShr:
          case llvm::Instruction::Shl:
          case llvm::Instruction::LShr: {  // i64 by 32 (checked), v0.9 index arithmetic, or v0.10 i32 shifts
            const std::uint64_t a = get64(I->getOperand(0));
            const std::uint64_t amt = get64(I->getOperand(1));
            if (I->getType()->isIntegerTy(32)) {
              // LLVM LangRef: an amount >= 32 is poison; nuw/nsw/exact add
              // poison cases. Each is outside the kernel's input domain.
              const std::uint32_t x = static_cast<std::uint32_t>(a), n = static_cast<std::uint32_t>(amt);
              if (n >= 32u) { out_of_domain(I, "shift amount >= 32 is poison (kernel input domain)"); val[I] = 0; break; }
              std::uint32_t r = 0;
              if (I->getOpcode() == llvm::Instruction::Shl) {
                r = x << n;
                auto* ob = llvm::cast<llvm::OverflowingBinaryOperator>(I);
                if (ob->hasNoUnsignedWrap() && (r >> n) != x) out_of_domain(I, "shl nuw shifts out a 1 (poison)");
                if (ob->hasNoSignedWrap() && (static_cast<std::int32_t>(r) >> n) != static_cast<std::int32_t>(x))
                  out_of_domain(I, "shl nsw changes the sign bits (poison)");
              } else {
                r = I->getOpcode() == llvm::Instruction::LShr
                        ? x >> n
                        : static_cast<std::uint32_t>(static_cast<std::int32_t>(x) >> n);  // C++20: arithmetic
                if (llvm::cast<llvm::PossiblyExactOperator>(I)->isExact() && n > 0 && (x << (32u - n)) != 0u)
                  out_of_domain(I, "exact right shift drops a 1 (poison)");
              }
              val[I] = r;
              break;
            }
            if (I->getOpcode() == llvm::Instruction::Shl && !(I->getType()->isIntegerTy(64) && amt == 32)) {
              const unsigned w = I->getType()->getIntegerBitWidth();
              const std::uint64_t mask = w >= 64 ? ~0ull : (1ull << w) - 1;
              val[I] = amt < w ? (a << amt) & mask : 0;
              break;
            }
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
          case llvm::Instruction::Trunc: {  // i64 to i32, or (v0.10) i32 to iN
            const unsigned w = I->getType()->getIntegerBitWidth();
            val[I] = get64(I->getOperand(0)) & (w >= 64 ? ~0ull : (1ull << w) - 1);
            break;
          }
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
            if (callee && (callee->getIntrinsicID() == llvm::Intrinsic::lifetime_start ||
                           callee->getIntrinsicID() == llvm::Intrinsic::lifetime_end)) {
              // The local's contents are undefined again (IR-SUBSET-V15.md §4).
              const unsigned a = ptr_of(C->getArgOperand(1)).first;
              std::fill(lset.at(a - nslots).begin(), lset.at(a - nslots).end(), 0);
              break;
            }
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
            if (callee && callee->isIntrinsic() &&
                (callee->getIntrinsicID() == llvm::Intrinsic::fshl || callee->getIntrinsicID() == llvm::Intrinsic::fshr)) {
              // LangRef: fshl(a, b, c) = high word of (a:b) << (c mod 32);
              // fshr(a, b, c) = low word of (a:b) >> (c mod 32). Never poison.
              const std::uint64_t hi = get(C->getArgOperand(0)), lo = get(C->getArgOperand(1));
              const std::uint64_t ab = hi << 32 | lo;
              const unsigned c = get(C->getArgOperand(2)) % 32u;
              val[I] = callee->getIntrinsicID() == llvm::Intrinsic::fshl ? static_cast<std::uint32_t>((ab << c) >> 32)
                                                                         : static_cast<std::uint32_t>(ab >> c);
              break;
            }
            if (callee && callee->isIntrinsic()) {
              val[I] = intrinsic(C, get);
              break;
            }
            if (const Circ co = circ_builtin_of(callee->getName().str()); co != Circ::none) {
              // IR-SUBSET-V9.md §3: buffer words at flat(a) .. flat(a) + L - 1,
              // the index pointer p at flat(a) + L; p must lie in [B, B + L).
              const unsigned a = llvm::cast<llvm::Argument>(C->getArgOperand(0))->getArgNo();
              const Slot& s = k.abi.slots.at(a);
              const std::size_t f = k.abi.flat(a);
              std::uint32_t& p = slot.at(f + s.len);
              if (!circ_step(p, s.addr, s.len, 0)) { out_of_domain(I, "circular pointer outside [B, B + L) (kernel input domain)"); val[I] = 0; break; }
              if (co == Circ::write) { slot.at(f + (p - s.addr)) = get(C->getArgOperand(1)); break; }
              const std::int32_t kk = static_cast<std::int32_t>(get(C->getArgOperand(1)));
              const auto q = circ_step(p, s.addr, s.len, kk);
              if (!q) { out_of_domain(I, std::string(co == Circ::read ? "offset" : "step") + " |k| >= L (kernel input domain)"); val[I] = 0; break; }
              if (co == Circ::advance) { p = *q; break; }
              const std::uint32_t w = slot.at(f + (*q - s.addr));
              if (!f32_value_in_domain(w)) out_of_domain(I, "operand outside domain");
              val[I] = w;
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
            if (S->getType()->isPointerTy()) {  // IR-SUBSET-V12.md §1: a chosen slot pointer
              ptrs[I] = get(S->getCondition()) ? ptr_of(S->getTrueValue()) : ptr_of(S->getFalseValue());
              break;
            }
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
