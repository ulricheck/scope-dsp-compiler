// llvm_sharc.emulator: compiled kernels run on the lab emulator (machine lane
// lab::v2::run, contract v0.2) and must equal the LLVM IR interpreter golden.
// Only kernels whose every instruction has a v0.2 logical form are run; the
// others must be refused by logical_listing (not emulator-verified).
// Usage: llvm_sharc_emulator_test <seed> <vectors>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <string>

#include <llvm/IR/LLVMContext.h>
#include <llvm/IR/Module.h>

#include "lab/contract_v2.hpp"
#include "sharc_kc.hpp"

extern std::vector<lab::v2::Instruction> g_llvm_sharc_table;

namespace {
struct Rng {
  std::uint64_t s;
  explicit Rng(std::uint64_t seed) : s(seed ? seed : 1) {}
  std::uint64_t next() { s ^= s >> 12; s ^= s << 25; s ^= s >> 27; return s * 2685821657736338717ull; }
  std::uint32_t u32() { return static_cast<std::uint32_t>(next() >> 32); }
};
// Normal binary32 with an 11-bit significand: products of two are exact.
std::uint32_t short_f32(Rng& r) {
  const std::uint32_t sign = r.u32() & 1u, exp = 127u - 8u + r.u32() % 17u, man = (r.u32() & 0x3ffu) << 13;
  return (sign << 31) | (exp << 23) | man;
}
int failures = 0;
void fail(const std::string& m) { if (failures++ < 20) std::fprintf(stderr, "FAIL %s\n", m.c_str()); }

lab::v2::Op op_of(const std::string& s) {
  if (s == "mul_f32") return lab::v2::Op::mul_f32;
  if (s == "mul_ssfr") return lab::v2::Op::mul_ssfr;
  if (s == "dm_load") return lab::v2::Op::dm_load;
  if (s == "dm_store") return lab::v2::Op::dm_store;
  return lab::v2::Op::jump;
}
}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) return 1;
  const std::uint64_t seed = std::strtoull(argv[1], nullptr, 10);
  const unsigned nvec = static_cast<unsigned>(std::strtoul(argv[2], nullptr, 10));
  const std::string dir = LS_DIR;
  struct K { const char* name; bool expect_listing; };
  const K ks[] = {{"gain_f32", true}, {"attenuverter", true}, {"gain_q31", true}, {"mixer2", false}, {"muladd", false},
                  {"onepole", false}, {"phase_acc", false}, {"phase_u32", false}};
  for (const K& kk : ks) {
    const std::string k = kk.name;
    std::string text, err;
    sharc::Abi abi;
    llvm::LLVMContext ctx;
    if (!sharc::read_text_file(dir + "/abi/" + k + ".abi", text) || !sharc::parse_abi(text, abi, err)) return 1;
    auto mod = sharc::load_ir_file(dir + "/kernels/" + k + ".ll", ctx, err);
    std::vector<sharc::Diagnostic> d;
    auto ck = mod ? sharc::check_kernel(*mod, abi, d) : std::nullopt;
    auto mk = ck ? sharc::compile(*ck, d) : std::nullopt;
    if (!mk) { fail(k + ": does not compile"); continue; }
    std::string why;
    auto lst = sharc::logical_listing(*ck, *mk, why);
    if (!kk.expect_listing) {
      if (lst || why.find("no contract v0.2 logical form") == std::string::npos) fail(k + ": listing unexpectedly available");
      else std::printf("%-13s NOT emulator-verified: %s\n", k.c_str(), why.c_str());
      continue;
    }
    if (!lst) { fail(k + ": " + why); continue; }
    g_llvm_sharc_table.clear();
    lab::v2::Machine base;
    for (std::size_t i = 0; i < lst->size(); ++i) {
      const auto& l = (*lst)[i];
      lab::v2::Instruction ins;
      ins.op = op_of(l.op);
      ins.rn = l.rn; ins.rx = l.rx; ins.ry = l.ry; ins.ireg = l.ireg; ins.imm = l.imm; ins.delayed = l.delayed;
      g_llvm_sharc_table.push_back(ins);
      base.pm[l.pm] = 0xEE0000000000ull | i;
    }
    base.regions.push_back({0xC000u, 0xC3FFu, true, true});
    Rng rng(seed ^ (0x9e3779b97f4a7c15ull * (k.size() + 1)));
    unsigned ran = 0, narrower = 0, golden_out = 0;
    for (unsigned v = 0; v < nvec; ++v) {
      std::vector<std::uint32_t> w(abi.slots.size(), 0);
      for (auto& s : abi.slots)
        if (s.kind == sharc::SlotKind::sync_in) w[s.arg] = s.type == sharc::Scalar::f32 ? short_f32(rng) : rng.u32();
      std::vector<std::uint32_t> gold = w;
      if (!sharc::interpret(*ck, gold).in_domain) { ++golden_out; continue; }
      for (unsigned i7 = 0; i7 < 2; ++i7) {
        lab::v2::Machine m = base;
        for (unsigned r = 0; r < 16; ++r) m.r[r] = 0xA5A50000u + r;
        m.i[7] = i7;
        m.pc = abi.code_base;
        for (auto& s : abi.slots) {
          m.dm[s.addr + i7] = s.kind == sharc::SlotKind::sync_out ? 0xDEADBEEFu : w[s.arg];
          m.dm[s.addr + (1 - i7)] = 0x5EED0000u + s.arg;  // other half must stay untouched
        }
        const lab::v2::Machine before = m;
        auto rr = lab::v2::run(m, abi.ret_sync, 16);
        if (rr.error == lab::v2::Error::unsupported_number) { ++narrower; continue; }  // emulator domain is stricter
        if (rr.error != lab::v2::Error::ok || rr.steps != lst->size() || m.pc != abi.ret_sync) {
          fail(k + ": run error " + std::to_string(static_cast<int>(rr.error)) + " steps " + std::to_string(rr.steps));
          continue;
        }
        ++ran;
        for (auto& s : abi.slots) {
          const std::uint32_t got = m.dm[s.addr + i7];
          const std::uint32_t want = s.kind == sharc::SlotKind::sync_out ? gold[s.arg] : w[s.arg];
          if (got != want) {
            char b[128];
            std::snprintf(b, sizeof b, "%s v%u I7=%u slot %s emulator %08x golden %08x", k.c_str(), v, i7, s.name.c_str(), got, want);
            fail(b);
          }
          if (m.dm[s.addr + (1 - i7)] != before.dm.at(s.addr + (1 - i7))) fail(k + ": other buffer half modified");
        }
        if (m.dm.size() != before.dm.size()) fail(k + ": DM words created outside the slots");
        // Registers not written by the listing keep their pattern.
        std::vector<bool> written(16, false);
        for (auto& l : *lst)
          if (l.op == "dm_load" || l.op == "mul_f32" || l.op == "mul_ssfr") written[l.rn] = true;
        for (unsigned r = 0; r < 16; ++r)
          if (!written[r] && m.r[r] != before.r[r]) fail(k + ": untouched register R" + std::to_string(r) + " changed");
        if (m.i != before.i || m.l != before.l) fail(k + ": I/L registers changed");
      }
    }
    std::printf("%-13s emulator runs %u (vectors %u, golden out-of-domain %u, emulator-domain rejections %u)\n", k.c_str(), ran,
                nvec, golden_out, narrower);
    if (ran < nvec / 2) fail(k + ": too few emulator runs");
  }
  if (failures) { std::fprintf(stderr, "%d failures\n", failures); return 1; }
  std::puts("llvm_sharc.emulator: OK");
  return 0;
}
