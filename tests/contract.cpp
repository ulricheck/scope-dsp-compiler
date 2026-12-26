#include "lab/contract.hpp"
#include <bit>
#include <limits>
static_assert(lab::word48(0xffffffffffffULL) && !lab::word48(1ULL<<48));
static_assert(sizeof(float)==4 && std::numeric_limits<float>::is_iec559);
static_assert(std::bit_cast<unsigned>(0.5f)==0x3f000000);
int main(){lab::State s; for(auto v:s.r) if(v!=0) return 1; return 0;}
