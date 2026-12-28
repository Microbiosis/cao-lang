/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check every left operand, all u8 right operands and eight wide boundaries.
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
    B in[10],out[8];
    /* 65,536 u8 pairs and 524,288 wide pairs per signedness per method. */
    for(U domain=0;domain<3;domain++){
        U tag=domain==0?0x15:domain==1?0x16:0x18;
        U bytes=domain==0?4:5, left_count=domain==0?256:65536;
        U right_count=domain==0?256:8;
        for(U lhs=0;lhs<left_count;lhs++)for(U c=0;c<right_count;c++){
            U rhs=c;
            if(domain){
                switch(c){
                case 0:rhs=0;break;
                case 1:rhs=1;break;
                case 2:rhs=32767;break;
                case 3:rhs=32768;break;
                case 4:rhs=65535;break;
                case 5:rhs=lhs;break;
                case 6:rhs=(lhs+1)&65535;break;
                default:rhs=(lhs-1)&65535;break;
                }
            }
            in[0]=in[bytes]=(B)tag;
            in[1]=in[2]=in[bytes+1]=in[bytes+2]=1;
            in[3]=(B)lhs;in[bytes+3]=(B)rhs;
            if(domain){in[4]=(B)(lhs>>8);in[bytes+4]=(B)(rhs>>8);}
            int x=(int)lhs,y=(int)rhs;
            if(domain==2){if(lhs>=32768)x-=65536;if(rhs>=32768)y-=65536;}
            for(U subtract=0;subtract<2;subtract++){
                int want=subtract?x-y:x+y;
                U signed_result=domain==2||(!domain&&subtract);
                U expected_tag=signed_result?0x18:0x16;
                int low=signed_result?-32768:0, high=signed_result?32767:65535;
                U error=(want<low||want>high);
                for(U j=0;j<8;j++)out[j]=0xa5;
                Q result=cao_number_linalg(42+subtract,in,2*bytes,out,5);
                if(result!=(error?6ull:5ull<<32))EXIT(97);
                for(U j=0;j<8;j++){
                    B expected=0xa5;
                    if(!error){
                        if(j==0)expected=(B)expected_tag;
                        if(j==1||j==2)expected=1;
                        if(j==3)expected=(B)want;
                        if(j==4)expected=(B)((U)want>>8);
                    }
                    if(out[j]!=expected)EXIT(98);
                }
            }
        }
    }
    EXIT(0);
}
