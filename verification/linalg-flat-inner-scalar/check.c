/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check every scalar value paired with extrema across eight rectangular shapes.
 */
typedef unsigned char B;
typedef unsigned U;
typedef unsigned long long Q;
extern Q cao_number_linalg(U,const B *,U,B *,U);
#if defined(_WIN32)
#define ENTRY int cao_pfn(void)
#define EXIT(n) return (n)
#else
static __attribute__((noreturn,always_inline)) inline void quit(int n){
#if defined(__x86_64__)
    __asm__ volatile("syscall"::"a"(60),"D"((long)n):"rcx","r11","memory");
#elif defined(__aarch64__)
    register long x0 __asm__("x0")=n;
    register long x8 __asm__("x8")=93;
    __asm__ volatile("svc 0"::"r"(x0),"r"(x8):"memory");
#elif defined(__riscv)
    register long a0 __asm__("a0")=n;
    register long a7 __asm__("a7")=93;
    __asm__ volatile("ecall"::"r"(a0),"r"(a7):"memory");
#endif
    __builtin_unreachable();
}
#if defined(__x86_64__)
#define ENTRY __attribute__((noreturn,force_align_arg_pointer)) void _start(void)
#else
#define ENTRY __attribute__((noreturn)) void _start(void)
#endif
#define EXIT(n) quit(n)
#endif
ENTRY {
    B in[270],out[12],want[9];
    for(U kind=0;kind<3;kind++){
        U tag=kind==0?0x15:kind==1?0x16:0x18,w=kind==0?1:2,domain=kind==0?256:65536;
        for(U m=1;m<=8;m++)for(U v=0;v<domain;v++){
            U n=9-m,count=m*n,off=3+w*count;
            in[0]=(B)tag;in[1]=(B)m;in[2]=(B)n;in[off]=(B)tag;in[off+1]=(B)m;in[off+2]=(B)n;
            long long total=0;
            for(U j=0;j<count;j++){
                U x=j&1?domain-1-v:v,y=j%5==0?domain-1:j%5==1?1:j%5==2?0:j%5==3?domain/2:domain/2-1;
                U a=3+w*j,b=off+3+w*j;in[a]=(B)x;in[b]=(B)y;
                if(w==2){in[a+1]=(B)(x>>8);in[b+1]=(B)(y>>8);}
                long long lhs=kind==2&&x>=32768?(int)x-65536:(int)x;
                long long rhs=kind==2&&y>=32768?(int)y-65536:(int)y;
                total+=lhs*rhs;
            }
            want[0]=0x0a;for(U i=0;i<8;i++)want[i+1]=(B)((Q)total>>(8*i));
            for(U attempt=0;attempt<2;attempt++){
                for(U i=0;i<12;i++)out[i]=0xa5;
                Q expected=attempt?8:(Q)9<<32;
                if(cao_number_linalg(46,in,2*off,out,9-attempt)!=expected)EXIT(95);
                for(U i=0;i<12;i++)if(out[i]!=(attempt||i>=9?0xa5:want[i]))EXIT(96);
            }
        }
    }
    EXIT(0);
}
