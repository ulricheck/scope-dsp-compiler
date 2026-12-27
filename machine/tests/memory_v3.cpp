// machine.v3.memory: Type 14 absolute DM, Type 17 load_imm, NOP, Type 15 as v0.2.
#include "check_v3.hpp"

using namespace mt3;

int main() {
  {
    Machine m = sentinel_machine();
    const Machine b = m;
    MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 9, 0x5001), __LINE__), Error::ok);
    Machine ex = b;
    ex.r[9] = 0x22222222u;
    MT_CHECK(m == ex);
    MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 1, 0x50ff), __LINE__), Error::ok);
    ex.dm[0x50ff] = b.r[1];
    MT_CHECK(m == ex);
    // I and L registers play no part in absolute addressing
    m.l[0] = 5; m.l[7] = 1; m.i[0] = 0xffffffffu;
    MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 2, 0x6000, 7), __LINE__), Error::ok);  // ireg ignored
    MT_CHECK(m.r[2] == 0x66666666u);
  }
  {
    Machine m = sentinel_machine();
    MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 0, 0x4fff), __LINE__), Error::bad_address);
    MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 0, 0x5002), __LINE__), Error::bad_address);  // uninit
    MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 0, 0x7000), __LINE__), Error::bad_address);  // write-only
    MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 0, 0x6000), __LINE__), Error::bad_address);  // read-only
    MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 0, 0x7000), __LINE__), Error::ok);
    MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 0, 0xffffffffu), __LINE__), Error::bad_address);
    MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 16, 0x5000), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 16, 0x4fff), __LINE__), Error::bad_register);
    m.regions = {{0xfffffff0u, 0xffffffffu, true, true}};
    MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 3, 0xffffffffu), __LINE__), Error::ok);
    MT_CHECK(m.dm.at(0xffffffffu) == m.r[3]);
  }
  // load_imm: any 32-bit value, status unchanged; NOP changes nothing.
  {
    Machine m = sentinel_machine();
    const Machine b = m;
    MT_ERR(exec_atomic(m, mem(Op::load_imm, 15, 0x80000000u), __LINE__), Error::ok);
    MT_ERR(exec_atomic(m, mem(Op::load_imm, 0, 0x7fc00000u), __LINE__), Error::ok);  // NaN bits: plain data
    Machine ex = b;
    ex.r[15] = 0x80000000u;
    ex.r[0] = 0x7fc00000u;
    MT_CHECK(m == ex);
    MT_ERR(exec_atomic(m, mem(Op::load_imm, 16, 0), __LINE__), Error::bad_register);
    Instruction n;
    n.op = Op::nop;
    n.rn = 99;  // unused fields ignored
    MT_ERR(exec_atomic(m, n, __LINE__), Error::ok);
    MT_CHECK(m == ex);
    n.delayed = true;
    MT_ERR(exec_atomic(m, n, __LINE__), Error::unsupported);
  }
  // Type 15 premodify (v0.2 rules).
  {
    Machine m = sentinel_machine();
    m.i[3] = 0xfffff000u;
    MT_ERR(exec_atomic(m, mem(Op::dm_load, 0, 0x6001, 3), __LINE__), Error::ok);
    MT_CHECK(m.r[0] == 0x22222222u && m.i[3] == 0xfffff000u);
    m.l[3] = 1;
    MT_ERR(exec_atomic(m, mem(Op::dm_load, 0, 0x6001, 3), __LINE__), Error::unsupported_state);
    MT_ERR(exec_atomic(m, mem(Op::dm_store, 0, 0, 8), __LINE__), Error::bad_register);
    m.l[3] = 0;
    MT_ERR(exec_atomic(m, mem(Op::dm_store, 0, 0x7001, 3), __LINE__), Error::bad_address);
  }
  return finish("machine.v3.memory");
}
