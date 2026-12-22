// SPDX-License-Identifier: MIT
// Development reference for the native workspace's file-digest CLI.
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#include <stdint.h>
#if !defined(CAO_TARGET_REPLAY) && !defined(__x86_64__)
#error Linux AMD64, ARM64 or RISC-V64 target required
#endif
static const uint32_t K[64]={
0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
static uint32_t rr(uint32_t x,unsigned n){return (x>>n)|(x<<(32-n));}

static void block(uint32_t h[8],const unsigned char p[64]) {
    uint32_t w[64];
    for(unsigned i=0;i<16;i++) {
        uint32_t v=0;
        for(unsigned j=0;j<4;j++)v=(v<<8)|p[i*4+j];
        w[i]=v;
    }
    for(unsigned i=16;i<64;i++) {
        uint32_t x=w[i-15],y=w[i-2];
        w[i]=w[i-16]+(rr(x,7)^rr(x,18)^(x>>3))+w[i-7]+(rr(y,17)^rr(y,19)^(y>>10));
    }
    uint32_t a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
    for(unsigned i=0;i<64;i++) {
        uint32_t t=z+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+K[i]+w[i];
        uint32_t s=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));
        z=g;g=f;f=e;e=d+t;d=c;c=b;b=a;a=t+s;
    }
    h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;
}
__attribute__((used,noinline)) static long digest_entry(long argc,char **argv) {
    if(argc!=3||!eq(argv[1],"sha256")||argv[2][0]!='/')return 1;
    int fd=regular(AT_FDCWD,argv[2]);
    if(fd<0)return 1;
    unsigned char *p=(unsigned char*)bytes;
    uint32_t h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    uint64_t total=0;
    int n;
    for(;;) {
        n=f_read(fd,p,sizeof bytes);
        if(n<0||(uint64_t)n>(UINT64_MAX/8)-total){S(close,fd,0,0);return 1;}
        total+=(unsigned)n;
        for(int i=0;i+64<=n;i+=64)block(h,p+i);
        if(n<(int)sizeof bytes)break;
    }
    if(S(close,fd,0,0)<0)return 1;
    unsigned char tail[64];
    unsigned rem=(unsigned)n%64;
    for(unsigned i=0;i<rem;i++)tail[i]=p[n-rem+i];
    tail[rem++]=0x80;
    for(unsigned i=rem;i<64;i++)tail[i]=0;
    if(rem>56) {
        block(h,tail);
        for(unsigned i=0;i<56;i++)tail[i]=0;
    }
    for(unsigned i=0;i<8;i++)tail[63-i]=(unsigned char)((total*8)>>(i*8));
    block(h,tail);
    const char *digit="0123456789abcdef";
    char out[65];
    for(unsigned i=0;i<64;i++)out[i]=digit[(h[i/8]>>(28-4*(i%8)))&15];
    out[64]='\n';
    return write_full(1,out,sizeof out)?0:1;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl digest_entry\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall digest_entry\nli a7,93\necall\n");
#elif defined(__x86_64__)
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall digest_entry\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
#endif
