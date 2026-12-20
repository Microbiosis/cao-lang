// SPDX-License-Identifier: MIT
#ifdef TEST_WEAK_UNDEFINED
extern int first_cao(int) __attribute__((weak));
#else
extern int first_cao(int);
#endif
extern int second_cao(int);
#ifdef TEST_DEFAULT
extern int cao_choice(int);
#define choice_v1 cao_choice
#else
extern int choice_v1(int);
__asm__(".symver choice_v1,cao_choice@CAO_1");
#endif
extern volatile int external_value;
#ifdef WIDE
extern int fourth_cao(int);
extern int fifth_cao(int);
extern int sixth_cao(int);
extern int seventh_cao(int);
#endif
#ifdef TOO_WIDE
extern int eighth_cao(int);
#endif
extern volatile int mutable_initial, mutable_zero;
int cao_external_bias(int argument) {
    if (mutable_initial - mutable_zero != 7) return 12345;
    ++mutable_initial;
    ++mutable_zero;
    int saved = external_value;
    external_value = saved + 1;
    if (external_value != saved + 1) return 12346;
    external_value = saved;
    int out = choice_v1(second_cao(first_cao(argument))) + saved;
#ifdef WIDE
    out = seventh_cao(sixth_cao(fifth_cao(fourth_cao(out))));
#endif
#ifdef TOO_WIDE
    out = eighth_cao(out);
#endif
    return out;
}
