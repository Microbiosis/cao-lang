/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check every u16 value with mixed extrema across vector lengths 1–8.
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

    for(U n=1;n<=8;n++)for(U v=0;v<65536;v++){
        U x[8],y[8],off=2+2*n;
        in[0]=in[off]=0x12;in[1]=in[off+1]=(B)n;
        for(U i=0;i<n;i++){
            x[i]=(i&1)?65535-v:v;
            y[i]=(i%3==0)?65535:(i%3==1?0:32769);
            store(in+2+2*i,x[i],2);store(in+off+2+2*i,y[i],2);
        }
        for(U m=0;m<(n==3?4u:3u);m++){
            U method=m==0?34:m==1?35:m==2?36:4,size=2+4*n,status=0;
            for(U i=0;i<40;i++)want[i]=0xa5;
            if(method==35){
                long long total=0;
                for(U i=0;i<n;i++)total+=(long long)x[i]*y[i];
                size=3;want[0]=2;store(want+1,(U)total,2);
                if(total>65535)status=6;
            }else{
                want[0]=0x14;want[1]=(B)n;
                for(U i=0;i<n;i++){
                    long long z;
                    if(method==4){
                        U j=(i+1)%3,k=(i+2)%3;
                        z=(long long)x[j]*y[k]-(long long)x[k]*y[j];
                        if(z<(-2147483647ll-1)||z>2147483647ll)status=6;
                    }else z=method==34?(long long)x[i]+y[i]:(long long)x[i]-y[i];
                    store(want+2+4*i,(U)z,4);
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
    /* Pass the original returned bytes, not a re-encoded vector. */
    volatile B req[10];
    req[0]=0x11;req[1]=3;req[2]=255;req[3]=1;req[4]=2;
    req[5]=0x11;req[6]=3;req[7]=255;req[8]=2;req[9]=5;
    if(cao_number_linalg(34,(const B *)req,10,in,8)!=(8ull<<32))EXIT(97);
    req[2]=1;req[3]=2;req[4]=3;req[7]=3;req[8]=3;req[9]=3;
    if(cao_number_linalg(34,(const B *)req,10,in+8,8)!=(8ull<<32))EXIT(97);
    for(U m=0;m<4;m++){
        U size=m==1?3:14;
        U method=m==0?34:m==1?35:m==2?36:4;
        Q got=cao_number_linalg(method,in,16,out,40);
        if(got!=(Q)size<<32)EXIT(98);
        if(m==1){if(out[0]!=2||out[1]!=49||out[2]!=8)EXIT(99);}
        else{
            if(out[0]!=0x14||out[1]!=3)EXIT(99);
            /* Keep COFF independent oracle single-section; decode each result. */
            U x=(U)out[2]|((U)out[3]<<8)|((U)out[4]<<16)|((U)out[5]<<24);
            U y=(U)out[6]|((U)out[7]<<8)|((U)out[8]<<16)|((U)out[9]<<24);
            U z=(U)out[10]|((U)out[11]<<8)|((U)out[12]<<16)|((U)out[13]<<24);
            if(m==0){if(x!=514||y!=8||z!=13)EXIT(99);}
            else if(m==2){if(x!=506||y!=(U)-2||z!=1)EXIT(99);}
            else if(x!=(U)-17||y!=(U)-3032||z!=2538)EXIT(99);
        }
    }
    EXIT(0);
}
