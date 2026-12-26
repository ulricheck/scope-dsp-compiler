// machine.product: fixture rows from fixtures/gain.json plus hand-computed exact
// products. Expected bit patterns below are derived by hand (see NOTES.md), not
// by host floating point.
#include "check.hpp"

#include <cctype>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

namespace {

using lab::Error;

// Extract every quoted 8-hex-digit string after "rows" in file order.
std::vector<std::uint32_t> fixture_words(const std::string& text) {
  std::vector<std::uint32_t> out;
  std::size_t pos = text.find("\"rows\"");
  if (pos == std::string::npos) return out;
  pos += 5;  // closing quote of "rows"
  for (;;) {
    const std::size_t open = text.find('"', pos + 1);
    if (open == std::string::npos) break;
    const std::size_t close = text.find('"', open + 1);
    if (close == std::string::npos) break;
    const std::string tok = text.substr(open + 1, close - open - 1);
    pos = close;
    bool hex = tok.size() == 8;
    for (char c : tok) hex = hex && std::isxdigit(static_cast<unsigned char>(c)) != 0;
    if (hex) out.push_back(static_cast<std::uint32_t>(std::stoul(tok, nullptr, 16)));
  }
  return out;
}

void ok(std::uint32_t x, std::uint32_t y, std::uint32_t z, unsigned line) {
  // Distinct registers, and also both operand orders.
  mt::expect_mul(x, y, Error::ok, z, 3, 7, 11, line);
  mt::expect_mul(y, x, Error::ok, z, 15, 0, 9, line);
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    std::fprintf(stderr, "usage: machine_product_test <fixtures/gain.json>\n");
    return EXIT_FAILURE;
  }
  std::ifstream in(argv[1], std::ios::binary);
  if (!in) {
    std::fprintf(stderr, "cannot open %s\n", argv[1]);
    return EXIT_FAILURE;
  }
  std::stringstream ss;
  ss << in.rdbuf();
  const std::string text = ss.str();
  MT_CHECK(text.find("\"lab.gain.v1\"") != std::string::npos);
  const std::vector<std::uint32_t> w = fixture_words(text);
  MT_CHECK(w.size() == 15);  // five rows x (x, gain, expected)
  for (std::size_t i = 0; i + 2 < w.size(); i += 3) {
    mt::expect_mul(w[i], w[i + 1], Error::ok, w[i + 2], 2, 0, 1, __LINE__);
  }

  // Simple exact products with varied signs.
  ok(0x3f800000u, 0x3f800000u, 0x3f800000u, __LINE__);  // 1 * 1 = 1
  ok(0x40000000u, 0x40400000u, 0x40c00000u, __LINE__);  // 2 * 3 = 6
  ok(0xc0000000u, 0x40400000u, 0xc0c00000u, __LINE__);  // -2 * 3 = -6
  ok(0xc0000000u, 0xc0400000u, 0x40c00000u, __LINE__);  // -2 * -3 = 6
  ok(0x40400000u, 0x40400000u, 0x41100000u, __LINE__);  // 3 * 3 = 9
  ok(0x3fc00000u, 0x3fc00000u, 0x40100000u, __LINE__);  // 1.5 * 1.5 = 2.25 (48-bit carry)
  ok(0x3fc00000u, 0xbfa00000u, 0xbff00000u, __LINE__);  // 1.5 * -1.25 = -1.875
  ok(0x447a0000u, 0x3a800000u, 0x3f7a0000u, __LINE__);  // 1000 * 2^-10 = 0.9765625
  ok(0x4b000001u, 0x3f800000u, 0x4b000001u, __LINE__);  // (2^23+1) * 1
  ok(0x3f800800u, 0x3f801000u, 0x3f801801u, __LINE__);  // (1+2^-12)(1+2^-11) = 1+2^-11+2^-12+2^-23
  ok(0x3ffff000u, 0x3ffff000u, 0x407fe001u, __LINE__);  // (2-2^-11)^2 = 4-2^-9+2^-22
  ok(0x3fffffffu, 0x3f800000u, 0x3fffffffu, __LINE__);  // (2-2^-23) * 1
  ok(0x3fffffffu, 0x40000000u, 0x407fffffu, __LINE__);  // (2-2^-23) * 2
  // Exponent boundaries.
  ok(0x20000000u, 0x20000000u, 0x00800000u, __LINE__);  // 2^-63 * 2^-63 = 2^-126 (min normal)
  ok(0x00800000u, 0x3f800000u, 0x00800000u, __LINE__);  // min normal * 1
  ok(0x80800000u, 0x3f800000u, 0x80800000u, __LINE__);  // -min normal * 1
  ok(0x00ffffffu, 0x3f800000u, 0x00ffffffu, __LINE__);  // largest significand at min exponent
  ok(0x01000000u, 0x3f000000u, 0x00800000u, __LINE__);  // 2^-125 * 0.5 = 2^-126
  ok(0x7f7fffffu, 0x3f800000u, 0x7f7fffffu, __LINE__);  // max normal * 1
  ok(0x7f7fffffu, 0xbf800000u, 0xff7fffffu, __LINE__);  // max normal * -1
  ok(0x5f7fffffu, 0x5f800000u, 0x7f7fffffu, __LINE__);  // (2-2^-23)2^63 * 2^64 = max normal
  ok(0x7e800000u, 0x40000000u, 0x7f000000u, __LINE__);  // 2^126 * 2 = 2^127
  ok(0x3fc00000u, 0x7f000000u, 0x7f400000u, __LINE__);  // 1.5 * 2^127 = 1.5*2^127
  ok(0x7f000000u, 0x00800000u, 0x40000000u, __LINE__);  // 2^127 * 2^-126 = 2
  // Zero cases in the domain.
  ok(0x00000000u, 0x3f800000u, 0x00000000u, __LINE__);  // +0 * 1
  ok(0x00000000u, 0x7f7fffffu, 0x00000000u, __LINE__);  // +0 * max normal
  ok(0x00000000u, 0x00800000u, 0x00000000u, __LINE__);  // +0 * min normal
  mt::expect_mul(0, 0, Error::ok, 0, 4, 5, 6, __LINE__);  // +0 * +0

  return mt::finish("machine.product");
}
