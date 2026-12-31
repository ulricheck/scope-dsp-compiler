#pragma once
// SHARC Lab A8 -- experimental restricted LLVM IR -> SHARC assembly translator
// (strategy B). Original code; no g21k (GPL) code is used. See
// research/llvm/ARCHITECTURE.md and research/llvm/IR-SUBSET.md.
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace llvm {
class AllocaInst;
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
// Contract v0.9 (IR-SUBSET-V9.md §1) adds array slots (N words at a fixed DM
// address, indexed through getelementptr) and circular state buffers (L words
// at base B plus one state word holding the saved index pointer, accessed only
// through the __sharc_circ_* builtins).
// IR-SUBSET-V17.md: async_in is one word written by the host or another
// module at any time (module/ASYNC-PADS.md); read with Type 14 only, at most once per sample.
enum class SlotKind { sync_in, sync_out, state, param, param_array, state_array, circ, async_in };
enum class Scalar { f32, i32 };

struct Slot {
  unsigned arg = 0;
  std::string name;
  SlotKind kind{};
  Scalar type{};
  std::uint32_t addr = 0;  // DM word address (sync: first word of the pair; array/circ: element 0 = B)
  std::uint32_t len = 1;   // array: N words; circ: L words; otherwise 1
  std::uint32_t ptr = 0;   // circ: DM address of the saved index pointer word
  bool midi = false;       // async_in midi: an i32 word (pad type nibble 0xE, IR-SUBSET-V17.md §1)
};
bool is_array(SlotKind k);  // param_array, state_array

struct Abi {
  std::string kernel;
  std::uint32_t code_base = 0x9000;  // PM address of the first instruction
  std::uint32_t ret_sync = 0x8192;   // PM address of the OS ret_sync label (synthetic)
  unsigned max_regs = 16;            // R0..R(max_regs-1) usable
  std::vector<Slot> slots;           // indexed by argument number
  // IR-SUBSET-V13.md §2: the spill area, spill_len private DM words at
  // spill_addr.. (directive `spill <addr> <N>`, 1 <= N <= kMaxSpill). Used only
  // when the register allocator spills; no slot word may lie in it.
  std::uint32_t spill_addr = 0;
  std::uint32_t spill_len = 0;
  // IR-SUBSET-V15.md §3: the local area, local_len private DM words at
  // local_addr.. (directive `local <addr> <N>`, 1 <= N <= kMaxLocal) holding
  // the kernel's local arrays (allocas) and, when a local is indexed by a
  // data value, one index transfer word. No slot or spill word may lie in it.
  std::uint32_t local_addr = 0;
  std::uint32_t local_len = 0;
  // IR-SUBSET-V16.md §3: the MODE1 save word (directive `mode1save <addr>`),
  // one private DM word. With --contract 17 a kernel with RND32-dependent ops
  // stores MODE1 there before it sets RND32 and reloads MODE1 from it before
  // the exit. No slot, spill or local word may be it.
  bool has_mode1save = false;
  std::uint32_t mode1save = 0;
  // Flat word layout of the host-side slot vector used by the interpreter,
  // the executors and the tests: slots in argument order; a scalar or sync
  // slot is one word, an array N words, a circular buffer L words followed by
  // its pointer word. For kernels without array/circ slots flat(arg) == arg.
  std::size_t flat(unsigned arg) const;
  std::size_t flat_size() const;
};

// Parses the line-based manifest (MEMORY-MODEL.md §4). Returns false and sets
// `err` on any malformed line, duplicate/missing argument or overlapping words.
bool parse_abi(const std::string& text, Abi& out, std::string& err);
// Largest spill area (IR-SUBSET-V13.md §2).
constexpr std::uint32_t kMaxSpill = 256;
// Largest local area (IR-SUBSET-V15.md §3).
constexpr std::uint32_t kMaxLocal = 1024;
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
  // Contract v0.9 (IR-SUBSET-V9.md §2): the induction variable may index
  // array slots. iv runs from `init` (a constant; 0 for a register count)
  // through init + passes - 1, passes <= max_count.
  const llvm::Value* iv = nullptr;
  const llvm::Value* next = nullptr;      // iv + 1
  std::uint32_t init = 0;
  std::uint32_t max_count = 0;
};

// Contract v0.9 lowering plan of one memory instruction (IR-SUBSET-V9.md §2-§4).
enum class Acc {
  abs,      // array element at a constant address: Rn = DM(addr) / DM(addr) = Rn         (Type 14)
  pre,      // a stream access that is not the last of its iteration: DM(0x0, Ik)         (Type 15)
  post,     // the last stream access: DM(Ik, step) (Type 4, mreg < 0) or DM(Ik, Mm)      (Type 3)
  circ,     // circ read(0) / write: DM(Ia, Mm); Mm = 0, or the fused constant step       (Type 3)
  advance,  // standalone circ advance: a dummy read Rn = DM(Ia, Mm)                        (Type 3)
  cursor,   // circ read at offset k: [DM(ptr) = Ia;] Ic = DM(ptr); Rn = DM(Ic, Mk); Rn = DM(0x0, Ic)
  mload,    // an i32 param load used only as a circ offset or step: Mm = DM(addr)       (Type 14)
  // IR-SUBSET-V15.md §3: a local array element at a data-dependent index:
  // DM(xfer) = Rx [+ off]; Mm = DM(xfer); Rn = DM(Mm, Ia) with Ia = the array base
  // (Type 14, Type 14, Type 3 premodify; premodify ignores L, DOMAIN_V9 §2).
  vidx
};
struct MemAccess {
  Acc kind = Acc::abs;
  std::uint32_t addr = 0;  // abs, mload: DM address; cursor: the pointer word
  int ireg = -1;           // I register (cursor: the buffer's own I register)
  int creg = -1;           // cursor: the cursor I register
  int mreg = -1;           // M register (post: -1 means the Type 4 immediate `step`)
  std::int32_t step = 0;   // post with mreg < 0: Type 4 modify
  bool sync_ptr = false;   // cursor: store Ia to the pointer word first
  std::string what;        // comment
  bool table = false;                  // vidx into an array slot (IR-SUBSET-V18.md)
  const llvm::Value* index = nullptr;  // vidx: the i32 index value
  std::int64_t off = 0;                // vidx: constant element offset added to it
};
// One DAG1 register setup instruction (prologue, loop entry or epilogue).
struct DagOp {
  char reg = 'I';          // I, M, L or B
  int index = 0;           // 0..7
  enum How { imm, load, store } how = imm;  // Type 17, Type 14 load, Type 14 store
  std::uint32_t value = 0; // imm: the value; load/store: the DM address
  std::string comment;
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
  // Contract v0.9 (kernel only): memory plan, DAG1 prologue (after entry),
  // per-loop stream setup (before the DO) and epilogue (before the exit).
  std::map<const llvm::Instruction*, MemAccess> mem;
  std::vector<DagOp> prologue, epilogue;
  std::map<int, std::vector<DagOp>> loop_setup;
};

// IR-SUBSET-V15.md §3: a fixed-size local array (an alloca of i32, float or
// [N x i32|float] in the kernel's entry block) at words off .. off + len - 1
// of the .abi local area.
struct LocalArray {
  const llvm::AllocaInst* alloca = nullptr;
  std::string name;
  Scalar type{};
  std::uint32_t len = 1;
  std::uint32_t off = 0;
};

struct CheckedKernel {
  llvm::Function* fn = nullptr;          // the kernel (funcs[0].fn)
  Abi abi;
  std::vector<CheckedFunction> funcs;    // [0] = kernel, then internal helpers
  bool uses_s2 = false;                  // compare/select extension used
  bool uses_cfg = false;                 // branches, loops or calls (subset S3/S4/S5)
  bool uses_dag = false;                 // contract v0.9 DAG1 addressing (array streams, circ buffers)
  std::vector<LocalArray> locals;        // IR-SUBSET-V15.md §3
  std::uint32_t local_words = 0;         // local area words used (arrays, then the transfer word)
  std::int64_t local_xfer = -1;          // offset of the index transfer word, -1: none
  int func_index(const llvm::Function* f) const;
};

// IR-SUBSET-V15.md §1: how a `switch` becomes compares and branches.
// automatic: the chain or the balanced tree, whichever has fewer tests on
// its longest path (then on its mean path; a tie keeps the chain).
enum class SwitchMode { automatic, chain, tree };
// IR-SUBSET-V15.md §1-§2: rewrites Clang's switch lookup tables into a
// switch (or, inside a loop, a chain of selects) and every `switch i32` into
// compares and branches marked !sharc.switch. False with diagnostics for a
// table or switch it cannot rewrite.
bool lower_switch_ir(llvm::Module& m, SwitchMode mode, std::vector<Diagnostic>& diags);

// Verifies the module with llvm::verifyModule and checks it against the
// restricted subset and the manifest. Any violation yields diagnostics and
// nullopt; nothing is approximated. The module is first rewritten by
// lower_switch_ir (a module without switch and tables is unchanged).
std::optional<CheckedKernel> check_kernel(llvm::Module& m, const Abi& abi,
                                          std::vector<Diagnostic>& diags, SwitchMode sw = SwitchMode::automatic);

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
// Contract v0.9 circular-buffer builtins (kernels/sharc_kernel.h, IR-SUBSET-V9.md §3).
enum class Circ { none, read, write, advance };
Circ circ_builtin_of(const std::string& name);
// The index rule of the builtins: B + ((p - B + k) mod L) with a non-negative
// mod (UM 4-10 for |k| < L). nullopt if p is outside [B, B + L) or |k| >= L.
std::optional<std::uint32_t> circ_step(std::uint32_t p, std::uint32_t base, std::uint32_t len, std::int32_t k);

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
  ffloat, ffloat_by,// Fd = FLOAT Ra [BY Rb]
  // contract v0.9 DAG1 moves (ireg = I index, mreg = M index, dag = 'I'/'M'/'L'/'B')
  load_pre,       // Rd = DM(imm, Ii)                  Type 15 premodify (ii != 7)
  store_pre,      // DM(imm, Ii) = Ra                  Type 15
  load_post,      // Rd = DM(Ii, Mm)                   Type 3 postmodify
  store_post,     // DM(Ii, Mm) = Ra                   Type 3
  load_post6,     // Rd = DM(Ii, <imm6>)               Type 4 postmodify (L = 0)
  store_post6,    // DM(Ii, <imm6>) = Ra               Type 4
  dag_imm,        // <dag><ireg> = imm                 Type 17
  dag_load,       // <dag><ireg> = DM(imm)             Type 14
  dag_store,      // DM(imm) = <dag><ireg>             Type 14
  // IR-SUBSET-V15.md §3: contract v0.9 Type 3 premodify (dm_load_pre / dm_store_pre)
  load_mpre,      // Rd = DM(Mm, Ii)                   Type 3 premodify (I unchanged)
  store_mpre,     // DM(Mm, Ii) = Ra                   Type 3
  // contract v0.10 shifter (DOMAIN_V10, IR-SUBSET-V10.md). Register form
  // (Type 2, CU = 10) when b >= 0 (b = the Ry vreg); otherwise the Type 6
  // immediate form, imm = the raw 12-bit {DATAEX, DATA} field: data8 =
  // sext(n) for shifts and bit ops, bit6 | len6 << 6 for FDEP/FEXT. The OR
  // forms read their destination: d is tied to tie_src (the old Rn value).
  // Shifter ops write only SV/SZ/SS; every ALU flag is unchanged (DOMAIN_V10 §4).
  sh_lshift,      // Rd = LSHIFT Ra BY Rb|<data8>
  sh_ashift,      // Rd = ASHIFT Ra BY Rb|<data8>
  sh_rot,         // Rd = ROT Ra BY Rb|<data8>
  sh_or_lshift,   // Rd = Rd OR LSHIFT Ra BY Rb|<data8>
  sh_or_ashift,   // Rd = Rd OR ASHIFT Ra BY Rb|<data8>
  sh_bset,        // Rd = BSET Ra BY Rb|<data8>
  sh_bclr,        // Rd = BCLR Ra BY Rb|<data8>
  sh_btgl,        // Rd = BTGL Ra BY Rb|<data8>
  sh_fext,        // Rd = FEXT Ra BY <bit6>:<len6>
  sh_fext_se,     // Rd = FEXT Ra BY <bit6>:<len6> (SE)
  sh_fdep,        // Rd = FDEP Ra BY <bit6>:<len6>
  sh_or_fdep,     // Rd = Rd OR FDEP Ra BY <bit6>:<len6>
  // IR-SUBSET-V14.md (contract v0.16): BTST Ra BY Rb|<data8>, no register
  // written (d = -1); sets SZ = 1 iff bit p of Ra is 0 (p > 31 or, register
  // form, p < 0: SZ = 1), read by the IF SZ / IF NOT SZ instruction that
  // directly follows it (DOMAIN_V16 §2-§3).
  sh_btst,
  // IR-SUBSET-V16.md (contract v0.17, DOMAIN_V17): per-module RND32. imm = the
  // .abi mode1save address (mode1_save / mode1_restore) or the mask 0x00010000.
  mode1_save,     // DM(addr) = MODE1                  Type 14 (v0.11 mode1_store_abs)
  mode1_restore,  // MODE1 = DM(addr)                  Type 14 (v0.17 mode1_load_abs)
  bit_set_mode1   // BIT SET MODE1 0x00010000          Type 18 (v0.17)
};
// True for the contract v0.8 compute ops above.
bool is_v8_op(MOp op);
// True for the contract v0.9 moves above.
bool is_v9_op(MOp op);
// True for the contract v0.10 shifter ops above; is_v10_or: the OR forms (tied destination).
bool is_v10_op(MOp op);
bool is_v10_or(MOp op);
// Type 6 field of a data8 operand n (-128 <= n <= 127): DATAEX = sext(DATA[7]) (DOMAIN_V10 §1, O10-1).
std::uint32_t v10_data8(std::int32_t n);
// Contract v0.10 shifter semantics (DOMAIN_V10 §3-§4), shared by the lane-local
// executor's immediate and register forms. nullopt: outside the operand domain
// (`unsupported_number`). z is the old Rn of the OR forms.
std::optional<std::uint32_t> v10_shift(MOp op, std::uint32_t x, std::int32_t n, std::uint32_t z);
std::optional<std::uint32_t> v10_field(MOp op, std::uint32_t x, unsigned bit6, unsigned len6, std::uint32_t z);

// IR-SUBSET-V12.md §3: the non-adjacent form of int32(C) as (bit, +-1) pairs,
// highest bit first (every bit <= 31, at most 16 digits); mul x, C is lowered
// from it with LSHIFT by immediate counts and add/sub.
std::vector<std::pair<int, int>> mul_naf(std::uint32_t C);

// sz / not_sz: contract v0.16 COND 8 / 24 (DOMAIN_V16 §2), emitted only with
// CompileOptions::contract >= 16, and only right after a BTST (IR-SUBSET-V14.md).
enum class Cond { eq, ne, lt, ge, le, gt, always, sz, not_sz };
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
  int ireg = -1, mreg = -1;    // contract v0.9 moves: DAG1 I and M index
  char dag = 0;                // dag_*: register class 'I', 'M', 'L' or 'B'
  bool int_copy = false;       // copy of an i32/i1 value: Rn = PASS Rx (v0.8) instead of Fn = PASS Fx (IR-SUBSET-V11.md §1)
  // IR-SUBSET-V13.md §3: spill code. 1 = spill store DM(spill word) = Rn, 2 =
  // reload Rn = DM(spill word) (both Type 14), 3 = rematerialised immediate
  // (Type 17); spill_word = the word's index in the spill area (1, 2).
  int spill = 0;
  int spill_word = -1;
  // IR-SUBSET-V16.md §2: part of the MODE1 sequence (a MODE1 write or the
  // settling instruction after it): never folded into a branch, never moved
  // into a delay slot.
  bool mode1_seq = false;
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
  // IR-SUBSET-V13.md §3-§4: spill code in the final code (0 when the kernel
  // fits the register file) and the spill words used (spill area indices
  // 0..spill_words-1).
  unsigned spills = 0, reloads = 0, remats = 0, spill_words = 0;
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
  // IR-SUBSET-V14.md: 16 lowers single-bit tests to BTST + IF SZ / IF NOT SZ
  // (contract v0.16, sharc-kc --contract 16). 15 (the default) emits no SZ
  // condition, byte-identical to the earlier subsets.
  unsigned contract = 15;
  // IR-SUBSET-V16.md §5: test-only fault injection into the MODE1 sequence
  // (0 = none; 1 = no restore, 2 = no settling instruction after the restore,
  // 3 = a float op as the settling instruction after BIT SET, 4 = the restore
  // before the last float op). The MODE1 rule check must turn each into an
  // internal error.
  unsigned mode1_fault = 0;
};

// IR-SUBSET-V16.md §1: true for an op whose result depends on MODE1 RND32
// (DOMAIN_V11 §3.2), also as a folded compute.
bool rnd32_dependent(const MInst& m);
// IR-SUBSET-V16.md §1: true if the code's results depend on RND32: it has a
// rounding float op (add, subtract, multiply, multifunction, dual
// add/subtract), or a FLOAT (whose 40-bit result has x != 0 in both modes)
// together with an op that reads F40 operands (PASS, ABS, NEG, MIN, MAX,
// COMP, FIX, TRUNC). Without either, every register has x = 0 and the F40
// readers give the RND32 = 1 result (DOMAIN_V11 §3).
bool needs_rnd32(const std::vector<MInst>& code);
// DOMAIN_V17 §3: a settling-safe form (may directly follow a MODE1 write).
bool settling_safe(const MInst& m);
// IR-SUBSET-V16.md §2: the MODE1 rule on scheduled code (contract v0.17).
// Without MODE1 forms: nullopt. Otherwise every path from the entry runs
// DM(save) = MODE1; BIT SET MODE1 RND32 before any RND32-dependent op (also
// in a called helper) and MODE1 = DM(save) after the last one and before the
// exit; each MODE1 write is followed directly by a settling-safe non-branch
// instruction, is not in a delay slot or at a loop end, and the exit's delay
// slots hold no RND32-dependent op. Returns the first violation.
std::optional<std::string> mode1_rule_violation(const std::vector<MInst>& code, const std::vector<MachineFunction>& funcs);
// True if the code has a contract v0.17 form (needs lab-asm --contract 17).
bool uses_v17(const MachineKernel& mk);
// IR-SUBSET-V17.md §2: every async_in word is accessed by at most one
// instruction, an unconditional Type 14 load outside DO loops; otherwise the
// first violation. A violation of compiled code is an internal error.
std::optional<std::string> async_rule_violation(const std::vector<MInst>& code, const Abi& abi);

// IR-SUBSET-V14.md §3: the SZ rule on scheduled code. Every IF SZ / IF NOT SZ
// instruction (or folded compute) must be preceded by a BTST with only SZ
// readers or the exit JUMP (DB) between them, and no label, loop end or other
// instruction; no DO loop may terminate on SZ. Returns the first violation.
std::optional<std::string> sz_rule_violation(const std::vector<MInst>& code);
// True if the code has an SZ condition (needs contract v0.16 / lab-asm --contract 16).
bool uses_v16(const MachineKernel& mk);

// Lowers, allocates registers (spilling to the .abi spill area only when the
// values do not fit max_regs, IR-SUBSET-V13.md), lays out blocks, loops and
// calls, and fills the two delay slots of the exit jump.
std::optional<MachineKernel> compile(const CheckedKernel& k, std::vector<Diagnostic>& diags,
                                     const CompileOptions& opt = {});

std::string emit_asm(const CheckedKernel& k, const MachineKernel& mk);
std::string inst_text(const MInst& m, const MachineKernel& mk);

// sharc-kc --module (include/lab/MODULE-PACKAGING.md §2, D-031): the same
// instructions with relocatable slot operands. Pads input<i> (sync_in and
// scalar param slots, .abi order, read DM(input<i>, I7)), outputs _out<j>
// (sync_out slots, .abi order, DM(_out<j>, I7)) and one private region _priv
// (state 1 word, state_array/param_array N words, circ L buffer words then the
// pointer word, .abi order).
struct ModuleLayout {
  std::vector<unsigned> pads;          // pad i -> argument index
  std::vector<unsigned> outs;          // output j -> argument index
  std::vector<std::int64_t> priv_off;  // argument -> offset in _priv (-1: not private)
  std::uint32_t priv_size = 0;         // words
  std::vector<int> pad_of, out_of;     // argument -> pad / output index (-1: none)
  // IR-SUBSET-V13.md §4: spill word w is _priv + spill_off + w, after the §2
  // layout and the G4-A4 scratch words (module_layout: spill_off = priv_size;
  // emit_module_asm adds the scratch words).
  std::uint32_t spill_off = 0;
  // IR-SUBSET-V15.md §3: local word w is _priv + local_off + w, after the
  // spill words (emit_module_asm: local_off = spill_off + spill words used).
  std::uint32_t local_off = 0;
  // IR-SUBSET-V16.md §3: the MODE1 save word is _priv + mode1_off, after the
  // spill words and before the local words (emit_module_asm).
  std::uint32_t mode1_off = 0;
};
ModuleLayout module_layout(const Abi& abi);
// The symbolic DM operand of an absolute slot address (`input3`, `_out0`,
// `_priv`, `_priv + 5`); nullopt if the address is in no slot. `pair` is true
// for a sync pad or output (the operand is accessed with I7).
struct ModuleOperand { std::string text; SlotKind kind{}; unsigned arg = 0; bool pair = false; bool spill = false; bool local = false; bool mode1 = false; };
std::optional<ModuleOperand> module_operand(const Abi& abi, const ModuleLayout& lay, std::uint32_t addr);
// The --module text, or nullopt with `why` when an instruction cannot take a
// relocatable operand under MODULE-PACKAGING.md §2 (sharc-kc exit status 4).
// G4-A4 (§9): a param loaded straight into a DAG register is emitted as
// `Rk = DM(input<i>, I7); DM(_priv + s) = Rk; <dag> = DM(_priv + s);` with Rk
// the lowest data register the kernel writes that is dead there and s its
// scratch word after the §2 layout (.abi order; header `scratch <param> <s>`);
// straight-line kernels only.
std::optional<std::string> emit_module_asm(const CheckedKernel& k, const MachineKernel& mk, std::string& why);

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
  unsigned mreg = 0;           // contract v0.9 (Type 3)
  std::string dag = "none";    // contract v0.9 dag_* ops: i, m, l, b
  std::uint32_t pm = 0;
  std::string source;
};
// The same listing format carries the lab::v8::Op names for v0.8 ops
// (DOMAIN_V8 §6: the 16 v0.7 fields are kept); uses_v8 reports whether any
// instruction needs contract v0.8.
std::vector<LogicalInst7> logical_listing7(const CheckedKernel& k, const MachineKernel& mk);
bool uses_v8(const MachineKernel& mk);
std::string listing7_tsv(const std::vector<LogicalInst7>& l);
// Contract v0.9 listing: the v0.7 columns plus mreg and dag, lab::v9::Op names.
// The contract v0.10 listing has the same columns, with the lab::v10::Op names
// of the shifter ops (IR-SUBSET-V10.md §6).
bool uses_v9(const MachineKernel& mk);
bool uses_v10(const MachineKernel& mk);
std::string listing9_tsv(const std::vector<LogicalInst7>& l);

// Signed range of an i32 value (constants, smin/smax, and with a mask,
// select); conservative. Used by the sitofp proof (IR-SUBSET-V8.md §3) and
// the shift-count proof (IR-SUBSET-V10.md §2).
std::pair<std::int64_t, std::int64_t> i32_value_range(const llvm::Value* v);

// Helpers used by tools/tests.
std::unique_ptr<llvm::Module> load_ir_file(const std::string& path, llvm::LLVMContext& ctx, std::string& err);
bool read_text_file(const std::string& path, std::string& out);
// Golden-text comparison independent of the LLVM point release: only the
// version token in a first line "/* Generated by sharc-kc ... LLVM x.y.z...)"
// is replaced by "LLVM <version>" (regex LLVM [0-9]+\.[0-9]+\.[0-9]+[^)]*);
// every other byte is compared exactly. Same rule as
// tools/check_asm.py version_neutral().
std::string version_neutral(const std::string& text);
bool golden_text_equal(const std::string& expected, const std::string& got);

}  // namespace sharc
