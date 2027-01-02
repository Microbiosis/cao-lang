/* SPDX-License-Identifier: MIT
 * Linux-only harness for the fixed-import fixture PE files, not Windows.
 * Never point this executable at an untrusted PE.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <errno.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#define MS __attribute__((ms_abi))
static MS intptr_t handles(int32_t n){return n==-10?0:n==-12?2:1;}
static MS int rd(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=read((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}
static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}
/* Test-only fault injection for resource exhaustion in dynamic snapshots. */
static MS void *alloc(void *p,size_t n,uint32_t type,uint32_t prot){
 (void)type;(void)prot;const char *limit=getenv("CAO_PE_ALLOC_FAIL_ABOVE");
 if(limit&&n>strtoull(limit,NULL,10))return NULL;
 const char *exact=getenv("CAO_PE_ALLOC_FAIL_EXACT");
 if(exact&&n==strtoull(exact,NULL,10))return NULL;
 p=mmap(p,n,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);return p==MAP_FAILED?NULL:p;
}
static MS void done(unsigned code){_exit(code);}
static MS uint32_t fixture_pid(void){return (uint32_t)getpid();}
static MS int fixture_strlen(const char*p){return (int)strlen(p);}
static MS int fixture_abs(int x){return abs(x);}
static uint32_t fixture_fmode=0;
static MS intptr_t fixture_process(void){return -1;}
static MS intptr_t fixture_thread(void){return -2;}
static MS unsigned fixture_thread_id(void){return (unsigned)getpid();}
static MS unsigned fixture_synthetic(void){return 42;}
static uint32_t fixture_long_data=0;
static MS int32_t fixture_user_model(uint32_t*n,void*p){(void)n;(void)p;return 15703;}
/* Interpret the newly emitted named import directory and lookup/IAT
 * tables. Only these known test exports get Linux ABI stubs. */
static int fixture_imports(unsigned char*m,const unsigned char*b){
 uint32_t dir,size,iat,isz;memcpy(&dir,b+0x110,4);memcpy(&size,b+0x114,4);memcpy(&iat,b+0x168,4);memcpy(&isz,b+0x16c,4);
 if(iat!=0x1080)return 0;
 unsigned expanded=dir!=0x1000&&dir!=0x1348;
 uint32_t import_end;memcpy(&import_end,b+0x190,4);import_end+=0x1000;
 if(expanded){
  if(size<80||size%20||size>import_end-0x1000||dir<0x1000||dir>import_end-size)return 0;
 }
 if(size==60)return isz==160;
 if(size<80||(!expanded&&size>180)||size%20||isz!=160+16*(size/20-3))return 0;
 unsigned n=size/20-3;unsigned seen=0;
 uint32_t iltbase=0x11a0;
 if(expanded){
  iltbase=0x1120+16*n+160;
  if(dir!=iltbase+16*n||dir+size+200>=import_end)return 0;
  // Verify both original descriptors are still present and use the
  // identical ABI slots and relocated lookup tables.
  for(unsigned j=0;j<2;j++){
   uint32_t *desc=(uint32_t*)(m+dir+20*j);
   uint32_t slot=j?0x1110:0x1080;
   if(desc[0]!=iltbase-160+slot-0x1080||desc[1]||desc[2]||desc[4]!=slot||
      desc[3]<dir+size||desc[3]>=dir+size+32)return 0;
  }
 }else if(dir!=(n>3?0x1348:0x1000))return 0;
 uint32_t lo=expanded?dir+size+200:n>3?0x1000:0x1350,hi=expanded?import_end:n>3?0x1080:0x1400;
 for(unsigned i=0;i<n;i++){
  uint32_t ilt,dll,slot;unsigned char*d=m+dir+40+20*i;
  memcpy(&ilt,d,4);memcpy(&dll,d+12,4);memcpy(&slot,d+16,4);
  if(ilt!=iltbase+16*i||slot!=0x1120+16*i||dll<lo||dll>=hi||!memchr(m+dll,0,hi-dll))return 0;
  uint64_t name,initial,zero;memcpy(&name,m+ilt,8);memcpy(&initial,m+slot,8);memcpy(&zero,m+ilt+8,8);
  if(name!=initial||zero)return 0;
  int ordinal=(name>>63)!=0;
  if(ordinal){if((name&UINT64_C(0x7fffffffffff0000))||!(name&0xffff))return 0;}
  else if(name<lo||name>=hi-2||!memchr(m+name+2,0,hi-name-2))return 0;
  memcpy(&zero,m+slot+8,8);if(zero)return 0;
  const char*lib=(const char*)m+dll,*sym=ordinal?NULL:(const char*)m+name+2;void*fn=0;unsigned bit=0;
  if(ordinal){
   // Synthetic ordinal mapping for the Linux fixture. Windows tests discover
   // the actual system DLL ordinals from the loaded export table.
   unsigned id=(unsigned)(name&0xffff);
   if(!strcmp(lib,"kernel32.dll")&&id==101)sym="GetCurrentProcessId";
   if(!strcmp(lib,"kernel32.dll")&&id==102)sym="lstrlenA";
   if(!strcmp(lib,"msvcrt.dll")&&id==101)sym="abs";
   if(!strcmp(lib,"msvcrt.dll")&&id==102)sym="_fmode";
   if(!sym&&!(expanded&&getenv("CAO_PE_TEST_SYNTHETIC_IMPORTS")&&(!strcmp(lib,"cao-test.dll")||!strcmp(lib,"cao-test2.dll")||!strncmp(lib,"cao-test-",9))))return 0;
  }
  if(sym&&!strcmp(lib,"kernel32.dll")&&!strcmp(sym,"GetCurrentProcessId")){fn=fixture_pid;bit=1;}
  if(sym&&!strcmp(lib,"kernel32.dll")&&!strcmp(sym,"lstrlenA")){fn=fixture_strlen;bit=2;}
  if(sym&&!strcmp(lib,"msvcrt.dll")&&!strcmp(sym,"abs")){fn=fixture_abs;bit=4;}
  if(sym&&!strcmp(lib,"msvcrt.dll")&&!strcmp(sym,"_fmode")){fn=&fixture_fmode;bit=8;}
  if(sym&&!strcmp(lib,"kernel32.dll")&&!strcmp(sym,"GetCurrentProcess")){fn=fixture_process;bit=16;}
  if(sym&&!strcmp(lib,"kernel32.dll")&&!strcmp(sym,"GetCurrentThread")){fn=fixture_thread;bit=32;}
  if(sym&&!strcmp(lib,"kernel32.dll")&&!strcmp(sym,"GetCurrentThreadId")){fn=fixture_thread_id;bit=64;}
  if(sym&&!strcmp(lib,"kernel32.dll")&&!strcmp(sym,"GetCurrentApplicationUserModelId")){fn=fixture_user_model;bit=128;}
  if(expanded&&getenv("CAO_PE_TEST_SYNTHETIC_IMPORTS")&&(!strcmp(lib,"cao-test.dll")||!strcmp(lib,"cao-test2.dll")||!strncmp(lib,"cao-test-",9))){
   if(ordinal||!strncmp(sym,"probe_",6))fn=fixture_synthetic;
   if((sym&&!strncmp(sym,"probe_data_",11))||(ordinal&&(name&0xffff)==60000&&!strncmp(lib,"cao-test-data",13)))fn=&fixture_long_data;
  }
  if(!fn||(seen&bit))return 0;seen|=bit;memcpy(m+slot,&fn,8);
 }
 for(unsigned i=0;i<20;i++)if(m[dir+40+20*n+i])return 0;
 return 1;
}
/* Known SDK test file arguments only. Translate explicit fixture paths,
 * never a shell command or arbitrary native PE. */
static uint16_t cmdline[]={'e','m','i','t',0};
static uint16_t strings[8][PATH_MAX];
static uint16_t *winargs[10]={cmdline};
static int winargc=1;
static const char *paths[9];
static int input_arg[9], output_arg[9], created_output[9], resolve_mode;
static uint32_t fixture_error;
static MS uint16_t *cmd(void){return cmdline;}
static MS uint16_t **argv_w(uint16_t *line,int *n){
 if(line!=cmdline)_exit(116);
 *n=winargc;return winargs;
}
/* Resolver test: allow composed read-only paths strictly under the explicit
 * fixture registry, or the explicit workspace/lock path. */
static int resolver_path(const uint16_t *p,char *out){
 if(!resolve_mode)return 0;
 unsigned n=0;for(;p[n];n++){
  if(n>=PATH_MAX-1||p[n]<32||p[n]>126)return 0;
  out[n]=p[n]=='\\'?'/':p[n];
 }out[n]=0;
 size_t root=strlen(paths[2]);
 if(!strncmp(out,paths[2],root)&&(out[root]=='/'||!out[root]))return 1;
 for(int i=3;i<winargc;i++)if(input_arg[i]&&!strcmp(out,paths[i]))return 1;
 return 0;
}
static MS uint32_t get_attributes(const uint16_t *p){
 char path[PATH_MAX];struct stat st;
 if(!resolver_path(p,path)){fixture_error=5;return UINT32_MAX;}
 if(lstat(path,&st)<0){fixture_error=errno==ENOENT?2:5;return UINT32_MAX;}
 fixture_error=0;
 return S_ISLNK(st.st_mode)?0x400:S_ISDIR(st.st_mode)?0x10:S_ISREG(st.st_mode)?0x80:0x40;
}
static MS uint32_t get_last_error(void){return fixture_error;}
static MS intptr_t create(const uint16_t *p,uint32_t access,uint32_t share,
                         void *security,uint32_t mode,uint32_t attr,void *template){
 (void)share;(void)security;(void)attr;(void)template;
 if(resolve_mode&&access==0x80000000&&mode==3){char path[PATH_MAX];if(resolver_path(p,path))return open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);return -1;}
 for(int i=2;i<winargc;i++)if(p==winargs[i]){
   if(input_arg[i]&&access==0x80000000&&mode==3)
     return open(paths[i],O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
   if(output_arg[i]&&access==0x40000000&&mode==1){
     int fd=open(paths[i],O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
     if(fd>=0)created_output[i]=1;
     return fd;
   }
 }
 return -1;
}
static MS int close_handle(intptr_t h){return h>2&&close((int)h)==0;}
static MS int delete_file(const uint16_t *p){
 for(int i=2;i<winargc;i++)if(p==winargs[i]&&created_output[i])return unlink(paths[i])==0;
 return 0;
}
static MS int release(void *p,size_t n,uint32_t t){(void)p;(void)n;(void)t;return 1;}
static uint64_t u64(unsigned char *p){uint64_t v;memcpy(&v,p,8);return v;}
static uint32_t u32(unsigned char *p){uint32_t v;memcpy(&v,p,4);return v;}
int main(int argc,char **argv){
 if(argc!=2&&argc!=5&&argc!=6&&argc!=7&&argc!=8&&argc!=9&&argc!=10)return 110;
 if(argc!=2){
   winargc=argc-1;
   if(argc==5&&(!strcmp(argv[2],"win64")||!strcmp(argv[2],"--emit-native")||!strcmp(argv[2],"--replay"))){
     input_arg[2]=1;output_arg[3]=1;
   }else if(argc==6&&(!strcmp(argv[2],"--resolve")||!strcmp(argv[2],"--check"))){
     resolve_mode=1;input_arg[3]=1;
     if(!strcmp(argv[2],"--resolve"))output_arg[4]=1;else input_arg[4]=1;
   }else if(argc==7&&!strcmp(argv[2],"--compose")){
     resolve_mode=1;input_arg[3]=input_arg[4]=1;output_arg[5]=1;
   }else if(argc==8&&(!strcmp(argv[2],"--fresh")||!strcmp(argv[2],"--reviewed"))){
     input_arg[2]=input_arg[3]=input_arg[4]=1;output_arg[6]=1;
     if(!strcmp(argv[2],"--fresh"))output_arg[5]=1;else input_arg[5]=1;
   }else if(argc==9&&(!strcmp(argv[2],"--fresh-managed")||!strcmp(argv[2],"--reviewed-managed"))){
     resolve_mode=1;input_arg[3]=input_arg[4]=1;output_arg[7]=1;
     if(!strcmp(argv[2],"--fresh-managed"))output_arg[5]=output_arg[6]=1;else input_arg[5]=input_arg[6]=1;
   }else if(argc==10&&(!strcmp(argv[2],"--fresh")||!strcmp(argv[2],"--reviewed"))){
     resolve_mode=1;input_arg[3]=input_arg[4]=input_arg[5]=1;output_arg[8]=1;
     if(!strcmp(argv[2],"--fresh"))output_arg[6]=output_arg[7]=1;else input_arg[6]=input_arg[7]=1;
   }else return 110;
   for(int i=1;i<winargc;i++){
     const char *arg=argv[i+1];size_t len=strlen(arg);
     if((i>=2&&arg[0]!='/')||len>=PATH_MAX)return 110;
     for(size_t j=0;j<len;j++){
       unsigned char ch=arg[j];if(ch<32||ch>126)return 110;
       strings[i-1][j]=ch;
     }
     winargs[i]=strings[i-1];paths[i]=arg;
   }
 }
 FILE*f=fopen(argv[1],"rb"); if(!f)return 111;
 struct stat st;
 if(fstat(fileno(f),&st)||st.st_size<0x600||st.st_size>=0x80000000LL){fclose(f);return 112;}
 size_t n=(size_t)st.st_size;
 unsigned char*b=malloc(n);
 if(!b||fread(b,1,n,f)!=n||fgetc(f)!=EOF){fclose(f);return 112;}fclose(f);
 if(n<0x600||u32(b+0x3c)!=0x80||u32(b+0x80)!=0x4550)return 112;
 if(argc!=2&&(u32(b+0xa8)!=0x2000||u32(b+0x84)!=0x00028664||u32(b+0x1c4)!=0x600))return 112;
 int aslr=(b[0xde]&0x40)!=0;
 uintptr_t base=0x400000;
 if(aslr){
   if(argc!=2||u64(b+0xb0)!=0x400000||u32(b+0xd4)!=0x400||(b[0x96]&1))return 112;
   base=0x180000000ULL;
   const char *where=getenv("CAO_PE_TEST_BASE");
   if(where){if(!strcmp(where,"preferred"))base=0x400000;else if(!strcmp(where,"alternate"))base=0x240000000ULL;else return 112;}
 }
 uint32_t mapped=u32(b+0xd0);
 if(mapped<0x3000||mapped>=0x80000000u||mapped%4096)return 112;
 unsigned char*m=mmap((void*)base,mapped,7,MAP_FIXED_NOREPLACE|MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(m==MAP_FAILED)return 113;
 unsigned sections=b[0x86]|(unsigned)b[0x87]<<8;
 unsigned unwind=u32(b+0x120),unwind_len=u32(b+0x124);
 if(unwind||unwind_len){
   if(aslr||sections<3||sections>4||!unwind||!unwind_len||unwind_len%12)return 112;
   unsigned char*pd=b+0x188+40*(sections-1);
   if(memcmp(pd,".pdata",6)||unwind!=u32(pd+12)||unwind_len!=u32(pd+8)||u32(pd+36)!=0x40000040)return 112;
 }else if(aslr?(sections<3||sections>4):(sections!=2&&sections!=3))return 112;
 if(sections>=3&&argc!=2)return 112;
 for(unsigned i=0;i<sections;i++){
   unsigned off=0x188+40*i;
   uint32_t vs=u32(b+off+8),va=u32(b+off+12),size=u32(b+off+16),src=u32(b+off+20);
   if(src>n||size>n-src||va>mapped||size>mapped-va||vs>mapped-va)return 114;
   memcpy(m+va,b+src,size);
 }
 if(aslr){
   uint32_t rva=u32(b+0x130),size=u32(b+0x134),last=0,claims=0,off=0;
   unsigned char *relsec=b+0x188+40*(sections-1);
   if(memcmp(relsec,".reloc",6)||rva!=u32(relsec+12)||size!=u32(relsec+8)||!size||rva>=mapped||size>mapped-rva)return 114;
   while(off<size){
     if(size-off<8)return 114;
     uint32_t page=u32(m+rva+off),block=u32(m+rva+off+4);
     if((page&4095)||block<12||(block&3)||block>size-off)return 114;
     for(unsigned i=8;i<block;i+=2){
       unsigned v=m[rva+off+i]|((unsigned)m[rva+off+i+1]<<8);
       if(!v)continue;
       uint32_t site=page+(v&4095);
       if((v>>12)!=10||site>=mapped-7||site<page||(claims&&site<last+8))return 114;
       unsigned valid=0;
       for(unsigned j=1;j+1<sections;j++){
         unsigned char *sec=b+0x188+40*j;
         uint32_t va=u32(sec+12),vs=u32(sec+8),raw=u32(sec+16);
         if(site>=va&&site-va<=vs&&vs-(site-va)>=8&&site-va<=raw&&raw-(site-va)>=8)valid++;
       }
       if(valid!=1)return 114;
       uint64_t value=u64(m+site);
       if(value<0x400000||value-0x400000>=u32(b+0xd0))return 114;
       value+=base-0x400000;memcpy(m+site,&value,8);last=site;claims++;
     }
     off+=block;
   }
   if(!claims)return 114;
 }
 void *stubs[]={handles,rd,wr,alloc,release,done};
 memcpy(m+0x1080,stubs,sizeof stubs);
 if(u32(b+0xa8)==0x2000){
   void *call=cmd,*parse=argv_w;
   void *files[]={create,close_handle,delete_file};
   memcpy(m+0x10b8,files,sizeof files);
   memcpy(m+0x10b0,&call,sizeof call);
   memcpy(m+0x1110,&parse,sizeof parse);
   if(resolve_mode){void *extra[]={get_last_error,get_attributes};memcpy(m+0x10d0,extra,sizeof extra);}
 }
 if(u32(b+0x114)>60&&!fixture_imports(m,b))return 114;
 if(u32(b+0xa8)>=mapped)return 114;
 if(sections>=3||u32(b+0x114)>60||getenv("CAO_PE_ENFORCE_SECTIONS")){
   /* The new application must actually run with RX code, RW/NX data and
      zero-filled BSS, not merely in a permissive RWX fixture mapping. */
   for(unsigned i=0;i<sections;i++){
     unsigned off=0x188+40*i;
     uint32_t va=u32(b+off+12),vs=u32(b+off+8),raw=u32(b+off+16),ch=u32(b+off+36);
     uint32_t extent=vs>raw?vs:raw;
     int prot=(ch&0x40000000?PROT_READ:0)|(ch&0x80000000?PROT_WRITE:0)|(ch&0x20000000?PROT_EXEC:0);
     if(va%4096||!extent||mprotect(m+va,(extent+4095)&~4095,prot))return 114;
   }
 }
 ((void(MS *)(void))(m+u32(b+0xa8)))();
 return 115;
}
