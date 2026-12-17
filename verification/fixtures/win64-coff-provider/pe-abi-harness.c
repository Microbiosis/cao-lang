/* SPDX-License-Identifier: MIT
 * Linux-only harness for the fixed-import fixture PE files, not Windows.
 * Never point this executable at an untrusted PE.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#define MS __attribute__((ms_abi))
static MS intptr_t handles(int32_t n){return n==-10?0:1;}
static MS int rd(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=read((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}
static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}
static MS void *alloc(void *p,size_t n,uint32_t type,uint32_t prot){(void)type;(void)prot;p=mmap(p,n,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);return p==MAP_FAILED?NULL:p;}
static MS void done(unsigned code){_exit(code);}
static uint32_t u32(unsigned char *p){uint32_t v;memcpy(&v,p,4);return v;}
int main(int argc,char **argv){
 if(argc!=2)return 110;
 FILE*f=fopen(argv[1],"rb"); if(!f)return 111;
 unsigned char*b=malloc(2097152);size_t n=fread(b,1,2097152,f);fclose(f);
 if(n<0x600||u32(b+0x3c)!=0x80||u32(b+0x80)!=0x4550)return 112;
 unsigned char*m=mmap((void*)0x400000,0x200000,7,MAP_FIXED_NOREPLACE|MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(m==MAP_FAILED)return 113;
 for(unsigned off=0x188;off<=0x1b0;off+=40){
   uint32_t va=u32(b+off+12),size=u32(b+off+16),src=u32(b+off+20);
   if(src>n||size>n-src||va>0x200000||size>0x200000-va)return 114;
   memcpy(m+va,b+src,size);
 }
 void *stubs[]={handles,rd,wr,alloc,NULL,done};
 memcpy(m+0x1080,stubs,sizeof stubs);
 ((void(MS *)(void))(m+u32(b+0xa8)))();
 return 115;
}
