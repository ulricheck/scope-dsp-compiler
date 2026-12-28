// Contract v0.10 tests of sharc-kc (IR-SUBSET-V10.md, the shifter). One
// program, two modes:
//
//   llvm_sharc_v10_test golden <seed> <vectors>
//     llvm_sharc.v10.golden: for the v0.10 kernels, the LLVM IR interpreter
//     (LLVM shift/funnel-shift semantics), the native C build (GCC 13,
//     tests/host_kernels10.cpp) and the lane-local executor (DOMAIN_V10
//     semantics; I7 = 0/1 and the three option variants) agree bit for bit on
//     seeded vectors with every count, bit and field edge; plus hand-written IR
//     cases. Out-of-domain shift counts must be outside the interpreter's
//     domain and must stop the executor.
//
//   llvm_sharc_v10_test emulator <seed> <vectors>
//     llvm_sharc.v10.emulator: the asm21k words of every v0.10 kernel
//     (self-generated fixture expected/asm21k_words_v10.tsv) must equal the
//     lab assembler's words for expected/<k>.s, must decode with the real
//     lab::v10::decode to sharc-kc's v0.10 listing field by field, and must run
//     on the real lab::v10::run (I7 = 0/1, junk in every register) bit-exactly
//     against the IR interpreter and native C, with empty stacks, unchanged
//     unnamed registers and no DM change outside the output slots. Out-of-domain
//     shift counts must give unsupported_number on the machine. The listing is
//     also checked for O10-1 (DATAEX = sext(DATA[7])), the field domain, and
//     that no shifter op sits between a flag-setting op and its conditional
//     reader.
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <map>
#include <regex>
#include <set>
#include <sstream>
#include <string>

#include <llvm/AsmParser/Parser.h>
#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>
#include <llvm/Support/SourceMgr.h>

#include "sharc_kc.hpp"
#include "v8_inputs.hpp"
#ifdef LS_V10_EMULATOR
#include "lab/contract_v10.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk10 {
bool native_v10(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk10

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 30) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"xorshift", "bitcrush", "field12", "flagrot"};

struct Compiled {
  sharc::Abi abi;
  std::unique_ptr<llvm::LLVMContext> ctx;
  std::unique_ptr<llvm::Module> mod;
  std::optional<sharc::CheckedKernel> ck;
  std::vector<sharc::MachineKernel> mk;  // [0] default, then --abs-branches, --no-multifunction, --no-short-branches
  std::string why;
};

bool compile_text(Compiled& c, const std::string& abi_text, const std::string& ir, bool from_file) {
  std::string err;
  if (!sharc::parse_abi(abi_text, c.abi, err)) { c.why = "abi: " + err; return false; }
  c.ctx = std::make_unique<llvm::LLVMContext>();
  if (from_file) {
    c.mod = sharc::load_ir_file(ir, *c.ctx, err);
  } else {
    llvm::SMDiagnostic d;
    c.mod = llvm::parseAssemblyString(ir, d, *c.ctx);
    if (!c.mod) err = d.getMessage().str();
  }
  if (!c.mod) { c.why = "ir: " + err; return false; }
  std::vector<sharc::Diagnostic> diags;
  c.ck = sharc::check_kernel(*c.mod, c.abi, diags);
  for (int o = 0; o < 4 && c.ck; ++o) {
    sharc::CompileOptions opt;
    if (o == 1) opt.pcrel = false;
    if (o == 2) opt.multifunction = false;
    if (o == 3) opt.short_branches = false;
    if (auto m = sharc::compile(*c.ck, diags, opt)) c.mk.push_back(*m);
  }
  if (c.mk.size() != 4) { c.why = diags.empty() ? "does not compile" : diags[0].message; return false; }
  return true;
}

bool compile_kernel(Compiled& c, const std::string& k) {
  std::string text;
  const std::string dir = LS_DIR;
  if (!sharc::read_text_file(dir + "/abi/" + k + ".abi", text)) { c.why = "no abi"; return false; }
  return compile_text(c, text, dir + "/kernels/" + k + ".ll", true);
}

// Shift counts outside 0..31 (LLVM poison): the machine must stop with
// unsupported_number. Every class: just above 31, the 8-bit and 7-bit edges
// of the bit-op check, negative counts that the shift alone accepts
// (-31..-1), large and sign-bit words.
const std::int32_t kBadCounts[] = {32, 33, 63, 64, 100, 127, 128, 255, 256, 0x1000, -1, -2, -16, -31, -32, -33,
                                   -127, -128, -129, INT32_MIN, INT32_MAX, static_cast<std::int32_t>(0x80000005u),
                                   static_cast<std::int32_t>(0xFFFFFF00u), static_cast<std::int32_t>(0x00000120u)};

std::uint32_t edge_word(Rng& r, unsigned e) {
  static const std::uint32_t E[] = {0u, 1u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu, 0x55555555u, 0xAAAAAAAAu,
                                    0x00000800u, 0x00800000u, 0x00000080u, 0x00008000u, 0x0000FFFFu, 0xFFFF0000u,
                                    0x00000FFFu, 0xFFF00000u, 0x80000001u};
  return e < 16 ? E[e] : r.u32();
}

// ---- seeded inputs (edges first; HANDOFF.md lists the domains and edges)
// fresh = true: also fill state words.
void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    if (is_array(s.kind)) {
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = edge_word(r, (v + e) % 24);
      continue;
    }
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 7 + s.arg) % 24);
  }
  if (k == "xorshift") {
    // state: every edge word, then random (0 stays 0: a fixed point)
    w[0] = edge_word(r, v % 20);
  } else if (k == "bitcrush") {
    // every count 0..31 against every edge of x
    w[0] = edge_word(r, (v / 32) % 24);
    w[1] = v % 32;
  } else if (k == "field12") {
    w[0] = edge_word(r, v % 24);
    w[1] = edge_word(r, (v / 3) % 24);
    w[2] = edge_word(r, (v / 5) % 24);
    w[3] = edge_word(r, (v / 11) % 24);
  } else if (k == "flagrot") {
    // k: every residue mod 32 and the wide edges (k is any word: k mod 32)
    static const std::uint32_t K[] = {0u, 1u, 7u, 31u, 32u, 33u, 63u, 64u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu,
                                      0xFFFFFFE0u, 0xFFFFFFE1u, 0x80000020u};
    w[0] = edge_word(r, v % 24);
    w[1] = v < 64 ? v % 32 : v < 64 + 14 ? K[v - 64] : r.u32();
  }
}

// Hand-written IR (interpreter, lane-local executor and the real machine with lab-asm words).
struct IrCase { const char* name; const char* abi; const char* ir; const char* count; };
const IrCase kIrCases[] = {
    // The former v0.8 negative case `ashr` (now ASHIFT BY -3).
    {"ashr3",
     "kernel ashr\nslot 0 a sync_in i32 0xC100\nslot 1 b sync_in i32 0xC102\nslot 2 out sync_out i32 0xC104\n",
     "define void @ashr(ptr %pa, ptr %pb, ptr %po) {\n  %a = load i32, ptr %pa, align 4\n  %b = load i32, ptr %pb, align 4\n"
     "  %y = ashr i32 %a, 3\n  store i32 %y, ptr %po, align 4\n  ret void\n}\n",
     nullptr},
    // Count 0 and multiples of 32 fold away (aliases); an alias user keeps
    // %x alive, so the later or must not tie %x (no_alias_users); constant
    // rotates by 5 right (ROT BY -5) and by 37 left (ROT BY 5).
    {"alias_rot",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 w param i32 0xC300\nslot 2 o1 sync_out i32 0xC104\n"
     "slot 3 o2 sync_out i32 0xC106\nslot 4 o3 sync_out i32 0xC108\nslot 5 o4 sync_out i32 0xC10A\nslot 6 o5 sync_out i32 0xC10C\n",
     "define void @t(ptr %px, ptr %pw, ptr %o1, ptr %o2, ptr %o3, ptr %o4, ptr %o5) {\n  %x = load i32, ptr %px, align 4\n"
     "  %w = load i32, ptr %pw, align 4\n  %a = shl i32 %x, 0\n  %s = shl i32 %w, 3\n  %o = or i32 %x, %s\n"
     "  store i32 %o, ptr %o1, align 4\n  store i32 %a, ptr %o2, align 4\n"
     "  %r0 = call i32 @llvm.fshl.i32(i32 %w, i32 %w, i32 32)\n  %r1 = call i32 @llvm.fshr.i32(i32 %r0, i32 %r0, i32 5)\n"
     "  store i32 %r1, ptr %o3, align 4\n  %r2 = call i32 @llvm.fshl.i32(i32 %x, i32 %x, i32 37)\n  store i32 %r2, ptr %o4, align 4\n"
     "  %b = lshr i32 %x, 0\n  %c = ashr i32 %b, 31\n  store i32 %c, ptr %o5, align 4\n  ret void\n}\n"
     "declare i32 @llvm.fshl.i32(i32, i32, i32)\ndeclare i32 @llvm.fshr.i32(i32, i32, i32)\n",
     nullptr},
    // Register counts: shl, lshr, ashr by y (checked once, negated once), and a
    // count proven in 0..31 by `and y, 31` (no check); variable rotate right
    // by a proven count.
    {"vshift",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 y param i32 0xC300\nslot 2 o1 sync_out i32 0xC104\n"
     "slot 3 o2 sync_out i32 0xC106\nslot 4 o3 sync_out i32 0xC108\nslot 5 o4 sync_out i32 0xC10A\nslot 6 o5 sync_out i32 0xC10C\n",
     "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2, ptr %o3, ptr %o4, ptr %o5) {\n  %x = load i32, ptr %px, align 4\n"
     "  %y = load i32, ptr %py, align 4\n  %a = shl i32 %x, %y\n  store i32 %a, ptr %o1, align 4\n  %b = lshr i32 %x, %y\n"
     "  store i32 %b, ptr %o2, align 4\n  %c = ashr i32 %a, %y\n  store i32 %c, ptr %o3, align 4\n  %m = and i32 %x, 31\n"
     "  %d = lshr i32 %y, %m\n  store i32 %d, ptr %o4, align 4\n  %e = call i32 @llvm.fshr.i32(i32 %y, i32 %y, i32 %m)\n"
     "  store i32 %e, ptr %o5, align 4\n  ret void\n}\ndeclare i32 @llvm.fshr.i32(i32, i32, i32)\n",
     "y"},
    // Field matchers.
    {"fields",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 y param i32 0xC300\nslot 2 z param i32 0xC301\n"
     "slot 3 o1 sync_out i32 0xC104\nslot 4 o2 sync_out i32 0xC106\nslot 5 o3 sync_out i32 0xC108\nslot 6 o4 sync_out i32 0xC10A\n"
     "slot 7 o5 sync_out i32 0xC10C\nslot 8 o6 sync_out i32 0xC10E\nslot 9 o7 sync_out i32 0xC110\nslot 10 o8 sync_out i32 0xC112\n"
     "slot 11 o9 sync_out i32 0xC114\nslot 12 o10 sync_out i32 0xC116\nslot 13 o11 sync_out i32 0xC118\n",
     "define void @t(ptr %px, ptr %py, ptr %pz, ptr %o1, ptr %o2, ptr %o3, ptr %o4, ptr %o5, ptr %o6, ptr %o7, ptr %o8, ptr %o9, "
     "ptr %o10, ptr %o11) {\n  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n  %z = load i32, ptr %pz, align 4\n"
     "  %a1 = and i32 %x, 4080\n  %a2 = lshr i32 %a1, 4\n  store i32 %a2, ptr %o1, align 4\n"
     "  %b1 = and i32 %y, 255\n  %b2 = shl i32 %b1, 4\n  store i32 %b2, ptr %o2, align 4\n"
     "  %c1 = shl i32 %x, 4\n  %c2 = lshr i32 %c1, 8\n  store i32 %c2, ptr %o3, align 4\n"
     "  %d1 = lshr i32 %x, 28\n  %d2 = and i32 %d1, 255\n  store i32 %d2, ptr %o4, align 4\n"
     "  %e1 = shl i32 %x, 24\n  %e2 = ashr i32 %e1, 24\n  store i32 %e2, ptr %o5, align 4\n"
     "  %f1 = and i32 %y, 15\n  %f2 = shl i32 %f1, 20\n  %f3 = or i32 %z, %f2\n  store i32 %f3, ptr %o6, align 4\n"
     "  %g0 = add i32 %y, %z\n  %g1 = ashr i32 %x, 3\n  %g2 = or i32 %g1, %g0\n  store i32 %g2, ptr %o7, align 4\n"
     "  %h0 = add i32 %x, %y\n  %h1 = shl i32 %h0, 3\n  %h2 = or i32 %h0, %h1\n  store i32 %h2, ptr %o8, align 4\n"
     "  %t8 = trunc i32 %x to i8\n  %s8 = sext i8 %t8 to i32\n  %u8 = zext i8 %t8 to i32\n  %v8 = xor i32 %s8, %u8\n"
     "  store i32 %v8, ptr %o9, align 4\n  %l4 = lshr i32 %y, 4\n  %t12 = trunc i32 %l4 to i12\n  %s12 = sext i12 %t12 to i32\n"
     "  store i32 %s12, ptr %o10, align 4\n  %a20 = ashr i32 %z, 20\n  %m20 = and i32 %a20, 1023\n  %t5 = trunc i32 %z to i5\n"
     "  %z5 = zext i5 %t5 to i32\n  %q = shl i32 %m20, %z5\n  store i32 %q, ptr %o11, align 4\n  ret void\n}\n",
     nullptr},
    // or z, (shl x, 3) with z still live afterwards: no tie, plain OR; and a
    // value used by a field op and by an OR form in the same block.
    {"or_live",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 z param i32 0xC300\nslot 2 o1 sync_out i32 0xC104\n"
     "slot 3 o2 sync_out i32 0xC106\nslot 4 o3 sync_out i32 0xC108\n",
     "define void @t(ptr %px, ptr %pz, ptr %o1, ptr %o2, ptr %o3) {\n  %x = load i32, ptr %px, align 4\n  %z = load i32, ptr %pz, align 4\n"
     "  %s = shl i32 %x, 3\n  %o = or i32 %z, %s\n  store i32 %o, ptr %o1, align 4\n  %p = add i32 %z, %o\n"
     "  store i32 %p, ptr %o2, align 4\n  %l = lshr i32 %x, 7\n  %f = and i32 %l, 63\n  %g = or i32 %f, %l\n"
     "  store i32 %g, ptr %o3, align 4\n  ret void\n}\n",
     nullptr},
    // A register count inside a counted loop over an i32 state array (the
    // check runs in every pass), BSET in the loop.
    {"loop_shift",
     "kernel t\nslot 0 s param i32 0xC300\nslot 1 buf state_array i32 0xC240 8\nslot 2 o sync_out i32 0xC104\n",
     "define void @t(ptr %ps, ptr %buf, ptr %o) {\nentry:\n  %s = load i32, ptr %ps, align 4\n  br label %loop\nloop:\n"
     "  %i = phi i64 [ 0, %entry ], [ %n, %loop ]\n  %p = getelementptr inbounds i32, ptr %buf, i64 %i\n"
     "  %e = load i32, ptr %p, align 4\n  %a = ashr i32 %e, %s\n  %b = or i32 %a, 1\n  store i32 %b, ptr %p, align 4\n"
     "  %n = add i64 %i, 1\n  %c = icmp eq i64 %n, 8\n  br i1 %c, label %done, label %loop\n"
     "done:\n  %q = lshr i32 %s, 1\n  store i32 %q, ptr %o, align 4\n  ret void\n}\n",
     "s"},
    // A shifter result feeding a compare and a select: COMP is still
    // immediately before its IF reader.
    {"shift_select",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 y param i32 0xC300\nslot 2 o sync_out i32 0xC104\nslot 3 o2 sync_out i32 0xC106\n",
     "define void @t(ptr %px, ptr %py, ptr %o, ptr %o2) {\n  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n"
     "  %a = lshr i32 %x, 3\n  %b = xor i32 %y, 16\n  %c = icmp slt i32 %a, %y\n  %r = select i1 %c, i32 %b, i32 %x\n"
     "  store i32 %r, ptr %o, align 4\n  %d = ashr i32 %x, 9\n  %e = icmp eq i32 %d, %b\n  %r2 = select i1 %e, i32 %a, i32 %d\n"
     "  store i32 %r2, ptr %o2, align 4\n  ret void\n}\n",
     nullptr},
    // nuw/nsw/exact: their poison cases are outside the interpreter's domain;
    // the emitted code computes the plain shift.
    {"poison_flags",
     "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 o1 sync_out i32 0xC104\nslot 2 o2 sync_out i32 0xC106\n"
     "slot 3 o3 sync_out i32 0xC108\nslot 4 o4 sync_out i32 0xC10A\n",
     "define void @t(ptr %px, ptr %o1, ptr %o2, ptr %o3, ptr %o4) {\n  %x = load i32, ptr %px, align 4\n  %a = shl nuw i32 %x, 4\n"
     "  store i32 %a, ptr %o1, align 4\n  %b = shl nsw i32 %x, 4\n  store i32 %b, ptr %o2, align 4\n  %c = lshr exact i32 %x, 4\n"
     "  store i32 %c, ptr %o3, align 4\n  %d = ashr exact i32 %x, 4\n  store i32 %d, ptr %o4, align 4\n  ret void\n}\n",
     nullptr},
};

void gen_case(const IrCase& ic, const sharc::Abi& abi, Words& w, Rng& r, unsigned v) {
  gen(ic.name, abi, w, r, v, true);
  for (const sharc::Slot& s : abi.slots)
    if (ic.count && s.name == ic.count) w[abi.flat(s.arg)] = (v + r.u32() % 2u) % 32u;  // every count 0..31
  if (std::string(ic.name) == "poison_flags" && v % 2) w[0] &= 0x07FFFFF0u;  // half the vectors without poison
}

unsigned samples_of(const std::string& k, const sharc::Abi& abi) {
  if (k == "xorshift") return 8;  // chained states
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::state || s.kind == sharc::SlotKind::state_array) return 4;
  return 1;
}

std::uint64_t fnv(const std::string& k) {
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  return h;
}

// The kernel inputs whose count slot gets a value outside 0..31.
struct BadCase { std::string what; std::size_t word; std::int32_t value; };
std::vector<BadCase> bad_cases(const std::string& k, const sharc::Abi& abi, const char* count) {
  std::vector<BadCase> out;
  for (const sharc::Slot& s : abi.slots)
    if ((k == "bitcrush" && s.name == "drop") || (count && s.name == count))
      for (std::int32_t y : kBadCounts) out.push_back({s.name + " = " + std::to_string(y), abi.flat(s.arg), y});
  return out;
}

// ------------------------------------------------------------------ golden
// Runs one compiled program through interpreter, (native), and the executor.
void golden_one(const std::string& k, Compiled& c, std::uint64_t seed, unsigned nvec, bool native,
                const std::function<void(Words&, Rng&, unsigned, bool)>& g, const char* count) {
  Rng rng(seed * 1000003u + fnv(k));
  const unsigned S = samples_of(k, c.abi);
  unsigned valid = 0, skipped = 0;
  std::map<std::string, unsigned> why;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    Words a = w, b = w;
    std::vector<Words> e(2 * c.mk.size(), w);
    bool ok = true;
    for (unsigned n = 0; n < S && ok; ++n) {
      if (n > 0) {  // new inputs, state carried
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param)
            for (std::uint32_t x = 0; x < s.len; ++x) {
              const std::size_t o = c.abi.flat(s.arg) + x;
              a[o] = b[o] = in[o];
              for (Words& ew : e) ew[o] = in[o];
            }
      }
      const sharc::ExecResult ri = sharc::interpret(*c.ck, a);
      if (!ri.in_domain) { ++why[ri.why]; ok = false; break; }
      if (native) {
        hostk10::native_v10(k, b);
        if (a != b) {
          for (std::size_t x = 0; x < a.size(); ++x)
            if (a[x] != b[x]) {
              char m[160];
              std::snprintf(m, sizeof m, "%s: native != IR interpreter, vector %u sample %u word %zu: %08x vs %08x", k.c_str(), v,
                            n, x, b[x], a[x]);
              fail(m);
              break;
            }
          ok = false;
          break;
        }
      }
      for (std::size_t o = 0; o < e.size(); ++o) {
        const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o / 2], e[o], static_cast<unsigned>(o % 2));
        if (!r.in_domain || e[o] != a) {
          fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 = " + std::to_string(o % 2) +
               ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why);
          ok = false;
          break;
        }
      }
    }
    if (ok) ++valid; else ++skipped;
  }
  std::printf("%-14s vectors %u in-domain %u skipped %u samples/vector %u\n", k.c_str(), nvec, valid, skipped, S);
  for (auto& [r, n] : why) std::printf("               skipped: %u x %s\n", n, r.c_str());
  // The committed kernels have no excluded inputs inside their stated domains.
  if (native && skipped) fail(k + ": in-domain vectors were rejected by the interpreter");
  if (valid < nvec / 3) fail(k + ": too few in-domain vectors");
  // Out-of-domain counts: outside the interpreter's domain, and the executor stops.
  unsigned stopped = 0;
  for (const BadCase& bc : bad_cases(k, c.abi, count)) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, 3, true);
    w[bc.word] = static_cast<std::uint32_t>(bc.value);
    Words a = w;
    if (sharc::interpret(*c.ck, a).in_domain) fail(k + ": " + bc.what + " is inside the interpreter's domain");
    for (std::size_t o = 0; o < c.mk.size(); ++o) {
      Words e = w;
      const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o], e, 0);
      if (r.in_domain || r.why.find("DOMAIN_V10") == std::string::npos)
        fail(k + ": " + bc.what + ": the lane-local executor does not stop (" + r.why + ")");
      else
        ++stopped;
    }
  }
  if (stopped) std::printf("               out-of-domain counts stopping the executor: %u\n", stopped);
}

int golden(std::uint64_t seed, unsigned nvec) {
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    if (!sharc::uses_v10(c.mk[0])) fail(k + ": not a contract v0.10 kernel");
    golden_one(k, c, seed, nvec, true, [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); },
               nullptr);
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_text(c, ic.abi, ic.ir, false)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    golden_one(std::string("IR ") + ic.name, c, seed, 512, false,
               [&](Words& w, Rng& r, unsigned v, bool fresh) {
                 Words t = w;
                 gen_case(ic, c.abi, t, r, v);
                 for (const sharc::Slot& sl : c.abi.slots)
                   if (fresh || sl.kind == sharc::SlotKind::sync_in || sl.kind == sharc::SlotKind::param)
                     for (std::uint32_t x = 0; x < sl.len; ++x) w[c.abi.flat(sl.arg) + x] = t[c.abi.flat(sl.arg) + x];
               },
               ic.count);
  }
  // The executor's shifter semantics (src/mexec.cpp) against a bit-by-bit
  // definition from DOMAIN_V10 §4, over every count and field.
  Rng r(seed);
  unsigned checked = 0;
  for (int t = 0; t < 64; ++t) {
    const std::uint32_t x = t < 16 ? edge_word(r, static_cast<unsigned>(t)) : r.u32(), z = r.u32();
    auto bit = [](std::uint32_t v, int i) { return i >= 0 && i < 32 ? (v >> i) & 1u : 0u; };
    for (int n = -40; n <= 140; ++n) {
      for (sharc::MOp op : {sharc::MOp::sh_lshift, sharc::MOp::sh_ashift, sharc::MOp::sh_rot, sharc::MOp::sh_or_lshift,
                            sharc::MOp::sh_or_ashift, sharc::MOp::sh_bset, sharc::MOp::sh_bclr, sharc::MOp::sh_btgl}) {
        const bool bitop = op == sharc::MOp::sh_bset || op == sharc::MOp::sh_bclr || op == sharc::MOp::sh_btgl;
        const bool in = bitop ? (n >= 0 && n <= 127) : (n >= -31 && n <= 31);
        const auto got = sharc::v10_shift(op, x, n, z);
        if (got.has_value() != in) { fail("v10_shift domain op " + std::to_string(static_cast<int>(op)) + " n " + std::to_string(n)); continue; }
        if (!in) continue;
        std::uint32_t want = 0;
        for (int i = 0; i < 32; ++i) {
          std::uint32_t b = 0;
          if (op == sharc::MOp::sh_rot) b = bit(x, ((i - n) % 32 + 32) % 32);
          else if (bitop) b = i == n ? (op == sharc::MOp::sh_bset ? 1u : op == sharc::MOp::sh_bclr ? 0u : bit(x, i) ^ 1u) : bit(x, i);
          else {
            const int src = i - n;  // result bit i comes from x bit i - n
            const bool arith = op == sharc::MOp::sh_ashift || op == sharc::MOp::sh_or_ashift;
            b = src > 31 ? (arith ? bit(x, 31) : 0u) : bit(x, src);
            if (op == sharc::MOp::sh_or_lshift || op == sharc::MOp::sh_or_ashift) b |= bit(z, i);
          }
          want |= b << i;
        }
        if (*got != want) fail("v10_shift value op " + std::to_string(static_cast<int>(op)) + " n " + std::to_string(n));
        ++checked;
      }
    }
    for (unsigned b6 = 0; b6 < 64; ++b6)
      for (unsigned l6 = 0; l6 < 64; ++l6)
        for (sharc::MOp op : {sharc::MOp::sh_fext, sharc::MOp::sh_fext_se, sharc::MOp::sh_fdep, sharc::MOp::sh_or_fdep}) {
          const bool in = l6 >= 1 && b6 + l6 <= 32;
          const auto got = sharc::v10_field(op, x, b6, l6, z);
          if (got.has_value() != in) { fail("v10_field domain"); continue; }
          if (!in) continue;
          std::uint32_t want = 0;
          for (int i = 0; i < 32; ++i) {
            std::uint32_t b = 0;
            const int bi = static_cast<int>(b6), li = static_cast<int>(l6);
            if (op == sharc::MOp::sh_fext || op == sharc::MOp::sh_fext_se)
              b = i < li ? bit(x, bi + i) : (op == sharc::MOp::sh_fext_se ? bit(x, bi + li - 1) : 0u);
            else
              b = (i >= bi && i < bi + li ? bit(x, i - bi) : 0u) | (op == sharc::MOp::sh_or_fdep ? bit(z, i) : 0u);
            want |= b << i;
          }
          if (*got != want) fail("v10_field value bit " + std::to_string(b6) + " len " + std::to_string(l6));
          ++checked;
        }
  }
  std::printf("executor shifter semantics checked bit by bit: %u cases\n", checked);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v10.golden: OK");
  return 0;
}

#ifdef LS_V10_EMULATOR
namespace v10 = lab::v10;

const std::map<std::string, v10::Op>& op_names() {
  static const std::map<std::string, v10::Op> m = [] {
    std::map<std::string, v10::Op> r = {
        {"mul_f32", v10::Op::mul_f32}, {"mul_ssfr", v10::Op::mul_ssfr}, {"add_f32", v10::Op::add_f32},
        {"sub_f32", v10::Op::sub_f32}, {"pass_f32", v10::Op::pass_f32}, {"comp_f32", v10::Op::comp_f32},
        {"add_i32", v10::Op::add_i32}, {"dm_load", v10::Op::dm_load}, {"dm_store", v10::Op::dm_store},
        {"dm_load_abs", v10::Op::dm_load_abs}, {"dm_store_abs", v10::Op::dm_store_abs}, {"load_imm", v10::Op::load_imm},
        {"jump", v10::Op::jump}, {"nop", v10::Op::nop}, {"mf_mul_add", v10::Op::mf_mul_add},
        {"mf_mul_sub", v10::Op::mf_mul_sub}, {"addsub_f32", v10::Op::addsub_f32}, {"mf_mul_addsub", v10::Op::mf_mul_addsub},
        {"jump_pc", v10::Op::jump_pc}, {"call", v10::Op::call}, {"call_pc", v10::Op::call_pc}, {"rts", v10::Op::rts},
        {"jump_pc6", v10::Op::jump_pc6}, {"call_pc6", v10::Op::call_pc6}, {"do_lce", v10::Op::do_lce},
        {"do_lce_r", v10::Op::do_lce_r}, {"sub_i32", v10::Op::sub_i32}, {"add_ci_i32", v10::Op::add_ci_i32},
        {"sub_ci_i32", v10::Op::sub_ci_i32}, {"pass_i32", v10::Op::pass_i32}, {"comp_i32", v10::Op::comp_i32},
        {"and_i32", v10::Op::and_i32}, {"or_i32", v10::Op::or_i32}, {"xor_i32", v10::Op::xor_i32},
        {"not_i32", v10::Op::not_i32}, {"min_i32", v10::Op::min_i32}, {"max_i32", v10::Op::max_i32},
        {"clip_i32", v10::Op::clip_i32}, {"abs_f32", v10::Op::abs_f32}, {"neg_f32", v10::Op::neg_f32},
        {"min_f32", v10::Op::min_f32}, {"max_f32", v10::Op::max_f32}, {"fix_f32", v10::Op::fix_f32},
        {"trunc_f32", v10::Op::trunc_f32}, {"fix_by_f32", v10::Op::fix_by_f32}, {"trunc_by_f32", v10::Op::trunc_by_f32},
        {"float_i32", v10::Op::float_i32}, {"float_by_i32", v10::Op::float_by_i32},
        {"dm_load_post", v10::Op::dm_load_post}, {"dm_store_post", v10::Op::dm_store_post},
        {"dm_load_pre", v10::Op::dm_load_pre}, {"dm_store_pre", v10::Op::dm_store_pre},
        {"dm_load_post6", v10::Op::dm_load_post6}, {"dm_store_post6", v10::Op::dm_store_post6},
        {"dm_load_pre6", v10::Op::dm_load_pre6}, {"dm_store_pre6", v10::Op::dm_store_pre6},
        {"dag_load_imm", v10::Op::dag_load_imm}, {"dag_load_abs", v10::Op::dag_load_abs},
        {"dag_store_abs", v10::Op::dag_store_abs}};
    const char* const sh[] = {"lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl",
                              "btst", "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"};
    for (int i = 0; i < 15; ++i) {  // contract_v10.hpp enum order
      r[std::string(sh[i]) + "_r"] = static_cast<v10::Op>(static_cast<int>(v10::Op::lshift_r) + i);
      r[std::string(sh[i]) + "_i"] = static_cast<v10::Op>(static_cast<int>(v10::Op::lshift_i) + i);
    }
    return r;
  }();
  return m;
}

bool is_shifter_name(const std::string& op) {
  return op.size() > 2 && (op.compare(op.size() - 2, 2, "_r") == 0 || op.compare(op.size() - 2, 2, "_i") == 0) &&
         op_names().count(op) && op_names().at(op) >= v10::Op::lshift_r;
}

bool to_v10(const sharc::LogicalInst7& l, v10::Instruction& o, std::string& why) {
  static const std::map<std::string, v10::Cond> conds = {{"always", v10::Cond::always}, {"eq", v10::Cond::eq},
                                                         {"ne", v10::Cond::ne}, {"lt", v10::Cond::lt},
                                                         {"ge", v10::Cond::ge}, {"le", v10::Cond::le},
                                                         {"gt", v10::Cond::gt}};
  static const std::map<std::string, v10::Dag> dags = {{"none", v10::Dag::none}, {"i", v10::Dag::i}, {"m", v10::Dag::m},
                                                       {"l", v10::Dag::l}, {"b", v10::Dag::b}};
  auto op = op_names().find(l.op), cop = op_names().find(l.cop);
  auto c = conds.find(l.cond);
  auto d = dags.find(l.dag);
  if (op == op_names().end() || cop == op_names().end() || c == conds.end() || d == dags.end()) {
    why = "unknown name in listing: " + l.op + "/" + l.cop + "/" + l.cond + "/" + l.dag;
    return false;
  }
  o = {};
  o.op = op->second;
  o.cond = c->second;
  o.rn = l.rn; o.rx = l.rx; o.ry = l.ry; o.ireg = l.ireg; o.imm = l.imm; o.delayed = l.delayed;
  o.ra = l.ra; o.rs = l.rs; o.rxa = l.rxa; o.rya = l.rya;
  o.cop = cop->second;
  o.else_compute = l.else_compute;
  o.count = l.count;
  o.mreg = l.mreg;
  o.dag = d->second;
  return true;
}

std::string show(const v10::Instruction& i) {
  char b[240];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %08x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u mreg %u dag %d",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count, i.mreg, static_cast<int>(i.dag));
  return b;
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

// The machine for one sample: program, junk in every register the sync ABI
// does not define, and DM holding exactly the slot words (sync pairs: the
// other half a marker).
v10::Machine machine_for(const v10::Machine& prog, const sharc::Abi& abi, const Words& w, unsigned i7) {
  v10::Machine m = prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  // Junk flags too: no emitted instruction may depend on a flag it did not set.
  m.status.sv = m.status.sz = true;
  m.status.az = m.status.an = true;
  m.pc = abi.code_base;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const bool pair = s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out;
    if (is_array(s.kind)) {
      for (std::uint32_t e = 0; e < s.len; ++e) m.dm[s.addr + e] = w[o + e];
      continue;
    }
    const std::uint32_t a = s.addr + (pair ? i7 : 0u);
    m.dm[a] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[o];
    if (pair) m.dm[s.addr + (1 - i7)] = 0x5EED0000u + s.arg;
  }
  return m;
}

std::set<std::uint32_t> outputs(const sharc::Abi& abi, unsigned i7) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) out.insert(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(s.addr);
    if (s.kind == sharc::SlotKind::state_array)
      for (std::uint32_t e = 0; e < s.len; ++e) out.insert(s.addr + e);
  }
  return out;
}

void read_back(const v10::Machine& m, const sharc::Abi& abi, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(s.addr);
    if (s.kind == sharc::SlotKind::state_array)
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = m.dm.at(s.addr + e);
  }
}

// Listing rules of IR-SUBSET-V10.md §4/§6: O10-1 for data8 immediates, the
// field domain, the operand domains of constant operands, and no shifter op
// between a flag-setting instruction and a conditional reader.
void listing_rules(const std::string& k, const std::vector<sharc::LogicalInst7>& lst) {
  for (std::size_t i = 0; i < lst.size(); ++i) {
    const auto& l = lst[i];
    if (is_shifter_name(l.op) && l.op.back() == 'i') {
      const bool field = l.op.rfind("fext", 0) == 0 || l.op.rfind("fdep", 0) == 0 || l.op.rfind("or_fdep", 0) == 0;
      if (l.imm >= 4096) fail(k + ": " + l.source + ": imm wider than 12 bits");
      if (field) {
        const unsigned bit = l.imm & 0x3fu, len = l.imm >> 6;
        if (len < 1 || bit + len > 32) fail(k + ": " + l.source + ": field outside DOMAIN_V10 §3");
      } else {
        const std::int32_t n = static_cast<std::int8_t>(l.imm & 0xffu);
        if ((l.imm >> 8) != (n < 0 ? 0xfu : 0u)) fail(k + ": " + l.source + ": DATAEX is not sext(DATA[7]) (O10-1)");
        const bool bitop = l.op.rfind("bset", 0) == 0 || l.op.rfind("bclr", 0) == 0 || l.op.rfind("btgl", 0) == 0;
        if (bitop ? (n < 0 || n > 31) : (n < -31 || n > 31 || n == 0)) fail(k + ": " + l.source + ": operand outside the emitted range");
      }
    }
    if (l.op.rfind("btst", 0) == 0) fail(k + ": BTST emitted");
    if (l.cond != "always" && i > 0 && is_shifter_name(lst[i - 1].op))
      fail(k + ": a shifter op sits right before the conditional `" + l.source + "`");
  }
}

void machine_check(const std::string& k, Compiled& c, const std::vector<Row>& rows, std::set<std::string>& seen,
                   std::uint64_t seed, unsigned nvec, bool native, const char* count,
                   const std::function<void(Words&, Rng&, unsigned, bool)>& g) {
  const sharc::MachineKernel& mk = c.mk[0];
  const auto lst = sharc::logical_listing7(*c.ck, mk);
  if (rows.size() != lst.size()) { fail(k + ": " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); return; }
  listing_rules(k, lst);
  std::set<std::string> named;
  v10::Machine base;
  bool decoded_ok = true;
  for (std::size_t i = 0; i < lst.size(); ++i) {
    const auto& l = lst[i];
    const Row& r = rows[i];
    if (r.pm != l.pm || (native && r.text != l.source)) {
      fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
      decoded_ok = false;
      continue;
    }
    v10::Instruction want;
    std::string why;
    if (!to_v10(l, want, why)) { fail(k + ": " + why); decoded_ok = false; continue; }
    const v10::Decoded got = v10::decode(r.word);
    if (got.error != v10::Error::ok || !got.instruction) {
      char b[160];
      std::snprintf(b, sizeof b, "%s: decode(%012llx) `%s` error %d", k.c_str(), static_cast<unsigned long long>(r.word),
                    r.text.c_str(), static_cast<int>(got.error));
      fail(b);
      decoded_ok = false;
      continue;
    }
    if (!(*got.instruction == want)) {
      fail(k + ": `" + r.text + "` decoded " + show(*got.instruction) + "\n     listing " + show(want));
      decoded_ok = false;
    }
    seen.insert(l.op);
    base.pm[r.pm] = r.word;
    static const std::regex reg(R"(\b([RFIMLB])(\d+)\b)");
    for (std::sregex_iterator it(r.text.begin(), r.text.end(), reg), e; it != e; ++it) {
      std::string nm = (*it)[1].str();
      if (nm == "F") nm = "R";
      named.insert(nm + (*it)[2].str());
    }
  }
  if (!decoded_ok) return;
  base.pm[c.abi.ret_sync] = 0;  // the a8_ret_sync stub: one NOP
  base.regions.push_back({0xC000u, 0xC3FFu, true, true});
  Rng rng(seed * 1000003u + fnv(k));
  const unsigned S = samples_of(k, c.abi);
  unsigned ran = 0, golden_out = 0;
  std::uint64_t max_steps = 0;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    Words st0 = w, st1 = w;
    for (unsigned n = 0; n < S; ++n) {
      if (n > 0) {
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param)
            for (std::uint32_t x = 0; x < s.len; ++x) {
              const std::size_t o = c.abi.flat(s.arg) + x;
              w[o] = st0[o] = st1[o] = in[o];
            }
      }
      Words gold = w, nat = w;
      if (!sharc::interpret(*c.ck, gold).in_domain) { ++golden_out; break; }
      if (native) hostk10::native_v10(k, nat);
      else nat = gold;
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        Words& st = i7 ? st1 : st0;
        v10::Machine m = machine_for(base, c.abi, st, i7);
        const v10::Machine before = m;
        const v10::RunResult rr = v10::run(m, c.abi.ret_sync, 1u << 22);
        if (rr.error != v10::Error::ok || m.pc != c.abi.ret_sync) {
          char b[200];
          std::snprintf(b, sizeof b, "%s v%u s%u I7=%u: run error %d steps %llu pc %06x", k.c_str(), v, n, i7,
                        static_cast<int>(rr.error), static_cast<unsigned long long>(rr.steps), m.pc);
          fail(b);
          continue;
        }
        ++ran;
        max_steps = std::max<std::uint64_t>(max_steps, rr.steps);
        Words mw = st;
        const sharc::ExecResult le = sharc::machine_execute(*c.ck, mk, mw, i7);
        if (!le.in_domain || rr.steps != le.steps)
          fail(k + ": lane-local executor steps " + std::to_string(le.steps) + " vs emulator " + std::to_string(rr.steps) + " " + le.why);
        read_back(m, c.abi, st, i7);
        if (st != gold || nat != gold) {
          for (std::size_t x = 0; x < st.size(); ++x)
            if (st[x] != gold[x] || nat[x] != gold[x]) {
              char b[200];
              std::snprintf(b, sizeof b, "%s v%u s%u I7=%u flat word %zu emulator %08x IR interpreter %08x native %08x", k.c_str(), v,
                            n, i7, x, st[x], gold[x], nat[x]);
              fail(b);
              break;
            }
        }
        if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(k + ": PC or loop stack not empty at ret_sync");
        if (m.pending_slots != 0) fail(k + ": delay slots pending at ret_sync");
        const auto out = outputs(c.abi, i7);
        if (m.dm.size() != before.dm.size()) fail(k + ": DM words created outside the slots");
        for (auto& [a, x] : before.dm)
          if (!out.count(a) && m.dm.at(a) != x) fail(k + ": DM word outside the output slots changed");
        for (unsigned r = 0; r < 16; ++r)
          if (!named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(k + ": unnamed R" + std::to_string(r) + " changed");
        for (unsigned r = 0; r < 8; ++r) {
          const std::string s = std::to_string(r);
          if (!named.count("I" + s) && m.i[r] != before.i[r]) fail(k + ": unnamed I" + s + " changed");
          if (!named.count("M" + s) && m.m[r] != before.m[r]) fail(k + ": unnamed M" + s + " changed");
          if (!named.count("B" + s) && m.b[r] != before.b[r]) fail(k + ": unnamed B" + s + " changed");
          if (!named.count("L" + s) && m.l[r] != before.l[r]) fail(k + ": unnamed L" + s + " changed");
          if (named.count("L" + s) && m.l[r] != 0) fail(k + ": L" + s + " is not 0 at exit");
        }
        if (m.i[7] != i7 || m.l[7] != 0 || m.b[7] != before.b[7] || m.m[7] != before.m[7]) fail(k + ": I7/L7/B7/M7 changed");
        if (m.pm != before.pm) fail(k + ": PM changed");
      }
      w = gold;
      if (st0 != gold || st1 != gold) break;
    }
  }
  // Out-of-domain register counts: the interpreter marks them out of domain
  // and the machine stops with unsupported_number.
  unsigned rejected = 0;
  for (const BadCase& bc : bad_cases(k.substr(0, 3) == "IR " ? k.substr(3) : k, c.abi, count)) {
    for (unsigned i7 = 0; i7 < 2; ++i7) {
      Words w(c.abi.flat_size(), 0);
      g(w, rng, 5, true);
      w[bc.word] = static_cast<std::uint32_t>(bc.value);
      Words gold = w;
      if (sharc::interpret(*c.ck, gold).in_domain) fail(k + ": " + bc.what + " is in the interpreter's domain");
      v10::Machine m = machine_for(base, c.abi, w, i7);
      const v10::RunResult rr = v10::run(m, c.abi.ret_sync, 1u << 22);
      if (rr.error != v10::Error::unsupported_number)
        fail(k + ": " + bc.what + ": machine error " + std::to_string(static_cast<int>(rr.error)) + ", want unsupported_number");
      else
        ++rejected;
    }
  }
  std::printf("%-16s %2zu words (%s, decoded); emulator runs %u (vectors %u, samples <= %u, golden "
              "out-of-domain %u, max steps %llu); out-of-domain counts with unsupported_number %u\n",
              k.c_str(), lst.size(), native ? "asm21k == lab-asm" : "lab-asm", ran, nvec, S, golden_out,
              static_cast<unsigned long long>(max_steps), rejected);
  if (ran < nvec) fail(k + ": too few emulator runs");
  if (native && golden_out) fail(k + ": in-domain vectors were rejected by the interpreter");
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v10.tsv");
    std::string line;
    std::getline(in, line);
    if (line != "kernel\tpm_addr\tword\ttext") { std::fprintf(stderr, "bad fixture header\n"); return 1; }
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::string k, pm, w, text;
      std::getline(ls, k, '\t'); std::getline(ls, pm, '\t'); std::getline(ls, w, '\t'); std::getline(ls, text);
      fixture[k].push_back({static_cast<std::uint32_t>(std::stoul(pm, nullptr, 16)), std::stoull(w, nullptr, 16), text});
    }
  }
  if (fixture.size() != std::size(kKernels)) fail("fixture kernel count " + std::to_string(fixture.size()));
  std::set<std::string> seen;
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const sharc::MachineKernel& mk = c.mk[0];
    const auto& rows = fixture[k];
    std::string src;
    if (!sharc::read_text_file(dir + "/expected/" + k + ".s", src)) { fail(k + ": no expected .s"); continue; }
    if (src != sharc::emit_asm(*c.ck, mk)) {
      fail(k + ": expected/" + k + ".s is stale");
      if (const char* d = std::getenv("LS_V10_DUMP")) std::ofstream(std::string(d) + "/" + k + ".s") << sharc::emit_asm(*c.ck, mk);
    }
    const lab::assembler::Program prog = lab::assembler::assemble(src);
    if (!prog.ok()) {
      fail(k + ": lab-asm rejects expected/" + k + ".s: " + (prog.errors.empty() ? std::string() : prog.errors[0].message));
      continue;
    }
    if (prog.items.size() != rows.size()) fail(k + ": lab-asm gives " + std::to_string(prog.items.size()) + " words");
    for (std::size_t i = 0; i < prog.items.size() && i < rows.size(); ++i)
      if (prog.items[i].word != rows[i].word || prog.items[i].addr != rows[i].pm) {
        char b[200];
        std::snprintf(b, sizeof b, "%s: `%s` asm21k %012llx lab-asm %012llx", k.c_str(), rows[i].text.c_str(),
                      static_cast<unsigned long long>(rows[i].word), static_cast<unsigned long long>(prog.items[i].word));
        fail(b);
      }
    machine_check(k, c, rows, seen, seed, nvec, true, nullptr,
                  [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_text(c, ic.abi, ic.ir, false)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]));
    if (!prog.ok()) { fail(std::string("IR case ") + ic.name + ": lab-asm rejects the output: " + prog.errors[0].message); continue; }
    std::vector<Row> rows;
    for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
    machine_check(std::string("IR ") + ic.name, c, rows, seen, seed, 256, false, ic.count,
                  [&](Words& w, Rng& r, unsigned v, bool fresh) {
                    Words t = w;
                    gen_case(ic, c.abi, t, r, v);
                    for (const sharc::Slot& sl : c.abi.slots)
                      if (fresh || sl.kind == sharc::SlotKind::sync_in || sl.kind == sharc::SlotKind::param)
                        for (std::uint32_t x = 0; x < sl.len; ++x) w[c.abi.flat(sl.arg) + x] = t[c.abi.flat(sl.arg) + x];
                  });
  }
  for (const char* op : {"lshift_i", "ashift_i", "rot_i", "or_lshift_i", "or_ashift_i", "bset_i", "bclr_i", "btgl_i",
                         "fext_i", "fext_se_i", "fdep_i", "or_fdep_i", "lshift_r", "ashift_r", "rot_r", "bclr_r"})
    if (!seen.count(op)) fail(std::string("no program exercises ") + op);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v10.emulator: OK");
  return 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: %s golden|emulator <seed> <vectors>\n", argv[0]); return 1; }
  const std::string mode = argv[1];
  const std::uint64_t seed = std::strtoull(argv[2], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10));
  if (mode == "golden") return golden(seed, nvec);
#ifdef LS_V10_EMULATOR
  if (mode == "emulator") return emulator(seed, nvec);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
