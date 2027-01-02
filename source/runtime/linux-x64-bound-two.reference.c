// SPDX-License-Identifier: MIT
// Optional development reference for the native machine-code emitter.
// Not a build input to Cao SDK reconstruction or to the public CLI.
typedef unsigned long U;
static long sc(long n,long a,long b,long c) {
    long out; register long d asm("r10")=0;
    __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(d):"rcx","r11","memory");
    return out;
}
static char t[28][96], dir[64], exe[6][4096], buf[8192];
static const char * const names[]={ "source.cao","source.bind","abi.tsv","abi.lock","provider.objlock","provider.o","identity","digest","app","rw-app","dynamic-app","archive-0.o","archive-1.o","archive-2.o","archive-3.o","archive-4.o","archive-5.o","archive-6.o","archive-7.o","dso-0","dso-1","dso-2","dso-3","dso-4","dso-5","dso-6","dso-7","dso-digest" };
static const char * const tools[] = {
 "/native-toolchain/experimental/linux-x64/cao-two-object",
 "/native-toolchain/experimental/linux-x64/cao-abi-envelope",
 "/native-toolchain/experimental/linux-x64/cao-sha256",
 "/native-toolchain/experimental/linux-x64/cao-bound-schedule",
 "/native-toolchain/linux-x64",
 "/native-toolchain/dynamic/linux-x64/cao-dyn-bound"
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
#include <sys/stat.h>
// Snapshot the bytes once; discovery and the later linker must use the
// same object, and pinned DSOs must be parsed from their verified snapshot.
static int snapshot(const char *a,const char *b,U limit){
 long in=sc(2,(long)a,0xa0800,0);if(in<0)return 1;
 struct stat st={0};int bad=sc(5,in,(long)&st,0)||!S_ISREG(st.st_mode)||st.st_size<=0||(U)st.st_size>limit;
 long out=-1;U total=0;
 if(!bad){out=sc(2,(long)b,0xa00c1,0600);bad=out<0;}
 while(!bad){long n=sc(0,in,(long)buf,sizeof buf);if(n==-4)continue;if(n<0){bad=1;break;}if(!n)break;
  if((U)n>limit-total||write_all(out,buf,(U)n))bad=1;else total+=(U)n;
 }
 sc(3,in,0,0);if(out>=0&&sc(3,out,0,0))bad=1;
 return bad||total!=(U)st.st_size;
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
 for(U i=0;i<28;i++){char suffix[48];if(join(suffix,sizeof suffix,"/",names[i])||join(t[i],sizeof t[i],dir,suffix))return 1;}
 return 0;
}
// The trailer comes only from the native lock-verifying prelinker. It is
// removed before the synthetic object is independently locked by the ABI gate.
static U g(const unsigned char *p,U n) {
 U r=0; for(U i=0;i<n;i++)r|=(U)p[i]<<(8*i);return r;
}
static void put(unsigned char *p,U n,U v) {
 for(U i=0;i<n;i++)p[i]=(unsigned char)(v>>(8*i));
}
static U split[4];
static int trim_trailer(void) {
 long f=sc(2,(long)t[5],0x80002,0);if(f<0)return 1;
 long n=sc(8,f,-40,2);int bad=1;unsigned char m[40];
 // Keep the same profile consumed by the native provider transaction:
 // raw synthetic ELF (header plus payload) representable with bounded U32 frame metadata, not a second
 // packed-payload quota. Read the complete private trailer.
 U have=0;
 if(n>=544 && (U)n<=0xffffffffUL-152)while(have<sizeof m){
  long k=sc(0,f,(long)m+have,sizeof m-have);
  if(k==-4)continue;if(k<=0)break;have+=(U)k;
 }
 if(have==sizeof m && g(m,8)==0x315752444e554f42UL){
  U ro=g(m+8,8),rw=g(m+16,8),file=g(m+24,8),mem=g(m+32,8);
  // 544 bytes is the fixed native merged ET_REL prefix.
  if(mem==(U)n-544 && file<=mem &&
     ((!rw&&!ro&&file==mem) || (rw&&!(rw&4095)&&rw<=file&&rw<mem&&
         (!ro||(!(ro&4095)&&ro<rw)))) && !sc(77,f,n,0)){
   split[0]=ro;split[1]=rw;split[2]=file;split[3]=mem;bad=0;
  }
 }
 sc(3,f,0,0);return bad;
}
static unsigned char *image;
static U image_size;
static long map_image(U n){
 register long r10 asm("r10")=34,r8 asm("r8")=-1,r9 asm("r9")=0;
 long ret;asm volatile("syscall":"=a"(ret):"a"(9L),"D"(0L),"S"(n),"d"(3L),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");return ret;
}
static unsigned decimal(char *dst,U n){
 char rev[20];unsigned i=0;
 do{rev[i++]=(char)('0'+n%10);n/=10;}while(n);
 for(unsigned j=0;j<i;j++)dst[j]=rev[i-1-j];
 dst[i]=0;return i;
}
static char (*object_paths)[96];
static U object_slots;
static int allocate_objects(U count){
 if(!count||count>~0UL/sizeof(*object_paths))return 1;
 long p=map_image(count*sizeof(*object_paths));if(p<0)return 1;
 object_paths=(void*)p;object_slots=count;
 for(U j=0;j<count;j++){
  char name[40]="/object-";decimal(name+8,j);
  if(join(object_paths[j],sizeof(*object_paths),dir,name))return 1;
 }
 return 0;
}
static char (*dso_paths)[96];
static U dso_slots;
static int allocate_dsos(U count){
 if(!count||count>~0UL/sizeof(*dso_paths))return 1;
 long p=map_image(count*sizeof(*dso_paths));if(p<0)return 1;
 dso_paths=(void*)p;dso_slots=count;
 for(U j=0;j<count;j++){
  char name[40]="/dso-snapshot-";decimal(name+14,j);
  if(join(dso_paths[j],sizeof(*dso_paths),dir,name))return 1;
 }
 return 0;
}
static char (*archive_paths)[96];
static U archive_slots;
static int allocate_archives(U count){
 if(!count||count>~0UL/sizeof(*archive_paths))return 1;
 long p=map_image(count*sizeof(*archive_paths));
 if(p<0)return 1;
 archive_paths=(void*)p;archive_slots=count;
 for(U j=0;j<count;j++){
  char name[40]="/archive-";unsigned n=9+decimal(name+9,j);
  name[n++]='.';name[n++]='o';name[n]=0;
  if(join(archive_paths[j],sizeof(*archive_paths),dir,name))return 1;
 }
 return 0;
}
static char *closure_selector(const char *s){
 U n=0;while(s[n])n++;
 if(n>~0UL-11)return 0;
 long p=map_image(n+11);if(p<0)return 0;
 char *dst=(char*)p;
 return join(dst,n+11,"ar-symbol:",s)?0:dst;
}
static int resize_image(U size){
 long p=map_image(size);if(p<0)return 1;
 unsigned char *next=(unsigned char*)p;
 if(image){for(U i=0;i<image_size&&i<size;i++)next[i]=image[i];sc(11,(long)image,image_size,0);}
 image=next;image_size=size;return 0;
}
static char publication[4096];
static U page(U n){return (n+4095)&~4095UL;}
static void load(unsigned char*p,U flags,U off,U f,U m){
 put(p,4,1);put(p+4,4,flags);put(p+8,8,off);
 put(p+16,8,0x400000+off);put(p+24,8,0x400000+off);
 put(p+32,8,f);put(p+40,8,m);put(p+48,8,4096);
}
static U read_image(const char*path){
 long f=sc(2,(long)path,0xa0800,0);if(f<0)return 0;
 struct stat st={0};U n=0;long k=0;
 if(sc(5,f,(long)&st,0)||!S_ISREG(st.st_mode)||st.st_size<4096||resize_image((U)st.st_size)){sc(3,f,0,0);return 0;}
 while(n<image_size){k=sc(0,f,(long)image+n,image_size-n);if(k==-4)continue;if(k<=0)break;n+=(U)k;}
 unsigned char extra;
 if(n==image_size)do{k=sc(0,f,(long)&extra,1);}while(k==-4);
 sc(3,f,0,0);
 return k==0&&n==image_size?n:0;
}
static int publish_bytes(const char*dest,U n){
 U base=0,len=0;
 for(;dest[len];len++){if(len>=sizeof publication-1)return 1;if(dest[len]=='/')base=len+1;}
 if(base==len||base+64>=sizeof publication)return 1;
 for(U i=0;i<base;i++)publication[i]=dest[i];
 publication[base]='.';
 if(join(publication+base+1,sizeof publication-base-1,dir+5,""))return 1;
 long fd=sc(2,(long)publication,0xa00c1,0700);if(fd<0)return 1;
 int failed=write_all(fd,(const char*)image,n)||sc(91,fd,0755,0);
 if(sc(3,fd,0,0))failed=1;
 if(!failed&&sc(86,(long)publication,(long)dest,0))failed=1;
 sc(87,(long)publication,0,0);return failed;
}
static int publish_rw(const char*dest){
 U n=read_image(t[8]);
 if(n<4096||g(image,8)!=0x00010102464c457fUL||
    g(image+16,4)!=0x003e0002||g(image+32,8)!=64||g(image+54,4)!=0x00020038||
    g(image+64,8)!=0x0000000500000001UL||g(image+72,8)!=0||
    g(image+80,8)!=0x400000||g(image+96,8)!=n||g(image+104,8)!=n||
    g(image+120,8)!=0x000000066474e551UL)return 1;
 U slot=0;
 for(U i=4096;i+32<=n;i+=16)if(g(image+i,8)==0x584c474d494f4143UL&&
                               g(image+i+8,8)==0x3a3a3a3a34563436UL&&g(image+i+16,4)==n-i){
  if(slot)return 1;slot=i;
 }
 if(!slot)return 1;
 U used=g(image+slot+16,4),table=g(image+slot+20,4)+32;
 U bindings=g(image+slot+24,4),packages=g(image+slot+28,4);
 if(!bindings||bindings>512||!packages||packages>32||table>n-slot||
    used!=table+108*packages+202*bindings||used!=n-slot)return 1;
 U row=0,old=0;
 for(U i=0;i<packages;i++){
  U p=slot+table+108*i,x=g(image+p+96,4),entry=g(image+p+100,4);
  if(!x){if(entry)return 1;continue;}
  if(row||x<48||x%16||x>=table||table-x!=split[3]||
     entry<x||entry-x>=(split[0]?split[0]:split[1]))return 1;
  row=p;old=x;
 }
 if(!row)return 1;
 U start=page(slot+old);
 U after=page(start+split[3]); // BSS covers only its declared virtual extent.
 U tail=used-table,oldabs=slot+old;
 if(start<oldabs||after<start+split[3]||after+tail<after||after+tail-slot>0xffffffffUL)return 1;
 U final=after+tail;if(final>image_size&&resize_image(final))return 1;
 n=final;
 U entry=g(image+row+100,4)-old;
 for(U i=tail;i;i--)image[after+i-1]=image[slot+table+i-1];
 for(U i=split[2];i;i--)image[start+i-1]=image[oldabs+i-1];
 for(U i=oldabs;i<start;i++)image[i]=0;
 for(U i=start+split[2];i<after;i++)image[i]=0;
 U new_row=after+row-(slot+table);
 put(image+new_row+96,4,start-slot);put(image+new_row+100,4,start-slot+entry);
 put(image+slot+16,4,after-slot+tail);put(image+slot+20,4,after-slot-32);
 U rxend=start+(split[0]?split[0]:split[1]);
 U rw=start+split[1];
 U ph=176;
 load(image+64,5,0,rxend,rxend);
 if(split[0]){
  load(image+ph,4,rxend,rw-rxend,rw-rxend);ph+=56;
 }
 load(image+ph,6,rw,split[2]-split[1],split[3]-split[1]);ph+=56;
 load(image+ph,4,after,n-after,n-after);ph+=56;
 put(image+56,2,(ph-64)/56);
 return publish_bytes(dest,n);
}
static int equal(const char*a,const char*b);
static int build(const char* const*v,int count,int dynamic,const char **pnames,const char **imports,int shared){
 U last=9+2*(U)count;
 const char **pr=(const char**)map_image((last+(U)dynamic+2)*sizeof(*pr));
 if((long)pr<0)return 1;
 const char *const head[]={exe[0],count>4?"--locked-bound-many":count==4?"--locked-bound-four":count==3?"--locked-bound-three":"--locked-bound-two",
                     v[2],t[0],t[1],t[2],t[3]};
 for(U x=0;x<7;x++)pr[x]=head[x];
 for(U x=8;x<last;x++)pr[x-1]=v[x];
 U next=last-1;
 if(dynamic&&count>4)pr[next++]="--imports";
 for(int x=0;x<dynamic;x++)pr[next++]=pnames[x];
 pr[next]=0;
 const char * const abi[]={exe[1],exe[4],t[2],t[6],0};
 const char * const digest[]={exe[2],exe[4],t[2],0};
 // For all arities, use exactly the verified binary object; no text fallback.
 if(run(exe[0],pr,0,t[5])||trim_trailer())return 1;
 sc(87,(long)t[7],0,0);
 if(run(abi[0],abi,0,t[7]))return 1;
 sc(87,(long)t[7],0,0);
 if(run(digest[0],digest,0,t[7]))return 1;
 const char * const lock[]={exe[2],exe[4],t[5],"--emit-object-lock",t[6],t[7],0};
 if(run(lock[0],lock,0,t[4]))return 1;
 const char * const end[]={exe[3],"--native-bound","--provider-object",v[2],(split[1]||dynamic)?t[8]:v[3],t[0],t[1],t[2],t[3],t[5],t[4],0};
 if(run(end[0],end,0,0))return 1;
 if(!dynamic)return split[1]&&publish_rw(v[3]);
 if(split[1]&&publish_rw(t[9]))return 1;
 const char **dyn=(const char**)map_image((4UL*(U)dynamic+4)*sizeof(*dyn));
 if((long)dyn<0)return 1;
 dyn[0]=exe[5];dyn[1]=split[1]?t[9]:t[8];
 if(!shared&&dynamic<=2){
  for(int x=0;x<dynamic;x++){
   dyn[2+2*x]=imports[4*x];
   dyn[3+2*x]=imports[4*x+1];
  }
 }else{
  dyn[2]="--imports";
  for(U x=0;x<4UL*(U)dynamic;x++)dyn[3+x]=imports[x];
 }
 if(run(dyn[0],dyn,0,t[10]))return 1;
 U size=read_image(t[10]);return !size||publish_bytes(v[3],size);
}
static int equal(const char*a,const char*b) {
 while(*a&&*a==*b){a++;b++;}
 return *a==*b;
}
#include "linux-x64-dso-discovery.reference.h"
static int ar_prefix(const char *s,const char *prefix){
 while(*prefix)if(*s++!=*prefix++)return 0;
 return 1;
}
__attribute__((used)) void start(U* sp) {
 const char * const *v=(const char* const*)(sp+1);
 int fail=1;int made=0;
 const U argc=*sp;
 // Internal managed-library identity probe: loader-view validation and
 // safe SONAME (or original basename), no execution of the DSO.
 if(argc==3&&equal(v[1],"--dso-identity")){
  soname=dso_vector(1,sizeof(*soname));
  if(!soname||dso_exports(v[2],v[2],0))sc(60,1,0,0);
  U n=0;while(soname[0][n])n++;
  if(sc(1,1,(long)soname[0],n)!=(long)n)sc(60,1,0,0);
  sc(60,0,0,0);__builtin_unreachable();
 }
 int many=0;
 if(argc>=13&&argc<=0x7fffffffUL&&equal(v[1],"--native-bound-many")){
  // An explicit suffix begins only at an arity boundary. All earlier
  // object/lock slots are still independently parsed and locked.
  for(U j=13;j<argc;j+=2){
   if(equal(v[j],"--dynamic")||equal(v[j],"--shared")||equal(v[j],"--shared-pin")){many=(int)((j-9)/2);break;}
  }
  if(!many&&(argc&1))many=(int)((argc-9)/2);
 }
 int count=argc>=13&&equal(v[1],"--native-bound-two")?2:
           argc>=15&&equal(v[1],"--native-bound-three")?3:
           argc>=17&&equal(v[1],"--native-bound-four")?4:many;
 U base=9+2*(U)count;
 const U extra=argc>=base?argc-base:99;
 const char **pnames=0,**imports=0;
 int dynamic=-1, shared=0,libs=0;
 if(count&&extra<=0x7fffffffUL){
  if(!extra)dynamic=0;
  else if(!(extra%3)&&equal(v[base],"--dynamic")){
   dynamic=(int)(extra/3);
   pnames=dso_vector((U)dynamic,sizeof(*pnames));imports=dso_vector((U)dynamic,4*sizeof(*imports));
   if(!pnames||!imports)sc(60,1,0,0);
   for(int i=0;i<dynamic;i++){
    if(!equal(v[base+3*i],"--dynamic")){dynamic=-1;break;}
    pnames[i]=v[base+3*i+2];
    if(!*pnames[i]||(pnames[i][0]=='+'||pnames[i][0]=='?'||pnames[i][0]=='!'||pnames[i][0]=='~'||pnames[i][0]=='^'||pnames[i][0]=='%'||pnames[i][0]==':'||pnames[i][0]==';'||pnames[i][0]=='&')){dynamic=-1;break;}
    imports[4UL*(U)i]=v[base+3*i+1];
    imports[4UL*(U)i+1]=pnames[i];
    imports[4UL*(U)i+2]="func";imports[4UL*(U)i+3]="-";
   }
  }else if(!(extra%2)&&equal(v[base],"--shared")){
   shared=1;libs=(int)(extra/2);
  }else if(!(extra%3)&&equal(v[base],"--shared-pin")){
   shared=2;libs=(int)(extra/3);
  }
  if(shared){
   U stride=shared+1;dynamic=1;
   for(int i=0;i<libs;i++)if(!equal(v[base+stride*i],shared==2?"--shared-pin":"--shared"))dynamic=-1;
  }
 }
 // Independent DSO and import limits do not constrain static object arity.
 if(count>=2&&dynamic>=0&&v[2][0]=='/'){
  U need=dynamic?6:5;U i=0;for(;i<need;i++)if(join(exe[i],sizeof exe[i],v[2],tools[i]))break;
  if(i==need&&!temp()){made=1;fail=0;for(i=0;i<4;i++)if(i?copy(v[i+4],t[i]):snapshot(v[i+4],t[i],(1UL<<61)-1)){fail=1;break;}if(!fail){
      const char **inputs=(const char**)map_image(base*sizeof(*inputs));
      if((long)inputs<0)fail=1;
      if(!fail)for(U j=0;j<base;j++)inputs[j]=v[j];
      // Static archive extraction uses actual object slots. Dynamic/shared
      // discovery is still independent and rejects all archive selectors.
      int use_archive=0;
      if(!fail)for(int j=0;j<count;j++){
       const char *x=v[8+2*j];
       if(ar_prefix(x,"ar:")||ar_prefix(x,"ar-symbol:")||ar_prefix(x,"ar-closure:")||equal(x,"ar-next"))use_archive=1;
      }
      if(!fail&&use_archive&&(dynamic||allocate_archives((U)count)))fail=1;
      if(!fail&&ar_prefix(v[8],"ar-closure:")){
        char archiver[4096],arity[21];decimal(arity,(U)count);
        char *selector=closure_selector(v[8]+11);
        for(int j=1;j<count;j++)if(!equal(v[8+2*j],"ar-next"))fail=1;
        const char *const args[]={archiver,"--closure",selector,arity,dir,0};
        if(!selector||fail||join(archiver,sizeof archiver,v[2],"/native-toolchain/experimental/linux-x64/cao-archive")||
           run(archiver,args,0,0))fail=1;
        if(!fail)for(int j=0;j<count;j++)inputs[8+2*j]=archive_paths[j];
      }else for(int j=0;j<count&&!fail;j++){
       U arg=8+2*j;
       if(ar_prefix(v[arg],"ar-closure:")||equal(v[arg],"ar-next")){fail=1;break;}
       if(ar_prefix(v[arg],"ar:")||ar_prefix(v[arg],"ar-symbol:")){
        char archiver[4096];
        const char *const args[]={archiver,v[arg],archive_paths[j],0};
        if(join(archiver,sizeof archiver,v[2],"/native-toolchain/experimental/linux-x64/cao-archive")||
           run(archiver,args,0,0)){fail=1;break;}
        inputs[arg]=archive_paths[j];
       }
      }
      if(!fail&&shared){
       const char **original=dso_vector((U)libs,sizeof(*original)),**dso=dso_vector((U)libs,sizeof(*dso));
       if(!original||!dso||allocate_objects((U)count)||allocate_dsos((U)libs))fail=1;
       for(int j=0;j<count&&!fail;j++){
        fail=snapshot(v[8+2*j],object_paths[j],(1UL<<61)-1);
        inputs[8+2*j]=object_paths[j];
       }
       for(int j=0;j<libs&&!fail;j++){
        U pos=base+(shared+1)*j;
        original[j]=v[pos+1];dso[j]=dso_paths[j];
        fail=snapshot(original[j],dso[j],(1UL<<61)-1);
        if(!fail&&shared==2){
         const char *hash=v[pos+2],*hex="0123456789abcdef";
         U n=0;while(hash[n]&&n<65)n++;
         const char *const digest[]={exe[2],exe[4],dso[j],0};
         if(n!=64||run(exe[2],digest,0,t[27]))fail=1;
         if(!fail){
          unsigned char bytes[33];long f=sc(2,(long)t[27],0xa0800,0);
          if(f<0)fail=1;else{
           long r=sc(0,f,(long)bytes,33);sc(3,f,0,0);
           if(r!=33||bytes[32]!=0xa6)fail=1;
           else for(U x=0;x<32;x++)if(hash[2*x]!=hex[bytes[x]>>4]||hash[2*x+1]!=hex[bytes[x]&15])fail=1;
          }
         }
         sc(87,(long)t[27],0,0);
        }
       }
       if(!fail){dynamic=discover(inputs,count,libs,dso,original,&pnames,&imports);if(dynamic<=0)fail=1;}
      }
      if(!fail)fail=build(inputs,count,dynamic,pnames,imports,shared);
  }}
 }
 if(made){
  for(U i=0;i<object_slots;i++)if(*object_paths[i])sc(87,(long)object_paths[i],0,0);
  for(U i=0;i<dso_slots;i++)if(*dso_paths[i])sc(87,(long)dso_paths[i],0,0);
  for(U i=0;i<archive_slots;i++)if(*archive_paths[i])sc(87,(long)archive_paths[i],0,0);
  for(U i=0;i<28;i++)sc(87,(long)t[i],0,0);
  sc(84,(long)dir,0,0);
 }
 if(fail){static const char msg[]="cao-bound-two: locked multi-object build rejected\n";(void)write_all(2,msg,sizeof msg-1);}
 sc(60,fail,0,0);__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start\n ud2\n");
