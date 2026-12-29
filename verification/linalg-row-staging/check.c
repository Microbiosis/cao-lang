/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check every valid matrix and matrix-vector shape with deterministic varied inputs.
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
static U rnd(U *state){*state=*state*1664525u+1013904223u;return *state;}
static long long value(U kind,U seed,U i,U *state){
    U r=rnd(state);
    if(seed==0)return 0;
    if(seed<=3)return (int)(r%7)-(kind==2?3:0);
    if(seed==4)return kind==0?255:kind==1?65535:(i&1?32767:-32768);
    if(seed==5)return kind==2?(i&1?-32768:32767):1;
    if(seed==6)return kind==2?(i&1?-1:1):1;
    U x=kind==0?r&255:r&65535;
    return kind==2&&x>=32768?(int)x-65536:(int)x;
}
static void write(B *p,U w,long long x){p[0]=(B)x;if(w==2)p[1]=(B)((Q)x>>8);}
ENTRY {
    B input[270],out[270],want[270];long long a[64],b[64];
    Q result;
    for(U kind=0;kind<3;kind++){
      U tag=kind==0?0x15:kind==1?0x16:0x18,vt=kind==0?0x11:kind==1?0x12:0x13,w=kind==0?1:2;
      for(U vec=0;vec<2;vec++)
      for(U m=1;m<=8;m++)for(U k=1;k<=8;k++)for(U n=1;n<=(vec?1:8);n++)
      for(U seed=0;seed<13;seed++){
        U state=1+seed*31337+kind*50019+m*6781+n*89+k*211,header=vec?2:3,off=3+w*m*k,size=header+2*m*n,len=off+header+w*k*n;
        input[0]=(B)tag;input[1]=(B)m;input[2]=(B)k;
        for(U i=0;i<m*k;i++){a[i]=kind==2&&seed==12?-32768:value(kind,seed,i,&state);write(input+3+w*i,w,a[i]);}
        input[off]=(B)(vec?vt:tag);input[off+1]=(B)k;if(!vec)input[off+2]=(B)n;
        for(U j=0;j<k*n;j++){b[j]=kind==2&&seed==12?(j/n<k/2?32767:-32767):value(kind,seed,j,&state);write(input+off+header+w*j,w,b[j]);}
        U bad=0;
        for(U i=0;i<270;i++)want[i]=0xa5;
        want[0]=(B)(vec?(kind==2?0x13:0x12):(kind==2?0x18:0x16));want[1]=(B)m;if(!vec)want[2]=(B)n;
        for(U i=0;i<m;i++)for(U j=0;j<n;j++){
          long long sum=0;for(U l=0;l<k;l++)sum+=a[i*k+l]*b[l*n+j];
          if(kind==2?(sum< -32768||sum>32767):(sum<0||sum>65535))bad=6;
          write(want+header+2*(i*n+j),2,sum);
        }
        for(U mode=0;mode<3;mode++){
          for(U i=0;i<270;i++)out[i]=0xa5;
          if(mode==2)for(U i=0;i<len;i++)out[i]=input[i];
          Q expected=bad?bad:mode==1?8:(Q)size<<32;
          result=cao_number_linalg(vec?47:10,mode==2?out:input,len,out,size-(mode==1));
          if(result!=expected)EXIT(95);
          for(U i=0;i<270;i++){
            B v=(result==(Q)size<<32&&i<size)?want[i]:mode==2&&i<len?input[i]:0xa5;
            if(out[i]!=v)EXIT(96);
          }
        }
      }
    }
    EXIT(0);
}
