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
    B in[149],out[24],want[24];
    for(U domain=0;domain<3;domain++){
        U tag=domain==0?0x15:domain==1?0x16:0x18,vt=domain==0?0x11:domain==1?0x12:0x13;
        U width=domain==0?1:2,count=domain==0?256:65536;
        for(U m=1;m<=8;m++)for(U v=0;v<count;v++){
            U k=9-m,off=3+width*m*k,size=2+2*m,bad=0;
            in[0]=(B)tag;in[1]=(B)m;in[2]=(B)k;in[off]=(B)vt;in[off+1]=(B)k;
            for(U j=0;j<k;j++){
                U y=j%3==0?count-1:j%3==1?1:0;
                U at=off+2+width*j;in[at]=(B)y;
                if(width==2)in[at+1]=(B)(y>>8);
            }
            for(U i=0;i<24;i++)want[i]=0xa5;
            want[0]=domain==2?0x13:0x12;want[1]=(B)m;
            for(U i=0;i<m;i++){
                long long total=0;
                for(U j=0;j<k;j++){
                    U x=(i+j)&1?count-1-v:v,y=j%3==0?count-1:j%3==1?1:0;
                    U at=3+width*(i*k+j);in[at]=(B)x;
                    if(width==2)in[at+1]=(B)(x>>8);
                    long long a=domain==2&&x>=32768?(int)x-65536:(int)x;
                    long long b=domain==2&&y>=32768?(int)y-65536:(int)y;
                    total+=a*b;
                }
                if(domain==2?(total<-32768||total>32767):(total<0||total>65535))bad=6;
                want[2+2*i]=(B)total;want[3+2*i]=(B)((Q)total>>8);
            }
            for(U attempt=0;attempt<2;attempt++){
                for(U i=0;i<24;i++)out[i]=0xa5;
                Q got=cao_number_linalg(47,in,off+2+width*k,out,size-attempt);
                Q expected=bad?bad:attempt?8:(Q)size<<32;
                if(got!=expected)EXIT(95);
                for(U i=0;i<24;i++)if(out[i]!=(expected==(Q)size<<32?want[i]:0xa5))EXIT(96);
            }
        }
    }
    /* Compose actual typed outputs; the second call writes the following
       record directly, and matvec consumes both without conversion. */
    volatile B a[14],b[8];
    a[0]=0x15;a[1]=2;a[2]=2;a[3]=255;a[4]=2;a[5]=3;a[6]=4;
    a[7]=0x15;a[8]=2;a[9]=2;a[10]=1;a[11]=6;a[12]=7;a[13]=8;
    b[0]=0x11;b[1]=2;b[2]=1;b[3]=2;b[4]=0x11;b[5]=2;b[6]=3;b[7]=4;
    if(cao_number_linalg(42,(const B *)a,14,in,11)!=(11ull<<32))EXIT(97);
    if(cao_number_linalg(34,(const B *)b,8,in+11,6)!=(6ull<<32))EXIT(97);
    if(cao_number_linalg(47,in,17,out,6)!=(6ull<<32))EXIT(98);
    if(out[0]!=0x12||out[1]!=2||out[2]!=48||out[3]!=4||out[4]!=112||out[5]!=0)EXIT(98);
    for(U i=0;i<6;i++)in[i]=out[i];
    if(cao_number_linalg(35,in+0,6,out,3)!=2)EXIT(98);
    for(U i=0;i<6;i++)in[6+i]=in[i];
    /* Dot of the vector with itself overflows the narrow u16 result. */
    if(cao_number_linalg(35,in,12,out,3)!=6)EXIT(99);
    EXIT(0);
}
