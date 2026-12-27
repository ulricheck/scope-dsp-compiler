// machine.v8.alu: hand-derived cases for each of the 22 D-027 ops
// (DOMAIN_V8 §2-§4), every edge named by the task: carries with both values
// of the AC input, INT_MIN, clip rejections, +-2^31, ties, scales -128 / 127 /
// +-128, FLOAT operands with more than 24 significant bits. Each case runs on
// two input statuses (all-clear and all-set except the AC input) and checks
// the result register, the exact ALU flags, the STKY rule (unchanged, or
// AOS |= AV), that every other register and the multiplier flags are
// unchanged, and bit-identity on error. Then aliasing (rn = rx, rn = ry,
// rx = ry), IF c on the new ops, and the post-overflow condition rule.
#include "check_v8.hpp"

#include <string>

using namespace mt8;

namespace {

constexpr std::uint32_t F1 = 0x3f800000u;   // 1.0
constexpr std::uint32_t Fm1 = 0xbf800000u;  // -1.0
constexpr std::uint32_t F2 = 0x40000000u;   // 2.0
constexpr std::uint32_t Fm2 = 0xc0000000u;  // -2.0
std::uint32_t s(std::int64_t v) { return static_cast<std::uint32_t>(v & 0xffffffff); }

// want flags: letters z n v c s i f = az an av ac as ai af set (all others of
// those seven clear); 'O' = AOS must be set (otherwise STKY unchanged).
struct Case {
  Op op;
  std::uint32_t x, y;
  int c;  // AC input: 0, 1, or -1 for both
  Error err;
  std::uint32_t v;
  const char* flags;
  unsigned line;
};

bool has(const char* f, char k) { return std::string(f).find(k) != std::string::npos; }

unsigned cases = 0;

void run(const Case& k) {
  for (int c = 0; c < 2; ++c) {
    if (k.c >= 0 && c != k.c) continue;
    for (int base = 0; base < 2; ++base) {
      ++cases;
      Machine m = sentinel_machine();
      m.status = status_of(base == 0 ? 0u : 0x7ffffu);
      m.status.ac = c != 0;
      m.r[3] = k.x;
      m.r[5] = k.y;
      const Status in = m.status;
      const bool writes = k.op != Op::comp_i32;
      const Machine before = m;
      const Error e = exec_fp(m, ins3(k.op, 7, 3, 5), writes ? 1u << 7 : 0u, k.line);
      if (e != k.err) {
        std::fprintf(stderr, "FAIL line %u (c=%d base=%d): got %s want %s\n", k.line, c, base, name(e), name(k.err));
        ++failures;
        continue;
      }
      if (e != Error::ok) continue;
      if (writes && m.r[7] != k.v) {
        std::fprintf(stderr, "FAIL line %u (c=%d): r7 = %08x want %08x\n", k.line, c, m.r[7], k.v);
        ++failures;
      }
      if (!writes && m.r[7] != before.r[7]) { std::fprintf(stderr, "FAIL line %u: comp wrote\n", k.line); ++failures; }
      Status w = in;
      w.az = has(k.flags, 'z'); w.an = has(k.flags, 'n'); w.av = has(k.flags, 'v'); w.ac = has(k.flags, 'c');
      w.as = has(k.flags, 's'); w.ai = has(k.flags, 'i'); w.af = has(k.flags, 'f');
      if (has(k.flags, 'O')) w.aos = true;
      if (!(m.status == w)) {
        std::fprintf(stderr, "FAIL line %u (c=%d base=%d): status %05x want %05x\n", k.line, c, base,
                     mask(m.status), mask(w));
        ++failures;
      }
    }
  }
}

#define OK(op, x, y, c, v, f) run({Op::op, x, y, c, Error::ok, v, f, __LINE__})
#define NUM(op, x, y) run({Op::op, x, y, -1, Error::unsupported_number, 0, "", __LINE__})

}  // namespace

int main() {
  // ---- sub_i32: x + NOT y + 1; AC = no borrow (x >= y unsigned); AC input ignored
  OK(sub_i32, 5, 3, -1, 2, "c");
  OK(sub_i32, 3, 5, -1, s(-2), "n");
  OK(sub_i32, 0, 0, -1, 0, "zc");
  OK(sub_i32, 7, 7, -1, 0, "zc");
  OK(sub_i32, 0x80000000u, 1, -1, 0x7fffffffu, "vcO");           // INT_MIN - 1
  OK(sub_i32, 0x7fffffffu, 0xffffffffu, -1, 0x80000000u, "nvO");  // INT_MAX - (-1)
  OK(sub_i32, 0, 0x80000000u, -1, 0x80000000u, "nvO");            // 0 - INT_MIN
  OK(sub_i32, 0x80000000u, 0x80000000u, -1, 0, "zc");
  OK(sub_i32, 0xffffffffu, 0x80000000u, -1, 0x7fffffffu, "c");    // -1 - INT_MIN = INT_MAX
  OK(sub_i32, 0xffffffffu, 0, -1, 0xffffffffu, "nc");
  OK(sub_i32, 0, 1, -1, 0xffffffffu, "n");
  // ---- add_ci_i32: x + y + AC
  OK(add_ci_i32, 1, 2, 0, 3, "");
  OK(add_ci_i32, 1, 2, 1, 4, "");
  OK(add_ci_i32, 0xffffffffu, 0, 0, 0xffffffffu, "n");
  OK(add_ci_i32, 0xffffffffu, 0, 1, 0, "zc");
  OK(add_ci_i32, 0x7fffffffu, 0, 0, 0x7fffffffu, "");
  OK(add_ci_i32, 0x7fffffffu, 0, 1, 0x80000000u, "nvO");          // INT_MAX + carry
  OK(add_ci_i32, 0xffffffffu, 0xffffffffu, 1, 0xffffffffu, "nc");
  OK(add_ci_i32, 0xffffffffu, 0xffffffffu, 0, 0xfffffffeu, "nc");
  OK(add_ci_i32, 0x80000000u, 0x80000000u, 0, 0, "zvcO");
  OK(add_ci_i32, 0x80000000u, 0x80000000u, 1, 1, "vcO");
  OK(add_ci_i32, 0x80000000u, 0xffffffffu, 1, 0x80000000u, "nc");
  OK(add_ci_i32, 0x80000000u, 0xffffffffu, 0, 0x7fffffffu, "vcO");
  OK(add_ci_i32, 0, 0, 0, 0, "z");
  OK(add_ci_i32, 0, 0, 1, 1, "");
  // ---- sub_ci_i32: x + NOT y + AC (= x - y + AC - 1)
  OK(sub_ci_i32, 5, 3, 1, 2, "c");
  OK(sub_ci_i32, 5, 3, 0, 1, "c");
  OK(sub_ci_i32, 3, 3, 0, 0xffffffffu, "n");
  OK(sub_ci_i32, 3, 3, 1, 0, "zc");
  OK(sub_ci_i32, 0, 0, 0, 0xffffffffu, "n");
  OK(sub_ci_i32, 0, 0, 1, 0, "zc");
  OK(sub_ci_i32, 0x80000000u, 0, 0, 0x7fffffffu, "vcO");          // INT_MIN - 0 - 1
  OK(sub_ci_i32, 0x80000000u, 0, 1, 0x80000000u, "nc");
  OK(sub_ci_i32, 0x7fffffffu, 0xffffffffu, 1, 0x80000000u, "nvO");
  OK(sub_ci_i32, 0x7fffffffu, 0xffffffffu, 0, 0x7fffffffu, "");
  OK(sub_ci_i32, 0, 0x80000000u, 0, 0x7fffffffu, "");             // 0 - INT_MIN - 1 = INT_MAX
  OK(sub_ci_i32, 0, 0x80000000u, 1, 0x80000000u, "nvO");
  // ---- comp_i32: az = equal, an = signed less; nothing written
  OK(comp_i32, 5, 3, -1, 0, "");
  OK(comp_i32, 3, 5, -1, 0, "n");
  OK(comp_i32, 3, 3, -1, 0, "z");
  OK(comp_i32, 0x80000000u, 0x7fffffffu, -1, 0, "n");
  OK(comp_i32, 0x7fffffffu, 0x80000000u, -1, 0, "");
  OK(comp_i32, 0xffffffffu, 1, -1, 0, "n");
  OK(comp_i32, 1, 0xffffffffu, -1, 0, "");
  OK(comp_i32, 0x80000000u, 0x80000000u, -1, 0, "z");
  // ---- pass / logic
  OK(pass_i32, 0, 0x1234u, -1, 0, "z");
  OK(pass_i32, 0x80000000u, 0, -1, 0x80000000u, "n");
  OK(pass_i32, 0x12345678u, 0, -1, 0x12345678u, "");
  OK(and_i32, 0xf0f0f0f0u, 0x0ff00ff0u, -1, 0x00f000f0u, "");
  OK(and_i32, 0xf0f0f0f0u, 0x0f0f0f0fu, -1, 0, "z");
  OK(and_i32, 0x80000001u, 0xffffffffu, -1, 0x80000001u, "n");
  OK(or_i32, 0x80000000u, 1, -1, 0x80000001u, "n");
  OK(or_i32, 0, 0, -1, 0, "z");
  OK(or_i32, 0x00f0u, 0x0f00u, -1, 0x0ff0u, "");
  OK(xor_i32, 0x5a5a5a5au, 0x5a5a5a5au, -1, 0, "z");
  OK(xor_i32, 0xffff0000u, 0x0000ffffu, -1, 0xffffffffu, "n");
  OK(xor_i32, 0x0f0fu, 0x00ffu, -1, 0x0ff0u, "");
  OK(not_i32, 0, 0x55u, -1, 0xffffffffu, "n");
  OK(not_i32, 0xffffffffu, 0, -1, 0, "z");
  OK(not_i32, 0x80000000u, 0, -1, 0x7fffffffu, "");
  // ---- signed min / max
  OK(min_i32, 0xffffffffu, 1, -1, 0xffffffffu, "n");
  OK(max_i32, 0xffffffffu, 1, -1, 1, "");
  OK(min_i32, 1, 0xffffffffu, -1, 0xffffffffu, "n");
  OK(max_i32, 1, 0xffffffffu, -1, 1, "");
  OK(min_i32, 0x80000000u, 0x7fffffffu, -1, 0x80000000u, "n");
  OK(max_i32, 0x80000000u, 0x7fffffffu, -1, 0x7fffffffu, "");
  OK(min_i32, 0x7fffffffu, 0x80000000u, -1, 0x80000000u, "n");
  OK(max_i32, 0x7fffffffu, 0x80000000u, -1, 0x7fffffffu, "");
  OK(min_i32, 5, 5, -1, 5, "");
  OK(max_i32, 0, 0, -1, 0, "z");
  OK(min_i32, 0, s(-3), -1, s(-3), "n");
  OK(max_i32, 0, s(-3), -1, 0, "z");
  // ---- clip (TR p. B-25)
  OK(clip_i32, 5, 3, -1, 3, "");
  OK(clip_i32, s(-5), 3, -1, s(-3), "n");
  OK(clip_i32, 2, 3, -1, 2, "");
  OK(clip_i32, s(-2), 3, -1, s(-2), "n");
  OK(clip_i32, 3, 3, -1, 3, "");
  OK(clip_i32, s(-3), 3, -1, s(-3), "n");
  OK(clip_i32, 5, s(-3), -1, 3, "");
  OK(clip_i32, s(-5), s(-3), -1, s(-3), "n");
  OK(clip_i32, 2, s(-3), -1, 2, "");
  OK(clip_i32, 0, 0, -1, 0, "z");
  OK(clip_i32, 0, 5, -1, 0, "z");
  OK(clip_i32, 7, 0, -1, 0, "z");
  OK(clip_i32, s(-7), 0, -1, 0, "z");
  OK(clip_i32, 0x7fffffffu, 0x7fffffffu, -1, 0x7fffffffu, "");
  OK(clip_i32, 0x80000001u, 0x7fffffffu, -1, 0x80000001u, "n");
  OK(clip_i32, 0x80000001u, 1, -1, 0xffffffffu, "n");
  OK(clip_i32, 0x7ffffffeu, 0x80000001u, -1, 0x7ffffffeu, "");
  NUM(clip_i32, 0x80000000u, 5);
  NUM(clip_i32, 5, 0x80000000u);
  NUM(clip_i32, 0x80000000u, 0x80000000u);
  NUM(clip_i32, 0, 0x80000000u);
  // ---- float ABS / NEG / MIN / MAX (TR pp. B-32, B-33, B-47, B-48)
  OK(abs_f32, Fm1, 0, -1, F1, "sf");
  OK(abs_f32, F1, 0, -1, F1, "f");
  OK(abs_f32, 0, 0, -1, 0, "zf");
  OK(abs_f32, 0xff7fffffu, 0, -1, 0x7f7fffffu, "sf");
  OK(abs_f32, 0x80800000u, 0, -1, 0x00800000u, "sf");
  NUM(abs_f32, 0x80000000u, 0);  // -0
  NUM(abs_f32, 0x00000001u, 0);  // denormal
  NUM(abs_f32, 0x807fffffu, 0);
  NUM(abs_f32, 0x7f800000u, 0);  // +inf
  NUM(abs_f32, 0xff800000u, 0);
  NUM(abs_f32, 0x7fc00000u, 0);  // NaN
  OK(neg_f32, F1, 0, -1, Fm1, "nf");
  OK(neg_f32, Fm1, 0, -1, F1, "f");
  OK(neg_f32, 0x00800000u, 0, -1, 0x80800000u, "nf");
  OK(neg_f32, 0xff7fffffu, 0, -1, 0x7f7fffffu, "f");
  NUM(neg_f32, 0, 0);  // result would be -0
  NUM(neg_f32, 0x80000000u, 0);
  NUM(neg_f32, 0x807fffffu, 0);
  NUM(neg_f32, 0x7f800000u, 0);
  NUM(neg_f32, 0xffc00001u, 0);
  OK(min_f32, F1, F2, -1, F1, "f");
  OK(max_f32, F1, F2, -1, F2, "f");
  OK(min_f32, F2, F1, -1, F1, "f");
  OK(max_f32, F2, F1, -1, F2, "f");
  OK(min_f32, Fm1, F1, -1, Fm1, "nf");
  OK(max_f32, Fm1, F1, -1, F1, "f");
  OK(min_f32, Fm2, Fm1, -1, Fm2, "nf");
  OK(max_f32, Fm2, Fm1, -1, Fm1, "nf");
  OK(min_f32, 0, Fm1, -1, Fm1, "nf");
  OK(max_f32, 0, Fm1, -1, 0, "zf");
  OK(min_f32, 0, F1, -1, 0, "zf");
  OK(min_f32, 0, 0, -1, 0, "zf");
  OK(max_f32, F1, F1, -1, F1, "f");
  OK(min_f32, 0x3f800001u, F1, -1, F1, "f");
  OK(max_f32, 0xbf800001u, Fm1, -1, Fm1, "nf");
  NUM(min_f32, F1, 0x00000001u);
  NUM(max_f32, 0x7f800000u, F1);
  NUM(min_f32, 0x80000000u, F1);
  NUM(max_f32, F1, 0x7fc00000u);
  // ---- FIX (nearest, ties to even) / TRUNC (toward zero), af = 1
  OK(fix_f32, 0x3fc00000u, 0, -1, 2, "f");            // 1.5
  OK(fix_f32, 0x40200000u, 0, -1, 2, "f");            // 2.5
  OK(fix_f32, 0x40600000u, 0, -1, 4, "f");            // 3.5
  OK(fix_f32, 0xbfc00000u, 0, -1, s(-2), "nf");       // -1.5
  OK(fix_f32, 0xc0200000u, 0, -1, s(-2), "nf");       // -2.5
  OK(fix_f32, 0x3f000000u, 0, -1, 0, "zf");           // 0.5
  OK(fix_f32, 0xbf000000u, 0, -1, 0, "zf");           // -0.5
  OK(fix_f32, 0x3f400000u, 0, -1, 1, "f");            // 0.75
  OK(fix_f32, 0xbf400000u, 0, -1, s(-1), "nf");       // -0.75
  OK(fix_f32, 0x3f000001u, 0, -1, 1, "f");            // just above 0.5
  OK(fix_f32, 0x3effffffu, 0, -1, 0, "zf");           // just below 0.5
  OK(fix_f32, 0x4afffffdu, 0, -1, 8388606u, "f");     // 8388606.5: tie, even
  OK(fix_f32, 0x4affffffu, 0, -1, 8388608u, "f");     // 8388607.5: tie, up to even
  OK(fix_f32, 0x4effffffu, 0, -1, 0x7fffff80u, "f");  // largest below 2^31
  OK(fix_f32, 0xceffffffu, 0, -1, 0x80000080u, "nf");
  OK(fix_f32, 0, 0, -1, 0, "zf");
  OK(fix_f32, 0x00800000u, 0, -1, 0, "zf");           // 2^-126, in domain
  OK(fix_f32, 0x80800000u, 0, -1, 0, "zf");
  OK(fix_f32, F1, 0x12345u, -1, 1, "f");              // ry ignored without BY
  NUM(fix_f32, 0x4f000000u, 0);                       // 2^31
  NUM(fix_f32, 0xcf000000u, 0);                       // -2^31 (TR p. B-40 AV rule)
  NUM(fix_f32, 0x7f7fffffu, 0);
  NUM(fix_f32, 0x80000000u, 0);
  NUM(fix_f32, 0x00400000u, 0);
  NUM(fix_f32, 0x7f800000u, 0);
  NUM(fix_f32, 0xffc00000u, 0);
  OK(trunc_f32, 0x3fc00000u, 0, -1, 1, "f");
  OK(trunc_f32, 0xbfc00000u, 0, -1, s(-1), "nf");
  NUM(trunc_f32, 0xbf000000u, 0);                     // -0.5: -1 < v < 0 excluded (HV-truncneg)
  NUM(trunc_f32, 0xbf7fffffu, 0);                     // just above -1
  NUM(trunc_f32, 0x80800000u, 0);                     // -2^-126
  OK(trunc_f32, 0xbf800000u, 0, -1, s(-1), "nf");     // -1 itself is in
  OK(trunc_f32, 0xbf800001u, 0, -1, s(-1), "nf");     // just below -1
  OK(trunc_f32, 0x3f7fffffu, 0, -1, 0, "zf");         // 0 < v < 1 still in
  OK(trunc_f32, 0x00800000u, 0, -1, 0, "zf");
  OK(fix_f32, 0xbeffffffu, 0, -1, 0, "zf");           // FIX of -1 < v < 0 unaffected
  OK(fix_f32, 0xbf7fffffu, 0, -1, s(-1), "nf");
  OK(trunc_f32, 0x403fffffu, 0, -1, 2, "f");          // 2.999...
  OK(trunc_f32, 0x40600000u, 0, -1, 3, "f");
  OK(trunc_f32, 0x4affffffu, 0, -1, 8388607u, "f");
  OK(trunc_f32, 0x4effffffu, 0, -1, 0x7fffff80u, "f");
  OK(trunc_f32, 0xceffffffu, 0, -1, 0x80000080u, "nf");
  NUM(trunc_f32, 0x4f000000u, 0);
  NUM(trunc_f32, 0xcf000000u, 0);
  NUM(trunc_f32, 0x00000001u, 0);
  // ---- FIX / TRUNC BY Ry: v = x * 2^s, -128 <= s <= 127
  OK(fix_by_f32, F1, 30, -1, 0x40000000u, "f");
  NUM(fix_by_f32, F1, 31);                            // 2^31
  NUM(fix_by_f32, Fm1, 31);                           // -2^31
  OK(fix_by_f32, Fm1, 30, -1, 0xc0000000u, "nf");
  OK(fix_by_f32, F1, s(-1), -1, 0, "zf");             // 0.5: tie to 0
  OK(fix_by_f32, 0x40400000u, s(-1), -1, 2, "f");     // 3 * 2^-1 = 1.5 -> 2
  OK(fix_by_f32, 0x40a00000u, s(-1), -1, 2, "f");     // 5 * 2^-1 = 2.5 -> 2
  OK(fix_by_f32, 0x00800000u, 127, -1, 2, "f");       // 2^-126 * 2^127
  OK(fix_by_f32, 0x00800000u, 0, -1, 0, "zf");
  OK(fix_by_f32, 0x4e800000u, s(-128), -1, 0, "zf");  // 2^30 * 2^-128 = 2^-98
  OK(fix_by_f32, F1, s(-126), -1, 0, "zf");           // 2^-126: lower bound, in
  NUM(fix_by_f32, F1, s(-127));                       // 2^-127: below
  NUM(fix_by_f32, 0x00800000u, s(-1));
  NUM(fix_by_f32, 0x3f000000u, 127);                  // 2^126
  NUM(fix_by_f32, F1, 128);                           // scale bound
  NUM(fix_by_f32, 0, 128);                            // FIX +0 BY 128: scale checked first (amendment)
  NUM(fix_by_f32, 0, s(-129));
  NUM(fix_by_f32, F1, 0x80000000u);
  NUM(fix_by_f32, F1, 0x7fffffffu);
  NUM(fix_by_f32, F1, 0x100u);
  OK(fix_by_f32, 0, s(-128), -1, 0, "zf");
  OK(fix_by_f32, 0, 127, -1, 0, "zf");
  OK(fix_by_f32, 0x30000000u, 61, -1, 0x40000000u, "f");  // 2^-31 * 2^61: E + s = 157
  NUM(fix_by_f32, 0x30000000u, 62);                       // E + s = 158
  OK(trunc_by_f32, 0xc0400000u, s(-1), -1, s(-1), "nf");  // -1.5 -> -1
  NUM(trunc_by_f32, 0xc0400000u, s(-2));                  // -0.75 (HV-truncneg)
  OK(trunc_by_f32, 0x40400000u, s(-2), -1, 0, "zf");     // +0.75 -> 0
  NUM(trunc_by_f32, 0, 128);                              // scale checked first, operand +0
  NUM(trunc_by_f32, 0, s(-129));
  OK(trunc_by_f32, 0, s(-128), -1, 0, "zf");
  OK(trunc_by_f32, 0x4effffffu, s(-31), -1, 0, "zf");     // just below 1
  OK(trunc_by_f32, 0x4f000000u, s(-31), -1, 1, "f");      // 2^31 * 2^-31
  OK(trunc_by_f32, 0x4f000000u, s(-1), -1, 0x40000000u, "f");
  NUM(trunc_by_f32, 0x4f000000u, 0);
  NUM(trunc_by_f32, F1, 128);
  NUM(trunc_by_f32, F1, s(-129));
  // ---- FLOAT: exact value truncated toward zero to binary32
  OK(float_i32, 0, 0x777u, -1, 0, "zf");
  OK(float_i32, 1, 0, -1, F1, "f");
  OK(float_i32, 0xffffffffu, 0, -1, Fm1, "nf");
  OK(float_i32, 2, 0, -1, F2, "f");
  OK(float_i32, 0x7fffffffu, 0, -1, 0x4effffffu, "f");       // not 2^31
  OK(float_i32, 0x80000000u, 0, -1, 0xcf000000u, "nf");       // -2^31 exact
  OK(float_i32, 0x80000001u, 0, -1, 0xceffffffu, "nf");       // toward zero
  OK(float_i32, 0x01000003u, 0, -1, 0x4b800001u, "f");        // DOMAIN_V8 example
  OK(float_i32, 0x01000001u, 0, -1, 0x4b800000u, "f");        // 16777217 -> 16777216
  OK(float_i32, 0xfefffffdu, 0, -1, 0xcb800001u, "nf");       // -16777219
  OK(float_i32, 0x00ffffffu, 0, -1, 0x4b7fffffu, "f");        // 24 bits: exact
  OK(float_i32, 0x0000ffffu, 0, -1, 0x477fff00u, "f");
  OK(float_by_i32, 1, s(-126), -1, 0x00800000u, "f");
  NUM(float_by_i32, 1, s(-127));
  OK(float_by_i32, 1, 127, -1, 0x7f000000u, "f");
  NUM(float_by_i32, 2, 127);                                  // 2^128
  OK(float_by_i32, 0x7fffffffu, 96, -1, 0x7effffffu, "f");
  OK(float_by_i32, 0x7fffffffu, 97, -1, 0x7f7fffffu, "f");    // truncated to max finite
  NUM(float_by_i32, 0x7fffffffu, 98);
  OK(float_by_i32, 0xffffffffu, s(-126), -1, 0x80800000u, "nf");  // -2^-126
  OK(float_by_i32, 0x80000000u, s(-128), -1, 0x8f000000u, "nf");  // -2^31 * 2^-128 = -2^-97
  NUM(float_by_i32, 0x80000000u, s(-157));                        // value in range, scale not
  OK(float_by_i32, 0, s(-128), -1, 0, "zf");
  OK(float_by_i32, 0, 127, -1, 0, "zf");
  NUM(float_by_i32, 0, 128);                                  // FLOAT 0 BY 128 (amendment)
  NUM(float_by_i32, 0, s(-129));
  NUM(float_by_i32, 1, 0x80000000u);
  NUM(float_by_i32, 0xffffffffu, s(-128));                    // -2^-128
  OK(float_by_i32, 0x40000000u, s(-128), -1, 0x0e800000u, "f");  // 2^30 * 2^-128 = 2^-98
  OK(float_by_i32, 3, s(-1), -1, 0x3fc00000u, "f");
  OK(float_by_i32, 0x01000003u, s(-24), -1, 0x3f800001u, "f");

  // ---- aliasing: rn = rx, rn = ry, rx = ry
  {
    Machine m = sentinel_machine();
    m.r[2] = 10; m.r[4] = 3;
    MT_ERR(exec_fp(m, ins3(Op::sub_i32, 2, 2, 4), 1u << 2, __LINE__), Error::ok);
    MT_CHECK(m.r[2] == 7u && m.r[4] == 3u);
    MT_ERR(exec_fp(m, ins3(Op::sub_i32, 4, 2, 4), 1u << 4, __LINE__), Error::ok);
    MT_CHECK(m.r[4] == 4u && m.r[2] == 7u);
    MT_ERR(exec_fp(m, ins3(Op::sub_i32, 6, 4, 4), 1u << 6, __LINE__), Error::ok);
    MT_CHECK(m.r[6] == 0u && m.status.az && m.status.ac);
    m.r[8] = 0x40200000u;  // 2.5
    m.r[9] = 1;
    MT_ERR(exec_fp(m, ins3(Op::fix_by_f32, 9, 8, 9), 1u << 9, __LINE__), Error::ok);  // 2.5 * 2 = 5
    MT_CHECK(m.r[9] == 5u);
    MT_ERR(exec_fp(m, ins3(Op::float_by_i32, 9, 9, 9), 1u << 9, __LINE__), Error::ok);  // 5 * 2^5 = 160
    MT_CHECK(m.r[9] == 0x43200000u);
    m.r[10] = 0xbf800000u;
    MT_ERR(exec_fp(m, ins3(Op::abs_f32, 10, 10, 0), 1u << 10, __LINE__), Error::ok);
    MT_CHECK(m.r[10] == F1 && m.status.as && m.status.af);
    m.r[11] = 0xffffffffu;
    MT_ERR(exec_fp(m, ins3(Op::min_i32, 11, 11, 11), 1u << 11, __LINE__), Error::ok);
    MT_CHECK(m.r[11] == 0xffffffffu && m.status.an);
    m.r[12] = 0x80000000u;
    const Machine before = m;
    MT_ERR(exec_fp(m, ins3(Op::clip_i32, 12, 1, 12), 1u << 12, __LINE__), Error::unsupported_number);
    MT_CHECK(m == before);
  }

  // ---- DOMAIN_V8 §1 clarification (main a0a6dfe): execute() ignores unused
  // register fields (COMP's rn, ry of the one-operand ops); a used field > 15
  // is bad_register.
  {
    Machine m = sentinel_machine();
    m.r[1] = 5; m.r[2] = 3;
    const std::uint32_t r3 = m.r[3];
    MT_ERR(exec_fp(m, ins3(Op::comp_i32, 3, 1, 2), 0u, __LINE__), Error::ok);  // rn = 3 ignored
    MT_CHECK(m.r[3] == r3 && !m.status.az && !m.status.an);
    MT_ERR(exec_fp(m, ins3(Op::comp_i32, 99, 2, 1), 0u, __LINE__), Error::ok);
    MT_CHECK(m.status.an);
    MT_ERR(exec_fp(m, ins3(Op::not_i32, 4, 1, 17), 1u << 4, __LINE__), Error::ok);  // ry = 17 ignored
    MT_CHECK(m.r[4] == ~5u && m.status.an);
    for (Op o : {Op::pass_i32, Op::not_i32, Op::abs_f32, Op::neg_f32, Op::fix_f32, Op::trunc_f32, Op::float_i32}) {
      Machine k = sentinel_machine();
      k.r[1] = F1;
      MT_ERR(exec_fp(k, ins3(o, 4, 1, 17 + static_cast<unsigned>(o)), 1u << 4, __LINE__), Error::ok);
      Machine k2 = sentinel_machine();
      k2.r[1] = F1;
      MT_ERR(exec_atomic(k2, ins3(o, 4, 1, 0), __LINE__), Error::ok);
      MT_CHECK(k == k2);
      MT_ERR(exec_atomic(k, ins3(o, 16, 1, 0), __LINE__), Error::bad_register);  // used rn
      MT_ERR(exec_atomic(k, ins3(o, 4, 17, 0), __LINE__), Error::bad_register);  // used rx
    }
    MT_ERR(exec_atomic(m, ins3(Op::comp_i32, 3, 16, 2), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, ins3(Op::comp_i32, 3, 1, 16), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, ins3(Op::fix_by_f32, 4, 1, 16), __LINE__), Error::bad_register);  // BY: ry used
    MT_ERR(exec_atomic(m, ins3(Op::sub_i32, 16, 1, 2), __LINE__), Error::bad_register);
  }

  // ---- IF c on the new ops; a false condition performs no domain check
  {
    Machine m = sentinel_machine();
    m.status = Status{};
    m.status.az = true;  // EQ true, NE false
    m.r[1] = 0x80000000u;
    m.r[2] = 5;
    const Machine before = m;
    MT_ERR(exec_atomic(m, ins3(Op::clip_i32, 3, 1, 2, Cond::ne), __LINE__), Error::ok);
    MT_CHECK(m == before);
    MT_ERR(exec_atomic(m, ins3(Op::clip_i32, 3, 1, 2, Cond::eq), __LINE__), Error::unsupported_number);
    MT_CHECK(m == before);
    MT_ERR(exec_atomic(m, ins3(Op::neg_f32, 3, 1, 0, Cond::ne), __LINE__), Error::ok);  // r1 = -0, not N0
    MT_CHECK(m == before);
    MT_ERR(exec_atomic(m, ins3(Op::neg_f32, 3, 1, 0, Cond::eq), __LINE__), Error::unsupported_number);
    MT_ERR(exec_atomic(m, ins3(Op::xor_i32, 3, 1, 2, Cond::eq), __LINE__), Error::ok);
    MT_CHECK(m.r[3] == 0x80000005u && m.status.an && !m.status.az);
    // az && an: LT/GE/LE/GT unsupported_state, even for an out-of-domain op
    m = before;
    m.status.an = true;
    const Machine b2 = m;
    for (Cond c : {Cond::lt, Cond::ge, Cond::le, Cond::gt}) {
      MT_ERR(exec_atomic(m, ins3(Op::clip_i32, 3, 1, 2, c), __LINE__), Error::unsupported_state);
      MT_ERR(exec_atomic(m, ins3(Op::and_i32, 3, 1, 2, c), __LINE__), Error::unsupported_state);
    }
    MT_CHECK(m == b2);
  }

  // ---- DOMAIN_V8 §5: after a fixed overflow (av = 1, af = 0) LT/GE/LE/GT are
  // unsupported_state; EQ/NE/TRUE still work. A float op then clears it.
  {
    Machine m = sentinel_machine();
    m.r[1] = 0x80000000u;
    m.r[2] = 1;
    MT_ERR(exec_atomic(m, ins3(Op::sub_i32, 3, 1, 2), __LINE__), Error::ok);
    MT_CHECK(m.status.av && !m.status.af && m.status.aos && m.r[3] == 0x7fffffffu);
    const Machine b = m;
    for (Cond c : {Cond::lt, Cond::ge, Cond::le, Cond::gt})
      MT_ERR(exec_atomic(m, ins3(Op::pass_i32, 4, 1, 0, c), __LINE__), Error::unsupported_state);
    MT_CHECK(m == b);
    MT_ERR(exec_atomic(m, ins3(Op::pass_i32, 4, 1, 0, Cond::ne), __LINE__), Error::ok);
    MT_CHECK(m.r[4] == 0x80000000u && !m.status.av && m.status.aos);
    MT_ERR(exec_atomic(m, ins3(Op::add_ci_i32, 3, 1, 1), __LINE__), Error::ok);  // overflow again, AC = 0 in
    MT_CHECK(m.status.av && m.status.ac && m.r[3] == 0u);
    MT_ERR(exec_atomic(m, ins3(Op::float_i32, 5, 2, 0), __LINE__), Error::ok);
    MT_CHECK(m.status.af && !m.status.av && m.r[5] == F1);
    MT_ERR(exec_atomic(m, ins3(Op::pass_i32, 4, 2, 0, Cond::gt), __LINE__), Error::ok);  // an = 0, az = 0
    MT_CHECK(m.r[4] == 1u);
    // AC chain: add_ci reads the AC of the previous op
    m.r[6] = 0xffffffffu; m.r[7] = 1; m.r[8] = 0;
    MT_ERR(exec_atomic(m, ins3(Op::add_i32, 9, 6, 7), __LINE__), Error::ok);     // carry out
    MT_ERR(exec_atomic(m, ins3(Op::add_ci_i32, 10, 8, 8), __LINE__), Error::ok);  // 0 + 0 + 1
    MT_CHECK(m.r[9] == 0u && m.r[10] == 1u && !m.status.ac);
    MT_ERR(exec_atomic(m, ins3(Op::sub_ci_i32, 11, 8, 8), __LINE__), Error::ok);  // 0 - 0 + 0 - 1
    MT_CHECK(m.r[11] == 0xffffffffu && !m.status.ac && m.status.an);
  }
  std::printf("%u status/value cases\n", cases);
  return finish("machine.v8.alu");
}
