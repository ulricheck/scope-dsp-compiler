#pragma once
// SHARC Lab A8 -- experimental restricted LLVM IR -> SHARC assembly translator
// (strategy B). Original code; no g21k (GPL) code is used. See
// research/llvm/ARCHITECTURE.md and research/llvm/IR-SUBSET.md.
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>

namespace llvm {
class BasicBlock;
class BranchInst;
class Function;
class Instruction;
class LLVMContext;
class Module;
class Value;
}  // namespace llvm

namespace sharc {

// ---------------------------------------------------------------- kernel ABI
// Layer 2 of MEMORY-MODEL.md: each slot is one 32-bit SHARC word (or a
// double-buffered pair of words for sync slots), bound to one pointer argument.
enum class SlotKind { sync_in, sync_out, state, param };
enum class Scalar { f32, i32 };

struct Slot {
  unsigned arg = 0;
  std::string name;
  SlotKind kind{};
  Scalar type{};
  std::uint32_t addr = 0;  // DM word address (sync: first word of the pair)
};

struct Abi {
  std::string kernel;
  std::uint32_t code_base = 0x9000;  // PM address of the first instruction
  std::uint32_t ret_sync = 0x8192;   // PM address of the OS ret_sync label (synthetic)
  unsigned max_regs = 16;            // R0..R(max_regs-1) usable
  std::vector<Slot> slots;           // indexed by argument number
};

// Parses the line-based manifest (MEMORY-MODEL.md §4). Returns false and sets
// `err` on any malformed line, duplicate/missing argument or overlapping words.
bool parse_abi(const std::string& text, Abi& out, std::string& err);
const char* kind_name(SlotKind k);
const char* scalar_name(Scalar s);

// ------------------------------------------------------------ subset checker
struct Diagnostic { std::string message; };

// A counted loop accepted for DO UNTIL LCE (IR-SUBSET.md section 8). LLVM's
// rotated loop form: header phis, one latch that is the only exiting block,
// exit test `icmp eq/ne (add iv, 1), N` with iv = phi [0, preheader].
struct CountedLoop {
  llvm::BasicBlock* header = nullptr;
  llvm::BasicBlock* latch = nullptr;
  llvm::BasicBlock* preheader = nullptr;
  llvm::BasicBlock* exit = nullptr;
  std::vector<llvm::BasicBlock*> blocks;  // layout order, header first, latch last
  const llvm::Value* count = nullptr;     // trip count value (ConstantInt or a guarded i32 value)
  std::uint32_t const_count = 0;          // 1..0xFFFF when count is a constant, else 0
  int parent = -1;                        // index of the enclosing loop, -1 if outermost
  unsigned depth = 1;
};

// An integer range test on an i32 value X lowered with add_i32 flags
// (IR-SUBSET.md section 8): the branch goes to `in` iff lo <= X <= hi
// (signed and unsigned agree because 0 <= lo <= hi <= 0x7FFFFFFF).
struct RangeGuard {
  const llvm::Value* x = nullptr;
  std::uint32_t lo = 0, hi = 0;
  llvm::BasicBlock* in = nullptr;
  llvm::BasicBlock* out = nullptr;
};

struct CheckedFunction {
  llvm::Function* fn = nullptr;
  bool is_kernel = false;
  std::vector<llvm::BasicBlock*> layout;               // emission order; the ret block is last
  std::vector<CountedLoop> loops;                      // outer loops before inner ones
  std::map<const llvm::BasicBlock*, int> innermost;    // block -> innermost loop index
  std::map<const llvm::BranchInst*, RangeGuard> guards;
  std::vector<const llvm::Instruction*> absorbed_list; // lowered implicitly (iv, exit tests, guards, branch fcmps)
  bool absorbed(const llvm::Instruction* i) const;
  std::vector<int> callees;                            // indices into CheckedKernel::funcs
};

struct CheckedKernel {
  llvm::Function* fn = nullptr;          // the kernel (funcs[0].fn)
  Abi abi;
  std::vector<CheckedFunction> funcs;    // [0] = kernel, then internal helpers
  bool uses_s2 = false;                  // compare/select extension used
  bool uses_cfg = false;                 // branches, loops or calls (subset S3/S4/S5)
  int func_index(const llvm::Function* f) const;
};

// Verifies the module with llvm::verifyModule and checks it against the
// restricted subset and the manifest. Any violation yields diagnostics and
// nullopt; nothing is approximated.
std::optional<CheckedKernel> check_kernel(llvm::Module& m, const Abi& abi,
                                          std::vector<Diagnostic>& diags);

// ------------------------------------------------------- IR interpreter (golden)
// Executes the validated LLVM instructions directly with host binary32 / int32
// semantics. Memory is a slot-indexed word array (one 32-bit word per slot).
// `in_domain` is cleared when any operation leaves the kernel numeric domain
// (IR-SUBSET.md §5); such vectors are not used for comparison.
struct ExecResult { bool in_domain = true; std::string why; std::uint64_t steps = 0; };
ExecResult interpret(const CheckedKernel& k, std::vector<std::uint32_t>& slot_words);

// Host binary32 domain helpers shared by the executors.
bool f32_value_in_domain(std::uint32_t bits);
// 1.31 SSFR per include/lab/DOMAIN_V2.md; returns nullopt for excluded inputs.
std::optional<std::int32_t> ssfr_mul(std::int32_t x, std::int32_t y);
// Contract v0.8 conversions and CLIP, exactly as include/lab/DOMAIN_V8.md
// sections 2 and 4 (integer arithmetic only). nullopt marks an input outside
// the contract domain (`unsupported_number`).
//   v8_fix:   FIX Fx BY s (trunc = false, round to nearest even) or
//             TRUNC Fx BY s (trunc = true, toward zero; -1 < v < 0 excluded)
//   v8_float: FLOAT Rx BY s, round toward zero to binary32
//   v8_clip:  CLIP Rx BY Ry (x or y = 0x80000000 excluded)
std::optional<std::int32_t> v8_fix(std::uint32_t fbits, std::int32_t s, bool trunc);
std::optional<std::uint32_t> v8_float(std::int32_t x, std::int32_t s);
std::optional<std::int32_t> v8_clip(std::int32_t x, std::int32_t y);
// Builtins of kernels/sharc_kernel.h (IR-SUBSET-V8.md §4).
enum class Builtin { none, mul_ssfr, float_q31, fix_q31, float_, float_by, fix, fix_by, trunc_by, clip };
Builtin builtin_of(const std::string& name);

// -------------------------------------------------------------- machine IR
enum class MOp {
  load_sync,   // Rd = DM(addr, I7)                 Type 15
  store_sync,  // DM(addr, I7) = Rs                 Type 15
  load_abs,    // Rd = DM(addr)                     Type 14
  store_abs,   // DM(addr) = Rs                     Type 14
  load_imm,    // Rd = <data32>                     Type 17
  fadd, fsub, fmul,  // Fd = Fa op Fb               Type 2 compute
  iadd,        // Rd = Ra + Rb                      Type 2 compute
  mul_ssfr,    // Rd = Ra * Rb (SSFR)               Type 2 compute
  fpass,       // Fd = PASS Fa                      Type 2 compute
  fcomp,       // COMP(Fa, Fb)                      Type 2 compute
  cond_fpass,  // IF cond Fd = PASS Fa              Type 2 compute (conditional)
  jump_db,     // JUMP ret_sync (DB)                Type 8
  nop,         // NOP                               Type 21
  // contract v0.4-v0.7 forms
  mf_mul_add,     // Fd = Fa * Fb, Fd2 = Fa2 + Fb2          multifunction (banks)
  mf_mul_sub,     // Fd = Fa * Fb, Fd2 = Fa2 - Fb2
  addsub,         // Fd2 = Fa2 + Fb2, Fd3 = Fa2 - Fb2       dual add/subtract
  mf_mul_addsub,  // Fd = Fa * Fb, Fd2 = Fa2 + Fb2, Fd3 = Fa2 - Fb2
  jump,           // [IF cond] JUMP (PC, L) / JUMP L [, [ELSE] compute]   Type 8 / Type 9
  call,           // CALL (PC, f) / CALL f [, compute]                    Type 8 / Type 9
  rts,            // RTS [, compute]                                      Type 11
  do_loop,        // LCNTR = n | Ra, DO end UNTIL LCE                     Type 12
  // pseudo instructions (no code)
  label,          // names the next instruction (label = id)
  loop_end,       // the previous instruction ends loop `label`
  fentry,         // function entry: defines the parameter registers
  exit,           // kernel exit (replaced by jump_db and its delay slots)
  copy,           // Fd = Fa before register allocation (removed or PASS)
  // contract v0.8 Type 2 ALU computes (all may carry IF cond, then tied like cond_fpass)
  isub,           // Rd = Ra - Rb
  iadd_ci,        // Rd = Ra + Rb + CI
  isub_ci,        // Rd = Ra - Rb + CI - 1
  icomp,          // COMP(Ra, Rb)
  ipass,          // Rd = PASS Ra
  iand, ior, ixor,// Rd = Ra AND/OR/XOR Rb
  inot,           // Rd = NOT Ra
  imin, imax,     // Rd = MIN/MAX(Ra, Rb)
  iclip,          // Rd = CLIP Ra BY Rb
  fneg,           // Fd = -Fa
  fabs,           // Fd = ABS Fa
  fmin, fmax,     // Fd = MIN/MAX(Fa, Fb)
  fix, fix_by,    // Rd = FIX Fa [BY Rb]
  trunc, trunc_by,// Rd = TRUNC Fa [BY Rb]
  ffloat, ffloat_by // Fd = FLOAT Ra [BY Rb]
};
// True for the contract v0.8 compute ops above.
bool is_v8_op(MOp op);

enum class Cond { eq, ne, lt, ge, le, gt, always };
const char* cond_name(Cond c);
Cond negate(Cond c);

struct MInst {
  MOp op{};
  int d = -1, a = -1, b = -1;  // virtual registers before RA, physical after
  int d2 = -1, d3 = -1, a2 = -1, b2 = -1;  // ALU half of multifunction / dual add-subtract
  std::uint32_t imm = 0;       // address, immediate data or loop count
  Cond cond = Cond::always;
  std::string comment;
  bool tied_to_a = false;      // cond_fpass: d is the register already holding the false value
  int tie_src = -1;            // cond_fpass: vreg whose register d inherits
  int label = -1;              // label/loop_end: id; jump/do_loop: target label or loop id
  int callee = -1;             // call: function index
  std::vector<int> uses, defs; // call/rts/fentry: extra operands (precoloured)
  bool count_reg = false;      // do_loop: count in register a
  std::vector<MInst> cop;      // jump/call/rts: folded compute (0 or 1 element)
  bool else_compute = false;
};

struct MachineFunction {
  std::string name;            // label of the entry (kernel: <kernel>_sync)
  unsigned first = 0, end = 0; // range in MachineKernel::code
};

struct MachineKernel {
  std::vector<MInst> code;  // final order, physical registers, delay slots filled (with pseudo ops)
  std::vector<std::string> labels;           // label id -> name
  std::vector<MachineFunction> funcs;        // [0] = kernel
  unsigned regs_used = 0;
  unsigned body_len = 0;    // instructions excluding jump/nops
  unsigned nops = 0;
  unsigned size = 0;        // real instructions (PM words)
  std::vector<std::uint32_t> pm;             // PM address per code index (pseudo ops: next address)
  bool pcrel = true;        // internal branches PC-relative (contract v0.5+)
};

struct CompileOptions {
  bool pcrel = true;          // internal jumps/calls as (PC, label); false = absolute Type 8 (v0.4)
  bool multifunction = true;  // pair independent multiply/add (contract v0.4)
  bool short_branches = true; // Type 9/11 branch with compute (contract v0.6)
};

// Lowers, allocates registers (no spills: reject if > max_regs), lays out
// blocks, loops and calls, and fills the two delay slots of the exit jump.
std::optional<MachineKernel> compile(const CheckedKernel& k, std::vector<Diagnostic>& diags,
                                     const CompileOptions& opt = {});

std::string emit_asm(const CheckedKernel& k, const MachineKernel& mk);
std::string inst_text(const MInst& m, const MachineKernel& mk);

// Lane-local executor of the machine code (NOT the lab emulator): runs the
// scheduled code with the documented SHARC semantics restricted to the domain.
ExecResult machine_execute(const CheckedKernel& k, const MachineKernel& mk,
                           std::vector<std::uint32_t>& slot_words, unsigned i7);

// Contract v0.2 logical listing (only forms of include/lab/contract_v2.hpp).
struct LogicalInst {
  std::string op;  // mul_f32 mul_ssfr dm_load dm_store jump
  unsigned rn = 0, rx = 0, ry = 0, ireg = 0;
  std::uint32_t imm = 0;
  bool delayed = false;
  std::uint32_t pm = 0;
  std::string source;
};
// Returns nullopt and a reason if any instruction has no v0.2 logical form.
std::optional<std::vector<LogicalInst>> logical_listing(const CheckedKernel& k, const MachineKernel& mk,
                                                        std::string& why_not);
std::string listing_tsv(const std::vector<LogicalInst>& l);

// Contract v0.7 logical listing (include/lab/contract_v7.hpp field usage;
// op and cop are the lab::v7::Op names). Every sharc-kc form has one.
struct LogicalInst7 {
  std::string op, cop = "nop";
  std::string cond = "always";
  unsigned rn = 0, rx = 0, ry = 0, ireg = 0, ra = 0, rs = 0, rxa = 0, rya = 0;
  std::uint32_t imm = 0, count = 0;
  bool delayed = false, else_compute = false;
  std::uint32_t pm = 0;
  std::string source;
};
// The same listing format carries the lab::v8::Op names for v0.8 ops
// (DOMAIN_V8 §6: the 16 v0.7 fields are kept); uses_v8 reports whether any
// instruction needs contract v0.8.
std::vector<LogicalInst7> logical_listing7(const CheckedKernel& k, const MachineKernel& mk);
bool uses_v8(const MachineKernel& mk);
std::string listing7_tsv(const std::vector<LogicalInst7>& l);

// Helpers used by tools/tests.
std::unique_ptr<llvm::Module> load_ir_file(const std::string& path, llvm::LLVMContext& ctx, std::string& err);
bool read_text_file(const std::string& path, std::string& out);

}  // namespace sharc
