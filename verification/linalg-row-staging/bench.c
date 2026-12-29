/* SPDX-License-Identifier: MIT
 * Linux x86-64 native ABI timing harness; no production implementation included. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <string.h>
extern uint64_t cao_number_linalg(unsigned,const unsigned char*,unsigned,unsigned char*,unsigned);
static double elapsed(struct timespec a,struct timespec b){return (b.tv_sec-a.tv_sec)*1e9+(b.tv_nsec-a.tv_nsec);}
int main(int argc,char**argv){
unsigned m=atoi(argv[1]),k=atoi(argv[2]),n=atoi(argv[3]),tag=atoi(argv[4]),vec=atoi(argv[5]),count=atoi(argv[6]),w=tag==21?1:2;
unsigned char in[270]={0},out[132],expected[132];
unsigned pos=0;in[pos++]=tag;in[pos++]=m;in[pos++]=k;
for(unsigned i=0;i<m*k;i++){in[pos++]=(i%3)+1;if(w==2)in[pos++]=0;}
in[pos++]=vec?(tag==24?19:tag-4):tag;in[pos++]=k;if(!vec)in[pos++]=n;
for(unsigned i=0;i<k*n;i++){in[pos++]=(i%5)+1;if(w==2)in[pos++]=0;}
uint64_t expect=cao_number_linalg(vec?47:10,in,pos,expected,sizeof(expected));
if((uint32_t)expect||expect>>32>sizeof(out))return 5;
struct timespec a,b,ca,cb;volatile uint64_t sum=0;
clock_gettime(CLOCK_MONOTONIC,&a);clock_gettime(CLOCK_THREAD_CPUTIME_ID,&ca);
for(unsigned t=0;t<count;t++){uint64_t v=cao_number_linalg(vec?47:10,in,pos,out,sizeof(out));sum+=v+out[3];}
clock_gettime(CLOCK_THREAD_CPUTIME_ID,&cb);clock_gettime(CLOCK_MONOTONIC,&b);
if(memcmp(out,expected,expect>>32))return 6;
printf("%.3f %.3f %llu\n",elapsed(ca,cb)/count,elapsed(a,b)/count,(unsigned long long)sum);
}
