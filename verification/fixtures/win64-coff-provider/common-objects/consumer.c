/* SPDX-License-Identifier: MIT */
extern unsigned extra[4];
unsigned cao_pfn(unsigned a,unsigned b) { extra[3]+=9; return a+b+extra[3]; }
