/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check exact determinants from independent integer oracle, including aliases.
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
extern const B test_vectors[];
static U get32(const B *p){return (U)p[0]|((U)p[1]<<8)|((U)p[2]<<16)|((U)p[3]<<24);}
ENTRY {
    const B *p=test_vectors;
    while(get32(p)!=0xffffffffu){
        U len=get32(p),status=get32(p+4);const B *req=p+8,*want=req+len;
        B in[132],out[144];
        for(U mode=0;mode<9;mode++){
            for(U i=0;i<len;i++)in[i]=req[i];
            for(U i=0;i<144;i++)out[i]=0xa5;
            U alias=mode==2||mode==3,delta=mode==3;
            if(alias)for(U i=0;i<len;i++)out[i]=req[i];
            U cap=mode==1?8:9,gotlen=len;
            Q expected=status?status:mode==1?8:mode==4?2:((Q)9<<32);
            if(mode==5){gotlen--;expected=2;}
            if(mode==6){in[0]=0xff;expected=5;}
            if(mode==7){in[1]=0;expected=3;}
            if(mode==8)expected=2;
            Q got=cao_number_linalg(38,mode==8?(const B*)0:alias?out:in,gotlen,mode==4?(B*)0:out+delta,cap);
            if(got!=expected)EXIT(91);
            for(U i=0;i<144;i++){
                B v=got==((Q)9<<32)&&i>=delta&&i<delta+9?want[i-delta]:alias&&i<len?req[i]:0xa5;
                if(out[i]!=v)EXIT(92);
            }
        }
        p=want+9;
    }
    EXIT(0);
}
