/* SPDX-License-Identifier: MIT
 * Independent test-only oracle; no code from the number provider is included.
 * Check all inner-product shapes, tags, capacity, alias and malformed input.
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
    B input[270],out[270],want[9];
    for(U kind=0;kind<3;kind++){
      U tag=kind==0?0x15:kind==1?0x16:0x18,w=kind==0?1:2;
      for(U m=1;m<=8;m++)for(U n=1;n<=8;n++)for(U seed=0;seed<16;seed++){
        U count=m*n,off=3+w*count,len=2*off,state=1+seed*31337+kind*50019+m*6781+n*89;
        long long sum=0;
        input[0]=(B)tag;input[1]=(B)m;input[2]=(B)n;
        input[off]=(B)tag;input[off+1]=(B)m;input[off+2]=(B)n;
        for(U i=0;i<count;i++){
            long long a=value(kind,seed,i,&state),b=value(kind,seed,i+1,&state);
            if(seed==13){a=kind==0?255:kind==1?65535:-32768;b=a;}
            if(seed==14){a=kind==0?255:kind==1?65535:-32768;b=kind==2?32767:a;}
            if(seed==15){a=kind==2?-32768:1;b=kind==2?(i&1?-32768:32767):1;}
            write(input+3+w*i,w,a);write(input+off+3+w*i,w,b);sum+=a*b;
        }
        want[0]=0x0a;for(U i=0;i<8;i++)want[i+1]=(B)((Q)sum>>(8*i));
        // Exact, insufficient, exact alias, partial alias, null output.
        for(U mode=0;mode<5;mode++){
          for(U i=0;i<270;i++)out[i]=0xa5;
          if(mode==2||mode==3)for(U i=0;i<len;i++)out[i]=input[i];
          U delta=mode==3?1:0;
          Q expected=mode==1?8:mode==4?2:(Q)9<<32;
          Q got=cao_number_linalg(46,mode==2||mode==3?out:input,len,mode==4?(B*)0:out+delta,mode==1?8:9);
          if(got!=expected)EXIT(91);
          for(U i=0;i<270;i++){
            B v=(got==(Q)9<<32&&i>=delta&&i<delta+9)?want[i-delta]:(mode==2||mode==3)&&i<len?input[i]:0xa5;
            if(out[i]!=v)EXIT(92);
          }
        }
        for(U mode=0;mode<4;mode++){
          for(U i=0;i<270;i++)out[i]=0xa5;
          U gotlen=len;Q wantstatus=2;
          if(mode==0)gotlen=len-1;
          if(mode==1){input[off]=0xff;wantstatus=5;}
          if(mode==2){input[off+1]=0;wantstatus=3;}
          const B *src=mode==3?(const B*)0:input;
          if(cao_number_linalg(46,src,gotlen,out,0)!=wantstatus)EXIT(93);
          for(U i=0;i<270;i++)if(out[i]!=0xa5)EXIT(94);
          input[off]=(B)tag;input[off+1]=(B)m;
        }
      }
    }
    EXIT(0);
}
