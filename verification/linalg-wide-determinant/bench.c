/* SPDX-License-Identifier: MIT */
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <time.h>
extern uint64_t cao_number_linalg(unsigned,const unsigned char*,unsigned,unsigned char*,unsigned);
int main(int argc,char **argv){
 if(argc!=4)return 2;
 unsigned method=atoi(argv[1]),n=atoi(argv[2]),count=atoi(argv[3]),len=3+2*n*n;
 unsigned char input[262]={0},out[16];input[0]=0x18;input[1]=input[2]=n;
 for(unsigned i=0;i<n*n;i++){unsigned v=(i/n==i%n)?7:2;input[3+i*2]=v;}
 if(method==46){for(unsigned i=0;i<len;i++)input[len+i]=input[i];len*=2;}
 struct timespec a,b;uint64_t acc=0;
 clock_gettime(CLOCK_THREAD_CPUTIME_ID,&a);
 for(unsigned i=0;i<count;i++){uint64_t r=cao_number_linalg(method,input,len,out,9);if(r!=((uint64_t)9<<32))return 3;acc+=out[1];}
 clock_gettime(CLOCK_THREAD_CPUTIME_ID,&b);
 printf("%.9f %llu\n",(b.tv_sec-a.tv_sec)+(b.tv_nsec-a.tv_nsec)*1e-9,(unsigned long long)acc);
}
