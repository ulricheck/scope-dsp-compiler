#pragma once
// SHARC Lab assembler lane (D-028): text assembler for the contract v0.3-v0.17 spellings used by
// integration/kernels/V3..V10-KERNELS.md, sharc-kc .s output and the research/g21k corpora.
// One statement (terminated by ';') is one 48-bit PM word. See assembler/ENCODING.md for the
// accepted syntax and every rejection decision.
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "lab/contract_v9.hpp"
#include "lab/contract_v10.hpp"
#include "lab/contract_v11.hpp"
#include "lab/contract_v13.hpp"
#include "lab/contract_v16.hpp"
#include "lab/contract_v17.hpp"
#include "lab_assembler/probe_ext.hpp"

namespace lab::assembler {

struct Frame {
  // PM address of the first word. Default as the g21k fixtures (lab9000.ach): 0x9000.
  std::uint32_t base = 0x9000;
  // External symbols and their link addresses. Default: ret_sync = 0x8192 (GAIN.md, D-011).
  std::map<std::string, std::uint32_t> externs = {{"ret_sync", 0x8192}};
  // asm21k object-file imitation (for comparing with unlinked .doj words): base 0, every
  // external resolves to 0, and a 24-bit PC-relative label/external field (Type 8 (PC, lbl),
  // Type 12 DO lbl) holds the raw symbol value, which the linker later turns into lbl - P.
  bool object_style = false;
  // lab.obj.v1 relocatable object (include/lab/MODULE-PACKAGING.md s.3, D-031): base 0, every
  // symbol must be a label or declared .EXTERN (Frame::externs is ignored), and a relocated field
  // holds the addend. Absolute internal code references are relocated against `sync`.
  bool relocatable = false;
};

struct Options {
  Frame frame{};
  // Continue after a rejected statement: it keeps its PM slot (word 0, ok = false) so that later
  // labels and addresses stay aligned. Program::ok() is still false.
  bool keep_going = false;
  // Probe-only extension (include/lab/PROBE-EXT.md, D-040; lab-asm --probe-ext). Contract v0.13 (D-042)
  // admits P2-P5 as ordinary forms, so the option now only adds P1 (stores of ASTAT, STKY, CURLCNTR,
  // LCNTR, and since D-045 IRPTL, IMASK, IMASKP) and the DO UNTIL loops with a body shorter than 3
  // instructions (DOMAIN_V13 B4 rejects them).
  // Every statement accepted without the option assembles to the same word with it.
  bool probe_ext = false;
  // Contract level (lab-asm --contract N, N = 13..16; default 15). 13, 14 and 15 accept the same forms
  // (lab::v14 / v15 reuse the lab::v13 Instruction). 16 (DOMAIN_V16 s.2, D-051) also accepts the
  // conditions SZ and NOT SZ wherever EQ..GT are accepted, except the DO UNTIL termination. Every
  // statement accepted at 15 gives the same word, Item and diagnostic-free result at 16.
  // 17 (DOMAIN_V17 s.1, D-053) accepts everything 16 does (same words and Items, Item::ins17 added) plus
  // MODE1 = DM(<addr32>), BIT SET MODE1 0x00010000 and BIT CLR MODE1 0x00010000. Other BIT masks are refused
  // (DOMAIN_V17 s.2), as are the new forms in the two delay slots of a (DB) branch and as the last instruction of
  // a DO loop, where assemble() can see them (ENCODING.md "Contract v0.17").
  int contract = 15;
};

enum class RelocKind {
  abs24,    // Type 8 direct ADDR (JUMP/CALL <addr24>)
  pcrel24,  // Type 8 (PC, <reladdr24>) and Type 12 DO end: field = symbol - P
  pcrel6,   // Type 9 (PC, <reladdr6>): field = symbol - P (always resolved locally)
  abs32,    // Type 14 DM(<addr32>), Type 15 DM(<data32>, Ia), Type 17 <data32>: bits 31:0
};

struct Reloc {
  std::uint32_t addr = 0;   // PM address of the word
  std::size_t index = 0;    // index into Program::items
  std::string symbol;
  RelocKind kind = RelocKind::abs24;
  bool external = false;    // true for .EXTERN / Frame::externs symbols (e.g. ret_sync)
  std::uint32_t value = 0;  // resolved symbol address in this frame (0 for an extern in a relocatable frame)
  std::int64_t addend = 0;  // k of `symbol + k` / `symbol - k` (abs24 and abs32 only)
};

// One lab.obj.v1 relocation (MODULE-PACKAGING.md s.3).
struct ObjReloc {
  std::size_t word = 0;     // index into Program::items
  int type = 2;             // 2 = bits 23:0 (Type 8 address), 3 = bits 31:0 (Type 14/15/17)
  std::string symbol;       // extern spelling as declared, or "sync" for an internal label
  std::int64_t addend = 0;  // the relocated field, read as two's complement in the field width
};

struct Item {
  std::uint32_t addr = 0;
  std::uint64_t word = 0;
  bool ok = false;          // false: rejected (only with keep_going)
  int line = 0;             // 1-based source line of the statement's first token
  std::string text;         // statement text, whitespace-normalised, with ';'
  std::string error;        // diagnostic when !ok
  // The logical instruction in contract v0.13 (D-042): every v0.11 form with the same op values, plus the
  // P2-P5 forms (jump_pc6 IF c + cop, modify, conditional dm_*_post, do_until). A probe-only item holds
  // op 255 (no enumerator).
  lab::v13::Instruction ins13{};
  // The contract v0.16 instruction (D-051): ins13 with the same values for every v0.13 form; for an
  // IF SZ / IF NOT SZ statement (Options::contract = 16) the only view that holds the instruction (cond
  // sz / not_sz); ins13 / ins11 / ins10 / ins then hold op 255 / 255 / 127 / 63. A probe-only item holds op 255.
  lab::v16::Instruction ins16{};
  // The contract v0.17 instruction (D-053): ins16 with the same values for every v0.16 form (lab::v17::Op extends
  // lab::v13::Op). For MODE1 = DM(<addr32>) / BIT SET|CLR MODE1 (Options::contract = 17) the only view that holds
  // the instruction; ins16 / ins13 / ins11 / ins10 / ins then hold op 255 / 255 / 255 / 127 / 63. A probe-only
  // item holds op 255.
  lab::v17::Instruction ins17{};
  // The v0.11 view (D-033). For a v0.13-only form (P2-P5) or a probe-only form it holds op 255, which
  // names no lab::v11::Op enumerator.
  lab::v11::Instruction ins11{};
  // v0.10 projection of ins11, for v0.10 callers (integration/v10probe.cpp). For a v0.11-only op
  // (mode1_store_abs, mode1_store) it holds an op value outside lab::v10::Op, so it never equals a
  // v0.10 instruction.
  lab::v10::Instruction ins10{};
  // v0.9 projection of ins11, for v0.9 callers (integration/v9probe.cpp compares it with
  // lab::v9::decode). For a v0.10/v0.11-only op (shifter, MODE1 store) it holds an op value outside lab::v9::Op, so it
  // never equals a v0.9 instruction.
  lab::v9::Instruction ins{};
  // Set iff the statement is a probe-only form (Options::probe_ext: P1, or a DO UNTIL body shorter than
  // 3 instructions). Then `word` is encode_probe(*probe), and ins13 / ins11 / ins10 / ins hold op values
  // that name no enumerator (255 / 255 / 127 / 63), so they never equal a decoded contract instruction.
  std::optional<ProbeInstruction> probe;
};

struct Diagnostic {
  int line = 0;
  std::string text;
  std::string message;
};

struct Program {
  std::vector<Item> items;
  std::vector<Reloc> relocs;
  std::map<std::string, std::uint32_t> labels;  // label -> PM address in this frame
  std::vector<Diagnostic> errors;
  // Relocatable frame only: the single .GLOBAL label (at offset 0) and the referenced .EXTERN
  // names in ascending byte order, each as first declared (G4-A1 Q-G4-8).
  std::string entry;
  std::vector<std::string> externs;
  bool ok() const { return errors.empty(); }
};

Program assemble(std::string_view source, const Options& options = {});

// Assembles exactly one statement (no labels) at `addr`; symbols resolve through `frame.externs`
// plus `labels`. Convenience for tests and probes.
Item assemble_statement(std::string_view statement, std::uint32_t addr,
                        const std::map<std::string, std::uint32_t>& labels = {},
                        const Frame& frame = {}, bool probe_ext = false, int contract = 15);

const char* kind_name(RelocKind k);         // abs24 pcrel24 pcrel6 abs32
std::string listing(const Program& p);      // "ADDR WORD  line  text" per word, then relocations
std::string hex12(std::uint64_t word);      // 12 lowercase hex digits

// The lab.obj.v1 relocations of a program assembled with Frame::relocatable (sorted by word,
// PC-relative internal references omitted).
std::vector<ObjReloc> object_relocs(const Program& p);
// The lab.obj.v1 JSON text (one line, '\n' at the end) of an ok() relocatable program.
std::string object_json(const Program& p);

}  // namespace lab::assembler
