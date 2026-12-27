/* SPDX-License-Identifier: MIT */
unsigned shared[1];
unsigned small(void) { shared[0]+=5; return shared[0]; }
