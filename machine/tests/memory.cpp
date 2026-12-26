// machine.v2.memory: Rn = DM(imm, Ia) and DM(imm, Ia) = Rn (Type 15 projection).
#include "check_v2.hpp"

using namespace mt2;

int main() {
  // Load: A = I + imm, I not updated, status unchanged, only rn changes.
  {
    Machine m = sentinel_machine();
    m.i[2] = 0x4f00u;
    const Machine before = m;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 7, 2, 0x101u), __LINE__), Error::ok);
    Machine ex = before;
    ex.r[7] = 0x22222222u;  // dm[0x5001]
    MT_CHECK(same(m, ex));
  }
  // Store: only dm[A] changes; I not updated; status unchanged.
  {
    Machine m = sentinel_machine();
    m.i[0] = 0x5000u;
    const Machine before = m;
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 12, 0, 0x80u), __LINE__), Error::ok);
    Machine ex = before;
    ex.dm[0x5080u] = before.r[12];
    MT_CHECK(same(m, ex));
    // overwrite an existing word, then read it back
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 3, 0, 0x1u), __LINE__), Error::ok);
    MT_CHECK(m.dm.at(0x5001u) == before.r[3]);
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 4, 0, 0x1u), __LINE__), Error::ok);
    MT_CHECK(m.r[4] == before.r[3]);
    MT_CHECK(m.i[0] == 0x5000u);
  }
  // Address wraps mod 2^32: I = 0xFFFFF000, imm = 0x6000 -> A = 0x5000.
  {
    Machine m = sentinel_machine();
    m.i[5] = 0xfffff000u;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 5, 0x6000u), __LINE__), Error::ok);
    MT_CHECK(m.r[0] == 0x11111111u && m.i[5] == 0xfffff000u);
    m.i[5] = 0x5001u;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 1, 5, 0xffffffffu), __LINE__), Error::ok);  // imm = -1
    MT_CHECK(m.r[1] == 0x11111111u);
  }
  // Region violations and uninitialised words.
  {
    Machine m = sentinel_machine();
    m.i[1] = 0;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x4fffu), __LINE__), Error::bad_address);  // below
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x5100u), __LINE__), Error::bad_address);  // above
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x5002u), __LINE__), Error::bad_address);  // uninit
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x50ffu), __LINE__), Error::bad_address);  // uninit edge
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x6000u), __LINE__), Error::ok);  // read-only ok
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 1, 0x6000u), __LINE__), Error::bad_address);  // RO
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 1, 0x7000u), __LINE__), Error::ok);  // write-only
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x7000u), __LINE__), Error::bad_address);  // WO
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 1, 0x8000u), __LINE__), Error::bad_address);  // none
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 1, 0x50ffu), __LINE__), Error::ok);  // last
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 1, 0x5100u), __LINE__), Error::bad_address);
    // a dm word outside every region is not readable even if present
    m.dm[0x9999u] = 1u;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 1, 0x9999u), __LINE__), Error::bad_address);
    // no regions at all
    Machine e = sentinel_machine();
    e.regions.clear();
    MT_ERR(exec_atomic(e, dm(Op::dm_load, 0, 0, 0x4000u), __LINE__), Error::bad_address);
    // region with first > last matches nothing
    e.regions = {{0x5001u, 0x5000u, true, true}};
    MT_ERR(exec_atomic(e, dm(Op::dm_load, 0, 0, 0x4001u), __LINE__), Error::bad_address);
    // full 32-bit region; wrap at top
    e.regions = {{0u, 0xffffffffu, true, true}};
    e.i[3] = 0xffffffffu;
    MT_ERR(exec_atomic(e, dm(Op::dm_store, 9, 3, 1u), __LINE__), Error::ok);
    MT_CHECK(e.dm.count(0u) == 1u && e.dm.at(0u) == e.r[9]);
  }
  // L != 0 -> unsupported_state (precedence over bad_address); I index / R index.
  {
    Machine m = sentinel_machine();
    m.l[7] = 1u;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 7, 0x0u), __LINE__), Error::unsupported_state);
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 7, 0x0u), __LINE__), Error::unsupported_state);
    m.i[7] = 0x5000u;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 7, 0x0u), __LINE__), Error::unsupported_state);
    m.l[7] = 0x80000000u;
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 7, 0x0u), __LINE__), Error::unsupported_state);
    // other L registers do not matter
    m.l[7] = 0;
    m.l[6] = 5;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 7, 0x0u), __LINE__), Error::ok);
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 8, 0x0u), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 16, 7, 0x0u), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 16, 7, 0x0u), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, dm(Op::dm_store, 0, 0xffffffffu, 0x0u), __LINE__), Error::bad_register);
    m.l[6] = 1;  // bad_register beats unsupported_state
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 16, 6, 0x0u), __LINE__), Error::bad_register);
    Instruction d = dm(Op::dm_load, 16, 9, 0);
    d.delayed = true;  // unsupported beats bad_register
    MT_ERR(exec_atomic(m, d, __LINE__), Error::unsupported);
  }
  // Load does not touch status even if the loaded value is negative.
  {
    Machine m = sentinel_machine();
    m.dm[0x5002u] = 0x80000000u;
    const auto st = m.status;
    m.i[0] = 0x5000u;
    MT_ERR(exec_atomic(m, dm(Op::dm_load, 0, 0, 2u), __LINE__), Error::ok);
    MT_CHECK(m.r[0] == 0x80000000u && m.status == st);
  }
  return finish("machine.v2.memory");
}
