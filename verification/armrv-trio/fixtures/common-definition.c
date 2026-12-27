// SPDX-License-Identifier: MIT
/* Real Clang -fcommon tentative definition, and explicit strong/weak variants. */
#ifndef COMMON_WORDS
#define COMMON_WORDS 4
#endif
#ifndef COMMON_ALIGN
#define COMMON_ALIGN 64
#endif
#if defined(COMMON_READONLY)
const unsigned provider_zero[COMMON_WORDS] __attribute__((aligned(COMMON_ALIGN))) = {1};
#elif defined(COMMON_FUNCTION)
unsigned provider_zero(void) { return 1; }
#elif defined(COMMON_STRONG)
unsigned provider_zero[COMMON_WORDS] __attribute__((aligned(COMMON_ALIGN))) = {1};
#elif defined(COMMON_WEAK)
unsigned provider_zero[COMMON_WORDS] __attribute__((weak,aligned(COMMON_ALIGN))) = {9};
#else
unsigned provider_zero[COMMON_WORDS] __attribute__((aligned(COMMON_ALIGN)));
#endif
