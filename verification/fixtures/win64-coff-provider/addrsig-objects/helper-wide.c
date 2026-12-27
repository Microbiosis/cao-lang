// SPDX-License-Identifier: MIT
extern unsigned counter, zero;
extern unsigned *wide_ptr;
unsigned *counter_ptr = &counter;
unsigned combine_arguments(unsigned a, unsigned b) {
    return a + b + ++*counter_ptr + ++zero + *wide_ptr;
}
