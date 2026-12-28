/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check every scalar value paired with extrema across eight rectangular/square shapes.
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
    B in[262],out[13];
    for(U domain=0;domain<3;domain++){
        U tag=domain==0?0x15:domain==1?0x16:0x18;
        U width=domain==0?1:2,count=domain==0?256:65536;
        for(U n=1;n<=8;n++)for(U v=0;v<count;v++){
            U m=n,k=9-n,off=3+width*m*k;
            in[0]=in[off]=(B)tag;in[1]=in[off+1]=(B)m;in[2]=in[off+2]=(B)k;
            long long total=0;
            for(U i=0;i<m*k;i++){
                U x=(i&1)?count-1-v:v;
                U y=domain==2?(i%3==0?32768:32767):(i%3==0?count-1:1);
                U at=3+width*i,bt=off+at;
                in[at]=(B)x;in[bt]=(B)y;
                if(width==2){in[at+1]=(B)(x>>8);in[bt+1]=(B)(y>>8);}
                long long sx=(domain==2&&x>=32768)?(int)x-65536:(int)x;
                long long sy=(domain==2&&y>=32768)?(int)y-65536:(int)y;
                total+=sx*sy;
            }
            for(U attempt=0;attempt<2;attempt++){
                for(U i=0;i<13;i++)out[i]=0xa5;
                Q result=cao_number_linalg(46,in,off*2,out,9-attempt);
                if(result!=(attempt?8ull:9ull<<32))EXIT(95);
                for(U i=0;i<13;i++){
                    B expected=0xa5;
                    if(!attempt){
                        if(i==0)expected=10;
                        else if(i<=8)expected=(B)((Q)total>>(8*(i-1)));
                    }
                    if(out[i]!=expected)EXIT(96);
                }
            }
        }
    }
    EXIT(0);
}
