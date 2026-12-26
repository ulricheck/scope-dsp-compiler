// Lowering, register allocation, delay-slot filling and emission.
// Original code; design notes in research/llvm/ARCHITECTURE.md.
#include <algorithm>
#include <bit>
#include <cstdio>
#include <set>
#include <sstream>

#include <llvm/Config/llvm-config.h>
#include <llvm/IR/Constants.h>
#include <llvm/IR/Function.h>
#include <llvm/IR/Instructions.h>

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
  }
  return "?";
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

namespace {

struct Lowering {
  const CheckedKernel& k;
  std::vector<Diagnostic>& diags;
  std::vector<MInst> code;
  int next_vreg = 0;
  std::map<const llvm::Value*, int> vreg_of;
  std::map<std::uint32_t, int> const_vreg;  // shared immediates (never tied)
  std::map<const llvm::Instruction*, unsigned> llvm_pos;

  Lowering(const CheckedKernel& kk, std::vector<Diagnostic>& d) : k(kk), diags(d) {
    unsigned i = 0;
    for (auto& I : k.fn->getEntryBlock()) llvm_pos[&I] = i++;
  }

  int fresh() { return next_vreg++; }

  static std::uint32_t const_bits(const llvm::Value* v) {
    if (auto* c = llvm::dyn_cast<llvm::ConstantFP>(v)) return std::bit_cast<std::uint32_t>(c->getValueAPF().convertToFloat());
    return static_cast<std::uint32_t>(llvm::cast<llvm::ConstantInt>(v)->getZExtValue());
  }

  int operand(const llvm::Value* v) {
    if (llvm::isa<llvm::ConstantFP>(v) || llvm::isa<llvm::ConstantInt>(v)) {
      const std::uint32_t bits = const_bits(v);
      auto it = const_vreg.find(bits);
      if (it != const_vreg.end()) return it->second;
      MInst m;
      m.op = MOp::load_imm;
      m.d = fresh();
      m.imm = bits;
      m.comment = llvm::isa<llvm::ConstantFP>(v) ? ("constant " + float_text(bits) + "f") : ("constant " + std::to_string(bits));
      code.push_back(m);
      const_vreg[bits] = m.d;
      return m.d;
    }
    return vreg_of.at(v);
  }

  const Slot& slot(const llvm::Value* p) { return k.abi.slots.at(llvm::cast<llvm::Argument>(p)->getArgNo()); }

  bool last_use_is(const llvm::Value* v, const llvm::Instruction* at) {
    for (auto* u : v->users()) {
      auto* ui = llvm::cast<llvm::Instruction>(u);
      if (ui == at) continue;
      if (llvm_pos.at(ui) >= llvm_pos.at(at)) return false;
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
      default: return Cond::always;
    }
  }

  void lower() {
    for (const llvm::Instruction* I : k.body) {
      switch (I->getOpcode()) {
        case llvm::Instruction::Load: {
          auto* L = llvm::cast<llvm::LoadInst>(I);
          const Slot& s = slot(L->getPointerOperand());
          MInst m;
          m.op = (s.kind == SlotKind::sync_in || s.kind == SlotKind::sync_out) ? MOp::load_sync : MOp::load_abs;
          m.d = fresh();
          m.imm = s.addr;
          m.comment = std::string("load ") + s.name + " (" + kind_name(s.kind) + ", " + scalar_name(s.type) + ")";
          code.push_back(m);
          vreg_of[I] = m.d;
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
          std::string note;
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
              MInst ld;
              const std::uint32_t bits = std::bit_cast<std::uint32_t>(pos);
              auto it = const_vreg.find(bits);
              int cv;
              if (it != const_vreg.end()) cv = it->second;
              else {
                ld.op = MOp::load_imm;
                ld.d = fresh();
                ld.imm = bits;
                ld.comment = "constant " + float_text(bits) + "f";
                code.push_back(ld);
                const_vreg[bits] = ld.d;
                cv = ld.d;
              }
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
        case llvm::Instruction::FCmp:
          break;  // emitted together with its select
        case llvm::Instruction::Select: {
          auto* S = llvm::cast<llvm::SelectInst>(I);
          auto* F = llvm::cast<llvm::FCmpInst>(S->getCondition());
          const Cond c = cond_of(F->getPredicate());
          const llvm::Value* tv = S->getTrueValue();
          const llvm::Value* fv = S->getFalseValue();
          int ca = operand(F->getOperand(0));
          int cb = operand(F->getOperand(1));
          int t = operand(tv);
          int f = operand(fv);
          int base = f;
          const bool f_reusable = llvm::isa<llvm::Instruction>(fv) && last_use_is(fv, S);
          if (!f_reusable) {
            MInst cp;
            cp.op = MOp::fpass;
            cp.d = fresh();
            cp.a = f;
            cp.comment = "copy false value (still live afterwards)";
            code.push_back(cp);
            base = cp.d;
          }
          MInst cmp;
          cmp.op = MOp::fcomp;
          cmp.a = ca;
          cmp.b = cb;
          cmp.comment = "fcmp " + std::string(llvm::CmpInst::getPredicateName(F->getPredicate()).str());
          code.push_back(cmp);
          MInst m;
          m.op = MOp::cond_fpass;
          m.cond = c;
          m.d = fresh();
          m.a = t;
          m.tie_src = base;
          m.tied_to_a = true;
          m.comment = "select: true value if condition holds";
          code.push_back(m);
          vreg_of[I] = m.d;
          break;
        }
        default:
          diags.push_back({"error: internal: unexpected opcode in lowering"});
      }
    }
  }
};

}  // namespace

std::optional<MachineKernel> compile(const CheckedKernel& k, std::vector<Diagnostic>& diags) {
  Lowering lw(k, diags);
  lw.lower();
  if (!diags.empty()) return std::nullopt;
  std::vector<MInst>& code = lw.code;
  const int nv = lw.next_vreg;
  // Liveness (single block): def index and last use index per vreg.
  std::vector<int> def(nv, -1), last(nv, -1);
  for (int i = 0; i < static_cast<int>(code.size()); ++i) {
    auto& m = code[i];
    for (int u : {m.a, m.b, m.tie_src})
      if (u >= 0) last[u] = std::max(last[u], i);
    if (m.d >= 0) def[m.d] = i;
  }
  for (int v = 0; v < nv; ++v)
    if (last[v] < def[v]) last[v] = def[v];
  // Linear scan without spilling. A register is released only after the
  // instruction holding the last use, so a destination never takes the
  // register of an operand that dies in the same instruction (matches the
  // G3 listing). Ties (cond_fpass) inherit the register of tie_src.
  std::vector<int> phys(nv, -1);
  std::vector<int> owner(16, -1);
  unsigned high = 0;
  const unsigned limit = k.abi.max_regs;
  for (int i = 0; i < static_cast<int>(code.size()); ++i) {
    for (unsigned r = 0; r < 16; ++r)
      if (owner[r] >= 0 && last[owner[r]] < i) owner[r] = -1;
    auto& m = code[i];
    if (m.d < 0) continue;
    if (m.op == MOp::cond_fpass) {
      const int r = phys[m.tie_src];
      owner[static_cast<unsigned>(r)] = m.d;
      phys[m.d] = r;
      continue;
    }
    int got = -1;
    for (unsigned r = 0; r < limit; ++r)
      if (owner[r] < 0) { got = static_cast<int>(r); break; }
    if (got < 0) {
      diags.push_back({"error: register pressure exceeds max_regs=" + std::to_string(limit) +
                       " at machine instruction " + std::to_string(i) +
                       "; spilling is not implemented in this prototype (IR-SUBSET.md §7)"});
      return std::nullopt;
    }
    owner[static_cast<unsigned>(got)] = m.d;
    phys[m.d] = got;
    high = std::max(high, static_cast<unsigned>(got) + 1);
  }
  for (auto& m : code) {
    if (m.d >= 0) m.d = phys[m.d];
    if (m.a >= 0) m.a = phys[m.a];
    if (m.b >= 0) m.b = phys[m.b];
    if (m.tie_src >= 0) m.tie_src = phys[m.tie_src];
  }
  // Exit: JUMP ret_sync (DB) with its two delay slots filled from the end of
  // the body (any non-branch instruction may occupy a slot; slots execute in
  // program order before the target, contract v0.2 / UM 3-x delayed branch).
  MachineKernel mk;
  mk.body_len = static_cast<unsigned>(code.size());
  mk.regs_used = high;
  MInst j;
  j.op = MOp::jump_db;
  j.comment = "exit to ret_sync; two delay slots follow";
  std::vector<MInst> out;
  const std::size_t n = code.size();
  const std::size_t in_slots = std::min<std::size_t>(2, n);
  out.insert(out.end(), code.begin(), code.end() - static_cast<long>(in_slots));
  out.push_back(j);
  out.insert(out.end(), code.end() - static_cast<long>(in_slots), code.end());
  for (std::size_t s = in_slots; s < 2; ++s) {
    MInst nop;
    nop.op = MOp::nop;
    nop.comment = "unfilled delay slot";
    out.push_back(nop);
    mk.nops++;
  }
  for (std::size_t s = out.size() - 2; s < out.size(); ++s)
    if (out[s].comment.empty()) out[s].comment = "delay slot";
    else out[s].comment = "delay slot: " + out[s].comment;
  mk.code = std::move(out);
  return mk;
}

static std::string inst_text(const MInst& m) {
  auto R = [](int r) { return "R" + std::to_string(r); };
  auto F = [](int r) { return "F" + std::to_string(r); };
  switch (m.op) {
    case MOp::load_sync: return R(m.d) + " = DM(" + hexaddr(m.imm) + ", I7);";
    case MOp::store_sync: return "DM(" + hexaddr(m.imm) + ", I7) = " + R(m.a) + ";";
    case MOp::load_abs: return R(m.d) + " = DM(" + hexaddr(m.imm) + ");";
    case MOp::store_abs: return "DM(" + hexaddr(m.imm) + ") = " + R(m.a) + ";";
    case MOp::load_imm: return R(m.d) + " = " + hex32(m.imm) + ";";
    case MOp::fadd: return F(m.d) + " = " + F(m.a) + " + " + F(m.b) + ";";
    case MOp::fsub: return F(m.d) + " = " + F(m.a) + " - " + F(m.b) + ";";
    case MOp::fmul: return F(m.d) + " = " + F(m.a) + " * " + F(m.b) + ";";
    case MOp::iadd: return R(m.d) + " = " + R(m.a) + " + " + R(m.b) + ";";
    case MOp::mul_ssfr: return R(m.d) + " = " + R(m.a) + " * " + R(m.b) + " (SSFR);";
    case MOp::fpass: return F(m.d) + " = PASS " + F(m.a) + ";";
    case MOp::fcomp: return "COMP(" + F(m.a) + ", " + F(m.b) + ");";
    case MOp::cond_fpass: return std::string("IF ") + cond_name(m.cond) + " " + F(m.d) + " = PASS " + F(m.a) + ";";
    case MOp::jump_db: return "JUMP ret_sync (DB);";
    case MOp::nop: return "NOP;";
  }
  return "?";
}

static const char* type_of(MOp op) {
  switch (op) {
    case MOp::load_sync: case MOp::store_sync: return "T15";
    case MOp::load_abs: case MOp::store_abs: return "T14";
    case MOp::load_imm: return "T17";
    case MOp::jump_db: return "T8";
    case MOp::nop: return "T21";
    default: return "T2";
  }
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
    o << " *   arg " << s.arg << "  " << s.name << "  " << kind_name(s.kind) << "  " << scalar_name(s.type) << "  DM "
      << hexaddr(s.addr) << (pair ? " (+I7, double-buffered pair)" : " (single word)") << "\n";
  }
  o << " * Instructions: " << mk.code.size() << " (body " << mk.body_len << ", jump 1, nop " << mk.nops
    << "); registers R0-R" << (mk.regs_used ? mk.regs_used - 1 : 0) << "; cycle estimate " << mk.code.size()
    << " (HYP: one cycle each, internal memory, no stalls)\n */\n";
  o << ".SEGMENT /PM seg_sync;\n.EXTERN ret_sync;\n.GLOBAL " << name << "_sync;\n" << name << "_sync:\n";
  for (auto& m : mk.code) {
    std::string t = "        " + inst_text(m);
    if (t.size() < 44) t.append(44 - t.size(), ' ');
    o << t << "/* " << type_of(m.op) << (m.comment.empty() ? "" : " " + m.comment) << " */\n";
  }
  o << ".ENDSEG;\n";
  return o.str();
}

std::optional<std::vector<LogicalInst>> logical_listing(const CheckedKernel& k, const MachineKernel& mk,
                                                        std::string& why_not) {
  std::vector<LogicalInst> out;
  std::uint32_t pm = k.abi.code_base;
  for (auto& m : mk.code) {
    LogicalInst l;
    l.pm = pm++;
    l.source = inst_text(m);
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
      default:
        why_not = "no contract v0.2 logical form for `" + inst_text(m) + "` (" + type_of(m.op) +
                  "); not emulator-verifiable until the lab contract grows";
        return std::nullopt;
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

}  // namespace sharc
