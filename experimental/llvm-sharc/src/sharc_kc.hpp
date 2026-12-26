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

struct CheckedKernel {
  llvm::Function* fn = nullptr;
  Abi abi;
  std::vector<llvm::Instruction*> body;  // validated instructions, program order, without ret
  bool uses_s2 = false;                  // compare/select extension used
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
struct ExecResult { bool in_domain = true; std::string why; };
ExecResult interpret(const CheckedKernel& k, std::vector<std::uint32_t>& slot_words);

// Host binary32 domain helpers shared by the executors.
bool f32_value_in_domain(std::uint32_t bits);
// 1.31 SSFR per include/lab/DOMAIN_V2.md; returns nullopt for excluded inputs.
std::optional<std::int32_t> ssfr_mul(std::int32_t x, std::int32_t y);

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
  nop          // NOP                               Type 21
};

enum class Cond { eq, ne, lt, ge, le, gt, always };
const char* cond_name(Cond c);

struct MInst {
  MOp op{};
  int d = -1, a = -1, b = -1;  // virtual registers before RA, physical after
  std::uint32_t imm = 0;       // address or immediate data
  Cond cond = Cond::always;
  std::string comment;
  bool tied_to_a = false;      // cond_fpass: d is the register already holding the false value
  int tie_src = -1;            // cond_fpass: vreg whose register d inherits
};

struct MachineKernel {
  std::vector<MInst> code;  // final order, physical registers, delay slots filled
  unsigned regs_used = 0;
  unsigned body_len = 0;    // instructions excluding jump/nops
  unsigned nops = 0;
};

// Lowers, allocates registers (linear scan, no spills: reject if > max_regs)
// and fills the two delay slots of the exit jump.
std::optional<MachineKernel> compile(const CheckedKernel& k, std::vector<Diagnostic>& diags);

std::string emit_asm(const CheckedKernel& k, const MachineKernel& mk);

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

// Helpers used by tools/tests.
std::unique_ptr<llvm::Module> load_ir_file(const std::string& path, llvm::LLVMContext& ctx, std::string& err);
bool read_text_file(const std::string& path, std::string& out);

}  // namespace sharc
