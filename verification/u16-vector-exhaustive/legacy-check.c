/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check previous u8/i16 vector semantics after the common-path refactor.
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

static void store(B *p,U x,U width){for(U j=0;j<width;j++)p[j]=(B)(x>>(j*8));}

ENTRY {
    B in[36],out[40],want[40];
    for(U domain=0;domain<2;domain++)for(U n=1;n<=8;n++)for(U v=0;v<(domain?65536u:256u);v++){
        long long x[8],y[8]; U w=domain?2:1,count=domain?65536:256,off=2+w*n;
        in[0]=in[off]=(B)(domain?0x13:0x11);in[1]=in[off+1]=(B)n;
        for(U i=0;i<n;i++){
            U a=(i&1)?count-1-v:v,b=(i%3==0)?count/2:(i%3==1?0:count/2-1);
            store(in+2+w*i,a,w);store(in+off+2+w*i,b,w);
            x[i]=domain&&a>=32768?(long long)a-65536:a;
            y[i]=domain&&b>=32768?(long long)b-65536:b;
        }
        for(U m=0;m<(n==3?4u:3u);m++){
            U method=m==0?34:m==1?35:m==2?36:4,ow=domain||method==4?4:2,size=2+ow*n,status=0;
            for(U i=0;i<40;i++)want[i]=0xa5;
            if(method==35){
                long long total=0;for(U i=0;i<n;i++)total+=x[i]*y[i];
                size=3;want[0]=(B)(domain?3:2);store(want+1,(U)total,2);
                if(domain?(total<-32768||total>32767):(total<0||total>65535))status=6;
            }else{
                want[0]=(B)(ow==4?0x14:method==34?0x12:0x13);want[1]=(B)n;
                for(U i=0;i<n;i++){
                    long long z;
                    if(method==4){U j=(i+1)%3,k=(i+2)%3;z=x[j]*y[k]-x[k]*y[j];}
                    else z=method==34?x[i]+y[i]:x[i]-y[i];
                    store(want+2+ow*i,(U)z,ow);
                }
            }
            for(U attempt=0;attempt<2;attempt++){
                for(U i=0;i<40;i++)out[i]=0xa5;
                Q got=cao_number_linalg(method,in,off*2,out,size-attempt);
                Q expected=status?status:attempt?8:(Q)size<<32;
                if(got!=expected)EXIT(95);
                for(U i=0;i<40;i++)if(out[i]!=(expected==(Q)size<<32?want[i]:0xa5))EXIT(96);
            }
        }
    }
    EXIT(0);
}
