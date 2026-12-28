// Contract v0.9 tests of sharc-kc (IR-SUBSET-V9.md). One program, two modes:
//
//   llvm_sharc_v9_test golden <seed> <vectors>
//     llvm_sharc.v9.golden: for the v0.9 kernels, the LLVM IR interpreter, the
//     native C build (GCC 13, strict FP, tests/host_kernels9.cpp) and the
//     lane-local executor (I7 = 0/1, and the three option variants) agree bit
//     for bit over several samples with persistent state; plus hand-written IR
//     cases (byte GEPs, i32 induction variables, register trip counts, nested
//     streams, two circular buffers, large and negative strides).
//
//   llvm_sharc_v9_test emulator <seed> <vectors>
//     llvm_sharc.v9.emulator: the asm21k words of every v0.9 kernel
//     (self-generated fixture expected/asm21k_words_v9.tsv) must equal the
//     lab assembler's words for expected/<k>.s, must decode with the real
//     lab::v9::decode to sharc-kc's v0.9 listing field by field, and must run
//     on the real lab::v9::run (I7 = 0/1) bit-exactly against the IR
//     interpreter and native C, with empty stacks, untouched unnamed registers
//     and no DM change outside the output slots. Out-of-domain circular
//     pointers and modifies must give unsupported_state on the machine.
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
#ifdef LS_V9_EMULATOR
#include "lab/contract_v9.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk9 {
bool native_v9(const sharc::Abi&, const std::string&, std::vector<std::uint32_t>&);
extern bool excluded;
}  // namespace hostk9

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 30) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"delayv", "fir8", "comb", "blockgain"};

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

// ---- seeded inputs (domain edges first; HANDOFF.md lists the tested ranges)
// fresh = true: also fill state, arrays, circular buffers and pointer words.
void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    switch (s.kind) {
      case sharc::SlotKind::sync_in:
      case sharc::SlotKind::param:
        if (s.type == sharc::Scalar::f32) w[o] = W(r.normal_f32());
        else w[o] = r.u32();
        break;
      case sharc::SlotKind::param_array:
        for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = W(r.normal_f32());
        break;
      case sharc::SlotKind::state:
      case sharc::SlotKind::state_array:
        if (fresh)
          for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = W(r.normal_f32());
        break;
      case sharc::SlotKind::circ:
        if (fresh) {
          for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = W(r.normal_f32());
          w[o + s.len] = s.addr + v % s.len;  // every pointer position, B <= p < B + L
        }
        break;
      case sharc::SlotKind::sync_out:
        break;
    }
  }
  if (k == "delayv") {
    // d at offset 1, step at 2, L = 16: every pointer position against the
    // offset edges, then the step edges, then random in (-L, L).
    const std::int32_t L = 16;
    const std::int32_t e[] = {0, 1, -1, L - 1, -(L - 1), L / 2};
    const unsigned a = v / 16, b = v / 96;
    w[1] = static_cast<std::uint32_t>(a < 6 ? e[a] : static_cast<std::int32_t>(r.u32() % 31u) - 15);
    w[2] = static_cast<std::uint32_t>(b < 6 ? e[b] : static_cast<std::int32_t>(r.u32() % 31u) - 15);
  }
  if (k == "comb" && v % 7 != 0) w[1] = W(r.unit() * 1.75f - 0.875f);  // g mostly inside (-1, 1)
}

// Hand-written IR for the golden cases (lane-local executor and interpreter).
struct IrCase { const char* name; const char* abi; const char* ir; };
const IrCase kIrCases[] = {
    {"i8gep",
     "kernel t\nslot 0 a param_array f32 0xC300 6\nslot 1 o sync_out f32 0xC104\n",
     "define void @t(ptr %a, ptr %o) {\nentry:\n  %a8 = getelementptr i8, ptr %a, i64 8\n  %v = load float, ptr %a8, align 4\n"
     "  br label %loop\nloop:\n  %i = phi i64 [ 0, %entry ], [ %n, %loop ]\n  %acc = phi float [ %v, %entry ], [ %s, %loop ]\n"
     "  %b = shl i64 %i, 2\n  %p = getelementptr inbounds i8, ptr %a, i64 %b\n  %e = load float, ptr %p, align 4\n"
     "  %s = fadd float %acc, %e\n  %n = add i64 %i, 1\n  %c = icmp eq i64 %n, 6\n  br i1 %c, label %done, label %loop\n"
     "done:\n  store float %s, ptr %o, align 4\n  ret void\n}\n"},
    {"i32iv",
     "kernel t\nslot 0 a param_array f32 0xC300 9\nslot 1 b state_array f32 0xC320 9\nslot 2 o sync_out f32 0xC104\n",
     "define void @t(ptr %a, ptr %b, ptr %o) {\nentry:\n  br label %loop\nloop:\n  %i = phi i32 [ 2, %entry ], [ %n, %loop ]\n"
     "  %acc = phi float [ 1.0, %entry ], [ %s, %loop ]\n  %j = add nsw i32 %i, -2\n  %js = sext i32 %j to i64\n"
     "  %p = getelementptr inbounds float, ptr %a, i64 %js\n  %e = load float, ptr %p, align 4\n  %iz = zext i32 %i to i64\n"
     "  %q = getelementptr inbounds float, ptr %b, i64 %iz\n  %f = load float, ptr %q, align 4\n  %m = fmul float %e, %f\n"
     "  store float %m, ptr %q, align 4\n  %s = fmul float %acc, %f\n  %n = add nuw nsw i32 %i, 1\n  %c = icmp eq i32 %n, 9\n"
     "  br i1 %c, label %done, label %loop\ndone:\n  store float %s, ptr %o, align 4\n  ret void\n}\n"},
    {"regcount",
     "kernel t\nslot 0 pn param i32 0xC300\nslot 1 pg param f32 0xC301\nslot 2 buf state_array f32 0xC320 8\n"
     "slot 3 o sync_out f32 0xC104\n",
     "define void @t(ptr %pn, ptr %pg, ptr %buf, ptr %o) {\nentry:\n  %n = load i32, ptr %pn, align 4\n"
     "  %g = load float, ptr %pg, align 4\n  %t = add i32 %n, -1\n  %c = icmp ult i32 %t, 8\n  br i1 %c, label %pre, label %done\n"
     "pre:\n  br label %loop\nloop:\n  %i = phi i32 [ 0, %pre ], [ %nx, %loop ]\n  %ix = zext i32 %i to i64\n"
     "  %p = getelementptr inbounds float, ptr %buf, i64 %ix\n  %e = load float, ptr %p, align 4\n  %m = fmul float %e, %g\n"
     "  store float %m, ptr %p, align 4\n  %nx = add i32 %i, 1\n  %ec = icmp eq i32 %nx, %n\n  br i1 %ec, label %post, label %loop\n"
     "post:\n  br label %done\n"
     "done:\n  %r = phi float [ %g, %entry ], [ %m, %post ]\n  store float %r, ptr %o, align 4\n  ret void\n}\n"},
    {"nested",
     "kernel t\nslot 0 a0 sync_in f32 0xC100\nslot 1 x param_array f32 0xC300 3\nslot 2 y param_array f32 0xC310 4\n"
     "slot 3 o sync_out f32 0xC104\n",
     "define void @t(ptr %a0, ptr %x, ptr %y, ptr %o) {\nentry:\n  %a = load float, ptr %a0, align 4\n  br label %outer\n"
     "outer:\n  %i = phi i64 [ 0, %entry ], [ %in, %olatch ]\n  %acc = phi float [ %a, %entry ], [ %s, %olatch ]\n"
     "  %px = getelementptr inbounds float, ptr %x, i64 %i\n  %xv = load float, ptr %px, align 4\n  br label %inner\n"
     "inner:\n  %j = phi i64 [ 0, %outer ], [ %jn, %inner ]\n  %acc2 = phi float [ %acc, %outer ], [ %s2, %inner ]\n"
     "  %py = getelementptr inbounds float, ptr %y, i64 %j\n  %yv = load float, ptr %py, align 4\n  %p = fmul float %xv, %yv\n"
     "  %s2 = fadd float %acc2, %p\n  %jn = add i64 %j, 1\n  %jc = icmp eq i64 %jn, 4\n  br i1 %jc, label %olatch, label %inner\n"
     "olatch:\n  %s = phi float [ %s2, %inner ]\n  %in = add i64 %i, 1\n  %ic = icmp eq i64 %in, 3\n"
     "  br i1 %ic, label %done, label %outer\ndone:\n  store float %s, ptr %o, align 4\n  ret void\n}\n"},
    {"two_circ",
     "kernel t\nslot 0 x sync_in f32 0xC100\nslot 1 s param i32 0xC300\nslot 2 a circ f32 0xC320 5 0xC310\n"
     "slot 3 b circ f32 0xC330 7 0xC311\nslot 4 o sync_out f32 0xC104\nslot 5 o2 sync_out f32 0xC106\n",
     "define void @t(ptr %x, ptr %s, ptr %a, ptr %b, ptr %o, ptr %o2) {\nentry:\n  %xv = load float, ptr %x, align 4\n"
     "  %r1 = call float @__sharc_circ_read(ptr %a, i32 -3)\n  call void @__sharc_circ_write(ptr %b, float %r1)\n"
     "  %sv = load i32, ptr %s, align 4\n  call void @__sharc_circ_advance(ptr %b, i32 %sv)\n"
     "  call void @__sharc_circ_write(ptr %a, float %xv)\n  call void @__sharc_circ_advance(ptr %a, i32 2)\n"
     "  %r2 = call float @__sharc_circ_read(ptr %b, i32 0)\n  store float %r2, ptr %o, align 4\n"
     "  %r3 = call float @__sharc_circ_read(ptr %a, i32 4)\n  %m = fmul float %r3, %xv\n  store float %m, ptr %o2, align 4\n"
     "  ret void\n}\ndeclare float @__sharc_circ_read(ptr, i32)\ndeclare void @__sharc_circ_write(ptr, float)\n"
     "declare void @__sharc_circ_advance(ptr, i32)\n"},
    {"circ_loop",
     "kernel t\nslot 0 x sync_in f32 0xC100\nslot 1 st param i32 0xC300\nslot 2 h circ f32 0xC320 6 0xC310\n"
     "slot 3 o sync_out f32 0xC104\n",
     "define void @t(ptr %x, ptr %st, ptr %h, ptr %o) {\nentry:\n  %xv = load float, ptr %x, align 4\n  br label %loop\n"
     "loop:\n  %i = phi i32 [ 0, %entry ], [ %n, %loop ]\n  %acc = phi float [ %xv, %entry ], [ %s, %loop ]\n"
     "  %v = call float @__sharc_circ_read(ptr %h, i32 0)\n  %s = fadd float %acc, %v\n"
     "  %hv = fmul float %s, 0.5\n  call void @__sharc_circ_write(ptr %h, float %hv)\n  %sv = load i32, ptr %st, align 4\n"
     "  call void @__sharc_circ_advance(ptr %h, i32 %sv)\n  %n = add i32 %i, 1\n  %c = icmp eq i32 %n, 5\n"
     "  br i1 %c, label %done, label %loop\ndone:\n  store float %s, ptr %o, align 4\n  ret void\n}\n"
     "declare float @__sharc_circ_read(ptr, i32)\ndeclare void @__sharc_circ_write(ptr, float)\n"
     "declare void @__sharc_circ_advance(ptr, i32)\n"},
    {"stride3",
     "kernel t\nslot 0 a param_array f32 0xC200 24\nslot 1 b state_array f32 0xC220 21\nslot 2 o sync_out f32 0xC104\n",
     "define void @t(ptr %a, ptr %b, ptr %o) {\nentry:\n  br label %loop\nloop:\n  %i = phi i64 [ 0, %entry ], [ %n, %loop ]\n"
     "  %acc = phi float [ 1.0, %entry ], [ %s, %loop ]\n  %m3 = mul i64 %i, 3\n  %ix = add i64 %m3, 2\n"
     "  %p = getelementptr inbounds float, ptr %a, i64 %ix\n  %e = load float, ptr %p, align 4\n"
     "  %m5 = mul i64 %i, -5\n  %jx = add i64 %m5, 20\n  %q = getelementptr inbounds float, ptr %b, i64 %jx\n"
     "  %f = load float, ptr %q, align 4\n  %t = fmul float %e, %f\n  store float %t, ptr %q, align 4\n  %s = fadd float %acc, %t\n"
     "  %n = add i64 %i, 1\n  %c = icmp eq i64 %n, 5\n  br i1 %c, label %done, label %loop\n"
     "done:\n  store float %s, ptr %o, align 4\n  ret void\n}\n"},
    {"stride40",
     "kernel t\nslot 0 a param_array f32 0xC200 200\nslot 1 b state_array f32 0xC300 4\nslot 2 o sync_out f32 0xC104\n",
     "define void @t(ptr %a, ptr %b, ptr %o) {\nentry:\n  br label %loop\nloop:\n  %i = phi i64 [ 0, %entry ], [ %n, %loop ]\n"
     "  %acc = phi float [ 1.0, %entry ], [ %s, %loop ]\n  %m40 = mul i64 %i, -40\n  %ix = add i64 %m40, 160\n"
     "  %p = getelementptr inbounds float, ptr %a, i64 %ix\n  %e = load float, ptr %p, align 4\n"
     "  %q = getelementptr inbounds float, ptr %b, i64 %i\n  %f1 = load float, ptr %q, align 4\n  %f2 = load float, ptr %q, align 4\n"
     "  %pr = fmul float %f1, %f2\n  %t = fmul float %pr, %e\n  store float %t, ptr %q, align 4\n  %s = fmul float %acc, %e\n"
     "  %n = add i64 %i, 1\n  %c = icmp eq i64 %n, 4\n  br i1 %c, label %done, label %loop\n"
     "done:\n  store float %s, ptr %o, align 4\n  ret void\n}\n"},
};

void gen_case(const std::string& name, const sharc::Abi& abi, Words& w, Rng& r, unsigned v) {
  gen(name, abi, w, r, v, true);
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::param && s.type == sharc::Scalar::i32) {
      if (name == "regcount") w[o] = v % 11;                                         // guard edges 0, 1, 8, 9, 10
      else w[o] = static_cast<std::uint32_t>(static_cast<std::int32_t>(r.u32() % 13u) - 6);  // step in (-7, 7)
    }
    if (name == "stride40" || name == "stride3" || name == "i32iv" || name == "circ_loop")
      for (std::uint32_t e = 0; e < s.len && s.type == sharc::Scalar::f32 && s.kind != sharc::SlotKind::sync_out; ++e)
        w[o + e] = W(1.0f + (r.unit() - 0.5f) * 0.25f);  // products of many factors stay normal
  }
}

unsigned samples_of(const sharc::Abi& abi) {
  unsigned n = 1;
  for (const sharc::Slot& s : abi.slots)
    if (s.kind == sharc::SlotKind::circ) n = std::max(n, 2 * s.len + 3);  // wrap the pointer at least twice
    else if (s.kind == sharc::SlotKind::state || s.kind == sharc::SlotKind::state_array) n = std::max(n, 4u);
  return n;
}

std::uint64_t fnv(const std::string& k) {
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  return h;
}

// ------------------------------------------------------------------ golden
int golden(std::uint64_t seed, unsigned nvec) {
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    if (!c.ck->uses_dag) fail(k + ": not a contract v0.9 kernel");
    Rng rng(seed * 1000003u + fnv(k));
    const unsigned S = samples_of(c.abi);
    unsigned valid = 0, skipped = 0;
    std::map<std::string, unsigned> why;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      gen(k, c.abi, w, rng, v, true);
      Words a = w, b = w;
      std::vector<Words> e(2 * c.mk.size(), w);
      bool ok = true;
      for (unsigned n = 0; n < S && ok; ++n) {
        if (n > 0) {  // new inputs, state carried
          Words in = w;
          gen(k, c.abi, in, rng, v, false);
          for (const sharc::Slot& s : c.abi.slots)
            if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param || s.kind == sharc::SlotKind::param_array)
              for (std::uint32_t x = 0; x < s.len; ++x) {
                const std::size_t o = c.abi.flat(s.arg) + x;
                a[o] = b[o] = in[o];
                for (Words& ew : e) ew[o] = in[o];
              }
        }
        const sharc::ExecResult ri = sharc::interpret(*c.ck, a);
        if (!ri.in_domain) { ++why[ri.why]; ok = false; break; }
        hostk9::excluded = false;
        hostk9::native_v9(c.abi, k, b);
        if (hostk9::excluded) { fail(k + ": native builtin excluded an in-domain vector " + std::to_string(v)); ok = false; break; }
        if (a != b) {
          fail(k + ": native != IR interpreter, vector " + std::to_string(v) + " sample " + std::to_string(n));
          ok = false;
          break;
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
    std::printf("%-10s vectors %u in-domain %u skipped %u samples/vector %u\n", k.c_str(), nvec, valid, skipped, S);
    for (auto& [r, n] : why) std::printf("           skipped: %u x %s\n", n, r.c_str());
    if (valid < nvec / 2) fail(k + ": too few in-domain vectors");
  }
  // circ_step (src/v8num.cpp, used by the interpreter) against an independent
  // definition at every pointer and offset edge: in domain iff B <= p < B + L
  // and |k| < L; then the result walks |k| single wrapped steps.
  for (std::uint32_t L : {2u, 3u, 8u, 16u, 1024u})
    for (std::uint32_t B : {0xC240u, 0u, 0xFFFFFFFFu - 1024u}) {
      for (std::int64_t po = -3; po <= static_cast<std::int64_t>(L) + 3; ++po)
        for (std::int64_t k : {std::int64_t{0}, std::int64_t{1}, std::int64_t{-1}, std::int64_t{L} - 1, -(std::int64_t{L} - 1),
                               std::int64_t{L}, -std::int64_t{L}, std::int64_t{L} + 1, std::int64_t{L} / 2, -(std::int64_t{L} / 2),
                               std::int64_t{INT32_MAX}, std::int64_t{INT32_MIN}}) {
          const std::uint32_t p = static_cast<std::uint32_t>(static_cast<std::int64_t>(B) + po);
          const bool in = po >= 0 && po < static_cast<std::int64_t>(L) && k > -static_cast<std::int64_t>(L) &&
                          k < static_cast<std::int64_t>(L) && static_cast<std::int64_t>(B) + po >= 0;
          const auto got = sharc::circ_step(p, B, L, static_cast<std::int32_t>(k));
          if (got.has_value() != in) { fail("circ_step domain at B " + std::to_string(B) + " p - B " + std::to_string(po) + " k " + std::to_string(k)); continue; }
          if (!in) continue;
          std::int64_t i = po;
          for (std::int64_t n = 0; n < (k < 0 ? -k : k); ++n) i = k < 0 ? (i == 0 ? L - 1 : i - 1) : (i + 1 == L ? 0 : i + 1);
          if (*got != B + static_cast<std::uint32_t>(i)) fail("circ_step value at p - B " + std::to_string(po) + " k " + std::to_string(k));
        }
    }
  // Hand-written IR cases: interpreter == lane-local executor, 4 option sets, I7 = 0/1.
  Rng rng(seed);
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_text(c, ic.abi, ic.ir, false)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    unsigned valid = 0;
    const unsigned S = samples_of(c.abi);
    for (unsigned v = 0; v < 400; ++v) {
      Words w(c.abi.flat_size(), 0);
      gen_case(ic.name, c.abi, w, rng, v);
      Words a = w;
      std::vector<Words> e(2 * c.mk.size(), w);
      bool ok = true;
      for (unsigned n = 0; n < S && ok; ++n) {
        if (!sharc::interpret(*c.ck, a).in_domain) { ok = false; break; }
        for (std::size_t o = 0; o < e.size(); ++o) {
          const sharc::ExecResult r = sharc::machine_execute(*c.ck, c.mk[o / 2], e[o], static_cast<unsigned>(o % 2));
          if (!r.in_domain || e[o] != a) {
            fail(std::string("IR case ") + ic.name + " option " + std::to_string(o / 2) + " vector " + std::to_string(v) +
                 " sample " + std::to_string(n) + ": " + r.why);
            ok = false;
            break;
          }
        }
      }
      valid += ok;
    }
    std::printf("IR %-10s in-domain %u of 400\n", ic.name, valid);
    if (valid < 100) fail(std::string("IR case ") + ic.name + ": too few in-domain vectors");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v9.golden: OK");
  return 0;
}

#ifdef LS_V9_EMULATOR
namespace v9 = lab::v9;

const std::map<std::string, v9::Op>& op_names() {
  static const std::map<std::string, v9::Op> m = {
      {"mul_f32", v9::Op::mul_f32}, {"mul_ssfr", v9::Op::mul_ssfr}, {"add_f32", v9::Op::add_f32},
      {"sub_f32", v9::Op::sub_f32}, {"pass_f32", v9::Op::pass_f32}, {"comp_f32", v9::Op::comp_f32},
      {"add_i32", v9::Op::add_i32}, {"dm_load", v9::Op::dm_load}, {"dm_store", v9::Op::dm_store},
      {"dm_load_abs", v9::Op::dm_load_abs}, {"dm_store_abs", v9::Op::dm_store_abs}, {"load_imm", v9::Op::load_imm},
      {"jump", v9::Op::jump}, {"nop", v9::Op::nop}, {"mf_mul_add", v9::Op::mf_mul_add},
      {"mf_mul_sub", v9::Op::mf_mul_sub}, {"addsub_f32", v9::Op::addsub_f32}, {"mf_mul_addsub", v9::Op::mf_mul_addsub},
      {"jump_pc", v9::Op::jump_pc}, {"call", v9::Op::call}, {"call_pc", v9::Op::call_pc}, {"rts", v9::Op::rts},
      {"jump_pc6", v9::Op::jump_pc6}, {"call_pc6", v9::Op::call_pc6}, {"do_lce", v9::Op::do_lce},
      {"do_lce_r", v9::Op::do_lce_r}, {"sub_i32", v9::Op::sub_i32}, {"add_ci_i32", v9::Op::add_ci_i32},
      {"sub_ci_i32", v9::Op::sub_ci_i32}, {"pass_i32", v9::Op::pass_i32}, {"comp_i32", v9::Op::comp_i32},
      {"and_i32", v9::Op::and_i32}, {"or_i32", v9::Op::or_i32}, {"xor_i32", v9::Op::xor_i32},
      {"not_i32", v9::Op::not_i32}, {"min_i32", v9::Op::min_i32}, {"max_i32", v9::Op::max_i32},
      {"clip_i32", v9::Op::clip_i32}, {"abs_f32", v9::Op::abs_f32}, {"neg_f32", v9::Op::neg_f32},
      {"min_f32", v9::Op::min_f32}, {"max_f32", v9::Op::max_f32}, {"fix_f32", v9::Op::fix_f32},
      {"trunc_f32", v9::Op::trunc_f32}, {"fix_by_f32", v9::Op::fix_by_f32}, {"trunc_by_f32", v9::Op::trunc_by_f32},
      {"float_i32", v9::Op::float_i32}, {"float_by_i32", v9::Op::float_by_i32},
      {"dm_load_post", v9::Op::dm_load_post}, {"dm_store_post", v9::Op::dm_store_post},
      {"dm_load_pre", v9::Op::dm_load_pre}, {"dm_store_pre", v9::Op::dm_store_pre},
      {"dm_load_post6", v9::Op::dm_load_post6}, {"dm_store_post6", v9::Op::dm_store_post6},
      {"dm_load_pre6", v9::Op::dm_load_pre6}, {"dm_store_pre6", v9::Op::dm_store_pre6},
      {"dag_load_imm", v9::Op::dag_load_imm}, {"dag_load_abs", v9::Op::dag_load_abs},
      {"dag_store_abs", v9::Op::dag_store_abs}};
  return m;
}

bool to_v9(const sharc::LogicalInst7& l, v9::Instruction& o, std::string& why) {
  static const std::map<std::string, v9::Cond> conds = {{"always", v9::Cond::always}, {"eq", v9::Cond::eq},
                                                        {"ne", v9::Cond::ne}, {"lt", v9::Cond::lt},
                                                        {"ge", v9::Cond::ge}, {"le", v9::Cond::le},
                                                        {"gt", v9::Cond::gt}};
  static const std::map<std::string, v9::Dag> dags = {{"none", v9::Dag::none}, {"i", v9::Dag::i}, {"m", v9::Dag::m},
                                                      {"l", v9::Dag::l}, {"b", v9::Dag::b}};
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

std::string show(const v9::Instruction& i) {
  char b[240];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %08x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u mreg %u dag %d",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count, i.mreg, static_cast<int>(i.dag));
  return b;
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

// Builds the machine for one sample: program, junk in every register the
// sync ABI does not define (I/M/L/B have no reset values, DOMAIN_V9 §2), and
// DM holding exactly the slot words (sync pairs: the other half a marker).
v9::Machine machine_for(const v9::Machine& prog, const sharc::Abi& abi, const Words& w, unsigned i7) {
  v9::Machine m = prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  m.pc = abi.code_base;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const bool pair = s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::sync_out;
    if (is_array(s.kind) || s.kind == sharc::SlotKind::circ) {
      for (std::uint32_t e = 0; e < s.len; ++e) m.dm[s.addr + e] = w[o + e];
      if (s.kind == sharc::SlotKind::circ) m.dm[s.ptr] = w[o + s.len];
      continue;
    }
    const std::uint32_t a = s.addr + (pair ? i7 : 0u);
    m.dm[a] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[o];
    if (pair) m.dm[s.addr + (1 - i7)] = 0x5EED0000u + s.arg;
  }
  return m;
}

// The DM words a sample may change: sync_out (this half), state, state
// arrays, circular buffers and their pointer words.
std::set<std::uint32_t> outputs(const sharc::Abi& abi, unsigned i7) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) out.insert(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(s.addr);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) out.insert(s.addr + e);
    if (s.kind == sharc::SlotKind::circ) out.insert(s.ptr);
  }
  return out;
}

// Reads the slot words back from DM (outputs only).
void read_back(const v9::Machine& m, const sharc::Abi& abi, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(s.addr + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(s.addr);
    if (s.kind == sharc::SlotKind::state_array || s.kind == sharc::SlotKind::circ)
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = m.dm.at(s.addr + e);
    if (s.kind == sharc::SlotKind::circ) w[o + s.len] = m.dm.at(s.ptr);
  }
}

// Decodes `rows` with the real lab::v9 decoder against sharc-kc's listing and
// runs them on the real lab::v9 machine (see the file comment). native: also
// compare with the native C build (committed kernels only).
void machine_check(const std::string& k, Compiled& c, const std::vector<Row>& rows, std::set<std::string>& seen,
                   std::uint64_t seed, unsigned nvec, bool native,
                   const std::function<void(Words&, Rng&, unsigned, bool)>& g) {
  const sharc::MachineKernel& mk = c.mk[0];
  const auto lst = sharc::logical_listing7(*c.ck, mk);
  if (rows.size() != lst.size()) { fail(k + ": " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); return; }
    // (2) decode
    std::set<std::string> named;
    v9::Machine base;
    bool decoded_ok = true;
    for (std::size_t i = 0; i < lst.size(); ++i) {
      const auto& l = lst[i];
      const Row& r = rows[i];
      if (r.pm != l.pm || (native && r.text != l.source)) {
        fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
        decoded_ok = false;
        continue;
      }
      v9::Instruction want;
      std::string why;
      if (!to_v9(l, want, why)) { fail(k + ": " + why); decoded_ok = false; continue; }
      const v9::Decoded got = v9::decode(r.word);
      if (got.error != v9::Error::ok || !got.instruction) {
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
      seen.insert(l.op + (l.dag != "none" ? "." + l.dag : std::string()) +
                  ((l.op == "dm_load" || l.op == "dm_store") && l.ireg != 7 ? ".dag1" : std::string()));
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
    // (3) run: chained samples from in-domain vectors
    Rng rng(seed * 1000003u + fnv(k));
    const unsigned S = std::min(samples_of(c.abi), 6u);
    unsigned ran = 0, golden_out = 0;
    std::uint64_t max_steps = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      g(w, rng, v, true);
      Words st0 = w, st1 = w;  // the machine's state per I7 value
      for (unsigned n = 0; n < S; ++n) {
        if (n > 0) {
          Words in = w;
          g(in, rng, v, false);
          for (const sharc::Slot& s : c.abi.slots)
            if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param || s.kind == sharc::SlotKind::param_array)
              for (std::uint32_t x = 0; x < s.len; ++x) {
                const std::size_t o = c.abi.flat(s.arg) + x;
                w[o] = st0[o] = st1[o] = in[o];
              }
        }
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain) { ++golden_out; break; }
        if (native) {
          hostk9::excluded = false;
          hostk9::native_v9(c.abi, k, nat);
          if (hostk9::excluded) { fail(k + ": native builtin excluded an in-domain vector"); break; }
        } else {
          nat = gold;
        }
        for (unsigned i7 = 0; i7 < 2; ++i7) {
          Words& st = i7 ? st1 : st0;
          v9::Machine m = machine_for(base, c.abi, st, i7);
          const v9::Machine before = m;
          const v9::RunResult rr = v9::run(m, c.abi.ret_sync, 1u << 22);
          if (rr.error != v9::Error::ok || m.pc != c.abi.ret_sync) {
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
        w = gold;  // carry the state
        if (st0 != gold || st1 != gold) break;
      }
    }
    // (4) out-of-domain circular pointers and modifies: the interpreter marks
    // them out of domain and the machine stops with unsupported_state.
    unsigned rejected = 0;
    for (const sharc::Slot& s : c.abi.slots) {
      if (s.kind != sharc::SlotKind::circ) continue;
      std::vector<std::pair<std::string, std::function<void(Words&)>>> bad;
      const std::size_t po = c.abi.flat(s.arg) + s.len;
      for (std::uint32_t p : {s.addr - 1u, s.addr + s.len, s.addr + s.len + 1u, s.addr + 2u * s.len, 0u, 0xFFFFFFFFu})
        bad.push_back({"p = " + std::to_string(p), [po, p](Words& w) { w[po] = p; }});
      if (k == "delayv")
        for (std::int32_t d : {16, -16, 17, INT32_MAX, INT32_MIN}) {
          bad.push_back({"d = " + std::to_string(d), [d](Words& w) { w[1] = static_cast<std::uint32_t>(d); }});
          bad.push_back({"step = " + std::to_string(d), [d](Words& w) { w[2] = static_cast<std::uint32_t>(d); w[1] = 3; }});
        }
      for (auto& [what, f] : bad) {
        for (unsigned i7 = 0; i7 < 2; ++i7) {
          Words w(c.abi.flat_size(), 0);
          g(w, rng, 5, true);
          f(w);
          Words gold = w;
          if (sharc::interpret(*c.ck, gold).in_domain) fail(k + ": " + what + " is in the interpreter's domain");
          v9::Machine m = machine_for(base, c.abi, w, i7);
          const v9::RunResult rr = v9::run(m, c.abi.ret_sync, 1u << 22);
          if (rr.error != v9::Error::unsupported_state) fail(k + ": " + what + ": machine error " + std::to_string(static_cast<int>(rr.error)) + ", want unsupported_state");
          else ++rejected;
        }
      }
    }
    std::printf("%-12s %2zu words (%s, decoded); emulator runs %u (vectors %u, samples <= %u, golden "
                "out-of-domain %u, max steps %llu); out-of-domain vectors with unsupported_state %u\n",
                k.c_str(), lst.size(), native ? "asm21k == lab-asm" : "lab-asm", ran, nvec, S, golden_out, static_cast<unsigned long long>(max_steps), rejected);
    if (ran < nvec) fail(k + ": too few emulator runs");
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v9.tsv");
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
  std::set<std::string> seen;  // op (and dag class) coverage
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const sharc::MachineKernel& mk = c.mk[0];
    const auto lst = sharc::logical_listing7(*c.ck, mk);
    const auto& rows = fixture[k];
    if (rows.size() != lst.size()) { fail(k + ": fixture has " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); continue; }
    // (1) the lab assembler on the committed expected/<k>.s gives the asm21k words
    std::string src;
    if (!sharc::read_text_file(dir + "/expected/" + k + ".s", src)) { fail(k + ": no expected .s"); continue; }
    if (src != sharc::emit_asm(*c.ck, mk)) fail(k + ": expected/" + k + ".s is stale");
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
    machine_check(k, c, rows, seen, seed, nvec, true,
                  [&](Words& w, Rng& r, unsigned v, bool fresh) { gen(k, c.abi, w, r, v, fresh); });
  }
  // The hand-written IR cases on the real machine, with lab-asm words (no
  // asm21k fixture: these are not committed kernels).
  for (const IrCase& ic : kIrCases) {
    Compiled c;
    if (!compile_text(c, ic.abi, ic.ir, false)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]));
    if (!prog.ok()) { fail(std::string("IR case ") + ic.name + ": lab-asm rejects the output: " + prog.errors[0].message); continue; }
    std::vector<Row> rows;
    for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
    const std::string name = ic.name;
    machine_check("IR " + name, c, rows, seen, seed, 256, false,
                  [&](Words& w, Rng& r, unsigned v, bool fresh) {
                    if (fresh) gen_case(name, c.abi, w, r, v);
                    else {
                      Words t = w;
                      gen_case(name, c.abi, t, r, v);
                      for (const sharc::Slot& sl : c.abi.slots)
                        if (sl.kind == sharc::SlotKind::sync_in || sl.kind == sharc::SlotKind::param ||
                            sl.kind == sharc::SlotKind::param_array)
                          for (std::uint32_t x = 0; x < sl.len; ++x) w[c.abi.flat(sl.arg) + x] = t[c.abi.flat(sl.arg) + x];
                    }
                  });
  }
  for (const char* op : {"dm_load_post", "dm_store_post", "dm_load_post6", "dm_store_post6", "dag_load_imm.m",
                         "dag_load_imm.l", "dag_load_imm.b", "dag_load_abs.i", "dag_load_abs.m", "dag_store_abs.i",
                         "dm_load.dag1", "dm_store.dag1", "dm_load_abs", "dm_store_abs", "do_lce"})
    if (!seen.count(op)) fail(std::string("no kernel exercises ") + op);
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v9.emulator: OK");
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
#ifdef LS_V9_EMULATOR
  if (mode == "emulator") return emulator(seed, nvec);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
