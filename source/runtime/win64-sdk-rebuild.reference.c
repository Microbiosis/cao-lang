// SPDX-License-Identifier: MIT
/* Development reference. The distribution is reconstructed from Cao source.
   Same fixed PE import ABI as the existing Win64 Cao compiler. */
typedef unsigned char B;
typedef unsigned int U;
typedef unsigned long long Q;
typedef unsigned short W;
#define MS __attribute__((ms_abi))
#define API(addr,ret,...) (*(ret (MS **)(__VA_ARGS__))(addr))
#define LIMIT (2u*1024u*1024u)
#define MAXPE 65535u
static U u16(const B *p){return p[0]|((U)p[1]<<8);}
static U u32(const B *p){return u16(p)|(u16(p+2)<<16);}
static int eq(const B *a,const B *b,U n){for(U i=0;i<n;i++)if(a[i]!=b[i])return 0;return 1;}
static int match(const W *p,const char *s){while(*s&&*p==(B)*s){p++;s++;}return !*p&&!*s;}
static int within(U at,U n,U len){return at<=len&&n<=len-at;}
static int valid(const B *p,U n){
 if(n<0x800||n>MAXPE||u16(p)!=0x5a4d||u32(p+0x3c)!=0x80||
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
 if(!virt||virt>raw||(raw&511)||!within(0x600,raw,n)||0x600+raw!=n)return 0;
 return u32(p+0xd0)==((0x2000+virt+0xfff)&~0xfffu);
}
static int decode(const B *src,U n,B *out,U *size){
 static const B *const op[]={(const B*)"草·",(const B*)"草艹",(const B*)"曹·",(const B*)"操·",(const B*)"曹草",(const B*)"操草",(const B*)"·艹"};
 static const U len[]={5,6,5,5,6,6,5};
 static const int delta[]={1,-1,10,-10,16,-16};
 U pos=0,used=0,current=0,pending=0;
 while(pos<n){
  B c=src[pos];if(c==' '||c=='\r'||c=='\n'||c=='\t'){pos++;continue;}
  U k=0;while(k<7&&(!within(pos,len[k],n)||!eq(src+pos,op[k],len[k])))k++;
  if(k==7)return 0;
  pos+=len[k];pending=k!=6;
  if(pending)current=(current+delta[k])&255;
  else{if(used==MAXPE)return 0;out[used++]=(B)current;}
 }
 if(pending||!valid(out,used))return 0;
 *size=used;return 1;
}
__attribute__((used,noinline)) static int rebuild_entry(void){
 W *line=API(0x4010b0,W*,void)();
 int argc=0;
 W **argv=API(0x401110,W**,W*,int*)(line,&argc);
 if(!argv||argc!=4||!match(argv[1],"--emit-native"))return 1;
 Q input=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(argv[2],0x80000000u,1,0,3,0x80,0);
 if(input==~0ull)return 1;
 B *mem=API(0x401098,B*,void*,Q,U,U)(0,LIMIT+1+MAXPE,0x3000,4);
 U used=0,n=0,good=0;
 if(mem){
  while(used<=LIMIT){
   U got=0;
   if(!API(0x401088,int,Q,void*,U,U*,void*)(input,mem+used,LIMIT+1-used,&got,0))break;
   if(!got){good=decode(mem,used,mem+LIMIT+1,&n);break;}
   if(got>LIMIT+1-used)break;
   used+=got;
  }
 }
 if(!API(0x4010c0,int,Q)(input)||!good)return 1;
 /* CREATE_NEW after complete validation, so invalid and occupied inputs
    never produce or overwrite a destination. Remove our own failed write. */
 Q output=API(0x4010b8,Q,const W*,U,U,void*,U,U,void*)(argv[3],0x40000000u,0,0,1,0x80,0);
 if(output==~0ull)return 1;
 U at=0;
 while(at<n){
  U got=0;
  if(!API(0x401090,int,Q,const void*,U,U*,void*)(output,mem+LIMIT+1+at,n-at,&got,0)||!got||got>n-at)break;
  at+=got;
 }
 int closed=API(0x4010c0,int,Q)(output);
 if(at!=n||!closed){API(0x4010c8,int,const W*)(argv[3]);return 1;}
 return 0;
}
__asm__(".section .text.entry,\"ax\"\n.globl _start\n_start:\nand $-16,%rsp\ncall rebuild_entry\nsub $32,%rsp\nmov %eax,%ecx\ncall *0x4010a8\nud2\n");
