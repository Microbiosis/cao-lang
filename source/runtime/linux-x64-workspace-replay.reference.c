// SPDX-License-Identifier: MIT
// Instruction-level development reference. Runtime uses its Cao ELF emitter.
#include <asm/unistd.h>
#include <fcntl.h>
#include <stddef.h>
#include <sys/stat.h>
#if defined(__aarch64__) || defined(__riscv)
#include <linux/stat.h>
#define CAO_TARGET_REPLAY 1
#if !defined(CAO_REPLAY_REFERENCE_LIBRARY) || defined(CAO_ROLE_VECTOR_TOOL)
#define CAO_ACTIVE_ROLE_VECTOR 1
#endif
#if !defined(CAO_REPLAY_REFERENCE_LIBRARY) || defined(CAO_REGISTRY_VECTOR_TOOL)
#define CAO_ACTIVE_REGISTRY_VECTOR 1
#endif
#if defined(__aarch64__)
#define CAO_ELF_MACHINE 183
#else
#define CAO_ELF_MACHINE 243
#endif
static char *runner, *self_path;
void *memset(void *p,int value,size_t n) {
    unsigned char *out=p;
    while(n--) *out++=(unsigned char)value;
    return p;
}
#else
#define CAO_ELF_MACHINE 62
#endif
static long sc(long n,long a,long b,long c,long d,long e) {
#if defined(__aarch64__)
    register long nr __asm__("x8")=n, r0 __asm__("x0")=a, r1 __asm__("x1")=b, r2 __asm__("x2")=c, r3 __asm__("x3")=d, r4 __asm__("x4")=e;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4):"memory","cc");
    return r0;
#elif defined(__riscv)
    register long nr __asm__("a7")=n, r0 __asm__("a0")=a, r1 __asm__("a1")=b, r2 __asm__("a2")=c, r3 __asm__("a3")=d, r4 __asm__("a4")=e;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4):"memory");
    return r0;
#else
    register long r10 __asm__("r10")=d, r8 __asm__("r8")=e;
    long out;
    __asm__ volatile("syscall":"=a"(out):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8):"rcx","r11","memory");
    return out;
#endif
}
#define S(n,a,b,c) sc(__NR_##n,(long)(a),(long)(b),(long)(c),0,0)
static char plan_path[4096];
static char stage[4096], snap[4096], composed[4096], digest[4096], image[4096];
static char lock[5+128*65+1], bytes[16384], sum[66], ehdr[64];
static char *const clean_env[]={"PATH=/nonexistent",0};
static int same(const char *a,const char *b,unsigned long n) {
    while(n--) if(*a++!=*b++) return 0;
    return 1;
}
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
#ifdef CAO_TARGET_REPLAY
    struct statx st;
#else
    struct stat st;
#endif
    int fd=S(openat,root,path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) return -1;
#ifdef CAO_TARGET_REPLAY
    if(sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_TYPE,(long)&st)<0 ||
       !(st.stx_mask&STATX_TYPE) || (st.stx_mode&S_IFMT)!=S_IFREG) {
#else
    if(S(fstat,fd,&st,0)<0 || (st.st_mode&S_IFMT)!=S_IFREG) {
#endif
        S(close,fd,0,0);return -1;
    }
    return fd;
}
static int create(const char *path) {
    return sc(__NR_openat,AT_FDCWD,(long)path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600,0);
}
#ifdef CAO_TARGET_REPLAY
static int target_helper(const char *path) {
    char h[20];
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    int n=f_read(fd,h,sizeof h);
    S(close,fd,0,0);
    return n==sizeof h&&same(h,"\177ELF\2\1\1",7)&&
        (h[16]==2||h[16]==3)&&!h[17]&&(unsigned char)h[18]==CAO_ELF_MACHINE&&!h[19];
}
#define REMOVE_FILE(path) S(unlinkat,AT_FDCWD,path,0)
#define REMOVE_DIR(path) S(unlinkat,AT_FDCWD,path,AT_REMOVEDIR)
#else
#define REMOVE_FILE(path) S(unlink,path,0,0)
#define REMOVE_DIR(path) S(rmdir,path,0,0)
#endif
static int child(char *const argv[],int stdout_fd) {
#ifdef CAO_TARGET_REPLAY
    char *wrapped[12];
    if(argv[0][0]!='/'||!target_helper(argv[0]))return 0;
    if(runner){
        wrapped[0]=runner;
        unsigned i=0;
        for(;i<11;i++)if(!(wrapped[i+1]=argv[i]))break;
        if(i>=11)return 0;
        argv=wrapped;
    }
    long pid=sc(__NR_clone,17,0,0,0,0);
    if(!pid) {
        if(stdout_fd>=0 && S(dup3,stdout_fd,1,0)<0) S(exit,1,0,0);
#else
    long pid=S(fork,0,0,0);
    if(!pid) {
        if(stdout_fd>=0 && S(dup2,stdout_fd,1,0)<0) S(exit,1,0,0);
#endif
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
#ifdef CAO_TARGET_REPLAY
    return S(mkdirat,AT_FDCWD,stage,0700)==0;
#else
    return S(mkdir,stage,0700,0)==0;
#endif
}
static int valid_hex(char c) {return (c>='0'&&c<='9')||(c>='a'&&c<='f');}
static void number_name(char *name,int k) {
    name[0]='0'+k/100; name[1]='0'+(k/10)%10; name[2]='0'+k%10;
}
static long author(long argc,char **a) {
    unsigned long total=0;
    int written=0,manifest=-1,ok=0;
    if(argc<5 || argc>132 || a[2][0]!='/' || a[3][0]!='/')return 1;
    for(int k=4;k<argc;k++) if(a[k][0]!='/')return 1;
    if(!set_stage(a[3]))return 1;
    if(!join(plan_path,stage,"/build.csp")||!join(digest,stage,"/digest"))goto done;
    manifest=create(plan_path);
    if(manifest<0 || !write_full(manifest,"CSP1\n",5))goto done;
    for(int k=4;k<argc;k++) {
        char name[]="/000.cao"; number_name(name+1,k-4);
        if(!join(snap,stage,name))goto done;
        int src=regular(AT_FDCWD,a[k]);
        if(src<0)goto done;
        int dest=create(snap);
        if(dest<0){S(close,src,0,0);goto done;}
        written++;
        int copied=copy(src,dest,&total);
        S(close,src,0,0);
        if(S(close,dest,0,0)<0 || !copied)goto done;
        int fd=create(digest);
        if(fd<0)goto done;
        char *args[]={a[2],"sha256",snap,0};
        int hashed=child(args,fd);
        S(close,fd,0,0);
        if(!hashed)goto done;
        fd=regular(AT_FDCWD,digest);
        if(fd<0)goto done;
        int n=f_read(fd,sum,sizeof sum);S(close,fd,0,0);
        if(n!=65 || sum[64]!='\n')goto done;
        for(int i=0;i<64;i++)if(!valid_hex(sum[i]))goto done;
        if(!write_full(manifest,sum,65) || REMOVE_FILE(digest)!=0)goto done;
    }
    int closed=S(close,manifest,0,0); manifest=-1;
    if(closed<0)goto done;
    if(sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[3],1)==0)ok=1;
done:
    if(manifest>=0)S(close,manifest,0,0);
    if(!ok) {
        for(int k=0;k<written;k++) {
            char name[]="/000.cao";number_name(name+1,k);
            if(join(snap,stage,name))REMOVE_FILE(snap);
        }
        if(*plan_path)REMOVE_FILE(plan_path);
        if(*digest)REMOVE_FILE(digest);
        REMOVE_DIR(stage);
    }
    return !ok;
}
// Reconstruct an approved source plan, without resolving new versions.
#ifdef CAO_ACTIVE_ROLE_VECTOR
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
static char locked_snapshot[4096];
#else
static char registry_rows[65537], locked_snapshot[4096];
#endif
#else
static char lock_rows[65537], registry_rows[65537], locked_snapshot[4096];
#endif
struct pin {char *name,*version,*manifest,*deps,*path;};
static struct pin pins[128];
static int eq(const char *a,const char *b) {
    while(*a&&*a==*b){a++;b++;}
    return *a==*b;
}
static int hex64(const char *s) {
    for(int j=0;j<64;j++)if(!valid_hex(s[j]))return 0;
    return !s[64];
}
static int word(const char *s,int version) {
    unsigned i=0;
    for(;*s;s++,i++) {
        char c=*s;
        if(i>=128 || !((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='-'||c=='_'||c=='.'||(version&&c=='+')))return 0;
    }
    return i>0;
}
static char *row(char **p) {
    char *start=*p,*s=start;
    while(*s&&*s!='\n')s++;
    if(!*s)return 0;
    *s=0;*p=s+1;
    return start;
}
static int columns(char *s,char **r,int n) {
    if(!s)return 0;
    for(int i=0;i<n;i++) {
        r[i]=s;
        while(*s&&*s!='\t')s++;
        if(s==r[i])return 0;
        if(i==n-1)return !*s;
        if(!*s)return 0;
        *s++=0;
    }
    return 0;
}
static char *read_rows(int root,const char *p,char *buf,unsigned cap) {
    int fd=regular(root,p);
    if(fd<0)return 0;
    int n=f_read(fd,buf,cap);S(close,fd,0,0);
    if(n<=0 || (unsigned)n==cap || buf[n-1]!='\n')return 0;
    for(int i=0;i<n;i++)if((unsigned char)buf[i]<32 && buf[i]!='\n' && buf[i]!='\t')return 0;
    buf[n]=0;
    return buf;
}
#define DIRFLAGS (O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC)
static int subdir(int root,const char *path) {
    int current=root;
    do {
        char part[129]; unsigned n=0;
        while(*path && *path!='/') {
            if(n==128)goto bad;
            part[n++]=*path++;
        }
        part[n]=0;
        if(!word(part,0)||eq(part,".")||eq(part,".."))goto bad;
        int next=S(openat,current,part,DIRFLAGS);
        if(current!=root)S(close,current,0,0);
        if(next<0)return -1;
        current=next;
        if(!*path)return current;
        path++;
    } while(1);
bad:
    if(current!=root)S(close,current,0,0);
    return -1;
}
static int snapshot(int fd,const char *path,unsigned long *total) {
    if(fd<0)return 0;
    int out=create(path),ok=out>=0 && copy(fd,out,total);
    S(close,fd,0,0);
    if(out>=0&&S(close,out,0,0)<0)ok=0;
    return ok;
}
static int verify_hash(const char *tool,const char *path,const char *expected) {
    int fd=create(digest);
    if(fd<0)return 0;
    char *args[]={(char*)tool,"sha256",(char*)path,0};
    int ok=child(args,fd);S(close,fd,0,0);
    if(!ok)return 0;
    fd=regular(AT_FDCWD,digest);
    if(fd<0)return 0;
    int n=f_read(fd,sum,sizeof sum);S(close,fd,0,0);
    return REMOVE_FILE(digest)==0 && n==65 && sum[64]=='\n' && same(sum,expected,64);
}
static char workspace_rows[65537], deps_rows[65537], discovery_rows[65537];
static struct {char *package,*entry;char hash[65];} requested[128];
static unsigned requested_count;
static int ident(const char *s);
#include "linux-workspace-version.reference.h"
#ifdef CAO_TARGET_REPLAY
#include "linux-armrv-object-limits.reference.h"
#define OBJECT_EXPLICIT 3
#define OBJECT_BASE discover_explicit
#ifdef CAO_ACTIVE_ROLE_VECTOR
#define OBJECT_CAP (CAO_ARM_RV_PLAN_NAMES-discover_explicit)
/* Anonymous private mappings, with explicit sixth syscall argument. */
static void *role_alloc(unsigned long bytes) {
    if(!bytes)return 0;
#if defined(__aarch64__)
    register long nr __asm__("x8")=__NR_mmap, r0 __asm__("x0")=0, r1 __asm__("x1")=bytes,
      r2 __asm__("x2")=3, r3 __asm__("x3")=0x22, r4 __asm__("x4")=-1, r5 __asm__("x5")=0;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory","cc");
#else
    register long nr __asm__("a7")=__NR_mmap, r0 __asm__("a0")=0, r1 __asm__("a1")=bytes,
      r2 __asm__("a2")=3, r3 __asm__("a3")=0x22, r4 __asm__("a4")=-1, r5 __asm__("a5")=0;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory","cc");
#endif
    return r0<0?0:(void*)r0;
}
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
/* Registry metadata has no row-number field. Read an exact regular-file
   snapshot and size the candidate vector by the actual number of rows.
   The only count bound here is the signed candidate index used by the solver. */
static char *read_registry_rows(int root,unsigned *rows) {
    int fd=regular(root,"cao.registry");
    if(fd<0)return 0;
    struct statx st;
    unsigned long n=0,at=0;
    char *buf=0,extra;
    unsigned count=0;
    if(sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_SIZE,(long)&st)<0||
       !(st.stx_mask&STATX_SIZE)||!st.stx_size||st.stx_size>(~0UL>>1)-1)goto bad;
    n=st.stx_size;
    buf=role_alloc(n+1);
    if(!buf)goto bad;
    while(at<n){
        unsigned chunk=n-at>65536?65536:(unsigned)(n-at);
        if(f_read(fd,buf+at,chunk)!=(int)chunk)goto bad;
        at+=chunk;
    }
    if(f_read(fd,&extra,1)!=0||buf[n-1]!='\n')goto bad;
    for(unsigned long i=0;i<n;i++){
        unsigned char c=buf[i];
        if(c=='\n'){
            if(count==0x7fffffffU)goto bad;
            count++;
        }else if(c<32&&c!='\t')goto bad;
    }
    buf[n]=0;
    S(close,fd,0,0);
    if(rows)*rows=count-1;
    return buf;
bad:
    if(buf)S(munmap,buf,n+1,0);
    S(close,fd,0,0);
    return 0;
}
#endif
/* CAO-DEPS-LOCK 1 is bounded by representable rows, not a byte quota.
   Header plus workspace digest <=128; package row <=396 (two 128-byte
   words and two 64-byte hashes); use row <=465 (three 128-byte words,
   fragment literal, 64-byte hash, separators and newline).
   The graph and plan enforce their own row counts during replay. */
enum { DEP_LOCK_MAX=128+48*396+CAO_ARM_RV_PLAN_NAMES*465 };
static char *read_dependency_lock(int root,const char *path,unsigned long *length) {
    int fd=regular(root,path);
    if(fd<0)return 0;
    struct statx st;
    char *buf=0;
    unsigned long n=0;
    if(sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_SIZE,(long)&st)<0||
       !(st.stx_mask&STATX_SIZE)||!st.stx_size||st.stx_size>DEP_LOCK_MAX)goto bad;
    n=st.stx_size;
    buf=role_alloc(n+1);
    if(!buf)goto bad;
    char extra;
    if(f_read(fd,buf,n)!=(int)n||f_read(fd,&extra,1)!=0||buf[n-1]!='\n')goto bad;
    for(unsigned long i=0;i<n;i++)
        if((unsigned char)buf[i]<32&&buf[i]!='\n'&&buf[i]!='\t')goto bad;
    buf[n]=0;
    S(close,fd,0,0);
    if(length)*length=n;
    return buf;
bad:
    if(buf)S(munmap,buf,n+1,0);
    S(close,fd,0,0);
    return 0;
}
#else
/* Uncalled replay routines in the other target tool reference translation
   units retain their original dead storage layout. They are not role
   discovery/build entry points; the real three tools use the vector. */
#define OBJECT_DISCOVERED 15
#define OBJECT_CAP (16-discover_explicit)
#endif
#define OBJECT_EXPLICIT_OK(n) ((n)==1||(n)==3)
#else
#define OBJECT_EXPLICIT 1
#define OBJECT_DISCOVERED 8
#define OBJECT_BASE OBJECT_EXPLICIT
#define OBJECT_CAP OBJECT_DISCOVERED
#define OBJECT_EXPLICIT_OK(n) ((n)==OBJECT_EXPLICIT)
#endif
// Object workspace discovers explicitly declared obj-* fragments.
static int discover_mode;
static unsigned discover_explicit,discovered_count;
struct discovered_object {char package[65],entry[65],hash[65];};
#ifdef CAO_ACTIVE_ROLE_VECTOR
static struct discovered_object *discovered;
static unsigned discovered_capacity;
static int reserve_discovered(void){
    if(discovered_count==OBJECT_CAP)return 0;
    if(discovered_count<discovered_capacity)return 1;
    unsigned next=discovered_capacity?2*discovered_capacity:8;
    if(next>OBJECT_CAP)next=OBJECT_CAP;
    unsigned long bytes=(unsigned long)next*sizeof(*discovered);
    void *p;
    if(discovered_capacity){
        long v=sc(__NR_mremap,(long)discovered,(unsigned long)discovered_capacity*sizeof(*discovered),bytes,1,0);
        p=v<0?0:(void*)v;
    }else p=role_alloc(bytes);
    if(!p)return 0;
    discovered=p;discovered_capacity=next;return 1;
}
#else
static struct discovered_object discovered[OBJECT_DISCOVERED];
#endif
#ifndef CAO_TARGET_REPLAY
static struct discovered_object discovered_dso[8],discovered_arc[8];static unsigned dso_count,arc_count;
#endif
// Recheck the pinned package graph, not the registry's latest versions.
// The native solver uses at most 48 selected packages / 2048 requirements.
static unsigned graph_count,graph_requirements;
static unsigned long graph_roots,graph_edges[48];
static int effect_mask(char *s);
static int version_limit(const char *s,unsigned limit){
    unsigned n=0;while(s[n]&&n<=limit)n++;return n<=limit;
}
static int graph_matches(const char *version,const char *spec){
    struct parsed_version v,r;
    int mode=*spec=='^'?1:*spec=='~'?2:0;
    if(!version_limit(version,64)||!version_limit(spec,65)||
       !parse_version(version,&v)||!parse_version(spec+(mode!=0),&r))return 0;
    if(!mode)return eq(version,spec);
    if(v.pre||r.pre||r.build)return 0;
    int cmp=0;
    for(unsigned i=0;i<3;i++)if(v.core[i]!=r.core[i]){
        cmp=v.core[i]>r.core[i]?1:-1;break;
    }
    if(cmp<0||v.core[0]!=r.core[0])return 0;
    if(mode==2||!r.core[0]){
        if(v.core[1]!=r.core[1])return 0;
        if(mode==1&&!r.core[1]&&v.core[2]!=r.core[2])return 0;
    }
    return 1;
}
static int graph_require(const char *name,const char *spec,int parent){
    if(++graph_requirements>2048||!ident(name))return 0;
    for(unsigned i=0;i<graph_count;i++)if(eq(pins[i].name,name)){
        if(!graph_matches(pins[i].version,spec))return 0;
        if(parent<0)graph_roots|=1UL<<i;
        else graph_edges[parent]|=1UL<<i;
        return 1;
    }
    return 0;
}
static int graph_deps(int dir,const char *hash,const char *tool,unsigned parent){
    unsigned long size=0;
    if(!snapshot(regular(dir,"cao.deps"),locked_snapshot,&size)||!verify_hash(tool,locked_snapshot,hash))return 0;
    char *p=read_rows(AT_FDCWD,locked_snapshot,deps_rows,sizeof deps_rows),*r[4];
    if(REMOVE_FILE(locked_snapshot)!=0||!p)return 0;
    char *head=row(&p);int v2=eq(head,"CAO-DEPS\t2");
    if(!v2&&!eq(head,"CAO-DEPS\t1"))return 0;
    for(unsigned n=0;*p;n++){
        char *line=row(&p);
        if(n==128)return 0;
        if(v2&&same(line,"effect\t",7)){
            if(!columns(line,r,4)||!(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||
               !ident(r[2])||effect_mask(r[3])<0)return 0;
        }else if(!columns(line,r,3)||!eq(r[0],"require")||!graph_require(r[1],r[2],parent))return 0;
    }
    return 1;
}
static int graph_complete(void){
    if(!graph_roots||!graph_count||graph_count>48)return 0;
    unsigned long reachable=graph_roots;
    for(;;){
        unsigned long next=reachable;
        for(unsigned i=0;i<graph_count;i++)if(reachable&(1UL<<i))next|=graph_edges[i];
        if(next==reachable)break;
        reachable=next;
    }
    // Every pinned package must be reachable; no hidden extra package,
    // and every requirement was already matched to its pinned version.
    if(reachable!=(1UL<<graph_count)-1)return 0;
    while(reachable){
        unsigned long leaves=0;
        for(unsigned i=0;i<graph_count;i++)
            if((reachable&(1UL<<i))&&!(graph_edges[i]&reachable))leaves|=1UL<<i;
        if(!leaves)return 0;
        reachable&=~leaves;
    }
    return 1;
}
static int string_rank(const char *a,const char *b){
    while(*a&&*a==*b){a++;b++;}
    return (unsigned char)*a-(unsigned char)*b;
}
static void string_copy(char *to,const char *from){
    while((*to++=*from++)){}
}
static int collect_manifest(int dir,const char *name,const char *version,const char *hash,const char *tool){
    unsigned long size=0;
    if(!snapshot(regular(dir,"cao.package"),locked_snapshot,&size)||
       !verify_hash(tool,locked_snapshot,hash))return 0;
    char *p=read_rows(AT_FDCWD,locked_snapshot,discovery_rows,sizeof discovery_rows),*r[4];
    if(REMOVE_FILE(locked_snapshot)!=0||!p||!eq(row(&p),"CAO-PACKAGE\t1")||
       !columns(row(&p),r,3)||!eq(r[0],"package")||!eq(r[1],name)||!eq(r[2],version)||
       !ident(name)||!columns(row(&p),r,2)||!eq(r[0],"license")||!hex64(r[1])||!*p)return 0;
    char *kinds[128],*entries[128];
    for(unsigned n=0;*p;n++){
        if(n==128||!columns(row(&p),r,4)||!eq(r[0],"file")||
           !(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||
           !ident(r[2])||!hex64(r[3]))return 0;
        for(unsigned j=0;j<n;j++)if(eq(kinds[j],r[1])&&eq(entries[j],r[2]))return 0;
        kinds[n]=r[1];entries[n]=r[2];
        if(!eq(r[1],"fragment"))continue;
        int explicit=0;
        for(unsigned j=0;j<requested_count;j++){
            if(eq(requested[j].package,name)&&eq(requested[j].entry,r[2])){
                for(unsigned k=0;k<65;k++)requested[j].hash[k]=r[3][k];
                explicit=1;
            }
        }
#ifdef CAO_TARGET_REPLAY
        if(!discover_mode||explicit||!same(r[2],"obj-",4)||!r[2][4])continue;
#ifdef CAO_ACTIVE_ROLE_VECTOR
        if(!reserve_discovered())return 0;
#else
        if(discovered_count>=OBJECT_CAP)return 0;
#endif
        unsigned j=discovered_count++;
        // Insertion ordering by (package, fragment), independent of manifest
        // row order and registry enumeration. The manifest hash still pins it.
        while(j){
            struct discovered_object *prev=discovered+j-1;
            int cmp=string_rank(prev->package,name);
            if(cmp<0||(cmp==0&&string_rank(prev->entry,r[2])<0))break;
            if(cmp==0&&eq(prev->entry,r[2]))return 0;
            string_copy(discovered[j].package,prev->package);
            string_copy(discovered[j].entry,prev->entry);
            string_copy(discovered[j].hash,prev->hash);j--;
        }
        string_copy(discovered[j].package,name);
        string_copy(discovered[j].entry,r[2]);
        string_copy(discovered[j].hash,r[3]);
#else
        if(!discover_mode||explicit||!r[2][0])continue;
        struct discovered_object *list=discovered;
        unsigned *count=&discovered_count,cap=OBJECT_CAP;
#ifndef CAO_TARGET_REPLAY
        if(same(r[2],"dso-",4)&&r[2][4]){list=discovered_dso;count=&dso_count;cap=8;}
        else if(same(r[2],"arc-",4)&&r[2][4]){list=discovered_arc;count=&arc_count;cap=8;}
        else
#endif
        if(!same(r[2],"obj-",4)||!r[2][4])continue;
        if(*count>=cap)return 0;
        unsigned j=(*count)++;
        // Each group is canonical by (package, fragment).
        while(j){
            struct discovered_object *prev=list+j-1;
            int cmp=string_rank(prev->package,name);
            if(cmp<0||(cmp==0&&string_rank(prev->entry,r[2])<0))break;
            if(cmp==0&&eq(prev->entry,r[2]))return 0;
            list[j]=*prev;j--;
        }
        string_copy(list[j].package,name);
        string_copy(list[j].entry,r[2]);
        string_copy(list[j].hash,r[3]);
#endif

    }
    return 1;
}
static int requested_complete(void){
    for(unsigned i=0;i<requested_count;i++)if(!hex64(requested[i].hash))return 0;
    return requested_count!=0;
}

static int effect_mask(char *s) {
    if(eq(s,"pure"))return 0;
    int mask=0;
    for(;;) {
        char *end=s;
        while(*end&&*end!=',')end++;
        int more=*end!=0;
        *end=0;
        int bit=eq(s,"read")?1:eq(s,"write")?2:eq(s,"spawn")?4:0;
        if(!bit || (mask&bit))return -1;
        mask|=bit;
        if(!more)return mask;
        s=end+1;
    }
}
static int workspace_policy(const char *path,const char *hash,const char *tool,int *budget,int *count) {
    unsigned long size=0;
    if(!snapshot(regular(AT_FDCWD,path),locked_snapshot,&size) ||
       !verify_hash(tool,locked_snapshot,hash))return 0;
    char *p=read_rows(AT_FDCWD,locked_snapshot,workspace_rows,sizeof workspace_rows);
    if(REMOVE_FILE(locked_snapshot)!=0 || !p)return 0;
    char *head=row(&p),*r[4];
    int v1=eq(head,"CAO-WORKSPACE\t1");
    if(eq(head,"CAO-OBJECT-WORKSPACE\t1")){
        int roots=0;
        discover_mode=1;
        if(!graph_count||graph_count>48)return 0;
        for(int rows=0;*p;rows++){
            if(rows==128)return 0;
            char *line=row(&p);
            if(same(line,"require\t",8)){
                if(!columns(line,r,3)||!graph_require(r[1],r[2],-1))return 0;
                roots++;
            }else{
                if(discover_explicit==OBJECT_EXPLICIT||!columns(line,r,4)||!eq(r[0],"use")||
                   !ident(r[1])||!eq(r[2],"fragment")||!ident(r[3]))return 0;
                for(unsigned j=0;j<discover_explicit;j++)
                    if(eq(requested[j].package,r[1])&&eq(requested[j].entry,r[3]))return 0;
                requested[discover_explicit].package=r[1];
                requested[discover_explicit++].entry=r[3];
            }
        }
        requested_count=discover_explicit;
        return roots&&OBJECT_EXPLICIT_OK(discover_explicit);
    }
    if(!v1&&(!eq(head,"CAO-WORKSPACE\t2") || !columns(row(&p),r,2) ||
       !eq(r[0],"allow") || (*budget=effect_mask(r[1]))<0))return 0;
    int roots=0,n=0;
    for(int rows=0;*p;rows++) {
        if(rows==128)return 0;
        char *line=row(&p);
        if(same(line,"require\t",8)){
            if(!columns(line,r,3)||!graph_require(r[1],r[2],-1))return 0;
            roots++;
        }else{
            if(!columns(line,r,4)||!eq(r[0],"use")||!ident(r[1])||
               !eq(r[2],"fragment")||!ident(r[3]))return 0;
            requested[n].package=r[1];
            requested[n++].entry=r[3];
        }
    }
    *count=n;requested_count=(unsigned)n;
    return roots&&n;
}
static int declared_allowed(int root,const char *hash,const char *entry,const char *tool,int budget) {
    unsigned long size=0;
    if(eq(hash,"-")||!snapshot(regular(root,"cao.deps"),locked_snapshot,&size)||
       !verify_hash(tool,locked_snapshot,hash))return 0;
    char *p=read_rows(AT_FDCWD,locked_snapshot,deps_rows,sizeof deps_rows);
    if(REMOVE_FILE(locked_snapshot)!=0 || !p || !eq(row(&p),"CAO-DEPS\t2"))return 0;
    int selected=-1;
    for(int rows=0;*p;rows++) {
        if(rows==128)return 0;
        char *line=row(&p),*r[4];
        if(same(line,"require\t",8)){
            if(!columns(line,r,3)||!word(r[1],0))return 0;
        }else{
            if(!columns(line,r,4)||!eq(r[0],"effect")||
               !(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||!word(r[2],0))return 0;
            int mask=effect_mask(r[3]);
            if(mask<0)return 0;
            if(eq(r[1],"fragment")&&eq(r[2],entry)){
                if(selected>=0)return 0;
                selected=mask;
            }
        }
    }
    return selected>=0 && !(selected&~budget);
}
#ifdef CAO_TARGET_REPLAY
#define V1_ARG
#define V1_DEFAULT
#define V1_REJECT
#else
#define V1_ARG ,int v1_only
#define V1_DEFAULT ,0
#define V1_REJECT || (discover_mode!=(v1_only==2)) || (v1_only==1&&budget>=0)
#endif
static long locked(long argc,char **a V1_ARG) {
    int root=-1,manifest=-1,staged=0,n=0,uses=0,written=0,ok=0,budget=-1,count=0;
    unsigned long total=0;
    char *r[6],*p,*line;
    if(argc!=7)return 1;
    for(int i=2;i<7;i++)if(a[i][0]!='/')return 1;
    root=S(openat,AT_FDCWD,a[3],DIRFLAGS);
    if(root<0)return 1;
#ifdef CAO_ACTIVE_ROLE_VECTOR
    p=read_dependency_lock(AT_FDCWD,a[5],0);
#else
    p=read_rows(AT_FDCWD,a[5],lock_rows,sizeof lock_rows);
#endif
    if(!p || !eq(row(&p),"CAO-DEPS-LOCK\t1") ||
       !columns(row(&p),r,2) || !eq(r[0],"workspace") || !hex64(r[1]))goto done;
    char *workspace_hash=r[1];
    while(*p && !same(p,"use\t",4)) {
        line=row(&p);
        if(n==128 || !columns(line,r,5) || !eq(r[0],"package") ||
           !word(r[1],0) || !word(r[2],1) || !hex64(r[3]) ||
           !(hex64(r[4])||eq(r[4],"-")))goto done;
        for(int i=0;i<n;i++)if(eq(pins[i].name,r[1]))goto done;
        pins[n++]=(struct pin){r[1],r[2],r[3],r[4],0};
    }
    if(!n || n>48 || !*p)goto done;
    graph_count=(unsigned)n;
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
    char *q=read_registry_rows(root,0);
#else
    char *q=read_rows(root,"cao.registry",registry_rows,sizeof registry_rows);
#endif
    if(!q || !eq(row(&q),"CAO-REGISTRY\t1"))goto done;
    while(*q) {
        if(!columns(row(&q),r,4)||!eq(r[0],"package")||!word(r[1],0)||!word(r[2],1))goto done;
        for(int i=0;i<n;i++)if(eq(pins[i].name,r[1])&&eq(pins[i].version,r[2])){
            if(pins[i].path)goto done;
            pins[i].path=r[3];
        }
    }
    if(!set_stage(a[6]))goto done;
    staged=1;
    if(!join(locked_snapshot,stage,"/metadata")||!join(digest,stage,"/digest")||!join(plan_path,stage,"/build.csp")||
       (!workspace_policy(a[4],workspace_hash,a[2],&budget,&count) V1_REJECT))goto done;
    for(int i=0;i<n;i++) {
        struct pin *b=pins+i;
        if(!b->path)goto done;
        int dir=subdir(root,b->path);
        if(dir<0)goto done;
        int verified=collect_manifest(dir,b->name,b->version,b->manifest,a[2]);
        if(verified) {
            if(eq(b->deps,"-")){
                int d=S(openat,dir,"cao.deps",O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
                if(d>=0)S(close,d,0,0);
                verified=d==-2;
            }else{
                verified=graph_deps(dir,b->deps,a[2],(unsigned)i);
            }
        }
        S(close,dir,0,0);
        if(!verified)goto done;
    }
    if(!requested_complete()||!graph_complete())goto done;
    manifest=create(plan_path);
    if(manifest<0 || !write_full(manifest,"CSP1\n",5))goto done;
    while(*p) {
#ifdef CAO_ACTIVE_ROLE_VECTOR
        if(uses==(discover_mode?CAO_ARM_RV_PLAN_NAMES:128))goto done;
        if(!columns(row(&p),r,6)||!eq(r[0],"use")||
#else
        if(uses==128||!columns(row(&p),r,6)||!eq(r[0],"use")||
#endif
           !eq(r[3],"fragment")||!word(r[4],0)||!hex64(r[5]))goto done;
        if((unsigned)uses<requested_count){
            if(!eq(requested[uses].package,r[1])||!eq(requested[uses].entry,r[4])||
               !eq(requested[uses].hash,r[5]))goto done;
        }else{
            if(discover_mode){
                #ifdef CAO_TARGET_REPLAY
                if((unsigned)(uses-OBJECT_BASE)>=discovered_count)goto done;
                struct discovered_object *o=discovered+uses-OBJECT_BASE;
#else
                unsigned offset=(unsigned)(uses-OBJECT_BASE);
                struct discovered_object *o;
#ifndef CAO_TARGET_REPLAY
                if(offset>=discovered_count){
                    offset-=discovered_count;
                    if(offset<arc_count){
                        o=discovered_arc+offset;
                        if(!offset&&!write_full(manifest,"ARC1\n",5))goto done;
                    }else{
                        offset-=arc_count;
                        if(offset>=dso_count)goto done;
                        o=discovered_dso+offset;
                        if(!offset&&!write_full(manifest,"DSO1\n",5))goto done;
                    }
                }else
#endif
                {
                    if(offset>=discovered_count)goto done;
                    o=discovered+offset;
                }
#endif
                if(!eq(o->package,r[1])||!eq(o->entry,r[4])||!eq(o->hash,r[5]))goto done;
            }else goto done;
        }
        int chosen=-1;
        for(int i=0;i<n;i++)if(eq(pins[i].name,r[1])&&eq(pins[i].version,r[2]))chosen=i;
        if(chosen<0)goto done;
        int dir=subdir(root,pins[chosen].path);
        if(dir<0)goto done;
        if(budget>=0 && !declared_allowed(dir,pins[chosen].deps,r[4],a[2],budget)){
            S(close,dir,0,0);goto done;
        }
        int fragment_dir=S(openat,dir,"fragments",DIRFLAGS);S(close,dir,0,0);
        if(fragment_dir<0)goto done;
        char filename[134],name[]="/000.cao"; unsigned k=0;
        while(r[4][k]){filename[k]=r[4][k];k++;}
        for(int j=0;j<5;j++)filename[k+j]=".cao"[j];
        number_name(name+1,uses);
        if(!join(snap,stage,name)){S(close,fragment_dir,0,0);goto done;}
        written=uses+1;
        int copied=snapshot(regular(fragment_dir,filename),snap,&total);
        S(close,fragment_dir,0,0);
        if(!copied||!verify_hash(a[2],snap,r[5])||
           !write_full(manifest,r[5],64)||!write_full(manifest,"\n",1))goto done;
        uses++;
    }
    int closed=S(close,manifest,0,0);manifest=-1;
    if(discover_mode)count=OBJECT_BASE+(int)discovered_count;
#ifdef CAO_TARGET_REPLAY
    if(discover_mode&&discover_explicit==1&&discovered_count<2)goto done;
#else
    if(discover_mode&&!arc_count&&discovered_count<2)goto done;
    if(discover_mode)count+=(int)(dso_count+arc_count);
#endif
    if(uses && uses==count && closed==0 && sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[6],1)==0)ok=1;
done:
    S(close,root,0,0);
    if(manifest>=0)S(close,manifest,0,0);
    if(staged&&!ok) {
        for(int i=0;i<written;i++){
            char name[]="/000.cao";number_name(name+1,i);
            if(join(snap,stage,name))REMOVE_FILE(snap);
        }
        if(*plan_path)REMOVE_FILE(plan_path);
        if(*digest)REMOVE_FILE(digest);
        if(*locked_snapshot)REMOVE_FILE(locked_snapshot);
        REMOVE_DIR(stage);
    }
    return !ok;
}
// Bounded first-lock profile: exact canonical numeric versions only.
struct candidate {char *name,*version,*path;};
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
static struct candidate *candidates;
#else
static struct candidate candidates[128];
#endif
static unsigned candidates_len, selected_len;
static struct fresh_pin {
    struct candidate *c;
    char manifest[65],deps[65];
    unsigned char edge[48],state;
} fresh_pins[48];
#ifdef CAO_ACTIVE_ROLE_VECTOR
struct raw_use {char *name,*entry;char digest[65];};
static struct raw_use raw_use_explicit[128],*raw_use=raw_use_explicit;
#else
static struct raw_use {char *name,*entry;char digest[65];} raw_use[128];
#endif
static unsigned use_len;
static char scan[65537], fresh_lock[4096], fresh_plan[4096], workspace_digest[65];
static int ident(const char *s) {
    if(*s<'a'||*s>'z')return 0;
    for(int j=0;*s;s++,j++)
        if(j==64 || !((*s>='a'&&*s<='z')||(*s>='0'&&*s<='9')||*s=='-'))return 0;
    return 1;
}
static int core_version(const char *s) {
    for(int part=0;part<3;part++) {
        unsigned long value=0;
        if(*s<'0'||*s>'9'||(*s=='0'&&s[1]>='0'&&s[1]<='9'))return 0;
        do {
            unsigned d=*s++-'0';
            if(value>(~0UL-d)/10)return 0;
            value=value*10+d;
        }while(*s>='0'&&*s<='9');
        if(part<2 && *s++!='.')return 0;
    }
    return !*s;
}
static int rank(const char *a,const char *b) {
    while(*a&&*a==*b){a++;b++;}
    return (unsigned char)*a-(unsigned char)*b;
}
static int select_exact(const char *name,const char *version) {
    if(!ident(name)||!core_version(version))return -1;
    for(unsigned i=0;i<selected_len;i++)
        if(eq(fresh_pins[i].c->name,name))
            return eq(fresh_pins[i].c->version,version)?(int)i:-1;
    if(selected_len==48)return -1;
    for(unsigned i=0;i<candidates_len;i++)if(eq(candidates[i].name,name)&&eq(candidates[i].version,version)){
        fresh_pins[selected_len].c=candidates+i;
        return selected_len++;
    }
    return -1;
}
static int lock_fresh_hash(const char *tool) {
    int fd=create(digest);
    if(fd<0)return 0;
    char *args[]={(char*)tool,"sha256",locked_snapshot,0};
    int ok=child(args,fd);S(close,fd,0,0);
    if(!ok)return 0;
    fd=regular(AT_FDCWD,digest);if(fd<0)return 0;
    int n=f_read(fd,sum,sizeof sum);S(close,fd,0,0);
    return REMOVE_FILE(digest)==0 && n==65 && sum[64]=='\n' &&
           (sum[64]=0,hex64(sum));
}
static char *fresh_read(int fd,const char *tool,char *out,char *buffer) {
    unsigned long size=0;
    if(!snapshot(fd,locked_snapshot,&size)||!lock_fresh_hash(tool))return 0;
    for(int i=0;i<65;i++)out[i]=sum[i];
    char *p=read_rows(AT_FDCWD,locked_snapshot,buffer,65537);
    return REMOVE_FILE(locked_snapshot)==0?p:0;
}
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
/* Keep ordinary registry validation proportional to the actual rows rather than
   repeatedly scanning all earlier candidates. Hashes select buckets only;
   exact string comparisons remain the duplicate authority. */
static unsigned long registry_hash(unsigned long h,const char *s) {
    while(*s){h^=(unsigned char)*s++;h*=1099511628211UL;}
    return (h^0xff)*1099511628211UL;
}
static int registry_insert(unsigned *slots,unsigned long mask,
                           const char *first,const char *second,int path) {
    unsigned long h=registry_hash(14695981039346656037UL,first);
    if(second)h=registry_hash(h,second);
    unsigned long i=h&mask;
    while(slots[i]){
        struct candidate *c=candidates+(slots[i]-1);
        if(path?eq(first,c->path):(eq(first,c->name)&&eq(second,c->version)))return 0;
        i=(i+1)&mask;
    }
    slots[i]=candidates_len+1;
    return 1;
}
#endif
static int registry_exact(int root) {
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
    unsigned capacity=0;
    char *p=read_registry_rows(root,&capacity),*r[4];
    if(!p||!capacity||!eq(row(&p),"CAO-REGISTRY\t1"))return 0;
    candidates=role_alloc((unsigned long)capacity*sizeof *candidates);
    if(!candidates)return 0;
    unsigned long slots=2;
    while(slots<2UL*capacity)slots*=2;
    unsigned *keys=role_alloc(slots*sizeof *keys),*paths=role_alloc(slots*sizeof *paths);
    if(!keys||!paths)return 0;
#else
    unsigned capacity=128;
    char *p=read_rows(root,"cao.registry",registry_rows,sizeof registry_rows),*r[4];
    if(!p||!eq(row(&p),"CAO-REGISTRY\t1"))return 0;
#endif
    while(*p) {
        if(candidates_len==capacity||!columns(row(&p),r,4)||!eq(r[0],"package")||
           !ident(r[1])||!word(r[2],1))return 0;
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
        if(!registry_insert(keys,slots-1,r[1],r[2],0)||
           !registry_insert(paths,slots-1,r[3],0,1))return 0;
#else
        for(unsigned i=0;i<candidates_len;i++)
            if((eq(candidates[i].name,r[1])&&eq(candidates[i].version,r[2]))||
               eq(candidates[i].path,r[3]))return 0;
#endif
        candidates[candidates_len++]=(struct candidate){r[1],r[2],r[3]};
    }
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
    S(munmap,keys,slots*sizeof *keys,0);
    S(munmap,paths,slots*sizeof *paths,0);
#endif
    return candidates_len>0;
}
static int workspace_exact(const char *path,const char *tool) {
    char *p=fresh_read(regular(AT_FDCWD,path),tool,workspace_digest,workspace_rows),*r[4];
    if(!p)return 0;
    char *head=row(&p);
    if(eq(head,"CAO-WORKSPACE\t2")) {
        if(!columns(row(&p),r,2)||!eq(r[0],"allow")||effect_mask(r[1])<0)return 0;
    }else if(!eq(head,"CAO-WORKSPACE\t1"))return 0;
    for(int k=0;*p;k++) {
        char *line=row(&p);
        if(k==128)return 0;
        if(same(line,"require\t",8)){
            if(!columns(line,r,3)||select_exact(r[1],r[2])<0)return 0;
        }else{
            if(!columns(line,r,4)||!eq(r[0],"use")||!ident(r[1])||
               !eq(r[2],"fragment")||!ident(r[3]))return 0;
            raw_use[use_len].name=r[1];
            raw_use[use_len++].entry=r[3];
        }
    }
    return selected_len&&use_len;
}
static int fresh_package(struct fresh_pin *b,int dir,const char *tool) {
    char *p=fresh_read(regular(dir,"cao.package"),tool,b->manifest,scan),*r[4];
    if(!p||!eq(row(&p),"CAO-PACKAGE\t1")||!columns(row(&p),r,3)||
       !eq(r[0],"package")||!eq(r[1],b->c->name)||!eq(r[2],b->c->version)||
       !columns(row(&p),r,2)||!eq(r[0],"license")||!hex64(r[1])||!*p)return 0;
    char *kinds[128],*entries[128];
    for(int n=0;*p;n++) {
        if(n==128||!columns(row(&p),r,4)||!eq(r[0],"file")||
           !(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||
           !ident(r[2])||!hex64(r[3]))return 0;
        for(int j=0;j<n;j++)if(eq(kinds[j],r[1])&&eq(entries[j],r[2]))return 0;
        kinds[n]=r[1];entries[n]=r[2];
        if(eq(r[1],"fragment"))
            for(unsigned u=0;u<use_len;u++)
                if(eq(raw_use[u].name,b->c->name)&&eq(raw_use[u].entry,r[2]))
                    for(int j=0;j<65;j++)raw_use[u].digest[j]=r[3][j];
    }
    int d=S(openat,dir,"cao.deps",O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(d==-2){b->deps[0]='-';return 1;}
    if(d<0)return 0;
    S(close,d,0,0);
    p=fresh_read(regular(dir,"cao.deps"),tool,b->deps,scan);
    if(!p)return 0;
    char *head=row(&p);
    int v2=eq(head,"CAO-DEPS\t2");
    if(!v2&&!eq(head,"CAO-DEPS\t1"))return 0;
    for(int n=0;*p;n++){
        char *line=row(&p);
        if(n==128)return 0;
        if(v2&&same(line,"effect\t",7)){
            if(!columns(line,r,4)||effect_mask(r[3])<0)return 0;
        }else{
            if(!columns(line,r,3)||!eq(r[0],"require"))return 0;
            int i=select_exact(r[1],r[2]);
            if(i<0)return 0;
            b->edge[i]=1;
        }
    }
    return 1;
}
static int acyclic(unsigned i) {
    struct fresh_pin *b=fresh_pins+i;
    if(b->state)return b->state==2;
    b->state=1;
    for(unsigned j=0;j<selected_len;j++)if(b->edge[j]&&!acyclic(j))return 0;
    b->state=2;return 1;
}
static int write_text(int fd,const char *s) {
    const char *end=s;
    while(*end)end++;
    return write_full(fd,s,end-s);
}
static int record(int fd,const char **r,unsigned n) {
    for(unsigned i=0;i<n;i++)
        if(!write_text(fd,r[i])||!write_full(fd,i+1==n?"\n":"\t",1))return 0;
    return 1;
}
static int write_fresh(int fd) {
    if(!write_text(fd,"CAO-DEPS-LOCK\t1\n")||
       !record(fd,(const char *[]){"workspace",workspace_digest},2))return 0;
    unsigned emitted[48]={0};
    for(unsigned i=0;i<selected_len;i++){
        int best=-1;
        for(unsigned j=0;j<selected_len;j++)
            if(!emitted[j]&&(best<0||rank(fresh_pins[j].c->name,fresh_pins[best].c->name)<0))best=j;
        struct fresh_pin *b=fresh_pins+best;
        emitted[best]=1;
        if(!record(fd,(const char *[]){"package",b->c->name,b->c->version,b->manifest,b->deps},5))return 0;
    }
    for(unsigned i=0;i<use_len;i++) {
        struct raw_use *u=raw_use+i;
        struct candidate *c=0;
        for(unsigned j=0;j<selected_len;j++)if(eq(fresh_pins[j].c->name,u->name))c=fresh_pins[j].c;
        if(!c||!hex64(u->digest)||!record(fd,(const char *[]){"use",c->name,c->version,"fragment",u->entry,u->digest},6))return 0;
    }
    return 1;
}
static long first_lock(long argc,char **a) {
    int root=-1,fd=-1,staged=0,ok=0;
    if(argc!=6)return 1;
    for(int k=2;k<6;k++)if(a[k][0]!='/')return 1;
    root=S(openat,AT_FDCWD,a[3],DIRFLAGS);
    if(root<0||!registry_exact(root)||!set_stage(a[5]))goto out;
    staged=1;
    if(!join(locked_snapshot,stage,"/metadata")||!join(digest,stage,"/digest")||
       !join(fresh_lock,stage,"/cao.resolved")||!join(fresh_plan,stage,"/plan")||
       !workspace_exact(a[4],a[2]))goto out;
    for(unsigned i=0;i<selected_len;i++){
        struct fresh_pin *b=fresh_pins+i;
        int dir=subdir(root,b->c->path);
        if(dir<0)goto out;
        int accept=fresh_package(b,dir,a[2]);
        S(close,dir,0,0);if(!accept)goto out;
    }
    for(unsigned i=0;i<selected_len;i++)if(!acyclic(i))goto out;
    fd=create(fresh_lock);
    if(fd<0||!write_fresh(fd))goto out;
    int closed=S(close,fd,0,0);fd=-1;
#ifdef CAO_TARGET_REPLAY
    char *wrapped[]={self_path,"--runner",runner,"--locked",a[2],a[3],a[4],fresh_lock,fresh_plan,0};
    char *plain[]={self_path,"--locked",a[2],a[3],a[4],fresh_lock,fresh_plan,0};
    char **args=runner?wrapped:plain;
#else
    char *args[]={"/proc/self/exe","--locked",a[2],a[3],a[4],fresh_lock,fresh_plan,0};
#endif
    if(closed==0&&child(args,-1)&&sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[5],1)==0)ok=1;
out:
    if(fd>=0)S(close,fd,0,0);
    if(root>=0)S(close,root,0,0);
    if(staged&&!ok){
        for(unsigned i=0;*fresh_plan && i<use_len;i++){
            char name[]="/000.cao";number_name(name+1,i);
            if(join(snap,fresh_plan,name))REMOVE_FILE(snap);
        }
        if(*fresh_plan){
            if(join(snap,fresh_plan,"/build.csp"))REMOVE_FILE(snap);
            REMOVE_DIR(fresh_plan);
        }
        if(*fresh_lock)REMOVE_FILE(fresh_lock);
        if(*locked_snapshot)REMOVE_FILE(locked_snapshot);
        if(*digest)REMOVE_FILE(digest);
        REMOVE_DIR(stage);
    }
    return !ok;
}
__attribute__((used, noinline)) static long replay(long argc,char **a) {
#ifdef CAO_TARGET_REPLAY
    self_path=a[0];
    if(argc>=3&&eq(a[1],"--runner")){
        if(a[2][0]!='/'||self_path[0]!='/')return 1;
        runner=a[2]; a+=2; argc-=2;
    }
#endif
    int plan=-1,root=-1,output=-1,staged=0,pass=0;
    unsigned long total=0;
    if(argc>1 && a[1][0]=='-' && same(a[1],"--author",9))return author(argc,a);
#ifndef CAO_TARGET_REPLAY
    if(argc==7&&eq(a[1],"--locked-objects"))return locked(argc,a,2);
#endif
    if(argc>1 && a[1][0]=='-' && same(a[1],"--locked",9))return locked(argc,a V1_DEFAULT);
    if(argc>1 && a[1][0]=='-' && eq(a[1],"--lock-exact"))return first_lock(argc,a);
#ifndef CAO_TARGET_REPLAY
    int source_only=0;
    if(argc==7&&eq(a[1],"--locked-v1"))return locked(argc,a,1);
    if(argc==6&&eq(a[1],"--compose-source"))source_only=1;
#endif
    if(argc!=6) goto done;
#ifdef CAO_TARGET_REPLAY
    for(int k=1;k<=5;k++) if(a[k][0]!='/') goto done;
#else
    for(int k=source_only?2:1;k<=5;k++) if(a[k][0]!='/') goto done;
#endif
    plan=regular(AT_FDCWD,a[3]);
    if(plan<0) goto done;
    int n=f_read(plan,lock,sizeof lock);
    S(close,plan,0,0);plan=-1;
    if(n<70 || n>(int)sizeof lock-1 || (n-5)%65 || !same(lock,"CSP1\n",5))goto done;
    for(int off=5;off<n;off+=65) {
        for(int j=0;j<64;j++)if(!valid_hex(lock[off+j]))goto done;
        if(lock[off+64]!='\n')goto done;
    }
    root=S(openat,AT_FDCWD,a[4],O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(root<0 || !set_stage(a[5]))goto done;
    staged=1;
    if(!join(snap,stage,"/fragment.cao")||!join(composed,stage,"/app.cao")||
       !join(digest,stage,"/digest")||!join(image,stage,"/app"))goto done;
    output=create(composed);
    if(output<0)goto done;
    for(int k=0;k<(n-5)/65;k++) {
        char name[]="000.cao";
        number_name(name,k);
        int src=regular(root,name);
        if(src<0)goto done;
        int dest=create(snap);
        if(dest<0){S(close,src,0,0);goto done;}
        unsigned long size=0;
        int ok=copy(src,dest,&size);
        S(close,src,0,0);S(close,dest,0,0);
        if(!ok || size>~0UL-total)goto done;
        int fd=create(digest);
        if(fd<0)goto done;
        char *hash_args[]={a[2],"sha256",snap,0};
        ok=child(hash_args,fd);
        S(close,fd,0,0);
        if(!ok)goto done;
        fd=regular(AT_FDCWD,digest); if(fd<0)goto done;
        int z=f_read(fd,sum,sizeof sum);S(close,fd,0,0);
        if(z!=65 || sum[64]!='\n' || !same(sum,lock+5+k*65,64))goto done;
        fd=regular(AT_FDCWD,snap);if(fd<0)goto done;
        ok=copy(fd,output,&total);S(close,fd,0,0);
        if(!ok || REMOVE_FILE(digest)!=0 || REMOVE_FILE(snap)!=0)goto done;
    }
#ifdef CAO_TARGET_REPLAY
    S(close,output,0,0);output=-1;
#else
    int closed=S(close,output,0,0);output=-1;
    if(closed<0)goto done;
    if(source_only) {
        pass=sc(__NR_renameat2,AT_FDCWD,(long)composed,AT_FDCWD,(long)a[5],1)==0;
        goto done;
    }
#endif
#ifdef CAO_TARGET_REPLAY
    char *compile_args[]={a[1],composed,image,0};
#else
    char *compile_args[]={a[1],"linux-x64",composed,image,0};
#endif
    if(!child(compile_args,-1))goto done;
    int f=regular(AT_FDCWD,image);
    if(f<0)goto done;
    int z=f_read(f,ehdr,sizeof ehdr);S(close,f,0,0);
    if(z!=64 || !same(ehdr,"\177ELF\2\1\1",7) || ehdr[16]!=2 || ehdr[17] || (unsigned char)ehdr[18]!=CAO_ELF_MACHINE || ehdr[19])goto done;
    if(sc(__NR_renameat2,AT_FDCWD,(long)image,AT_FDCWD,(long)a[5],1)!=0)goto done;
    pass=1;
done:
    if(plan>=0)S(close,plan,0,0);
    if(root>=0)S(close,root,0,0);
    if(output>=0)S(close,output,0,0);
    if(staged) {
        if(*snap) REMOVE_FILE(snap);
        if(*digest) REMOVE_FILE(digest);
        if(*composed) REMOVE_FILE(composed);
        if(*image) REMOVE_FILE(image);
        REMOVE_DIR(stage);
    }
    return !pass;
}
#ifndef CAO_REPLAY_REFERENCE_LIBRARY
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl replay\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall replay\nli a7,93\necall\n");
#else
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall replay\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
#endif
#endif
