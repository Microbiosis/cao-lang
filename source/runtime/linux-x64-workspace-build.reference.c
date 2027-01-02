// SPDX-License-Identifier: MIT
// Instruction-level development reference. Runtime uses its Cao ELF emitter.
#include <asm/unistd.h>
#include <fcntl.h>
#include <stddef.h>
#include <sys/stat.h>
static long sc(long n,long a,long b,long c,long d,long e) {
    register long r10 __asm__("r10")=d, r8 __asm__("r8")=e;
    long out;
    __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8):"rcx","r11","memory");
    return out;
}
#define S(n,a,b,c) sc(__NR_##n,(long)(a),(long)(b),(long)(c),0,0)
static char stage[4096], snap[4096];
static char bytes[16384];
static char *const clean_env[]={"PATH=/nonexistent",0};
static int append(char *out,unsigned long at,const char *s) {
    for(;at<4096;at++) if(!(out[at]=*s++)) return 1;
    return 0;
}
static int join(char *out,const char *base,const char *name) {
    unsigned long i=0;
    while(*base && i<4096) out[i++]=*base++;
    return append(out,i,name);
}
static int f_read(int fd,void *data,unsigned long max) {
    unsigned long at=0;
    while(at<max) {
        long n=S(read,fd,(char*)data+at,max-at);
        if(n==-4) continue;
        if(n<0) return -1;
        if(!n) break;
        at+=n;
    }
    return (int)at;
}
static int write_full(int fd,const void *data,unsigned long len) {
    const char *p=data;
    while(len) {
        long n=S(write,fd,p,len);
        if(n==-4) continue;
        if(n<=0) return 0;
        p+=n;len-=n;
    }
    return 1;
}
static int regular(int root,const char *path) {
    struct stat st;
    int fd=S(openat,root,path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) return -1;
    if(S(fstat,fd,&st,0)<0 || (st.st_mode&S_IFMT)!=S_IFREG) {
        S(close,fd,0,0);return -1;
    }
    return fd;
}
static int create(const char *path) {
    return sc(__NR_openat,AT_FDCWD,(long)path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600,0);
}
static int child(char *const argv[],int stdout_fd) {
    long pid=S(fork,0,0,0);
    if(!pid) {
        if(stdout_fd>=0 && S(dup2,stdout_fd,1,0)<0) S(exit,1,0,0);
        S(execve,argv[0],argv,clean_env);
        S(exit,127,0,0);
        __builtin_unreachable();
    }
    if(pid<0) return 0;
    int status;
    long r;
    do { r=S(wait4,pid,&status,0); } while(r==-4);
    return r==pid&&status==0;
}
static int copy(int input,int a,unsigned long *total) {
    for(;;) {
        int n=f_read(input,bytes,sizeof bytes);
        if(n<0 || (unsigned long)n>~0UL-*total) return 0;
        if(!n) return 1;
        *total+=n;
        if(!write_full(a,bytes,n)) return 0;
    }
}
static int set_stage(const char *out) {
    unsigned char rnd[8]; unsigned long i=0;
    const char suffix[]=".cao-replay."; const char hex[]="0123456789abcdef";
    if(S(getrandom,rnd,8,0)!=8) return 0;
    while(*out&&i<4000) stage[i++]=*out++;
    if(*out)return 0;
    for(unsigned j=0;j<sizeof(suffix)-1;j++) stage[i++]=suffix[j];
    for(unsigned j=0;j<8;j++){stage[i++]=hex[rnd[j]>>4];stage[i++]=hex[rnd[j]&15];}
    stage[i]=0;
    return S(mkdir,stage,0700,0)==0;
}
#include "linux-workspace-plan.reference.h"

static int snapshot(int fd,const char *path,unsigned long *total) {
    if(fd<0)return 0;
    int out=create(path),ok=out>=0 && copy(fd,out,total);
    S(close,fd,0,0);
    if(out>=0&&S(close,out,0,0)<0)ok=0;
    return ok;
}
static int eq(const char *a,const char *b) {
    while(*a&&*a==*b){a++;b++;}
    return *a==*b;
}
// One approval pins the ordered interface and object cohort as well as
// the workspace lock. Hash exactly the private snapshots used by the build.
static int cohort_mode,cohort_n,cohort_len,dynamic_work;
static const char *approved_cohort;
static char (*cohort_paths)[4096],cohort_digest[4096],cohort_published[4096],(*closure_paths)[4096];
static unsigned long closure_count;
static char *cohort_record;
static unsigned long cohort_capacity,record_capacity;
static void *memory(unsigned long size){
    if(!size)return 0;
    register long r10 __asm__("r10")=0x22,r8 __asm__("r8")=-1,r9 __asm__("r9")=0;
    long mapped;
    __asm__ volatile("syscall":"=a"(mapped):"a"((long)__NR_mmap),"D"(0L),"S"(size),"d"(3L),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");
    return mapped<0?0:(void*)mapped;
}
static char **arguments(unsigned long n){
    if(n>~0UL/sizeof(char*))return 0;
    return memory(n*sizeof(char*));
}
static unsigned decimal(char *dst,unsigned long n){
    char rev[20];unsigned i=0;
    do{rev[i++]=(char)('0'+n%10);n/=10;}while(n);
    for(unsigned j=0;j<i;j++)dst[j]=rev[i-1-j];
    dst[i]=0;return i;
}
static unsigned managed_dso_count,managed_arc_count;
static char (*managed_arc_paths)[4096];
static char managed_dso_names[8][128],managed_dso_paths[8][4096],managed_dso_hashes[8][65];
static int cohort_append(const char *p,int n) {
    if(n<0||(unsigned long)n>record_capacity-(unsigned long)cohort_len)return 0;
    for(int i=0;i<n;i++)cohort_record[cohort_len++]=p[i];
    return 1;
}
static int sdk_executable(const char *path);
static int selector_prefix(const char *s,const char *prefix){
    while(*prefix)if(*s++!=*prefix++)return 0;
    return 1;
}
static int archive_selector(const char *s){
    return selector_prefix(s,"ar:")||selector_prefix(s,"ar-symbol:");
}
static int cohort_snapshot(char **path,unsigned long *total,const char *link_root) {
    if((unsigned long)cohort_n>=cohort_capacity)return 0;
    char name[28]="/input-";decimal(name+7,(unsigned long)cohort_n);
    char *dst=cohort_paths[cohort_n++];
    if(!join(dst,stage,name))return 0;
    if(link_root&&archive_selector(*path)){
        // Resolve each explicit archive selection once, then hash and
        // link the very same private object snapshot (not the archive path).
        char helper[4096];
        if(!join(helper,link_root,"/native-toolchain/experimental/linux-x64/cao-archive")||
           !sdk_executable(helper))return 0;
        char *cmd[]={helper,*path,dst,0};
        if(!child(cmd,-1))return 0;
        int fd=regular(AT_FDCWD,dst);
        if(fd<0)return 0;
        struct stat st;
        int ok=S(fstat,fd,&st,0)==0&&st.st_size>0&&
            (unsigned long)st.st_size<=65536&&(unsigned long)st.st_size<=~0UL-*total;
        S(close,fd,0,0);
        if(!ok)return 0;
        *total+=(unsigned long)st.st_size;
    }else if(!snapshot(regular(AT_FDCWD,*path),dst,total))return 0;
    *path=dst;
    return 1;
}
static int cohort_hash(const char *tool,char *file) {
    int fd=create(cohort_digest);
    if(fd<0)return 0;
    char *cmd[]={(char*)tool,"sha256",file,0};
    int ok=child(cmd,fd);
    if(S(close,fd,0,0)<0)ok=0;
    fd=regular(AT_FDCWD,cohort_digest);
    char digest[66];
    int n=fd<0?-1:f_read(fd,digest,sizeof digest);
    if(fd>=0)S(close,fd,0,0);
    if(S(unlink,cohort_digest,0,0)<0||!ok||n!=65||digest[64]!='\n')return 0;
    for(int i=0;i<64;i++)if(!((digest[i]>='0'&&digest[i]<='9')||(digest[i]>='a'&&digest[i]<='f')))return 0;
    return cohort_append(digest,65);
}
static int cohort_prepare(long argc,char **a,int count) {
    unsigned long total=0;
    if(count<2||managed_dso_count>8)return 0;
    cohort_capacity=5+2*(unsigned long)count;
    if(cohort_capacity>~0UL/sizeof(*cohort_paths))return 0;
    // 65 bytes per input digest; exact upper bound on small headers/name rows.
    record_capacity=cohort_capacity*65+256+193*(unsigned long)managed_dso_count+65*(unsigned long)managed_arc_count;
    if(record_capacity>0x7fffffffUL||cohort_capacity>0x7fffffffUL)return 0;
    cohort_paths=memory(cohort_capacity*sizeof(*cohort_paths));
    cohort_record=memory(record_capacity);
    if(!cohort_paths||!cohort_record)return 0;
    // Order: workspace, resolved lock, binding, ABI, ABI lock,
    // then object/lock pairs. Registry contents remain bound by the resolved lock.
    if(!join(cohort_digest,stage,"/digest")||
       !cohort_snapshot(&a[6],&total,0)||!cohort_snapshot(&a[7],&total,0))return 0;
    if(selector_prefix(a[14],"ar-closure:")){
        char helper[4096],arity[21];
        decimal(arity,(unsigned long)count);
        for(int j=1;j<count;j++)if(!eq(a[14+2*j],"ar-next"))return 0;
        if((unsigned long)count>~0UL/sizeof(*closure_paths))return 0;
        closure_paths=memory((unsigned long)count*sizeof(*closure_paths));
        if(!closure_paths)return 0;
        closure_count=(unsigned long)count;
        for(int j=0;j<count;j++){
            char name[40]="/archive-";
            unsigned n=9+decimal(name+9,(unsigned long)j);
            name[n++]='.';name[n++]='o';name[n]=0;
            if(!join(closure_paths[j],stage,name))return 0;
        }
        if(!join(helper,a[9],"/native-toolchain/experimental/linux-x64/cao-archive")||
           !sdk_executable(helper))return 0;
        const char *root=a[14]+11;unsigned long len=0;
        while(root[len])len++;
        if(len>~0UL-11)return 0;
        char *selector=memory(len+11);
        if(!selector)return 0;
        const char *prefix="ar-symbol:";
        for(unsigned i=0;i<10;i++)selector[i]=prefix[i];
        for(unsigned long i=0;i<=len;i++)selector[10+i]=root[i];
        char *cmd[]={helper,"--closure",selector,arity,stage,0};
        int ok=child(cmd,-1);
        S(munmap,selector,len+11,0);
        if(!ok)return 0;
        for(int j=0;j<count;j++)a[14+2*j]=closure_paths[j];
    }
    for(int i=11;i<argc-1;i++){
        int object=i>=14&&!((i-14)&1);
        if(!cohort_snapshot(&a[i],&total,object?a[9]:0))return 0;
    }
    const char *head=managed_arc_count&&managed_dso_count?"CAO-COHORT\t4\tx86-64\t":managed_arc_count?"CAO-COHORT\t3\tx86-64\t":managed_dso_count?"CAO-COHORT\t2\tx86-64\t":"CAO-COHORT\t1\tx86-64\t";
    char arity[21];unsigned arity_len=decimal(arity,(unsigned long)count);arity[arity_len++]='\n';
    const char *entry=a[argc-1];
    int len=0;
    while(entry[len]){
        if(len==127)return 0;
        char c=entry[len];
        if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||c=='_'||(len&&c>='0'&&c<='9')))return 0;
        len++;
    }
    if(!len||!cohort_append(head,20))return 0;
    if(managed_dso_count&&managed_arc_count){
        char shape[65];unsigned n=decimal(shape,(unsigned long)count);
        shape[n++]='\t';n+=decimal(shape+n,managed_arc_count);shape[n++]='\t';
        n+=decimal(shape+n,managed_dso_count);shape[n++]='\n';
        if(!cohort_append(shape,n))return 0;
    }else if(managed_arc_count){
        char shape[44];unsigned n=decimal(shape,(unsigned long)count);
        shape[n++]='\t';n+=decimal(shape+n,managed_arc_count);shape[n++]='\n';
        if(!cohort_append(shape,n))return 0;
    }else if(managed_dso_count){
        char shape[44];unsigned n=decimal(shape,(unsigned long)count);
        shape[n++]='\t';n+=decimal(shape+n,managed_dso_count);shape[n++]='\n';
        if(!cohort_append(shape,n))return 0;
    }else if(!cohort_append(arity,arity_len))return 0;
    if(!cohort_append(entry,len)||!cohort_append("\n",1))return 0;
    for(int i=0;i<cohort_n;i++)if(!cohort_hash(a[4],cohort_paths[i]))return 0;
    for(unsigned i=0;i<managed_dso_count;i++){
        int len=0;while(managed_dso_names[i][len])len++;
        if(!cohort_append(managed_dso_names[i],len)||!cohort_append("\n",1)||
           !cohort_hash(a[4],managed_dso_paths[i]))return 0;
        for(int j=0;j<64;j++)managed_dso_hashes[i][j]=cohort_record[cohort_len-65+j];
    }
    for(unsigned i=0;i<managed_arc_count;i++)if(!cohort_hash(a[4],managed_arc_paths[i]))return 0;
    if(cohort_mode==2) {
        int fd=regular(AT_FDCWD,approved_cohort);
        if(fd<0)return 0;
        int ok=1;
        for(int off=0;off<cohort_len&&ok;){
            unsigned long want=(unsigned long)(cohort_len-off);
            if(want>sizeof bytes)want=sizeof bytes;
            int n=f_read(fd,bytes,want);
            if(n!=(int)want){ok=0;break;}
            for(int j=0;j<n;j++)if(bytes[j]!=cohort_record[off+j]){ok=0;break;}
            off+=n;
        }
        if(ok&&f_read(fd,bytes,1)!=0)ok=0;
        if(S(close,fd,0,0)||!ok)return 0;
    }
    return 1;
}
static int cohort_publish(const char *base) {
    if(!join(cohort_published,base,"/cao.cohort"))return 0;
    int fd=create(cohort_published);
    if(fd<0)return 0;
    int ok=write_full(fd,cohort_record,cohort_len);
    return S(close,fd,0,0)==0&&ok;
}
static void cohort_cleanup(void) {
    if(*cohort_digest)S(unlink,cohort_digest,0,0);
    for(unsigned long i=0;i<closure_count;i++)if(*closure_paths[i])S(unlink,closure_paths[i],0,0);
    if(closure_paths)S(munmap,closure_paths,closure_count*sizeof(*closure_paths),0);
    for(int i=0;i<cohort_n;i++)if(*cohort_paths[i])S(unlink,cohort_paths[i],0,0);
    if(cohort_paths)S(munmap,cohort_paths,cohort_capacity*sizeof(*cohort_paths),0);
    if(cohort_record)S(munmap,cohort_record,record_capacity,0);
}
static char fresh_lock[4096],fresh_plan[4096],bundle[4096],bundle_csp[4096],bundle_app[4096],bundle_src[4096];
static long build_bundle(long argc,char **a,int mode) {
    int end=mode?8:7;
    int bound=mode>=3;
    if(argc!=(bound?13+2*mode+dynamic_work:end+1))return 1;
    for(int i=2;i<=end;i++)if(a[i][0]!='/')return 1;
    if(!set_stage(a[end]))return 1;
    int ok=0,owned=0,ready=0;
    if(!join(bundle,stage,"/build")||
       !join(fresh_lock,bundle,"/cao.resolved")||
       !join(fresh_plan,bundle,"/plan")||
       !join(bundle_app,bundle,"/app")||
       !join(bundle_csp,fresh_plan,"/build.csp"))goto out;
    if(cohort_mode&&!cohort_prepare(argc,a,mode-1))goto out;
    if(mode==1 || bound) {
        unsigned long total=0;
        if(S(mkdir,bundle,0700,0)!=0)goto out;
        owned=1;
        // Retain and use the same private lock snapshot, not two input reads.
        if(!snapshot(regular(AT_FDCWD,a[7]),fresh_lock,&total))goto out;
        char *cmd[]={a[2],bound?"--locked-v1":"--locked",a[4],a[5],a[6],fresh_lock,fresh_plan,0};
        ready=child(cmd,-1);
    } else if(mode==2) {
        char *cmd[]={a[7],a[2],a[4],a[5],a[6],bundle,0};
        ready=child(cmd,-1);
        owned=1; // This path lives inside our private staging directory.
    } else {
        char *cmd[]={a[2],"--lock-exact",a[4],a[5],a[6],bundle,0};
        owned=ready=child(cmd,-1);
    }
    if(!ready)goto out;
    int lock=regular(AT_FDCWD,fresh_lock), plan=regular(AT_FDCWD,bundle_csp);
    if(lock>=0)S(close,lock,0,0);
    if(plan>=0)S(close,plan,0,0);
    if(lock<0||plan<0)goto out;
    char *compile[]={a[2],a[3],a[4],bundle_csp,fresh_plan,bundle_app,0};
    if(bound) {
        if(!join(bundle_src,bundle,"/source.cao"))goto out;
        char *compose[]={a[2],"--compose-source",a[4],bundle_csp,fresh_plan,bundle_src,0};
        if(!child(compose,-1))goto out;
        const char *const verbs[]={"--native-bound-two","--native-bound-three","--native-bound-four"};
        unsigned long slots=(unsigned long)argc-5;
        char **link=arguments(slots);
        if(!link)goto out;
        link[0]=a[10];link[1]=(char*)(mode>5?"--native-bound-many":verbs[mode-3]);
        link[2]=a[9];link[3]=bundle_app;link[4]=bundle_src;
        for(int i=11;i<argc;i++)link[i-6]=a[i];
        int linked=child(link,-1);
        S(munmap,link,slots*sizeof(char*),0);
        if(!linked || S(unlink,bundle_src,0,0)!=0)goto out;
    } else if(!child(compile,-1))goto out;
    int app=regular(AT_FDCWD,bundle_app);
    struct stat st;
    if(app<0)goto out;
    int executable=S(fstat,app,&st,0)==0 && st.st_size>0 && (st.st_mode&S_IXUSR);
    S(close,app,0,0);
    if(executable&&(!cohort_mode||cohort_publish(bundle))&&sc(__NR_renameat2,AT_FDCWD,(long)bundle,AT_FDCWD,(long)a[end],1)==0)ok=1;
out:
    if(!ok&&owned) {
        {
            unsigned long count=0;
            int fd=regular(AT_FDCWD,bundle_csp);
            if(fd>=0){
                struct stat st;
                if(S(fstat,fd,&st,0)==0&&st.st_size>=0)csp_count((unsigned long)st.st_size,&count);
                S(close,fd,0,0);
            }
            for(unsigned long i=0;i<count;i++){
                char name[CSP_NAME_BYTES];csp_name(name,i,1);
                if(join(snap,fresh_plan,name))S(unlink,snap,0,0);
            }
            S(unlink,bundle_csp,0,0);
            S(rmdir,fresh_plan,0,0);
        }
        if(*bundle_src)S(unlink,bundle_src,0,0);
        S(unlink,bundle_app,0,0);
        if(*cohort_published)S(unlink,cohort_published,0,0);
        S(unlink,fresh_lock,0,0);
        S(rmdir,bundle,0,0);
    }
    if(cohort_mode)cohort_cleanup();
    S(rmdir,stage,0,0);
    return !ok;
}
// Short entry for a reconstructed workspace SDK. Restrict the helper
// names to the explicitly selected SDK and keep the existing bundle transaction.
static char sdk_paths[4][4096];
static int sdk_executable(const char *path) {
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    unsigned char h[64];
    struct stat st;
    int ok=f_read(fd,h,sizeof h)==sizeof h && S(fstat,fd,&st,0)==0 &&
        (st.st_mode&S_IXUSR) && h[0]==127 && h[1]=='E' && h[2]=='L' && h[3]=='F' &&
        h[4]==2 && h[5]==1 && h[6]==1 && (h[16]==2||h[16]==3) &&
        h[17]==0 && h[18]==62 && h[19]==0;
    S(close,fd,0,0);
    return ok;
}
static long sdk_bound(long argc,char **a,int count) {
    if(cohort_mode==2){
        if(argc!=13+2*count || a[argc-1][0]!='/')return 1;
        approved_cohort=a[--argc];
    }
    int base=12+2*count;
    if(argc!=base+dynamic_work || !*a[base-1])return 1;
    for(int i=2;i<base-1;i++){
        int object=i>=11&&!((i-11)&1);
        if(dynamic_work&&object&&a[i][0]!='/')return 1;
        if(object&&selector_prefix(a[11],"ar-closure:")){
            if(i!=11&&!eq(a[i],"ar-next"))return 1;
        }else if(a[i][0]!='/'&&!(object&&archive_selector(a[i])))return 1;
    }
    const char *const names[]={"/cao-workspace-replay","/cao-integrity"};
    for(int i=0;i<2;i++)if(!join(sdk_paths[i],a[2],names[i])||!sdk_executable(sdk_paths[i]))return 1;
    if(!join(sdk_paths[2],a[3],"/native-toolchain/experimental/linux-x64/cao-bound-schedule")||
       !sdk_executable(sdk_paths[2]))return 1;
    unsigned long slots=(unsigned long)argc+4;
    char **args=arguments(slots);
    if(!args)return 1;
    char *head[]={a[0],a[1],sdk_paths[0],sdk_paths[0],sdk_paths[1],a[4],a[5],a[6],a[7],a[3],sdk_paths[2]};
    for(int i=0;i<11;i++)args[i]=head[i];
    for(int i=8;i<argc;i++)args[i+3]=a[i];
    long result=build_bundle(argc+3,args,count+1);
    S(munmap,args,slots*sizeof(char*),0);
    return result;
}
static long sdk_bundle(long argc,char **a,int mode) {
    if(argc!=(mode==1?7:6))return 1;
    for(int i=2;i<argc;i++)if(a[i][0]!='/')return 1;
    const char *const names[]={"/cao-workspace-replay","/cao","/cao-integrity","/cao-workspace-range"};
    for(int i=0;i<(mode==2?4:3);i++)
        if(!join(sdk_paths[i],a[2],names[i])||!sdk_executable(sdk_paths[i]))return 1;
    char *args[]={a[0],a[1],sdk_paths[0],sdk_paths[1],sdk_paths[2],a[3],a[4],a[5],0,0};
    if(mode==1)args[8]=a[6];
    if(mode==2){args[7]=sdk_paths[3];args[8]=a[5];}
    return build_bundle(mode?9:8,args,mode);
}
static long sdk_pack(long argc,char **a){
    if(argc!=6)return 1;
    for(int i=2;i<argc;i++)if(a[i][0]!='/')return 1;
    if(!join(sdk_paths[0],a[2],"/cao-package-pack")||!sdk_executable(sdk_paths[0]))return 1;
    char *cmd[]={sdk_paths[0],a[2],a[3],a[4],a[5],0};
    return !child(cmd,-1);
}
static long sdk_install(long argc,char **a){
    if(argc!=7)return 1;
    for(int i=2;i<=4;i++)if(a[i][0]!='/')return 1;
    if(!join(sdk_paths[0],a[2],"/cao-package-pack")||!sdk_executable(sdk_paths[0]))return 1;
    char *cmd[]={sdk_paths[0],"--install",a[2],a[3],a[4],a[5],a[6],0};
    return !child(cmd,-1);
}
static long sdk_registry(long argc,char **a,int build){
    int first=build?5:4;
    if(argc<first+3||(argc-first)%3)return 1;
    for(int i=2;i<first;i++)if(a[i][0]!='/')return 1;
    if(!join(sdk_paths[0],a[2],"/cao-package-pack")||!sdk_executable(sdk_paths[0]))return 1;
    if((unsigned long)argc>~0UL/sizeof(char*)-1)return 1;
    unsigned long size=((unsigned long)argc+1)*sizeof(char*);
    register long r10 __asm__("r10")=0x22,r8 __asm__("r8")=-1,r9 __asm__("r9")=0;
    long mapped;
    __asm__ volatile("syscall":"=a"(mapped):"a"((long)__NR_mmap),"D"(0L),"S"(size),"d"(3L),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");
    if(mapped<0)return 1;
    char **cmd=(char**)mapped;
    cmd[0]=sdk_paths[0];cmd[1]=build?"--registry-build":"--registry";
    for(long i=2;i<argc;i++)cmd[i]=a[i];
    int ok=child(cmd,-1);
    S(munmap,cmd,size,0);
    return !ok;
}
#include "linux-x64-workspace-managed.reference.h"
__attribute__((used,noinline)) static long main_entry(long argc,char **a){
    if(argc>1&&eq(a[1],"--sdk-managed-author"))return managed_build(argc,a,0);
    if(argc>1&&eq(a[1],"--sdk-managed-replay"))return managed_build(argc,a,1);
    if(argc>1&&(eq(a[1],"--sdk-locked-bound-many")||eq(a[1],"--sdk-cohort-author-many")||eq(a[1],"--sdk-cohort-replay-many"))){
        if(eq(a[1],"--sdk-cohort-author-many"))cohort_mode=1;
        if(eq(a[1],"--sdk-cohort-replay-many"))cohort_mode=2;
        if(argc>0x7fffffffL-32)return 1;
        if(!cohort_mode){
            for(int base=16;base<argc;base+=2){
                if(eq(a[base],"--shared")||eq(a[base],"--shared-pin")||eq(a[base],"--dynamic")){
                    dynamic_work=(int)(argc-base);
                    if(dynamic_work>24&&!eq(a[base],"--dynamic"))return 1;
                    return sdk_bound(argc,a,(base-12)/2);
                }
            }
        }
        long rest=argc-12-(cohort_mode==2);
        if(rest<4||(rest&1))return 1;
        return sdk_bound(argc,a,(int)(rest/2));
    }
    const char *const author[]={"--sdk-cohort-author-two","--sdk-cohort-author-three","--sdk-cohort-author-four"};
    const char *const replay[]={"--sdk-cohort-replay-two","--sdk-cohort-replay-three","--sdk-cohort-replay-four"};
    for(int i=0;argc>1&&i<3;i++){
        if(eq(a[1],author[i])){cohort_mode=1;return sdk_bound(argc,a,i+2);}
        if(eq(a[1],replay[i])){cohort_mode=2;return sdk_bound(argc,a,i+2);}
    }
    if(argc>1 && eq(a[1],"--sdk-locked-bound-two"))return sdk_bound(argc,a,2);
    if(argc>1 && eq(a[1],"--sdk-locked-bound-three"))return sdk_bound(argc,a,3);
    if(argc>1 && eq(a[1],"--sdk-locked-bound-four"))return sdk_bound(argc,a,4);
    if(argc>1 && eq(a[1],"--sdk-registry"))return sdk_registry(argc,a,0);
    if(argc>1 && eq(a[1],"--sdk-registry-build"))return sdk_registry(argc,a,1);
    if(argc>1 && eq(a[1],"--sdk-install"))return sdk_install(argc,a);
    if(argc>1 && eq(a[1],"--sdk-pack"))return sdk_pack(argc,a);
    if(argc>1 && eq(a[1],"--sdk-exact"))return sdk_bundle(argc,a,0);
    if(argc>1 && eq(a[1],"--sdk-locked"))return sdk_bundle(argc,a,1);
    if(argc>1 && eq(a[1],"--sdk-range"))return sdk_bundle(argc,a,2);
    if(argc>1 && eq(a[1],"--exact"))return build_bundle(argc,a,0);
    if(argc>1 && eq(a[1],"--locked"))return build_bundle(argc,a,1);
    if(argc>1 && eq(a[1],"--range"))return build_bundle(argc,a,2);
    return 1;
}
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall main_entry\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
