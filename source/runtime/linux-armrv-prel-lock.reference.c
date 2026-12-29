// SPDX-License-Identifier: MIT
/* Development reference for the target-native Cao machine-code emitter. */
typedef unsigned U;
typedef unsigned char B;
typedef unsigned long long Q;
static const U K[64]={
0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
static U rr(U x,U n){return (x>>n)|(x<<(32-n));}
/* CBL3 has an independent U32 source length, including values whose
   SHA padding extends beyond U32. Other bounded lock profiles use their
   original 32-bit loop indices. */
#ifdef CAO_WIDE_CBL3_SHA
typedef Q ShaIndex;
#else
typedef U ShaIndex;
#endif
static void hexsha(const B *p,U n,B out[64]){
 U h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
 ShaIndex end=((ShaIndex)n+72)&~(ShaIndex)63;
 for(ShaIndex pos=0;pos<end;pos+=64){
  U w[64];
  for(U i=0;i<16;++i){U v=0;for(U j=0;j<4;++j){ShaIndex k=pos+i*4+j;B c=k<n?p[k]:k==n?128:k>=end-8?(B)(((Q)n*8)>>((end-1-k)*8)):0;v=(v<<8)|c;}w[i]=v;}
  for(U i=16;i<64;++i){U x=w[i-15],y=w[i-2];w[i]=w[i-16]+(rr(x,7)^rr(x,18)^(x>>3))+w[i-7]+(rr(y,17)^rr(y,19)^(y>>10));}
  U a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
  for(U i=0;i<64;++i){U t=z+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+K[i]+w[i];
   U s=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));z=g;g=f;f=e;e=d+t;d=c;c=b;b=a;a=t+s;}
  h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;
 }
 const B *digit=(const B*)"0123456789abcdef";
 for(U i=0;i<64;++i)out[i]=digit[(h[i/8]>>(28-4*(i%8)))&15];
}

#define MAX_OBJECT 1048576
/* AArch64 and RV64 use matching generic Linux syscall numbers. */
static long sc(long n,long a,long b,long c,long d,long e,long f) {
#if defined(__aarch64__)
 register long a0 asm("x0")=a,a1 asm("x1")=b,a2 asm("x2")=c,a3 asm("x3")=d,a4 asm("x4")=e,a5 asm("x5")=f, nr asm("x8")=n;
 __asm__ volatile("svc 0":"+r"(a0):"r"(a1),"r"(a2),"r"(a3),"r"(a4),"r"(a5),"r"(nr):"memory");
#elif defined(__riscv) && __riscv_xlen == 64
 register long a0 asm("a0")=a,a1 asm("a1")=b,a2 asm("a2")=c,a3 asm("a3")=d,a4 asm("a4")=e,a5 asm("a5")=f, nr asm("a7")=n;
 __asm__ volatile("ecall":"+r"(a0):"r"(a1),"r"(a2),"r"(a3),"r"(a4),"r"(a5),"r"(nr):"memory");
#else
#error unsupported target
#endif
 return a0;
}
static long io(long n,long fd,const B *p,U size) {
 long r; do { r=sc(n,fd,(long)p,size,0,0,0); } while(r==-4); return r;
}
static int read_exact(B *p,U n) {
 while(n){long r=io(63,0,p,n);if(r<=0)return 1; p+=r;n-=(U)r;}
 return 0;
}
static U read32(const B *p){return (U)p[0]|(U)p[1]<<8|(U)p[2]<<16|(U)p[3]<<24;}
static int write_exact(const B *p,U n){
 while(n){long w=io(64,1,p,n);if(w<=0)return 1;p+=w;n-=(U)w;}
 return 0;
}
static void write32(B *p,U x){for(U i=0;i<4;i++)p[i]=(B)(x>>(8*i));}
static int acceptable(const B *p,U n,U machine){
 return n>=64&&read32(p)==0x464c457f&&p[4]==2&&p[5]==1&&p[6]==1
  &&p[16]==1&&p[17]==0&&p[18]==machine&&p[19]==0&&read32(p+20)==1;
}
static long author(U machine){
 long m=sc(222,0,MAX_OBJECT+1,3,0x22,-1,0);
 if(m<0)return 1;
 B *p=(B*)m; U n=0;
 while(n<=MAX_OBJECT){long z=io(63,0,p+n,MAX_OBJECT+1-n);if(z<0)return 1;if(!z)break;n+=(U)z;}
 if(n>MAX_OBJECT||!acceptable(p,n,machine))return 1;
 B frame[76];
 write32(frame,0x314c5043);write32(frame+4,machine);write32(frame+8,n);
 hexsha(p,n,frame+12);
 return write_exact(frame,76)||write_exact(p,n)?1:2;
}
long locked_ingress(const long *sp){
#if defined(__aarch64__)
 const U machine=183;
#else
 const U machine=243;
#endif
 if(*sp==2){
  const B *v=(const B*)sp[2], *k=(const B*)"--author";
  for(;*k&&*v==*k;v++,k++){}
  return *k||*v?1:author(machine);
 }
 if(*sp!=1)return 1;
 B header[76], actual[64], tail;
 if(read_exact(header,sizeof header)||read32(header)!=0x314c5043)return 1;
 U n=read32(header+8);
 if(read32(header+4)!=machine||n<64||n>MAX_OBJECT)return 1;
 long m=sc(222,0,n,3,0x22,-1,0);
 if(m<0)return 1;
 B *p=(B*)m;
 if(read_exact(p,n)||io(63,0,&tail,1)!=0)return 1;
 /* Hash the one immutable-in-practice private snapshot before the same
    bytes, not a reopened path, are staged and kernel-sealed. */
 hexsha(p,n,actual);
 U diff=0;for(U i=0;i<64;i++)diff|=actual[i]^header[12+i];
 if(diff||!acceptable(p,n,machine))return 1;
 long fd=sc(279,(long)"cao-locked-object",3,0,0,0,0);
 if(fd<3)return 1;
 for(U i=0;i<n;){long w=io(64,fd,p+i,n-i);if(w<=0)return 1;i+=(U)w;}
 if(sc(25,fd,1033,15,0,0,0)||sc(62,fd,0,0,0,0,0)||sc(24,fd,0,0,0,0,0))return 1;
 if(sc(57,fd,0,0,0,0,0)||sc(215,m,n,0,0,0,0))return 1;
 return 0;
}
