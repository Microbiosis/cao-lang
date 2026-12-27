// SPDX-License-Identifier: MIT
/* Force an address-significance index above 127 without changing COFF bounds. */
#define N(x) unsigned wide_##x = 1;
#define TEN(x) N(x##0) N(x##1) N(x##2) N(x##3) N(x##4) N(x##5) N(x##6) N(x##7) N(x##8) N(x##9)
TEN(a) TEN(b) TEN(c) TEN(d) TEN(e) TEN(f) TEN(g)
TEN(h) TEN(i) TEN(j) TEN(k) TEN(l) TEN(m)
unsigned wide_target=3;
unsigned *wide_ptr=&wide_target;
