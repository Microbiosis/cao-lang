// SPDX-License-Identifier: MIT
// Development reference. The distributed executable is emitted by Cao.
typedef unsigned long U;
typedef unsigned int W;
typedef unsigned short H;
typedef unsigned char B;
typedef struct {W type, flags; U off, va, pa, fs, ms, align;} P;
static long call(long n,long a,long b,long c,long d,long e,long f){
  register long r10 __asm__("r10")=d,r8 __asm__("r8")=e,r9 __asm__("r9")=f;
  long ret;
  __asm__ volatile("syscall":"=a"(ret):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");
  return ret;
}
static const char interp[]="/lib64/ld-linux-x86-64.so.2";
static const B mark[]={15,11,67,65,79,45,68,89,78,45,73,77,80,79,82,84,45,49};
static void bytes(B*d,const B*s,U len){while(len--)*d++=*s++;}
static int match(const B*a,const B*b,U len){while(len--) if(*a++!=*b++) return 0;return 1;}
static int name(const char*s){
  U i=0;
  while(s[i]) {
    unsigned c=(B)s[i];
    if(i>=63||!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||(i&&(c=='.'||c=='-'))))return 0;
    ++i;
  }
  return (int)i;
}
static U page(U x){return (x+4095)&~4095UL;}
static void ph(P*p,W t,W f,U off,U va,U sz,U al){*p=(P){t,f,off,va,va,sz,sz,al};}
static int emit(const char *src,const char *lib,const char *sym){
  const U lim=0x400000;
  int ll=name(lib),sl=name(sym); if(!ll||!sl)return 1;
  long p=call(9,0,lim+0x4000,3,34,-1,0);
  if(p<0)return 1;
  B*b=(B*)p; long fd=call(2,(long)src,0x80800,0,0,0,0);
  if(fd<0)return 1;
  U size=0;
  while(size<lim){
    long n=call(0,fd,(long)(b+size),lim-size,0,0,0);
    if(n==-4)continue;
    if(n<0)return 1;
    if(!n)break;
    size+=(U)n;
  }
  call(3,fd,0,0,0,0,0);
  if(size<4096||size==lim||!match(b,(const B*)"\177ELF\002\001\001",7)||*(W*)(b+16)!=0x003e0002||*(U*)(b+32)!=64||*(U*)(b+40)||*(H*)(b+52)!=64||*(H*)(b+54)!=56)return 1;
  H count=*(H*)(b+56);
  if(count<2||count>5)return 1;
  P*tab=(P*)(b+64);
  U rx=0,maxva=0;
  for(U i=0;i<count;i++){
    P k=tab[i];
    if(k.type==0x6474e551){if(k.flags!=6) return 1;continue;}
    if(k.type!=1||k.flags<4||k.flags>6||k.align!=4096||k.off>size||k.fs>size-k.off||k.ms<k.fs||k.va<0x400000||k.va>=0x400000+lim||k.ms>lim||k.va>0x400000+lim-k.ms||(k.va&4095)!=(k.off&4095))return 1;
    if(k.flags==5){if(i||k.va!=0x400000||k.off||k.fs<4096)return 1;rx=k.fs;}
    if(k.va+k.ms>maxva)maxva=k.va+k.ms;
  }
  if(!rx||*(U*)(b+24)<0x401000||*(U*)(b+24)>=0x400000+rx)return 1;
  for(U i=64+count*56;i<64+(count+5)*56;i++)if(b[i])return 1;
  U where=0;
  for(U i=4096;i+sizeof mark<=rx;i++){
    if(!match(b+i,mark,sizeof mark))continue;
    if(where)return 1;
    where=i;
  }
  if(!where)return 1;
  U ro=page(size), rw=ro+4096, rva=page(maxva), wva=rva+4096;
  if(rw+4096>lim+0x4000)return 1;
  // PHDR must precede LOAD in the table.
  for(U i=count;i>0;i--)tab[i+1]=tab[i-1];
  ph(&tab[0],6,4,64,0x400040,(count+5)*56,8);
  ph(&tab[1],3,4,ro,rva,sizeof interp,1);
  ph(&tab[count+2],1,4,ro,rva,0x136,4096);
  ph(&tab[count+3],1,6,rw,wva,0xc8,4096);
  ph(&tab[count+4],2,6,rw,wva,160,8);
  *(H*)(b+56)=count+5;
  bytes(b+ro,(const B*)interp,sizeof interp);
  bytes(b+ro+0x41,(const B*)lib,ll);
  bytes(b+ro+0x81,(const B*)sym,sl);
  W *hash=(W*)(b+ro+0xc0);
  hash[0]=hash[1]=hash[2]=1;hash[1]=2;
  *(W*)(b+ro+0xf8)=65;b[ro+0xfc]=0x12;
  U*rela=(U*)(b+ro+0x110);rela[0]=wva+0xc0;rela[1]=(1UL<<32)|6;
  U *dyn=(U*)(b+rw);
  U fields[]={1,1,5,rva+0x40,10,129,6,rva+0xe0,11,24,4,rva+0xc0,7,rva+0x110,8,24,9,24,0,0};
  for(U i=0;i<sizeof fields/8;i++)dyn[i]=fields[i];
  b[where]=0xff;b[where+1]=0x25;
  *(W*)(b+where+2)=(W)(wva+0xc0-(0x400000+where+6));
  U len=rw+0xc8;
  while(len){long n=call(1,1,(long)b,len,0,0,0);if(n==-4)continue;if(n<=0)return 1;len-=(U)n;b+=n;}
  return 0;
}
__attribute__((used)) void start(U*sp){
  const char*const*v=(const char*const*)(sp+1);
  long status=*sp==4?emit(v[1],v[2],v[3]):1;
  call(60,status,0,0,0,0,0);__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start\n ud2\n");
