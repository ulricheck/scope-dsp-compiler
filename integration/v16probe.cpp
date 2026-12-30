// SPDX-License-Identifier: GPL-2.0-or-later
// integration v0.16 probe (coordinator, D-051): integration/v15probe.cpp over lab::v16 (Cond adds sz, not_sz; decode is
// lab::v16::decode from the decoder lane, linked through lab_decoder). Op names are the v0.13 names; cond names are
// lab-asm's v0.16 names (v0.11 names, "sz", "not_sz"); pmi: encodes with encode(lab::v16::Instruction). asmdec
// assembles at contract 16 and compares Item::ins16 with lab::v16::decode. New command:
//   wordchk WORD  decode WORD with lab::v16::decode and re-encode the Instruction with encode(lab::v16::Instruction);
//            prints "D <error> W <reencoded word or -> I <op,cond,rn,rx,ry,ra,rs,rxa,rya,ireg,mreg,imm,dag,cop,else,
//            delayed,count>". Additions for the lab.v13ops.v1 programs:
//   pmi:ADDR=op,cond,rn,rx,ry,ra,rs,rxa,rya,ireg,mreg,imm,dag,cop,else,delayed,count  a logical instruction, encoded
//            with the assembler lane's encode(lab::v13::Instruction) into pm[ADDR] (prints "E unencodable" if rejected)
//   PS=a,b,..  pc_stack (hex, bottom first)   LS=end:rem:term:ending;..  loop_stack   SL= TG=  pending slots/target
// Output adds PSV= LSV= SL= TG= (always printed).
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include "lab/contract_v16.hpp"
#include "lab_assembler/assemble.hpp"
#include "lab_assembler/encode.hpp"
using namespace lab::v16;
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
static std::vector<std::string> split(const std::string& s, char c) {
  std::vector<std::string> out;
  std::string cur;
  std::istringstream is(s);
  while (std::getline(is, cur, c)) out.push_back(cur);
  return out;
}
static Dag dag_of(const std::string& v) {
  return v == "i" ? Dag::i : v == "m" ? Dag::m : v == "l" ? Dag::l : v == "b" ? Dag::b : Dag::none;
}
// pmi field list (see header); returns false if a name is unknown or the encoder rejects the instruction.
static bool pmi(const std::string& spec, std::uint64_t& word) {
  const auto f = split(spec, ',');
  if (f.size() != 17) return false;
  Instruction ins;
  auto o = la::op_from_name_v13(f[0]);
  auto c = la::cond_from_name_v16(f[1]);
  auto co = la::op_from_name_v13(f[13]);
  if (!o || !c || !co) return false;
  ins.op = *o; ins.cond = *c; ins.cop = *co;
  ins.rn = std::stoul(f[2]); ins.rx = std::stoul(f[3]); ins.ry = std::stoul(f[4]);
  ins.ra = std::stoul(f[5]); ins.rs = std::stoul(f[6]); ins.rxa = std::stoul(f[7]); ins.rya = std::stoul(f[8]);
  ins.ireg = std::stoul(f[9]); ins.mreg = std::stoul(f[10]); ins.imm = (std::uint32_t)hx(f[11]);
  ins.dag = dag_of(f[12]); ins.else_compute = f[14] == "1"; ins.delayed = f[15] == "1"; ins.count = (std::uint32_t)hx(f[16]);
  const la::Encoded e = la::encode(ins);
  if (!e.word) return false;
  word = *e.word;
  return true;
}

static void dump(const Machine& m) {
  std::printf(" st=%06x MODE1=%08x", status_bits(m.status), m.mode1);
  if (const unsigned u = status_bits(m.unknown)) std::printf(" UNK=%06x", u);
  for (int k = 0; k < 8; ++k) std::printf(" I%d=%x M%d=%x L%d=%x B%d=%x", k, m.i[k], k, m.m[k], k, m.l[k], k, m.b[k]);
  for (int k = 0; k < 16; ++k) std::printf(" R%d=%x", k, m.r[k]);
  for (int k = 0; k < 16; ++k)
    if (m.x[k]) std::printf(" X%d=%02x", k, m.x[k]);
  for (auto& [a, v] : m.dm) std::printf(" dm:%x=%x", a, v);
  std::printf(" PSV=");
  for (std::size_t k = 0; k < m.pc_stack.size(); ++k) std::printf("%s%x", k ? "," : "", m.pc_stack[k]);
  std::printf(" LSV=");
  for (std::size_t k = 0; k < m.loop_stack.size(); ++k) {
    const Loop& l = m.loop_stack[k];
    std::printf("%s%x:%x:%d:%d", k ? ";" : "", l.end, l.remaining, static_cast<int>(l.term), l.ending ? 1 : 0);
  }
  std::printf(" SL=%u TG=%x\n", m.pending_slots, m.pending_target);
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
      const la::Item it = la::assemble_statement(text, 0x9000u, {}, {}, false, 16);
      const Decoded d = decode(hx(w));
      const char* f = "-";
      if (it.ok && d.error == Error::ok) f = (*d.instruction == it.ins16) ? "eq" : "ne";
      std::printf("A %s W %s D %s F %s\n", it.ok ? "ok" : "rej", it.ok ? la::hex12(it.word).c_str() : "-", err(d.error), f);
      continue;
    }
    if (cmd == "wordchk") {
      std::string w;
      is >> w;
      const Decoded d = decode(hx(w));
      std::string re = "-";
      if (d.error == Error::ok) {
        const la::Encoded e = la::encode(*d.instruction);
        if (e.word) re = la::hex12(*e.word);
      }
      std::printf("D %s W %s", err(d.error), re.c_str());
      if (d.error == Error::ok) {
        const Instruction& i = *d.instruction;
        std::printf(" I %s,%s,%u,%u,%u,%u,%u,%u,%u,%u,%u,%x,%s,%s,%d,%d,%x", la::op_name(i.op), la::cond_name(i.cond), i.rn,
                    i.rx, i.ry, i.ra, i.rs, i.rxa, i.rya, i.ireg, i.mreg, i.imm,
                    i.dag == Dag::i ? "i" : i.dag == Dag::m ? "m" : i.dag == Dag::l ? "l" : i.dag == Dag::b ? "b" : "none",
                    la::op_name(i.cop), i.else_compute ? 1 : 0, i.delayed ? 1 : 0, i.count);
      }
      std::printf("\n");
      std::fflush(stdout);
      continue;
    }
    if (cmd != "exec" && cmd != "run") { std::printf("? %s\n", cmd.c_str()); continue; }
    Machine m;
    Instruction ins;
    std::uint32_t stop = 0;
    std::uint64_t max = 0;
    std::string tok;
    bool bad = false, unenc = false;
    while (is >> tok) {
      const std::size_t eq = tok.find('=');
      const std::string k = tok.substr(0, eq), v = eq == std::string::npos ? "" : tok.substr(eq + 1);
      if (k.rfind("dm:", 0) == 0) m.dm[(std::uint32_t)hx(k.substr(3))] = (std::uint32_t)hx(v);
      else if (k.rfind("pm:", 0) == 0) m.pm[(std::uint32_t)hx(k.substr(3))] = hx(v);
      else if (k.rfind("pmi:", 0) == 0) {
        std::uint64_t w = 0;
        if (!pmi(v, w)) { unenc = true; break; }
        m.pm[(std::uint32_t)hx(k.substr(4))] = w;
      } else if (k == "PS") { for (auto& a : split(v, ',')) if (!a.empty()) m.pc_stack.push_back((std::uint32_t)hx(a)); }
      else if (k == "LS") {
        for (auto& e : split(v, ';')) {
          const auto q = split(e, ':');
          if (q.size() != 4) { bad = true; break; }
          m.loop_stack.push_back({(std::uint32_t)hx(q[0]), (std::uint32_t)hx(q[1]), static_cast<Cond>(std::stoi(q[2])), q[3] == "1"});
        }
      } else if (k == "SL") m.pending_slots = std::stoul(v);
      else if (k == "TG") m.pending_target = (std::uint32_t)hx(v);
      else if (k.rfind("region:", 0) == 0) {
        std::istringstream r(k.substr(7));
        std::string a, z, fl;
        std::getline(r, a, ':'); std::getline(r, z, ':'); std::getline(r, fl, ':');
        m.regions.push_back({(std::uint32_t)hx(a), (std::uint32_t)hx(z), fl.find('r') != std::string::npos, fl.find('w') != std::string::npos});
      } else if (k == "op") {
        auto o = la::op_from_name_v13(v);
        if (!o) { bad = true; break; }
        ins.op = *o;
      } else if (k == "rn") ins.rn = std::stoul(v);
      else if (k == "cond") {
        auto c = la::cond_from_name_v16(v);
        if (!c) { bad = true; break; }
        ins.cond = *c;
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
      else if (k == "dag") ins.dag = dag_of(v);
      else if (k == "cop") {
        auto o = la::op_from_name_v13(v);
        if (!o) { bad = true; break; }
        ins.cop = *o;
      } else if (k == "else") ins.else_compute = v == "1";
      else if (k == "delayed") ins.delayed = v == "1";
      else if (k == "count") ins.count = (std::uint32_t)hx(v);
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
    if (unenc) { std::printf("E unencodable\n"); std::fflush(stdout); continue; }
    if (bad) { std::printf("? bad request\n"); continue; }
    if (cmd == "exec") {
      const Error e = lab::v16::execute(m, ins);
      std::printf("S %s N 0 P %x PS %zu LS %zu", err(e), m.pc, m.pc_stack.size(), m.loop_stack.size());
    } else {
      const RunResult r = lab::v16::run(m, stop, max);
      std::printf("S %s N %llu P %x PS %zu LS %zu", err(r.error), (unsigned long long)r.steps, r.pc, m.pc_stack.size(), m.loop_stack.size());
    }
    dump(m);
    std::fflush(stdout);
  }
  return 0;
}
