// SPDX-License-Identifier: MIT
extern unsigned counter, zero;
extern unsigned twist(unsigned);
unsigned *counter_ptr = &counter;
__declspec(noinline) unsigned stage(unsigned a, unsigned b) {
    volatile unsigned scratch[80];
    scratch[a & 63] = a + b;
    scratch[79] = ++*counter_ptr;
    return twist(scratch[a & 63]) + scratch[79];
}
unsigned combine_arguments(unsigned a, unsigned b) {
    return stage(a,b) + ++zero;
}
