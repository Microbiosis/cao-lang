// SPDX-License-Identifier: MIT
/* Development reference. The distribution is reconstructed from Cao source.
   Same fixed PE import ABI as the existing Win64 Cao compiler. */
typedef unsigned char B;
typedef unsigned int U;
typedef unsigned long long Q;
typedef unsigned short W;
#define MS __attribute__((ms_abi))
#define API(addr,ret,...) (*(ret (MS **)(__VA_ARGS__))(addr))
#define CAO_WIN_FRAME_NO_ENTRY
#include "win64-coff-frame.reference.h"
static U u16(const B *p){return p[0]|((U)p[1]<<8);}
static U u32(const B *p){return u16(p)|(u16(p+2)<<16);}
static int eq(const B *a,const B *b,U n){for(U i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int match(const W *p,const char *s){while(*s&&*p==(B)*s){p++;s++;}return !*p&&!*s;}
static int within(U at,U n,U len){return at<=len&&n<=len-at;}
static int valid(const B *p,U n){
 if(n<0x800||u16(p)!=0x5a4d||u32(p+0x3c)!=0x80||
    u32(p+0x80)!=0x4550||u16(p+0x84)!=0x8664||u16(p+0x86)!=2||
    u16(p+0x94)!=240||u16(p+0x98)!=0x20b||u32(p+0xa8)!=0x2000||
    u32(p+0xb0)!=0x400000||u32(p+0xb4)||u32(p+0xb8)!=0x1000||
    u32(p+0xbc)!=0x200||u32(p+0xd4)!=0x200)return 0;
 /* Exact two-section layout used by this SDK's native console helpers.
    Never execute the candidate to validate it. Check both raw extents. */
 const B *id=p+0x188,*tx=p+0x1b0;
 if(!eq(id,(const B*)".idata\0\0",8)||!eq(tx,(const B*)".text\0\0\0",8)||
    u32(id+12)!=0x1000||u32(id+16)!=0x400||u32(id+20)!=0x200||
    u32(tx+12)!=0x2000||u32(tx+20)!=0x600||u32(tx+36)!=0x60000020||
    u32(id+36)!=0xc0000040)return 0;
 U raw=u32(tx+16),virt=u32(tx+8);
 if(!virt||raw!=((virt+511ull)&~511ull)||u32(p+0x9c)!=raw||!within(0x600,raw,n)||0x600+raw!=n)return 0;
 Q mapped=(0x2000ull+virt+0xfff)&~0xfffull;
 return mapped<0x80000000ull&&u32(p+0xd0)==mapped;
}
/* Match complete UTF-8 opcodes across physical read boundaries,
 * preserving only the at-most-five-byte unfinished token and scalar
 * state. Output grows with actual decoded bytes; no source snapshot
 * or fixed expansion budget. Do not publish until full EOF validation. */
static B*decode(Q input,U *size){
 static const B *const op[]={(const B*)"草·",(const B*)"草艹",(const B*)"曹·",(const B*)"操·",(const B*)"曹草",(const B*)"操草",(const B*)"·艹"};
 static const U len[]={5,6,5,5,6,6,5};
 static const int delta[]={1,-1,10,-10,16,-16};
 U left=0,used=0,current=0,pending=0,cap=4096;
 B*src=frame_alloc(65536),*out=frame_alloc(cap);
 if(!src||!out)return 0;
 for(;;){
  U got=0,want=65536-left;
  if(!API(0x401088,int,Q,void*,U,U*,void*)(input,src+left,want,&got,0)||got>want)return 0;
  U n=left+got,pos=0;
  while(pos<n){
   B c=src[pos];if(c==' '||c=='\r'||c=='\n'||c=='\t'){pos++;continue;}
   if(got&&n-pos<6)break;
   /* The first UTF-8 bytes identify the sole possible opcode;
      one exact comparison still checks all bytes. */
   if(n-pos<5)return 0;
   const B*t=src+pos;U k;
   if(c==0xc2)k=6;
   else if(c==0xe8)k=t[3]==0xc2?0:1;
   else if(c==0xe6)k=t[1]==0x9b?(t[3]==0xc2?2:4):(t[3]==0xc2?3:5);
   else return 0;
   if(!within(pos,len[k],n)||!eq(t,op[k],len[k]))return 0;
   pos+=len[k];pending=k!=6;
   if(pending)current=(current+delta[k])&255;
   else{
    if(used==cap){
     /* The existing signed PE image model, not an input quota. */
     if(cap==0x7fffffffu)return 0;
     U next=cap>0x7fffffffu-cap?0x7fffffffu:cap*2;
     B*q=frame_alloc(next);if(!q)return 0;
     frame_copy(q,out,used);out=q;cap=next;
    }
    out[used++]=(B)current;
   }
  }
  if(!got){if(pos!=n||pending||!valid(out,used))return 0;*size=used;return out;}
  left=n-pos;for(U j=0;j<left;j++)src[j]=src[pos+j];
 }
}
__attribute__((used,noinline)) static int rebuild_entry(void){
 W *line=API(0x4010b0,W*,void)();
 int argc=0;
 W **argv=API(0x401110,W**,W*,int*)(line,&argc);
 if(!argv||argc!=4||!match(argv[1],"--emit-native"))return 1;
 Q input=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(argv[2],0x80000000u,1,0,3,0x80,0);
 if(input==~0ull)return 1;
 U n=0;B*mem=decode(input,&n);
 if(!API(0x4010c0,int,Q)(input)||!mem)return 1;
 /* CREATE_NEW after complete validation, so invalid and occupied inputs
    never produce or overwrite a destination. Remove our own failed write. */
 Q output=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(argv[3],0x40000000u,0,0,1,0x80,0);
 if(output==~0ull)return 1;
 U at=0;
 while(at<n){
  U got=0,want=n-at;if(want>65536)want=65536;
  if(!API(0x401090,int,Q,const void*,U,U*,void*)(output,mem+at,want,&got,0)||!got||got>want)break;
  at+=got;
 }
 int closed=API(0x4010c0,int,Q)(output);
 if(at!=n||!closed){API(0x4010c8,int,const W*)(argv[3]);return 1;}
 return 0;
}
__asm__(".section .text.entry,\"ax\"\n.globl _start\n_start:\nand $-16,%rsp\ncall rebuild_entry\nsub $32,%rsp\nmov %eax,%ecx\ncall *0x4010a8\nud2\n");
