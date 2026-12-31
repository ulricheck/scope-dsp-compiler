// IR-SUBSET-V15.md tests of sharc-kc (`switch`, switch lookup tables and
// constant arrays, local arrays). One program, four modes:
//
//   llvm_sharc_v15_test golden <seed> <vectors>
//     llvm_sharc.v15.golden: for the V15 kernels (modesel, drumsw, chordtab,
//     median5, wavelut), compiled with each switch lowering (auto, chain,
//     tree) and the four option variants, the LLVM IR interpreter, the
//     native C build (GCC 13, tests/host_kernels15.cpp) and the lane-local
//     executor (I7 = 0/1) agree bit for bit on seeded vectors, states carried
//     over 24 samples. The interpreter runs on the rewritten IR; the native
//     build is GCC's own switch and arrays, so it checks the rewrite. Also
//     hand-written IR cases: duplicate and range cases with phis on the
//     switch edges, the i32 extremes as cases, a constant table read inside a
//     counted loop (select chain), local arrays at index + offset, i1 flags
//     in an i32 local, memset and memcpy initialisers, lifetime markers, a
//     data-dependent index inside a counted loop; each
//     against a C++ reference of the IR.
//
//   llvm_sharc_v15_test negative <seed> <n>
//     llvm_sharc.v15.negative: every rejection of IR-SUBSET-V15.md §1-§4
//     (dynamic alloca, escapes, possibly unwritten reads including a value
//     carried between samples and a read after lifetime.start, i8 locals,
//     locals in helpers, no / too small local area, switch on i64, a table
//     that cannot be converted, a switch inside a loop, indirectbr) with its
//     diagnostic, and the .abi `local` checks (duplicate, size, slot and spill
//     overlap, short-word space, wrap). No indirect jump is ever emitted.
//
//   llvm_sharc_v15_test emulator <seed> <vectors>
//     llvm_sharc.v15.emulator: the asm21k words of the V15 kernels
//     (expected/asm21k_words_v15.tsv, route-2 build) equal the lab-asm words
//     of expected/v15/<k>.s, decode with the real lab::v16::decode to
//     sharc-kc's listing and run on the real lab::v16::run (I7 = 0/1, junk in
//     every register and flag) bit-exactly against the IR interpreter and the
//     native C, with steps equal to the lane-local executor's, empty stacks,
//     unchanged unnamed registers and no DM change outside the outputs, the
//     state words and the local area. The IR cases run there too (lab-asm words).
//
//   llvm_sharc_v15_test module <seed> <vectors>
//     llvm_sharc.v15.module: sharc-kc --module of the V15 kernels equals
//     expected/v15/module/<k>.s; the absolute image and two placements of
//     pads, outputs and _priv (the local words included) are assembled with
//     lab-asm and run on lab::v16 bit-exactly against the IR interpreter,
//     with the same steps and steps <= the syncCycles of expected/v15/cycles.tsv.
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
#include "v15_inputs.hpp"
#ifdef LS_V15_EMULATOR
#include "lab/contract_v16.hpp"
#include "lab_assembler/assemble.hpp"
#endif

namespace hostk15 {
bool native_v15(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk15

namespace {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

int failures = 0;
void fail(const std::string& m) {
  if (failures++ < 40) std::fprintf(stderr, "FAIL %s\n", m.c_str());
}

const char* const kKernels[] = {"modesel", "drumsw", "chordtab", "median5", "wavelut"};
constexpr unsigned kSamples = 24;

struct Compiled {
  sharc::Abi abi;
  std::unique_ptr<llvm::LLVMContext> ctx;
  std::unique_ptr<llvm::Module> mod;
  std::optional<sharc::CheckedKernel> ck;
  std::vector<sharc::MachineKernel> mk;  // [0] default, then --abs-branches, --no-multifunction, --no-short-branches
  std::string why;
};

bool compile_text(Compiled& c, const std::string& abi_text, const std::string& ir, bool from_file,
                  sharc::SwitchMode sw = sharc::SwitchMode::automatic) {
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
  c.ck = sharc::check_kernel(*c.mod, c.abi, diags, sw);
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

std::string read(const std::string& path) {
  std::string t;
  sharc::read_text_file(path, t);
  return t;
}

bool compile_kernel(Compiled& c, const std::string& k, sharc::SwitchMode sw = sharc::SwitchMode::automatic) {
  const std::string dir = LS_DIR;
  const std::string text = read(dir + "/abi/" + k + ".abi");
  if (text.empty()) { c.why = "no abi"; return false; }
  return compile_text(c, text, dir + "/kernels/" + k + ".ll", true, sw);
}

std::uint64_t fnv(const std::string& k) {
  std::uint64_t h = 1469598103934665603ull;
  for (char ch : k) h = (h ^ static_cast<unsigned char>(ch)) * 1099511628211ull;
  return h;
}
std::string hex(std::uint32_t v) {
  char b[16];
  std::snprintf(b, sizeof b, "0x%X", v);
  return b;
}
const char* mode_name(sharc::SwitchMode m) {
  return m == sharc::SwitchMode::chain ? "chain" : m == sharc::SwitchMode::tree ? "tree" : "auto";
}

// ------------------------------------------------------------- golden runs
using Gen = std::function<void(Words&, Rng&, unsigned, bool)>;
using Native = std::function<bool(Words&)>;

struct GoldStats { unsigned valid = 0, skipped = 0; std::map<std::string, unsigned> why; };

GoldStats golden_runs(const std::string& k, Compiled& c, std::uint64_t seed, unsigned nvec, unsigned S, const Native& native,
                      const Gen& g) {
  Rng rng(seed * 1000003u + fnv(k));
  GoldStats gs;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    Words a = w, b = w;
    std::vector<Words> e(2 * c.mk.size(), w);
    bool ok = true;
    for (unsigned n = 0; n < S && ok; ++n) {
      if (n > 0) {
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) {
            const std::size_t o = c.abi.flat(s.arg);
            a[o] = b[o] = in[o];
            for (Words& ew : e) ew[o] = in[o];
          }
      }
      const sharc::ExecResult ri = sharc::interpret(*c.ck, a);
      if (!ri.in_domain) { ++gs.why[ri.why]; ok = false; break; }
      if (native) {
        if (!native(b)) { ok = false; break; }
        if (a != b) {
          for (std::size_t x = 0; x < a.size(); ++x)
            if (a[x] != b[x]) {
              char m[200];
              std::snprintf(m, sizeof m, "%s: native != IR interpreter, vector %u sample %u word %zu: %08x vs %08x", k.c_str(), v, n,
                            x, b[x], a[x]);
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
          std::string d;
          for (std::size_t x = 0; x < a.size() && d.empty(); ++x)
            if (e[o][x] != a[x]) {
              char m[96];
              std::snprintf(m, sizeof m, " word %zu: %08x, interpreter %08x", x, e[o][x], a[x]);
              d = m;
            }
          fail(k + ": lane-local executor (option " + std::to_string(o / 2) + ", I7 = " + std::to_string(o % 2) +
               ") differs, vector " + std::to_string(v) + " sample " + std::to_string(n) + ": " + r.why + d);
          ok = false;
          break;
        }
      }
    }
    if (ok) ++gs.valid; else ++gs.skipped;
  }
  return gs;
}

// ------------------------------------------------------------ IR cases
// Hand-written IR with a C++ reference `ref` of the same IR (on the flat words).
struct IrCase {
  const char* name;
  const char* abi;
  const char* ir;
  std::function<void(Words&)> ref;
};
#define IO2 "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 y sync_in i32 0xC102\nslot 2 o1 sync_out i32 0xC104\nslot 3 o2 sync_out i32 0xC106\n"
using I32 = std::int32_t;
using U32 = std::uint32_t;
const std::vector<IrCase>& ir_cases() {
  static const std::vector<IrCase> cases = {
      // Ranges (1..3, and 11 with the same block), a lone case, a negative case,
      // a case and the default straight to the join (two phi entries from the switch block).
      {"sw_dup", IO2,
       "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2) {\nentry:\n  %x = load i32, ptr %px, align 4\n"
       "  %y = load i32, ptr %py, align 4\n  switch i32 %x, label %j [\n    i32 1, label %a\n    i32 2, label %a\n"
       "    i32 3, label %a\n    i32 11, label %a\n    i32 10, label %b\n    i32 -5, label %c\n    i32 20, label %j\n  ]\n"
       "a:\n  %va = add i32 %x, %y\n  br label %j\nb:\n  %vb = sub i32 %x, %y\n  br label %j\nc:\n  %vc = xor i32 %x, %y\n"
       "  br label %j\nj:\n  %p = phi i32 [ %y, %entry ], [ %y, %entry ], [ %va, %a ], [ %vb, %b ], [ %vc, %c ]\n"
       "  %q = phi i32 [ 0, %entry ], [ 0, %entry ], [ 1, %a ], [ 2, %b ], [ 3, %c ]\n"
       "  store i32 %p, ptr %o1, align 4\n  store i32 %q, ptr %o2, align 4\n  ret void\n}\n",
       [](Words& w) {
         const I32 x = static_cast<I32>(w[0]);
         const U32 y = w[1];
         if ((x >= 1 && x <= 3) || x == 11) { w[2] = w[0] + y; w[3] = 1; }
         else if (x == 10) { w[2] = w[0] - y; w[3] = 2; }
         else if (x == -5) { w[2] = w[0] ^ y; w[3] = 3; }
         else { w[2] = y; w[3] = 0; }
       }},
      // The i32 extremes and their neighbours as cases.
      {"sw_extreme", IO2,
       "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2) {\nentry:\n  %x = load i32, ptr %px, align 4\n"
       "  %y = load i32, ptr %py, align 4\n  switch i32 %x, label %d [\n    i32 -2147483648, label %a\n"
       "    i32 -2147483647, label %b\n    i32 2147483647, label %c\n    i32 2147483646, label %a\n    i32 0, label %b\n  ]\n"
       "a:\n  br label %j\nb:\n  br label %j\nc:\n  br label %j\nd:\n  br label %j\n"
       "j:\n  %p = phi i32 [ 7, %a ], [ 8, %b ], [ 9, %c ], [ %y, %d ]\n  store i32 %p, ptr %o1, align 4\n"
       "  store i32 %x, ptr %o2, align 4\n  ret void\n}\n",
       [](Words& w) {
         const I32 x = static_cast<I32>(w[0]);
         w[2] = x == INT32_MIN || x == INT32_MAX - 1 ? 7u : x == INT32_MIN + 1 || x == 0 ? 8u : x == INT32_MAX ? 9u : w[1];
         w[3] = w[0];
       }},
      // A constant table read inside a counted loop (4 passes): a select chain.
      {"table_loop", IO2,
       "@tb = private unnamed_addr constant [4 x i32] [i32 5, i32 -3, i32 5, i32 1000], align 4\n"
       "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2) {\nentry:\n  %x = load i32, ptr %px, align 4\n"
       "  %y = load i32, ptr %py, align 4\n  %i0 = and i32 %x, 3\n  %ix = zext nneg i32 %i0 to i64\n  br label %h\n"
       "h:\n  %k = phi i32 [ 0, %entry ], [ %k1, %h ]\n  %acc = phi i32 [ %y, %entry ], [ %acc1, %h ]\n"
       "  %g = getelementptr inbounds [4 x i32], ptr @tb, i64 0, i64 %ix\n  %v = load i32, ptr %g, align 4\n"
       "  %acc1 = add i32 %acc, %v\n  %k1 = add i32 %k, 1\n  %e = icmp eq i32 %k1, 4\n  br i1 %e, label %x2, label %h\n"
       "x2:\n  store i32 %acc1, ptr %o1, align 4\n  store i32 %i0, ptr %o2, align 4\n  ret void\n}\n",
       [](Words& w) {
         static const U32 tb[4] = {5u, static_cast<U32>(-3), 5u, 1000u};
         w[2] = w[1] + 4u * tb[w[0] & 3u];
         w[3] = w[0] & 3u;
       }},
      // A local [8 x i32] filled at constant indices, read at (x & 3) + 4 through
      // a byte offset, written at y & 7 and read back at constant index 5.
      {"local_off", IO2 "local 0xC380 9\n",
       "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2) {\nentry:\n  %t = alloca [8 x i32], align 4\n"
       "  call void @llvm.lifetime.start.p0(i64 32, ptr %t)\n  %x = load i32, ptr %px, align 4\n"
       "  %y = load i32, ptr %py, align 4\n"
       "  store i32 10, ptr %t, align 4\n  %p1 = getelementptr inbounds i8, ptr %t, i64 4\n  store i32 11, ptr %p1, align 4\n"
       "  %p2 = getelementptr inbounds [8 x i32], ptr %t, i64 0, i64 2\n  store i32 12, ptr %p2, align 4\n"
       "  %p3 = getelementptr inbounds i32, ptr %t, i64 3\n  store i32 13, ptr %p3, align 4\n"
       "  %p4 = getelementptr inbounds i32, ptr %t, i64 4\n  store i32 %x, ptr %p4, align 4\n"
       "  %p5 = getelementptr inbounds i32, ptr %t, i64 5\n  store i32 %y, ptr %p5, align 4\n"
       "  %p6 = getelementptr inbounds i32, ptr %t, i64 6\n  store i32 16, ptr %p6, align 4\n"
       "  %p7 = getelementptr inbounds i32, ptr %t, i64 7\n  store i32 17, ptr %p7, align 4\n"
       "  %a = and i32 %x, 3\n  %ae = zext nneg i32 %a to i64\n  %g = getelementptr inbounds [8 x i32], ptr %t, i64 0, i64 %ae\n"
       "  %g4 = getelementptr inbounds i8, ptr %g, i64 16\n  %v = load i32, ptr %g4, align 4\n"
       "  %b = and i32 %y, 7\n  %be = sext i32 %b to i64\n  %h = getelementptr inbounds i32, ptr %t, i64 %be\n"
       "  store i32 -1, ptr %h, align 4\n  %r = load i32, ptr %p5, align 4\n  %s = add i32 %r, %v\n"
       "  call void @llvm.lifetime.end.p0(i64 32, ptr %t)\n"
       "  store i32 %v, ptr %o1, align 4\n  store i32 %s, ptr %o2, align 4\n  ret void\n}\n"
       "declare void @llvm.lifetime.start.p0(i64 immarg, ptr nocapture)\ndeclare void @llvm.lifetime.end.p0(i64 immarg, ptr nocapture)\n",
       [](Words& w) {
         U32 t[8] = {10, 11, 12, 13, w[0], w[1], 16, 17};
         const U32 r = t[(w[0] & 3u) + 4u];
         t[w[1] & 7u] = 0xFFFFFFFFu;
         w[2] = r;
         w[3] = t[5] + r;
       }},
      // i1 compare results stored as i32 0/1 flags, read at x & 3; memset and memcpy initialisers.
      {"local_init", IO2 "local 0xC380 16\n",
       "@c4 = private unnamed_addr constant [4 x i32] [i32 3, i32 1, i32 4, i32 1], align 4\n"
       "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2) {\nentry:\n  %f = alloca [4 x i32], align 4\n"
       "  %z = alloca [6 x float], align 4\n  %c = alloca [4 x i32], align 4\n  %x = load i32, ptr %px, align 4\n"
       "  %y = load i32, ptr %py, align 4\n"
       "  %c0 = icmp slt i32 %x, %y\n  %z0 = zext i1 %c0 to i32\n  store i32 %z0, ptr %f, align 4\n"
       "  %c1 = icmp eq i32 %x, 7\n  %z1 = zext i1 %c1 to i32\n  %f1 = getelementptr inbounds i32, ptr %f, i64 1\n  store i32 %z1, ptr %f1, align 4\n"
       "  %c2 = icmp ult i32 %y, 100\n  %z2 = zext i1 %c2 to i32\n  %f2 = getelementptr inbounds i32, ptr %f, i64 2\n  store i32 %z2, ptr %f2, align 4\n"
       "  %f3 = getelementptr inbounds i32, ptr %f, i64 3\n  store i32 1, ptr %f3, align 4\n"
       "  call void @llvm.memset.p0.i64(ptr %z, i8 0, i64 24, i1 false)\n"
       "  call void @llvm.memcpy.p0.p0.i64(ptr %c, ptr @c4, i64 16, i1 false)\n"
       "  %a = and i32 %x, 3\n  %ae = zext nneg i32 %a to i64\n  %g = getelementptr inbounds [4 x i32], ptr %f, i64 0, i64 %ae\n"
       "  %v = load i32, ptr %g, align 4\n  %b = and i32 %y, 3\n  %be = zext nneg i32 %b to i64\n"
       "  %gc = getelementptr inbounds [4 x i32], ptr %c, i64 0, i64 %be\n  store i32 %x, ptr %gc, align 4\n"
       "  %gc2 = getelementptr inbounds [4 x i32], ptr %c, i64 0, i64 %ae\n  %u = load i32, ptr %gc2, align 4\n"
       "  %gz = getelementptr inbounds [6 x float], ptr %z, i64 0, i64 %be\n  %zf = load float, ptr %gz, align 4\n"
       "  %zi = fptosi float %zf to i32\n  %s = add i32 %v, %zi\n  store i32 %s, ptr %o1, align 4\n  store i32 %u, ptr %o2, align 4\n  ret void\n}\n"
       "declare void @llvm.memset.p0.i64(ptr nocapture writeonly, i8, i64, i1 immarg)\n"
       "declare void @llvm.memcpy.p0.p0.i64(ptr noalias nocapture writeonly, ptr noalias nocapture readonly, i64, i1 immarg)\n",
       [](Words& w) {
         const I32 x = static_cast<I32>(w[0]), y = static_cast<I32>(w[1]);
         const U32 f[4] = {x < y ? 1u : 0u, x == 7 ? 1u : 0u, w[1] < 100u ? 1u : 0u, 1u};
         U32 c[4] = {3, 1, 4, 1};
         c[w[1] & 3u] = w[0];
         w[2] = f[w[0] & 3u];
         w[3] = c[w[0] & 3u];
       }},
      // A data-dependent index read inside a counted loop (the transfer is
      // repeated each pass), a data-dependent store after a memset.
      {"local_loop", IO2 "local 0xC380 8\n",
       "define void @t(ptr %px, ptr %py, ptr %o1, ptr %o2) {\nentry:\n  %t = alloca [4 x i32], align 4\n"
       "  %x = load i32, ptr %px, align 4\n  %y = load i32, ptr %py, align 4\n"
       "  call void @llvm.memset.p0.i64(ptr %t, i8 1, i64 16, i1 false)\n  %b = and i32 %y, 3\n  %be = zext nneg i32 %b to i64\n"
       "  %g = getelementptr inbounds [4 x i32], ptr %t, i64 0, i64 %be\n  store i32 %x, ptr %g, align 4\n"
       "  %a = and i32 %x, 3\n  %e = zext nneg i32 %a to i64\n  %h = getelementptr inbounds [4 x i32], ptr %t, i64 0, i64 %e\n"
       "  br label %l\nl:\n  %k = phi i32 [ 0, %entry ], [ %k1, %l ]\n  %s = phi i32 [ %y, %entry ], [ %s1, %l ]\n"
       "  %v = load i32, ptr %h, align 4\n  %s1 = add i32 %s, %v\n  %k1 = add i32 %k, 1\n  %c = icmp eq i32 %k1, 3\n"
       "  br i1 %c, label %x2, label %l\nx2:\n  store i32 %s1, ptr %o1, align 4\n  store i32 %v, ptr %o2, align 4\n  ret void\n}\n"
       "declare void @llvm.memset.p0.i64(ptr nocapture writeonly, i8, i64, i1 immarg)\n",
       [](Words& w) {
         U32 t[4] = {0x01010101u, 0x01010101u, 0x01010101u, 0x01010101u};
         t[w[1] & 3u] = w[0];
         const U32 v = t[w[0] & 3u];
         w[2] = w[1] + 3u * v;
         w[3] = v;
       }},
  };
  return cases;
}
#undef IO2

void gen_case(const sharc::Abi& abi, Words& w, Rng& r, unsigned v) {
  static const std::vector<std::int32_t> cases = {1, 2, 3, 10, 11, -5, 20, INT32_MIN, INT32_MIN + 1, INT32_MAX, INT32_MAX - 1, 0, 7};
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) continue;
    w[abi.flat(s.arg)] = v % 3 ? r.u32() : v11in::edge_word(r, (v + 3 * s.arg) % (2 * v11in::kEdges));
  }
  w[0] = v15in::selector(r, v, cases);
}

bool compile_case(Compiled& c, const IrCase& ic, sharc::SwitchMode sw = sharc::SwitchMode::automatic) {
  return compile_text(c, ic.abi, ic.ir, false, sw);
}

int golden(std::uint64_t seed, unsigned nvec) {
  const sharc::SwitchMode modes[] = {sharc::SwitchMode::automatic, sharc::SwitchMode::chain, sharc::SwitchMode::tree};
  for (const char* kn : kKernels) {
    const std::string k = kn;
    for (sharc::SwitchMode sw : modes) {
      Compiled c;
      if (!compile_kernel(c, k, sw)) { fail(k + " (" + mode_name(sw) + "): " + c.why); continue; }
      for (const sharc::MachineKernel& m : c.mk)
        for (const sharc::MInst& i : m.code)
          if (i.op == sharc::MOp::jump && i.label < 0) fail(k + ": a jump without a label target");
      const GoldStats gs = golden_runs(k, c, seed, nvec, kSamples, [&](Words& w) { return hostk15::native_v15(k, w); },
                                       [&](Words& w, Rng& r, unsigned v, bool fresh) { v15in::gen(k, c.abi, w, r, v, fresh); });
      std::printf("%-9s switch %-5s: %3u instructions, local words %u; %u vectors x %u samples agree, %u out of domain\n",
                  k.c_str(), mode_name(sw), c.mk[0].size, c.ck->local_words, gs.valid, kSamples, gs.skipped);
      for (auto& [why, n] : gs.why) std::printf("    out of domain %u: %s\n", n, why.c_str());
      if (gs.skipped) fail(k + ": every input word is in the domain, but " + std::to_string(gs.skipped) + " vectors were skipped");
    }
  }
  for (const IrCase& ic : ir_cases()) {
    for (sharc::SwitchMode sw : modes) {
      Compiled c;
      if (!compile_case(c, ic, sw)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
      const std::string nm = ic.name;
      const GoldStats gs = golden_runs("IR " + nm, c, seed, nvec, 1, [&](Words& w) { ic.ref(w); return true; },
                                       [&](Words& w, Rng& r, unsigned v, bool) { gen_case(c.abi, w, r, v); });
      std::printf("IR %-10s switch %-5s: %3u instructions; %u vectors agree, %u out of domain\n", ic.name, mode_name(sw),
                  c.mk[0].size, gs.valid, gs.skipped);
      for (auto& [why, n] : gs.why) std::printf("    out of domain %u: %s\n", n, why.c_str());
      if (gs.skipped) fail(std::string("IR case ") + ic.name + ": vectors out of the domain");
    }
  }
  // The former negative case `switch` (contract v0.4 rejection), now accepted/switch.
  for (sharc::SwitchMode sw : modes) {
    Compiled c;
    const std::string dir = LS_DIR;
    if (!compile_text(c, read(dir + "/accepted/switch.abi"), dir + "/accepted/switch.ll", true, sw)) {
      fail("accepted/switch: " + c.why);
      continue;
    }
    const GoldStats gs = golden_runs(
        "accepted/switch", c, seed, nvec, 1,
        [](Words& w) {
          const float y = std::bit_cast<float>(w[1]);
          const std::int32_t m = static_cast<std::int32_t>(w[0]);
          const float r = m == 0 ? y * 2.0f : m == 1 ? y * 3.0f + 1.0f : m == 5 ? y + 9.0f : y;
          w[2] = std::bit_cast<std::uint32_t>(r);
          return true;
        },
        [&](Words& w, Rng& r, unsigned v, bool) {
          w[0] = v15in::selector(r, v, {0, 1, 5});
          w[1] = W(r.normal_f32());
        });
    std::printf("accepted/switch switch %-5s: %3u instructions; %u vectors agree, %u out of domain\n", mode_name(sw), c.mk[0].size,
                gs.valid, gs.skipped);
    if (gs.skipped) fail("accepted/switch: vectors out of the domain");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v15.golden: OK");
  return 0;
}

// ------------------------------------------------------------ negative
struct Neg { const char* name; const char* abi; const char* ir; const char* want; };
#define ABI2 "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 o sync_out i32 0xC102\n"
#define LOC "local 0xC380 16\n"
#define HEAD "define void @t(ptr %px, ptr %po) {\nentry:\n  %x = load i32, ptr %px, align 4\n"
#define LT "declare void @llvm.lifetime.start.p0(i64 immarg, ptr nocapture)\n"
const Neg kNeg[] = {
    {"dyn_alloca", ABI2 LOC, HEAD "  %n = and i32 %x, 3\n  %t = alloca i32, i32 %n, align 4\n  store i32 1, ptr %t, align 4\n"
     "  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "a dynamic-size alloca"},
    {"late_alloca", ABI2 LOC, HEAD "  br label %b\nb:\n  %t = alloca i32, align 4\n  store i32 1, ptr %t, align 4\n"
     "  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "a dynamic-size alloca"},
    {"escape_call", ABI2 LOC, HEAD "  %t = alloca [4 x i32], align 4\n  store i32 1, ptr %t, align 4\n  call void @ext(ptr %t)\n"
     "  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\ndeclare void @ext(ptr)\n",
     "escapes: it is passed to a call"},
    {"escape_store", ABI2 LOC "slot 2 p sync_out i32 0xC104\n",
     "define void @t(ptr %px, ptr %po, ptr %pp) {\nentry:\n  %t = alloca i32, align 4\n  store i32 1, ptr %t, align 4\n"
     "  store ptr %t, ptr %pp, align 4\n  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n",
     "the address of the local array escapes"},
    {"escape_cmp", ABI2 LOC, HEAD "  %t = alloca [2 x i32], align 4\n  store i32 1, ptr %t, align 4\n"
     "  %g = getelementptr inbounds i32, ptr %t, i64 1\n  store i32 2, ptr %g, align 4\n  %c = icmp eq ptr %g, %px\n"
     "  %v = select i1 %c, i32 3, i32 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "the address of the local array escapes"},
    {"uninit_part", ABI2 LOC, HEAD "  %t = alloca [8 x i32], align 4\n  store i32 1, ptr %t, align 4\n"
     "  %g = getelementptr inbounds i32, ptr %t, i64 1\n  store i32 2, ptr %g, align 4\n  %a = and i32 %x, 3\n"
     "  %e = zext nneg i32 %a to i64\n  %h = getelementptr inbounds [8 x i32], ptr %t, i64 0, i64 %e\n"
     "  %v = load i32, ptr %h, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "elements 2, 3 not written"},
    {"uninit_path", ABI2 LOC, HEAD "  %t = alloca i32, align 4\n  %c = icmp slt i32 %x, 0\n  br i1 %c, label %a, label %j\n"
     "a:\n  store i32 1, ptr %t, align 4\n  br label %j\nj:\n  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n"
     "  ret void\n}\n", "may be read before it is written"},
    {"carry", ABI2 LOC, HEAD "  %t = alloca i32, align 4\n  %v = load i32, ptr %t, align 4\n  store i32 %x, ptr %t, align 4\n"
     "  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "A local array is not state"},
    {"lifetime_reset", ABI2 LOC, HEAD "  %t = alloca i32, align 4\n  store i32 %x, ptr %t, align 4\n"
     "  call void @llvm.lifetime.start.p0(i64 4, ptr %t)\n  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n"
     "  ret void\n}\n" LT, "may be read before it is written"},
    {"vidx_write_only", ABI2 LOC, HEAD "  %t = alloca [4 x i32], align 4\n  %a = and i32 %x, 3\n  %e = zext nneg i32 %a to i64\n"
     "  %h = getelementptr inbounds [4 x i32], ptr %t, i64 0, i64 %e\n  store i32 5, ptr %h, align 4\n"
     "  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "element 0 not written"},
    {"i8_local", ABI2 LOC, HEAD "  %t = alloca [4 x i8], align 1\n  store i8 1, ptr %t, align 1\n  %v = load i8, ptr %t, align 1\n"
     "  %z = zext i8 %v to i32\n  store i32 %z, ptr %po, align 4\n  ret void\n}\n", "a bool or char array is i8"},
    {"two_dim", ABI2 LOC, HEAD "  %t = alloca [2 x [2 x i32]], align 4\n  store i32 1, ptr %t, align 4\n  %v = load i32, ptr %t, align 4\n"
     "  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "one-dimensional arrays"},
    {"helper_local", ABI2 LOC "slot 2 f sync_in f32 0xC104\nslot 3 g sync_out f32 0xC106\n",
     "define internal float @h(float %a) {\n  %t = alloca float, align 4\n  store float %a, ptr %t, align 4\n"
     "  %v = load float, ptr %t, align 4\n  ret float %v\n}\n"
     "define void @t(ptr %px, ptr %po, ptr %pf, ptr %pg) {\nentry:\n  %x = load i32, ptr %px, align 4\n  store i32 %x, ptr %po, align 4\n"
     "  %f = load float, ptr %pf, align 4\n  %r = call float @h(float %f)\n  store float %r, ptr %pg, align 4\n  ret void\n}\n",
     "a local array in an internal function"},
    {"no_area", ABI2, HEAD "  %t = alloca i32, align 4\n  store i32 %x, ptr %t, align 4\n  %v = load i32, ptr %t, align 4\n"
     "  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "must declare a local area"},
    {"small_area", ABI2 "local 0xC380 3\n", HEAD "  %t = alloca [4 x i32], align 4\n  store i32 %x, ptr %t, align 4\n"
     "  %v = load i32, ptr %t, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n", "the local arrays need 4 words"},
    {"xfer_area", ABI2 "local 0xC380 4\n",
     HEAD "  %t = alloca [4 x i32], align 4\n  call void @llvm.memset.p0.i64(ptr %t, i8 0, i64 16, i1 false)\n"
     "  %a = and i32 %x, 3\n  %e = zext nneg i32 %a to i64\n  %h = getelementptr inbounds [4 x i32], ptr %t, i64 0, i64 %e\n"
     "  %v = load i32, ptr %h, align 4\n  store i32 %v, ptr %po, align 4\n  ret void\n}\n"
     "declare void @llvm.memset.p0.i64(ptr nocapture writeonly, i8, i64, i1 immarg)\n",
     "and the index transfer word need 5 words"},
    {"memset_var", ABI2 LOC, HEAD "  %t = alloca [4 x i32], align 4\n  %b = trunc i32 %x to i8\n"
     "  call void @llvm.memset.p0.i64(ptr %t, i8 %b, i64 16, i1 false)\n  %v = load i32, ptr %t, align 4\n"
     "  store i32 %v, ptr %po, align 4\n  ret void\n}\ndeclare void @llvm.memset.p0.i64(ptr nocapture writeonly, i8, i64, i1 immarg)\n",
     "a memset/memcpy that the IR rewrite could not turn into stores"},
    {"switch_i64", ABI2, HEAD "  %w = zext i32 %x to i64\n  switch i64 %w, label %d [\n    i64 1, label %a\n  ]\n"
     "a:\n  br label %d\nd:\n  %p = phi i32 [ 1, %a ], [ 0, %entry ]\n  store i32 %p, ptr %po, align 4\n  ret void\n}\n",
     "only a switch on an i32 value is lowered"},
    {"table_i8", ABI2,
     "@switch.table.t = private unnamed_addr constant [4 x i8] c\"\\01\\02\\03\\04\", align 1\n" HEAD
     "  %a = and i32 %x, 3\n  %e = zext nneg i32 %a to i64\n  %g = getelementptr inbounds [4 x i8], ptr @switch.table.t, i64 0, i64 %e\n"
     "  %v = load i8, ptr %g, align 1\n  %z = zext i8 %v to i32\n  store i32 %z, ptr %po, align 4\n  ret void\n}\n",
     "-fno-jump-tables"},
    {"switch_loop", ABI2, HEAD "  br label %h\nh:\n  %k = phi i32 [ 0, %entry ], [ %k1, %l ]\n  %s = phi i32 [ 0, %entry ], [ %s1, %l ]\n"
     "  switch i32 %x, label %l [\n    i32 3, label %a\n  ]\na:\n  br label %l\n"
     "l:\n  %d = phi i32 [ 1, %a ], [ 2, %h ]\n  %s1 = add i32 %s, %d\n  %k1 = add i32 %k, 1\n  %e = icmp eq i32 %k1, 4\n"
     "  br i1 %e, label %x2, label %h\nx2:\n  store i32 %s1, ptr %po, align 4\n  ret void\n}\n",
     "a conditional branch inside a counted loop body"},
    {"indirectbr", ABI2, HEAD "  indirectbr ptr blockaddress(@t, %l2), [label %l1, label %l2]\nl1:\n  br label %j\nl2:\n  br label %j\n"
     "j:\n  %p = phi i32 [ 1, %l1 ], [ 2, %l2 ]\n  store i32 %p, ptr %po, align 4\n  ret void\n}\n",
     "terminator 'indirectbr' is not supported"},
};
#undef ABI2
#undef LOC
#undef HEAD
#undef LT

int negative() {
  for (const Neg& n : kNeg) {
    Compiled c;
    const bool ok = compile_text(c, n.abi, n.ir, false);
    if (ok) { fail(std::string(n.name) + ": accepted"); continue; }
    if (c.why.find(n.want) == std::string::npos) fail(std::string(n.name) + ": unexpected diagnostic: " + c.why);
    std::printf("%-16s refused: %s\n", n.name, c.why.substr(0, 200).c_str());
  }
  // The .abi `local` line.
  const std::string base = "kernel t\nslot 0 x sync_in i32 0xC100\nslot 1 o sync_out i32 0xC102\n";
  const std::pair<const char*, const char*> abis[] = {
      {"local 0xC380 4\nlocal 0xC390 4\n", "duplicate local line"},
      {"local 0xC380 0\n", "the local area must be 1..1024 words"},
      {"local 0xC380 1025\n", "the local area must be 1..1024 words"},
      {"local 0xC0FF 2\n", "the local area overlaps a slot word"},
      {"local 0xC380 8\nspill 0xC384 4\n", "the local area overlaps the spill area"},
      {"local 0xFFFE 4\n", "short-word space"},
      {"local 0xFFFFFFFE 4\n", "exceeds the 32-bit DM space"},
      {"local 0xC380\n", "expected: local <DM address> <N>"},
  };
  for (auto& [line, want] : abis) {
    sharc::Abi a;
    std::string err;
    if (sharc::parse_abi(base + line, a, err)) { fail(std::string("abi accepted: ") + line); continue; }
    if (err.find(want) == std::string::npos) fail(std::string("abi: unexpected error: ") + err);
    std::printf("abi %-28s refused: %s\n", std::string(line).substr(0, std::string(line).size() - 1).c_str(), err.c_str());
  }
  // No indirect jump in any V15 kernel or IR case (contract v0.16 has none, IR-SUBSET-V15.md §1).
  for (const char* kn : kKernels) {
    Compiled c;
    if (!compile_kernel(c, kn)) { fail(std::string(kn) + ": " + c.why); continue; }
    const std::string s = sharc::emit_asm(*c.ck, c.mk[0]);
    if (s.find("JUMP (M") != std::string::npos || s.find("CALL (M") != std::string::npos) fail(std::string(kn) + ": indirect jump");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v15.negative: OK");
  return 0;
}

#ifdef LS_V15_EMULATOR
namespace v16 = lab::v16;

const std::map<std::string, v16::Op>& op_names() {
  static const std::map<std::string, v16::Op> m = [] {
    std::map<std::string, v16::Op> r = {
        {"mul_f32", v16::Op::mul_f32}, {"mul_ssfr", v16::Op::mul_ssfr}, {"add_f32", v16::Op::add_f32},
        {"sub_f32", v16::Op::sub_f32}, {"pass_f32", v16::Op::pass_f32}, {"comp_f32", v16::Op::comp_f32},
        {"add_i32", v16::Op::add_i32}, {"dm_load", v16::Op::dm_load}, {"dm_store", v16::Op::dm_store},
        {"dm_load_abs", v16::Op::dm_load_abs}, {"dm_store_abs", v16::Op::dm_store_abs}, {"load_imm", v16::Op::load_imm},
        {"jump", v16::Op::jump}, {"nop", v16::Op::nop}, {"mf_mul_add", v16::Op::mf_mul_add},
        {"mf_mul_sub", v16::Op::mf_mul_sub}, {"addsub_f32", v16::Op::addsub_f32}, {"mf_mul_addsub", v16::Op::mf_mul_addsub},
        {"jump_pc", v16::Op::jump_pc}, {"call", v16::Op::call}, {"call_pc", v16::Op::call_pc}, {"rts", v16::Op::rts},
        {"jump_pc6", v16::Op::jump_pc6}, {"call_pc6", v16::Op::call_pc6}, {"do_lce", v16::Op::do_lce},
        {"do_lce_r", v16::Op::do_lce_r}, {"sub_i32", v16::Op::sub_i32}, {"add_ci_i32", v16::Op::add_ci_i32},
        {"sub_ci_i32", v16::Op::sub_ci_i32}, {"pass_i32", v16::Op::pass_i32}, {"comp_i32", v16::Op::comp_i32},
        {"and_i32", v16::Op::and_i32}, {"or_i32", v16::Op::or_i32}, {"xor_i32", v16::Op::xor_i32},
        {"not_i32", v16::Op::not_i32}, {"min_i32", v16::Op::min_i32}, {"max_i32", v16::Op::max_i32},
        {"clip_i32", v16::Op::clip_i32}, {"abs_f32", v16::Op::abs_f32}, {"neg_f32", v16::Op::neg_f32},
        {"min_f32", v16::Op::min_f32}, {"max_f32", v16::Op::max_f32}, {"fix_f32", v16::Op::fix_f32},
        {"trunc_f32", v16::Op::trunc_f32}, {"fix_by_f32", v16::Op::fix_by_f32}, {"trunc_by_f32", v16::Op::trunc_by_f32},
        {"float_i32", v16::Op::float_i32}, {"float_by_i32", v16::Op::float_by_i32},
        {"dm_load_post", v16::Op::dm_load_post}, {"dm_store_post", v16::Op::dm_store_post},
        {"dm_load_pre", v16::Op::dm_load_pre}, {"dm_store_pre", v16::Op::dm_store_pre},
        {"dm_load_post6", v16::Op::dm_load_post6}, {"dm_store_post6", v16::Op::dm_store_post6},
        {"dm_load_pre6", v16::Op::dm_load_pre6}, {"dm_store_pre6", v16::Op::dm_store_pre6},
        {"dag_load_imm", v16::Op::dag_load_imm}, {"dag_load_abs", v16::Op::dag_load_abs},
        {"dag_store_abs", v16::Op::dag_store_abs}};
    const char* const sh[] = {"lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl",
                              "btst", "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"};
    for (int i = 0; i < 15; ++i) {  // contract_v13.hpp enum order (= v0.10)
      r[std::string(sh[i]) + "_r"] = static_cast<v16::Op>(static_cast<int>(v16::Op::lshift_r) + i);
      r[std::string(sh[i]) + "_i"] = static_cast<v16::Op>(static_cast<int>(v16::Op::lshift_i) + i);
    }
    return r;
  }();
  return m;
}

bool to_v16(const sharc::LogicalInst7& l, v16::Instruction& o, std::string& why) {
  static const std::map<std::string, v16::Cond> conds = {
      {"always", v16::Cond::always}, {"eq", v16::Cond::eq}, {"ne", v16::Cond::ne}, {"lt", v16::Cond::lt}, {"ge", v16::Cond::ge},
      {"le", v16::Cond::le},         {"gt", v16::Cond::gt}};
  static const std::map<std::string, v16::Dag> dags = {{"none", v16::Dag::none}, {"i", v16::Dag::i}, {"m", v16::Dag::m},
                                                       {"l", v16::Dag::l}, {"b", v16::Dag::b}};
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

std::string show(const v16::Instruction& i) {
  char b[240];
  std::snprintf(b, sizeof b, "op %d cond %d rn %u rx %u ry %u ireg %u imm %08x db %d ra %u rs %u rxa %u rya %u cop %d else %d count %u mreg %u dag %d",
                static_cast<int>(i.op), static_cast<int>(i.cond), i.rn, i.rx, i.ry, i.ireg, i.imm, i.delayed ? 1 : 0, i.ra,
                i.rs, i.rxa, i.rya, static_cast<int>(i.cop), i.else_compute ? 1 : 0, i.count, i.mreg, static_cast<int>(i.dag));
  return b;
}

struct Place {
  std::string name;
  std::vector<std::uint32_t> addr;
  std::vector<v16::Region> regions;
  std::map<std::string, std::uint32_t> sym;
  bool param_pad = true;
  std::uint32_t local_lo = 0, local_n = 0;  // the local area (may change)
};

Place absolute_place(const sharc::CheckedKernel& k) {
  Place p;
  p.name = "absolute";
  p.param_pad = false;
  for (const sharc::Slot& s : k.abi.slots) p.addr.push_back(s.addr);
  p.regions.push_back({0xC000u, 0xC3FFu, true, true});
  p.local_lo = k.abi.local_addr;
  p.local_n = k.local_words;
  return p;
}

// P0: ascending with gaps; P1: pads in reverse order, odd private base. The
// private region holds the slot layout, then the local words.
Place module_place(const sharc::CheckedKernel& k, const sharc::ModuleLayout& lay, unsigned n) {
  const sharc::Abi& abi = k.abi;
  Place p;
  p.name = "P" + std::to_string(n);
  p.addr.assign(abi.slots.size(), 0);
  const std::uint32_t priv = n == 0 ? 0xD400u : 0xD601u;
  for (std::size_t i = 0; i < lay.pads.size(); ++i) {
    const std::uint32_t a = n == 0 ? 0xD100u + 4u * static_cast<std::uint32_t>(i) : 0xD3F0u - 2u * static_cast<std::uint32_t>(i);
    p.addr[lay.pads[i]] = a;
    p.sym["input" + std::to_string(i)] = a;
    p.regions.push_back({a, a + 1, true, false});
  }
  for (std::size_t j = 0; j < lay.outs.size(); ++j) {
    const std::uint32_t a = n == 0 ? 0xD200u + 2u * static_cast<std::uint32_t>(j) : 0xD180u + 6u * static_cast<std::uint32_t>(j);
    p.addr[lay.outs[j]] = a;
    p.sym["_out" + std::to_string(j)] = a;
    p.regions.push_back({a, a + 1, true, true});
  }
  for (const sharc::Slot& s : abi.slots)
    if (lay.priv_off[s.arg] >= 0) p.addr[s.arg] = priv + static_cast<std::uint32_t>(lay.priv_off[s.arg]);
  p.sym["_priv"] = priv;
  const std::uint32_t words = lay.priv_size + k.local_words;  // no scratch or spill words in the V15 kernels
  if (words) p.regions.push_back({priv, priv + words - 1, true, true});
  p.local_lo = priv + lay.priv_size;
  p.local_n = k.local_words;
  return p;
}

v16::Machine machine_for(const v16::Machine& prog, const sharc::Abi& abi, const Place& p, const Words& w, unsigned i7) {
  v16::Machine m = prog;
  for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
  for (unsigned r = 0; r < 8; ++r) {
    m.i[r] = r == 7 ? i7 : 0x100u + r;
    m.l[r] = r == 7 ? 0u : 0x30u + r;  // junk except L7 (K-3); premodify DM(Mm, Ia) ignores L
    m.m[r] = 0x7000u + r;
    m.b[r] = 0xB000u + r;
  }
  m.status.sv = true;
  m.status.az = m.status.an = true;
  // K-1 (header of every sharc-kc text): RND32 = 1. The lab::v16 default is the
  // Pulsar II word 0x14FC (RND32 = 0, D-034), under which a float multiply or add
  // can differ from binary32 by rounding; the V15 kernels multiply floats.
  m.mode1 = lab::v11::mode1_pulsar2 | lab::v11::mode1_rnd32;
  m.pc = abi.code_base;
  if (!p.regions.empty()) m.regions = p.regions;
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    const std::uint32_t a = p.addr[s.arg];
    switch (s.kind) {
      case sharc::SlotKind::async_in: m.dm[a] = w[o]; break;  // one word, no I7 (IR-SUBSET-V17.md)
      case sharc::SlotKind::param:
        if (!p.param_pad) { m.dm[a] = w[o]; break; }
        [[fallthrough]];
      case sharc::SlotKind::sync_in:
      case sharc::SlotKind::sync_out:
        m.dm[a + i7] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[o];
        m.dm[a + 1 - i7] = 0x5EED0000u + s.arg;
        break;
      case sharc::SlotKind::state: m.dm[a] = w[o]; break;
      default: break;
    }
  }
  // Old local words from an earlier sample: junk (a local is written before it is read).
  for (std::uint32_t e = 0; e < p.local_n; ++e) m.dm[p.local_lo + e] = 0x10CA1000u + e;
  return m;
}

std::set<std::uint32_t> changeable(const sharc::Abi& abi, const Place& p, unsigned i7) {
  std::set<std::uint32_t> out;
  for (const sharc::Slot& s : abi.slots) {
    if (s.kind == sharc::SlotKind::sync_out) out.insert(p.addr[s.arg] + i7);
    if (s.kind == sharc::SlotKind::state) out.insert(p.addr[s.arg]);
  }
  for (std::uint32_t e = 0; e < p.local_n; ++e) out.insert(p.local_lo + e);
  return out;
}

void read_back(const v16::Machine& m, const sharc::Abi& abi, const Place& p, Words& w, unsigned i7) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) w[o] = m.dm.at(p.addr[s.arg] + i7);
    if (s.kind == sharc::SlotKind::state) w[o] = m.dm.at(p.addr[s.arg]);
  }
}

struct Image {
  Place place;
  v16::Machine prog;
  std::set<std::string> named;
};

void name_regs(Image& img, const std::string& text) {
  static const std::regex reg(R"(\b([RFIMLB])(\d+)\b)");
  for (std::sregex_iterator r(text.begin(), text.end(), reg), e; r != e; ++r) {
    std::string nm = (*r)[1].str();
    if (nm == "F") nm = "R";
    img.named.insert(nm + (*r)[2].str());
    if (nm == "B") img.named.insert("I" + (*r)[2].str());  // a B write also sets I
  }
}

struct Outcome { v16::Error error = v16::Error::ok; std::uint64_t steps = 0; std::uint32_t pc = 0; Words words; };

Outcome run_one(const std::string& k, const sharc::Abi& abi, const Image& img, const Words& w, unsigned i7) {
  Outcome o;
  v16::Machine m = machine_for(img.prog, abi, img.place, w, i7);
  const v16::Machine before = m;
  const v16::RunResult rr = v16::run(m, abi.ret_sync, 1u << 22);
  o.error = rr.error;
  o.steps = rr.steps;
  o.pc = rr.pc;
  if (rr.error != v16::Error::ok) return o;
  const std::string where = k + " " + img.place.name + " I7=" + std::to_string(i7);
  if (m.pc != abi.ret_sync) fail(where + ": did not stop at ret_sync");
  if (!m.pc_stack.empty() || !m.loop_stack.empty()) fail(where + ": PC or loop stack not empty at ret_sync");
  if (m.pending_slots != 0) fail(where + ": delay slots pending at ret_sync");
  const auto ch = changeable(abi, img.place, i7);
  if (m.dm.size() != before.dm.size()) fail(where + ": DM words created outside the slots and the local area");
  for (const auto& [a, x] : before.dm)
    if (!ch.count(a) && m.dm.at(a) != x) fail(where + ": DM word " + hex(a) + " outside the outputs, state and locals changed");
  for (unsigned r = 0; r < 16; ++r)
    if (!img.named.count("R" + std::to_string(r)) && m.r[r] != before.r[r]) fail(where + ": unnamed R" + std::to_string(r) + " changed");
  for (unsigned r = 0; r < 8; ++r) {
    const std::string n = std::to_string(r);
    if ((!img.named.count("I" + n) && m.i[r] != before.i[r]) || (!img.named.count("M" + n) && m.m[r] != before.m[r]) ||
        (!img.named.count("B" + n) && m.b[r] != before.b[r]) || (!img.named.count("L" + n) && m.l[r] != before.l[r]))
      fail(where + ": an unnamed DAG register changed");
  }
  if (m.pm != before.pm) fail(where + ": PM changed");
  o.words = w;
  read_back(m, abi, img.place, o.words, i7);
  return o;
}

struct Row { std::uint32_t pm; std::uint64_t word; std::string text; };

lab::assembler::Options asmopt(const sharc::Abi& abi) {
  lab::assembler::Options opt;
  opt.frame.base = abi.code_base;
  opt.frame.externs = {{"ret_sync", abi.ret_sync}};
  return opt;
}

void machine_check(const std::string& k, Compiled& c, const std::vector<Row>& rows, std::uint64_t seed, unsigned nvec, unsigned S,
                   const Native& native, const Gen& g, bool same_text) {
  const sharc::MachineKernel& mk = c.mk[0];
  const auto lst = sharc::logical_listing7(*c.ck, mk);
  if (rows.size() != lst.size()) { fail(k + ": " + std::to_string(rows.size()) + " words, listing " + std::to_string(lst.size())); return; }
  Image img;
  img.place = absolute_place(*c.ck);
  for (std::size_t i = 0; i < lst.size(); ++i) {
    const auto& l = lst[i];
    const Row& r = rows[i];
    if (r.pm != l.pm || (same_text && r.text != l.source)) {
      fail(k + ": fixture row " + std::to_string(i) + " is stale (`" + r.text + "` vs `" + l.source + "`); rerun tools/asm21k_words.sh");
      return;
    }
    v16::Instruction want;
    std::string why;
    if (!to_v16(l, want, why)) { fail(k + ": " + why); return; }
    const v16::Decoded got = v16::decode(r.word);
    if (got.error != v16::Error::ok || !got.instruction) { fail(k + ": decode error on `" + r.text + "`"); return; }
    if (!(*got.instruction == want)) {
      fail(k + ": `" + r.text + "` decoded " + show(*got.instruction) + "\n     listing " + show(want));
      return;
    }
    img.prog.pm[r.pm] = r.word;
    name_regs(img, r.text);
  }
  img.prog.pm[c.abi.ret_sync] = 0;
  Rng rng(seed * 1000003u + fnv(k));
  unsigned ran = 0;
  std::uint64_t max_steps = 0, min_steps = ~0ull;
  for (unsigned v = 0; v < nvec; ++v) {
    Words w(c.abi.flat_size(), 0);
    g(w, rng, v, true);
    for (unsigned n = 0; n < S; ++n) {
      if (n > 0) {
        Words in = w;
        g(in, rng, v + n, false);
        for (const sharc::Slot& s : c.abi.slots)
          if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) w[c.abi.flat(s.arg)] = in[c.abi.flat(s.arg)];
      }
      Words gold = w, nat = w;
      if (!sharc::interpret(*c.ck, gold).in_domain) { fail(k + ": out of domain"); break; }
      if (!native(nat)) { fail(k + ": native"); break; }
      bool ok = true;
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        const Outcome o = run_one(k, c.abi, img, w, i7);
        if (o.error != v16::Error::ok) {
          fail(k + " v" + std::to_string(v) + " s" + std::to_string(n) + " I7=" + std::to_string(i7) + ": run error " +
               std::to_string(static_cast<int>(o.error)) + " at " + hex(o.pc));
          ok = false;
          continue;
        }
        ++ran;
        max_steps = std::max(max_steps, o.steps);
        min_steps = std::min(min_steps, o.steps);
        Words lw = w;
        const sharc::ExecResult le = sharc::machine_execute(*c.ck, mk, lw, i7);
        if (!le.in_domain || le.steps != o.steps)
          fail(k + ": lane-local executor steps " + std::to_string(le.steps) + " vs emulator " + std::to_string(o.steps) + " " + le.why);
        if (o.words != gold || nat != gold) {
          for (std::size_t x = 0; x < gold.size(); ++x)
            if (o.words[x] != gold[x] || nat[x] != gold[x]) {
              char b[200];
              std::snprintf(b, sizeof b, "%s v%u s%u I7=%u flat word %zu emulator %08x IR interpreter %08x native %08x", k.c_str(), v,
                            n, i7, x, o.words[x], gold[x], nat[x]);
              fail(b);
              break;
            }
          ok = false;
        }
      }
      if (!ok) break;
      w = gold;
    }
  }
  std::printf("%-13s %3zu words (%s, decoded by lab::v16); emulator runs %u (vectors %u x <= %u samples, steps %llu..%llu)\n",
              k.c_str(), lst.size(), same_text ? "asm21k == lab-asm" : "lab-asm", ran, nvec, S,
              static_cast<unsigned long long>(ran ? min_steps : 0), static_cast<unsigned long long>(max_steps));
  if (ran < nvec) fail(k + ": too few emulator runs");
}

bool lab_rows(const std::string& k, Compiled& c, std::vector<Row>& rows) {
  const lab::assembler::Program prog = lab::assembler::assemble(sharc::emit_asm(*c.ck, c.mk[0]), asmopt(c.abi));
  if (!prog.ok()) { fail(k + ": lab-asm rejects the output: " + prog.errors[0].message); return false; }
  for (const auto& it : prog.items) rows.push_back({it.addr, it.word, it.text});
  return true;
}

int emulator(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::vector<Row>> fixture;
  {
    std::ifstream in(dir + "/expected/asm21k_words_v15.tsv");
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
  unsigned premod = 0;
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const auto& rows = fixture[k];
    std::string src;
    if (!sharc::read_text_file(dir + "/expected/v15/" + k + ".s", src)) { fail(k + ": no expected/v15 .s"); continue; }
    if (!sharc::golden_text_equal(src, sharc::emit_asm(*c.ck, c.mk[0]))) fail(k + ": expected/v15/" + k + ".s is stale");
    const lab::assembler::Program prog = lab::assembler::assemble(src, asmopt(c.abi));
    if (!prog.ok()) { fail(k + ": lab-asm rejects expected/v15/" + k + ".s: " + prog.errors[0].message); continue; }
    if (prog.items.size() != rows.size()) fail(k + ": lab-asm gives " + std::to_string(prog.items.size()) + " words");
    for (std::size_t i = 0; i < prog.items.size() && i < rows.size(); ++i) {
      if (prog.items[i].word != rows[i].word || prog.items[i].addr != rows[i].pm) {
        char b[200];
        std::snprintf(b, sizeof b, "%s: `%s` asm21k %012llx lab-asm %012llx", k.c_str(), rows[i].text.c_str(),
                      static_cast<unsigned long long>(rows[i].word), static_cast<unsigned long long>(prog.items[i].word));
        fail(b);
      }
      if (rows[i].text.find("DM(M") != std::string::npos) ++premod;
    }
    machine_check(k, c, rows, seed, nvec, kSamples, [&](Words& w) { return hostk15::native_v15(k, w); },
                  [&](Words& w, Rng& r, unsigned v, bool fresh) { v15in::gen(k, c.abi, w, r, v, fresh); }, true);
  }
  std::printf("Type 3 premodify words DM(Mm, Ia) compared with asm21k: %u\n", premod);
  if (premod < 3) fail("too few Type 3 premodify words in the asm21k fixture");
  for (const IrCase& ic : ir_cases()) {
    Compiled c;
    std::vector<Row> rows;
    if (!compile_case(c, ic)) { fail(std::string("IR case ") + ic.name + ": " + c.why); continue; }
    if (!lab_rows(ic.name, c, rows)) continue;
    machine_check(std::string("IR ") + ic.name, c, rows, seed, nvec, 1, [&](Words& w) { ic.ref(w); return true; },
                  [&](Words& w, Rng& r, unsigned v, bool) { gen_case(c.abi, w, r, v); }, false);
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v15.emulator: OK");
  return 0;
}

std::string substitute(const std::string& text, const Place& p, std::string& err) {
  std::string out;
  std::istringstream in(text);
  static const std::regex ext(R"(^\.EXTERN ret_sync(, (input\d+|_out\d+|_priv))*;$)");
  static const std::regex sym(R"(\b(input\d+|_out\d+|_priv)\b( \+ (\d+))?)");
  for (std::string line; std::getline(in, line);) {
    if (line.rfind(".EXTERN", 0) == 0) {
      if (!std::regex_match(line, ext)) err = "bad .EXTERN line: " + line;
      out += ".EXTERN ret_sync;\n";
      continue;
    }
    if (line.rfind("/*", 0) == 0 || line.rfind(" *", 0) == 0) { out += line + "\n"; continue; }
    std::string code = line.substr(0, line.find("/*"));
    const std::string rest = line.substr(code.size());
    std::string res;
    std::size_t last = 0;
    for (auto it = std::sregex_iterator(code.begin(), code.end(), sym); it != std::sregex_iterator(); ++it) {
      const auto& m = *it;
      res += code.substr(last, static_cast<std::size_t>(m.position()) - last);
      auto f = p.sym.find(m[1].str());
      if (f == p.sym.end()) { err = "unplaced symbol " + m[1].str(); return {}; }
      std::uint32_t a = f->second;
      if (m[3].matched) a += static_cast<std::uint32_t>(std::stoul(m[3].str()));
      res += hex(a);
      last = static_cast<std::size_t>(m.position() + m.length());
    }
    res += code.substr(last);
    out += res + rest + "\n";
  }
  return out;
}

int module_mode(std::uint64_t seed, unsigned nvec) {
  const std::string dir = LS_DIR;
  std::map<std::string, std::uint64_t> cycles;
  {
    std::ifstream in(dir + "/expected/v15/cycles.tsv");
    std::string line;
    std::getline(in, line);
    while (std::getline(in, line)) {
      std::istringstream ls(line);
      std::vector<std::string> f;
      for (std::string x; std::getline(ls, x, '\t');) f.push_back(x);
      if (f.size() >= 3 && f[1] == "auto" && f.back() != "-") cycles[f[0]] = std::stoull(f.back());
    }
  }
  for (const char* kn : kKernels) {
    const std::string k = kn;
    Compiled c;
    if (!compile_kernel(c, k)) { fail(k + ": " + c.why); continue; }
    const sharc::MachineKernel& mk = c.mk[0];
    std::string why, text;
    auto mtext = sharc::emit_module_asm(*c.ck, mk, why);
    if (!mtext) { fail(k + ": --module refused: " + why); continue; }
    if (!sharc::read_text_file(dir + "/expected/v15/module/" + k + ".s", text) || !sharc::golden_text_equal(text, *mtext))
      fail(k + ": expected/v15/module/" + k + ".s is missing or stale");
    const sharc::ModuleLayout lay = sharc::module_layout(c.abi);
    std::vector<Image> imgs(3);
    imgs[0].place = absolute_place(*c.ck);
    imgs[1].place = module_place(*c.ck, lay, 0);
    imgs[2].place = module_place(*c.ck, lay, 1);
    bool built = true;
    for (std::size_t n = 0; n < imgs.size() && built; ++n) {
      std::string serr;
      const std::string t = n == 0 ? sharc::emit_asm(*c.ck, mk) : substitute(*mtext, imgs[n].place, serr);
      if (!serr.empty()) { fail(k + ": " + serr); built = false; break; }
      const lab::assembler::Program prog = lab::assembler::assemble(t, asmopt(c.abi));
      if (!prog.ok()) { fail(k + " " + imgs[n].place.name + ": lab-asm rejects the text: " + prog.errors[0].message); built = false; break; }
      for (const auto& it : prog.items) {
        imgs[n].prog.pm[it.addr] = it.word;
        name_regs(imgs[n], it.text);
      }
      imgs[n].prog.pm[c.abi.ret_sync] = 0;
    }
    if (!built) continue;
    Rng rng(seed * 1000003u + fnv(k));
    unsigned ran = 0;
    std::uint64_t max_steps = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      Words w(c.abi.flat_size(), 0);
      v15in::gen(k, c.abi, w, rng, v, true);
      for (unsigned n = 0; n < kSamples; ++n) {
        if (n > 0) {
          Words in = w;
          v15in::gen(k, c.abi, in, rng, v + n, false);
          for (const sharc::Slot& s : c.abi.slots)
            if (s.kind == sharc::SlotKind::sync_in || s.kind == sharc::SlotKind::param) w[c.abi.flat(s.arg)] = in[c.abi.flat(s.arg)];
        }
        Words gold = w, nat = w;
        if (!sharc::interpret(*c.ck, gold).in_domain || !hostk15::native_v15(k, nat)) { fail(k + ": out of domain"); break; }
        for (unsigned i7 = 0; i7 < 2; ++i7) {
          std::vector<Outcome> res;
          for (const Image& img : imgs) res.push_back(run_one(k, c.abi, img, w, i7));
          for (std::size_t m = 0; m < res.size(); ++m) {
            if (res[m].error != v16::Error::ok) { fail(k + " " + imgs[m].place.name + ": run error"); continue; }
            if (res[m].steps != res[0].steps) fail(k + " " + imgs[m].place.name + ": steps differ from the absolute image");
            if (res[m].words != gold || nat != gold) fail(k + " " + imgs[m].place.name + " v" + std::to_string(v) + ": differs from the IR interpreter");
            max_steps = std::max(max_steps, res[m].steps);
            ++ran;
          }
        }
        w = gold;
      }
    }
    const auto cy = cycles.find(k);
    if (cy == cycles.end()) fail(k + ": not in expected/v15/cycles.tsv");
    else if (max_steps > cy->second) fail(k + ": " + std::to_string(max_steps) + " steps exceed syncCycles " + std::to_string(cy->second));
    std::printf("%-9s module: %3u instr, local words %u; runs %u over 3 images and I7 = 0/1 (vectors %u x %u samples), max steps %llu <= syncCycles %llu\n",
                k.c_str(), mk.size, c.ck->local_words, ran, nvec, kSamples, static_cast<unsigned long long>(max_steps),
                static_cast<unsigned long long>(cy == cycles.end() ? 0 : cy->second));
    if (ran < nvec * kSamples * 6) fail(k + ": too few runs");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.v15.module: OK");
  return 0;
}
#endif

}  // namespace

int main(int argc, char** argv) {
  if (argc != 4) { std::fprintf(stderr, "usage: %s golden|negative|emulator|module <seed> <n>\n", argv[0]); return 1; }
  const std::string mode = argv[1];
  const std::uint64_t seed = std::strtoull(argv[2], nullptr, 10);
  const unsigned n = static_cast<unsigned>(std::strtoul(argv[3], nullptr, 10));
  if (mode == "golden") return golden(seed, n);
  if (mode == "negative") return negative();
#ifdef LS_V15_EMULATOR
  if (mode == "emulator") return emulator(seed, n);
  if (mode == "module") return module_mode(seed, n);
#endif
  std::fprintf(stderr, "unknown or unavailable mode %s\n", mode.c_str());
  return 1;
}
