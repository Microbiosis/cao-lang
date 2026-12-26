extern unsigned counter, zero;
unsigned *counter_ptr = &counter;
unsigned combine_arguments(unsigned a, unsigned b) {
    return a + b + ++*counter_ptr + ++zero;
}
