// SPDX-License-Identifier: MIT
// Optional development reference for the native machine-code emitter.
// Not a build input to Cao SDK reconstruction or to the public CLI.
typedef unsigned long U;
static long sc(long n,long a,long b,long c) {
    long out; register long d asm("r10")=0;
    __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(d):"rcx","r11","memory");
    return out;
}
static char t[8][96], dir[64], exe[7][4096], buf[8192];
static const char * const names[]={ "source.cao","source.bind","abi.tsv","abi.lock","provider.caohex","provider.o","identity","digest" };
static const char * const tools[] = {
 "/native-toolchain/experimental/linux-x64/cao-two-object",
 "/native-toolchain/linux-x64/provider-hex",
 "/native-toolchain/linux-x64/elf-object-pack",
 "/native-toolchain/experimental/linux-x64/cao-abi-envelope",
 "/native-toolchain/experimental/linux-x64/cao-sha256",
 "/native-toolchain/experimental/linux-x64/cao-bound-schedule",
 "/native-toolchain/linux-x64"
};
static int join(char*d,U n,const char*a,const char*b) {
 U i=0; for(;a[i];i++){ if(i+1>=n)return 1;d[i]=a[i]; }
 while(*b){if(i+1>=n)return 1;d[i++]=*b++;}d[i]=0;return 0;
}
static int write_all(long fd,const char *b,U n) {
 while(n){long r=sc(1,fd,(long)b,n);if(r==-4)continue;if(r<=0)return 1;b+=r;n-=r;}return 0;
}
static int copy(const char *a,const char*b) {
 long in=sc(2,(long)a,0x80800,0);if(in<0)return 1;
 long out=sc(2,(long)b,0x800c1,0600);int fail=out<0;U total=0;
 while(!fail){long n=sc(0,in,(long)buf,sizeof buf);if(n==-4)continue;if(n<0){fail=1;break;}if(!n)break;
 total+=(U)n;if(total>=sizeof buf||write_all(out,buf,n))fail=1;}
 sc(3,in,0,0);if(out>=0)sc(3,out,0,0);return fail||!total;
}
static int run(const char*file,const char* const *args,const char*in,const char*out) {
 long pid=sc(57,0,0,0);
 if(!pid){
  if(in){long f=sc(2,(long)in,0,0);if(f<0||(f!=0&&sc(33,f,0,0)<0))sc(60,125,0,0);if(f!=0)sc(3,f,0,0);}
  if(out){long f=sc(2,(long)out,0xc1,0600);if(f<0||(f!=1&&sc(33,f,1,0)<0))sc(60,125,0,0);if(f!=1)sc(3,f,0,0);}
  const char* const env[]={"PATH=/nonexistent",0};
  sc(59,(long)file,(long)args,(long)env);sc(60,126,0,0);
 }
 if(pid<0)return 1;
 int status=0;long r;
 do {r=sc(61,pid,(long)&status,0);}while(r==-4);
 return r!=pid||status!=0;
}
static int temp(void){
 const char *prefix="/tmp/cao-bound-two-";const char *hex="0123456789abcdef";
 unsigned char random[16];char *p=dir;while(*prefix)*p++=*prefix++;
 if(sc(318,(long)random,sizeof random,0)!=sizeof random)return 1;
 for(U i=0;i<sizeof random;i++){*p++=hex[random[i]>>4];*p++=hex[random[i]&15];}
 *p=0;if(sc(83,(long)dir,0700,0))return 1;
 for(U i=0;i<8;i++){char suffix[48];if(join(suffix,sizeof suffix,"/",names[i])||join(t[i],sizeof t[i],dir,suffix))return 1;}
 return 0;
}
static int build(const char* const*v,int count){
 const char * const pr[]={exe[0],"--locked",v[2],t[0],t[1],t[2],t[3],v[8],v[9],v[10],v[11],v[12],0};
 const char * const pr3[]={exe[0],"--locked-three",v[2],t[0],t[1],t[2],t[3],v[8],v[9],v[10],v[11],v[12],v[13],v[14],0};
 const char * const pr4[]={exe[0],"--locked-rel-four",v[2],t[0],t[1],t[2],t[3],v[8],v[9],v[10],v[11],v[12],v[13],v[14],v[15],v[16],0};
 const char * const hex[]={exe[1],0},* const pack[]={exe[2],0};
 const char * const abi[]={exe[3],exe[6],t[2],t[6],0};
 const char * const digest[]={exe[4],exe[6],t[2],0};
 // Discard the binary ABI carrier after the identity receipt is produced.
 if (count==4) {
  // A full-width, locked ET_REL goes straight into the native object reader.
  // Do not serialise it through the old 8-bit hex carrier or retry on failure.
  if(run(exe[0],pr4,0,t[5]))return 1;
 } else if(run(exe[0],count==3?pr3:pr,0,t[4])||run(exe[1],hex,t[4],t[7])||run(exe[2],pack,t[7],t[5]))return 1;
 sc(87,(long)t[7],0,0);
 if(run(exe[3],abi,0,t[7]))return 1;
 sc(87,(long)t[7],0,0);
 if(run(exe[4],digest,0,t[7]))return 1;
 // Text intermediate is no longer needed; replace with the merged-object lock.
 sc(87,(long)t[4],0,0);
 const char * const lock[]={exe[4],exe[6],t[5],"--emit-object-lock",t[6],t[7],0};
 if(run(exe[4],lock,0,t[4]))return 1;
 const char * const end[]={exe[5],"--native-bound","--provider-object",v[2],v[3],t[0],t[1],t[2],t[3],t[5],t[4],0};
 return run(exe[5],end,0,0);
}
static int equal(const char*a,const char*b) {
 while(*a&&*a==*b){a++;b++;}
 return *a==*b;
}
__attribute__((used)) void start(U* sp) {
 const char * const *v=(const char* const*)(sp+1);
 int fail=1;int made=0;
 const int count=(*sp==17&&equal(v[1],"--native-bound-four"))?4:(*sp==15&&equal(v[1],"--native-bound-three"))?3:(*sp==13&&equal(v[1],"--native-bound-two"))?2:0;
 if(count&&v[2][0]=='/'){
  U i=0;for(;i<7;i++)if(join(exe[i],sizeof exe[i],v[2],tools[i]))break;
  if(i==7&&!temp()){made=1;fail=0;for(i=0;i<4;i++)if(copy(v[i+4],t[i])){fail=1;break;}if(!fail)fail=build(v,count);}
 }
 if(made){for(U i=0;i<8;i++)sc(87,(long)t[i],0,0);sc(84,(long)dir,0,0);}
 if(fail){static const char msg[]="cao-bound-two: locked multi-object build rejected\n";(void)write_all(2,msg,sizeof msg-1);}
 sc(60,fail,0,0);__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start\n ud2\n");
