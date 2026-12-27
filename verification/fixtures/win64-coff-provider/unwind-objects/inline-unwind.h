// SPDX-License-Identifier: MIT
extern "C" unsigned twist(unsigned);
inline __declspec(noinline) unsigned shared_frame(unsigned a) { return twist(a)+1; }
