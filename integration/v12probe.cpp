// SPDX-License-Identifier: GPL-2.0-or-later
// integration v0.12 probe (coordinator, D-039): the v0.11 probe protocol over lab::v12, plus the state key
// UNK=HEX6 (the unknown flags as a bitmask in st= bit order, DOMAIN_V12 section 4; absent = none).
// Output adds " UNK=%06x" after MODE1= when any flag is unknown. Everything else is integration/v11probe.cpp.
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include "lab/contract_v10.hpp"
#include "lab/contract_v12.hpp"
#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"
using namespace lab::v12;
namespace la = lab::assembler;

static const char* err(Error e) {
  switch (e) {
    case Error::ok: return "ok"; case Error::bad_word: return "bad_word"; case Error::unsupported: return "unsupported";
    case Error::bad_register: return "bad_register"; case Error::unsupported_number: return "unsupported_number";
    case Error::bad_address: return "bad_address"; case Error::unsupported_state: return "unsupported_state";
    case Error::step_limit: return "step_limit"; case Error::bad_sequence: return "bad_sequence";
  }
  return "?";
}
#define LAB_V3_STATUS_BITS(X) X(az) X(av) X(an) X(ac) X(as) X(ai) X(af) X(mn) X(mv) X(mu) X(mi) \
  X(aus) X(avs) X(aos) X(ais) X(mos) X(mvs) X(mus) X(mis) X(sv) X(sz) X(ss)
static unsigned status_bits(const Status& s) {  // DOMAIN_V10 §5 text encoding, bit 0 = az, 19 sv, 20 sz, 21 ss
  unsigned b = 0, k = 0;
#define X(f) b |= (s.f ? 1u : 0u) << k++;
  LAB_V3_STATUS_BITS(X)
#undef X
  return b;
}
static Status status_from(unsigned b) {
  Status s;
  unsigned k = 0;
#define X(f) s.f = (b >> k++) & 1u;
  LAB_V3_STATUS_BITS(X)
#undef X
  return s;
}
static std::uint64_t hx(const std::string& s) { return std::stoull(s, nullptr, 16); }

static void dump(const Machine& m) {
  std::printf(" st=%06x MODE1=%08x", status_bits(m.status), m.mode1);
  if (const unsigned u = status_bits(m.unknown)) std::printf(" UNK=%06x", u);
  for (int k = 0; k < 8; ++k) std::printf(" I%d=%x M%d=%x L%d=%x B%d=%x", k, m.i[k], k, m.m[k], k, m.l[k], k, m.b[k]);
  for (int k = 0; k < 16; ++k) std::printf(" R%d=%x", k, m.r[k]);
  for (int k = 0; k < 16; ++k)
    if (m.x[k]) std::printf(" X%d=%02x", k, m.x[k]);
  for (auto& [a, v] : m.dm) std::printf(" dm:%x=%x", a, v);
  std::printf("\n");
}

int main() {
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream is(line);
    std::string cmd;
    is >> cmd;
    if (cmd == "asmdec") {
      std::string w;
      is >> w;
      std::string text;
      std::getline(is, text);
      const std::size_t b = text.find_first_not_of(' ');
      text = b == std::string::npos ? "" : text.substr(b);
      const la::Item it = la::assemble_statement(text, 0x9000u);
      const Decoded d = decode(hx(w));
      const char* f = "-";
      if (it.ok && d.error == Error::ok) f = (*d.instruction == it.ins11) ? "eq" : "ne";
      std::printf("A %s W %s D %s F %s\n", it.ok ? "ok" : "rej", it.ok ? la::hex12(it.word).c_str() : "-", err(d.error), f);
      continue;
    }
    if (cmd != "exec" && cmd != "run") { std::printf("? %s\n", cmd.c_str()); continue; }
    Machine m;
    Instruction ins;
    std::uint32_t stop = 0;
    std::uint64_t max = 0;
    std::string tok;
    bool bad = false;
    while (is >> tok) {
      const std::size_t eq = tok.find('=');
      const std::string k = tok.substr(0, eq), v = eq == std::string::npos ? "" : tok.substr(eq + 1);
      if (k.rfind("dm:", 0) == 0) m.dm[(std::uint32_t)hx(k.substr(3))] = (std::uint32_t)hx(v);
      else if (k.rfind("pm:", 0) == 0) m.pm[(std::uint32_t)hx(k.substr(3))] = hx(v);
      else if (k.rfind("region:", 0) == 0) {
        std::istringstream r(k.substr(7));
        std::string a, z, fl;
        std::getline(r, a, ':'); std::getline(r, z, ':'); std::getline(r, fl, ':');
        m.regions.push_back({(std::uint32_t)hx(a), (std::uint32_t)hx(z), fl.find('r') != std::string::npos, fl.find('w') != std::string::npos});
      } else if (k == "op") {
        if (v == "mode1_store_abs") ins.op = Op::mode1_store_abs;
        else if (v == "mode1_store") ins.op = Op::mode1_store;
        else {
          auto o = la::op_from_name_v10(v);
          if (!o) { bad = true; break; }
          ins.op = static_cast<Op>(static_cast<int>(*o));
        }
      } else if (k == "rn") ins.rn = std::stoul(v);
      else if (k == "cond") {
        auto c = la::cond_from_name_v10(v);
        if (!c) { bad = true; break; }
        ins.cond = static_cast<Cond>(static_cast<int>(*c));
      } else if (k == "rx") ins.rx = std::stoul(v);
      else if (k == "ra") ins.ra = std::stoul(v);
      else if (k == "rs") ins.rs = std::stoul(v);
      else if (k == "rxa") ins.rxa = std::stoul(v);
      else if (k == "rya") ins.rya = std::stoul(v);
      else if (k == "ry") ins.ry = std::stoul(v);
      else if (k == "ireg") ins.ireg = std::stoul(v);
      else if (k == "mreg") ins.mreg = std::stoul(v);
      else if (k == "imm") ins.imm = (std::uint32_t)hx(v);
      else if (k == "MODE1") m.mode1 = (std::uint32_t)hx(v);
      else if (k.size() >= 2 && k[0] == 'X' && std::stoul(k.substr(1)) < 16) m.x[std::stoul(k.substr(1))] = (std::uint8_t)hx(v);
      else if (k == "dag") ins.dag = v == "i" ? Dag::i : v == "m" ? Dag::m : v == "l" ? Dag::l : v == "b" ? Dag::b : Dag::none;
      else if (k == "st") m.status = status_from((unsigned)hx(v));
      else if (k == "UNK") m.unknown = status_from((unsigned)hx(v));
      else if (k == "pc") m.pc = (std::uint32_t)hx(v);
      else if (k == "stop") stop = (std::uint32_t)hx(v);
      else if (k == "max") max = std::stoull(v);
      else if (k.size() >= 2 && (k[0] == 'I' || k[0] == 'M' || k[0] == 'L' || k[0] == 'B' || k[0] == 'R')) {
        const unsigned n = std::stoul(k.substr(1));
        const std::uint32_t x = (std::uint32_t)hx(v);
        if (k[0] == 'R' && n < 16) m.r[n] = x;
        else if (n < 8) (k[0] == 'I' ? m.i : k[0] == 'M' ? m.m : k[0] == 'L' ? m.l : m.b)[n] = x;
      } else { bad = true; break; }
    }
    if (bad) { std::printf("? bad request\n"); continue; }
    if (cmd == "exec") {
      const Error e = execute(m, ins);
      std::printf("S %s N 0 P %x PS %zu LS %zu", err(e), m.pc, m.pc_stack.size(), m.loop_stack.size());
    } else {
      const RunResult r = run(m, stop, max);
      std::printf("S %s N %llu P %x PS %zu LS %zu", err(r.error), (unsigned long long)r.steps, r.pc, m.pc_stack.size(), m.loop_stack.size());
    }
    dump(m);
    std::fflush(stdout);
  }
  return 0;
}
