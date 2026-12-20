// SPDX-License-Identifier: MIT
// Development reference for the matching ARM64/RISC-V64 Cao byte emitters.
// Linux generic 64-bit read/write/exit ABI; bounded CDP1 backtracking.
#if !defined(__aarch64__) && !defined(__riscv)
#error "requires Linux AArch64 or RISC-V"
#endif
static long syscall3(long n, long a, long b, long c) {
#if defined(__aarch64__)
    register long nr __asm__("x8")=n, r0 __asm__("x0")=a, r1 __asm__("x1")=b, r2 __asm__("x2")=c;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2):"memory","cc");
#else
    register long nr __asm__("a7")=n, r0 __asm__("a0")=a, r1 __asm__("a1")=b, r2 __asm__("a2")=c;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2):"memory");
#endif
    return r0;
}
typedef unsigned u32;
static unsigned char frame[2177],receipt[17];
static u32 slots[16],masks[32][16],edges[32],roots,uses,n,m;
static unsigned steps=100000;
static u32 read_le(const unsigned char *p,unsigned width){
    u32 v=0;for(unsigned i=0;i<width;i++)v|=(u32)p[i]<<(i*8);return v;
}
// Recursive depth <=16. Each branch recomputes its active requirements.
static int search(void){
    if(!--steps)return 3;
    u32 active=roots, chosen=0, allowed[16];
    for(unsigned s=0;s<n;s++)allowed[s]=slots[s];
    for(unsigned s=0;s<n;s++){
        unsigned i=receipt[1+s];if(i==255)continue;
        chosen|=1u<<s;active|=edges[i];
        for(unsigned t=0;t<n;t++)if(edges[i]&(1u<<t))allowed[t]&=masks[i][t];
    }
    for(unsigned s=0;s<n;s++){
        unsigned i=receipt[1+s];
        if(i!=255&&!(allowed[s]&(1u<<i)))return 2;
        if((active&(1u<<s))&&!allowed[s])return 2;
    }
    u32 pending=active&~chosen;
    if(!pending){
        if(uses&~active)return 2;
        // Strip all nodes whose dependencies have already been removed.
        while(active){
            u32 leaves=0;
            for(unsigned s=0;s<n;s++)if((active&(1u<<s))&&!(edges[receipt[1+s]]&active))leaves|=1u<<s;
            if(!leaves)return 2;
            active&=~leaves;
        }
        return 0;
    }
    unsigned s=0;while(!(pending&(1u<<s)))s++;
    for(unsigned i=0;i<m;i++)if(allowed[s]&(1u<<i)){
        receipt[s+1]=i;
        int rc=search();
        if(rc!=2)return rc;
    }
    receipt[s+1]=255;
    return 2;
}
__attribute__((used,noinline)) static long entry(void){
    unsigned count=0;
    while(count<sizeof frame){
        long k=syscall3(63,0,(long)(frame+count),sizeof frame-count);
        if(k==-4)continue;
        if(k<0)return 1;
        if(!k)break;
        count+=k;
    }
    if(count<10||read_le(frame,4)!=0x31504443)return 1;
    n=frame[4];m=frame[5];
    if(!n||n>16||!m||m>32||count!=10+m*(3+4*n))return 1;
    u32 scope=(1u<<n)-1;
    roots=read_le(frame+6,2);uses=read_le(frame+8,2);
    if(!roots||((roots|uses)&~scope))return 1;
    for(unsigned i=0;i<m;i++){
        unsigned s=frame[10+i*(3+4*n)];
        if(s>=n)return 1;
        slots[s]|=1u<<i;
    }
    for(unsigned i=0;i<m;i++){
        const unsigned char *p=frame+10+i*(3+4*n);
        edges[i]=read_le(p+1,2);
        if(edges[i]&~scope)return 1;
        for(unsigned s=0;s<n;s++){
            u32 mask=read_le(p+3+4*s,4);
            if(mask&~((edges[i]&(1u<<s))?slots[s]:0))return 1;
            masks[i][s]=mask;
        }
    }
    for(unsigned s=0;s<n;s++)receipt[s+1]=255;
    int rc=search();
    if(rc)return rc;
    receipt[0]=0xa7;
    for(unsigned i=0;i<n+1;){
        long k=syscall3(64,1,(long)(receipt+i),n+1-i);
        if(k==-4)continue;
        if(k<=0)return 1;
        i+=k;
    }
    return 0;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nbl entry\nmov x8,#93\nsvc #0\n");
#else
__asm__(".text\n.globl _start\n_start:\ncall entry\nli a7,93\necall\n");
#endif
