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
#if !defined(CAO_REPLAY_REFERENCE_LIBRARY) || defined(CAO_REGISTRY_VECTOR_TOOL)
#define CAO_ACTIVE_REGISTRY_VECTOR 1
#endif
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
static char bytes[16384], sum[66], ehdr[64];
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
#include "linux-workspace-plan.reference.h"
static __attribute__((unused)) void number_name(char *name,int k) {
    name[0]='0'+k/100; name[1]='0'+(k/10)%10; name[2]='0'+k%10;
}
static long author(long argc,char **a) {
    unsigned long total=0;
    unsigned long written=0;
    int manifest=-1,ok=0;
    if(argc<5 || a[2][0]!='/' || a[3][0]!='/')return 1;
    for(long k=4;k<argc;k++) if(a[k][0]!='/')return 1;
    if(!set_stage(a[3]))return 1;
    if(!join(plan_path,stage,"/build.csp")||!join(digest,stage,"/digest"))goto done;
    manifest=create(plan_path);
    if(manifest<0 || !write_full(manifest,"CSP1\n",5))goto done;
    for(long k=4;k<argc;k++) {
        char name[CSP_NAME_BYTES]; csp_name(name,(unsigned long)(k-4),1);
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
        for(unsigned long k=0;k<written;k++) {
            char name[CSP_NAME_BYTES];csp_name(name,k,1);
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
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
static char locked_snapshot[4096];
#else
static char registry_rows[65537], locked_snapshot[4096];
#endif
#endif
struct pin {char *name,*version,*manifest,*deps,*path;};
static struct pin *pins;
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
static __attribute__((unused)) char *read_rows(int root,const char *p,char *buf,unsigned cap) {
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
/* Anonymous private mappings, with explicit sixth syscall argument. */
static void *role_alloc(unsigned long bytes) {
    if(!bytes)return 0;
#if defined(__aarch64__)
    register long nr __asm__("x8")=__NR_mmap, r0 __asm__("x0")=0, r1 __asm__("x1")=bytes,
      r2 __asm__("x2")=3, r3 __asm__("x3")=0x22, r4 __asm__("x4")=-1, r5 __asm__("x5")=0;
    __asm__ volatile("svc #0":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory","cc");
#elif defined(__riscv)
    register long nr __asm__("a7")=__NR_mmap, r0 __asm__("a0")=0, r1 __asm__("a1")=bytes,
      r2 __asm__("a2")=3, r3 __asm__("a3")=0x22, r4 __asm__("a4")=-1, r5 __asm__("a5")=0;
    __asm__ volatile("ecall":"+r"(r0):"r"(nr),"r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r5):"memory","cc");
#else
    register long r10 __asm__("r10")=0x22,r8 __asm__("r8")=-1,r9 __asm__("r9")=0;
    long r0;
    __asm__ volatile("syscall":"=a"(r0):"a"((long)__NR_mmap),"D"(0L),"S"(bytes),"d"(3L),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");
#endif
    return r0<0?0:(void*)r0;
}
/* Grow by checked element counts; mappings are zero initialized. */
static int grow_vector(void **ptr,unsigned *capacity,unsigned need,unsigned long width){
    if(need<=*capacity)return 1;
    if(need>0x7fffffffU)return 0;
    unsigned next=*capacity?*capacity:16;
    while(next<need){if(next>0x7fffffffU/2){next=need;break;}next*=2;}
    if(width>~0UL/next)return 0;
    void *p=role_alloc(width*next);
    if(!p)return 0;
    if(*ptr){
        unsigned char *from=*ptr,*to=p;
        for(unsigned long i=0;i<width*(*capacity);i++)to[i]=from[i];
        S(munmap,*ptr,width*(*capacity),0);
    }
    *ptr=p;*capacity=next;return 1;
}
/* Regular-file snapshot with exact EOF and checked allocation; there is no
   dependency metadata byte quota. Count only complete LF-terminated rows. */
static char *read_table(int root,const char *path,unsigned *rows,unsigned long *length){
    int fd=regular(root,path);
    if(fd<0)return 0;
    unsigned long n=0,at=0;char *buf=0,extra;unsigned count=0;
#ifdef CAO_TARGET_REPLAY
    struct statx st;
    if(sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_SIZE,(long)&st)<0||
       !(st.stx_mask&STATX_SIZE)||!st.stx_size||st.stx_size>(~0UL>>1)-1)goto bad;
    n=st.stx_size;
#else
    struct stat st;
    if(S(fstat,fd,&st,0)<0||st.st_size<=0||(unsigned long)st.st_size>(~0UL>>1)-1)goto bad;
    n=st.st_size;
#endif
    buf=role_alloc(n+1);if(!buf)goto bad;
    while(at<n){
        unsigned chunk=n-at>65536?65536:(unsigned)(n-at);
        if(f_read(fd,buf+at,chunk)!=(int)chunk)goto bad;
        at+=chunk;
    }
    if(f_read(fd,&extra,1)!=0||buf[n-1]!='\n')goto bad;
    for(unsigned long i=0;i<n;i++){
        unsigned char c=buf[i];
        if(c=='\n'){if(count==0x7fffffffU)goto bad;count++;}
        else if(c<32&&c!='\t')goto bad;
    }
    buf[n]=0;S(close,fd,0,0);
    if(rows)*rows=count;
    if(length)*length=n;
    return buf;
bad:
    if(buf)S(munmap,buf,n+1,0);
    S(close,fd,0,0);return 0;
}
/* Metadata identity index: exact (kind,name) keys, in original row order.
   Size is derived from the validated LF table; no per-package row quota. */
struct meta_entry { const char *name; unsigned kind, seen; };
struct meta_index { struct meta_entry *entries; unsigned *slots; unsigned count,capacity; unsigned long slot_count; };
static unsigned meta_kind(const char *s){
    return eq(s,"fragment")?0:eq(s,"tool")?1:eq(s,"example")?2:3;
}
static void meta_release(struct meta_index *m){
    if(m->entries)S(munmap,m->entries,(unsigned long)m->capacity*sizeof *m->entries,0);
    if(m->slots)S(munmap,m->slots,m->slot_count*sizeof *m->slots,0);
}
static int meta_init(struct meta_index *m,const char *data,unsigned long size){
    if(!data)return 0;
    unsigned long count=0;
    for(unsigned long i=0;i<size;i++)if(data[i]=='\n'){if(count==0x7fffffffU)return 0;count++;}
    if(!count||count>~0UL/sizeof *m->entries)return 0;
    m->capacity=count;m->slot_count=2;
    while(m->slot_count<2UL*count)m->slot_count*=2;
    if(m->slot_count>~0UL/sizeof *m->slots)return 0;
    m->entries=role_alloc((unsigned long)count*sizeof *m->entries);
    m->slots=role_alloc(m->slot_count*sizeof *m->slots);
    return m->entries&&m->slots;
}
static unsigned long meta_slot(const struct meta_index *m,unsigned kind,const char *name){
    unsigned long hash=14695981039346656037UL^kind,mask=m->slot_count-1;
    for(const char *p=name;*p;p++){hash^=(unsigned char)*p;hash*=1099511628211UL;}
    unsigned long at=hash&mask;
    while(m->slots[at]){
        const struct meta_entry *e=m->entries+m->slots[at]-1;
        if(e->kind==kind&&eq(e->name,name))break;
        at=(at+1)&mask;
    }
    return at;
}
static int meta_insert(struct meta_index *m,unsigned kind,const char *name){
    if(kind>=3||m->count>=m->capacity)return 0;
    unsigned long at=meta_slot(m,kind,name);
    if(m->slots[at])return 0;
    m->entries[m->count]=(struct meta_entry){name,kind,0};
    m->slots[at]=++m->count;
    return 1;
}
static __attribute__((unused)) int meta_effect(struct meta_index *m,unsigned kind,const char *name){
    if(kind>=3)return 0;
    unsigned entry=m->slots[meta_slot(m,kind,name)];
    if(!entry||m->entries[entry-1].seen)return 0;
    m->entries[entry-1].seen=1;return 1;
}
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
static char *read_registry_rows(int root,unsigned *rows){
    unsigned count;
    char *p=read_table(root,"cao.registry",&count,0);
    if(p&&rows)*rows=count-1;
    return p;
}
#endif
static char *read_dependency_lock(int root,const char *path,unsigned long *length){
    return read_table(root,path,0,length);
}
struct requested_use {char *package,*entry;char hash[65];};
static struct requested_use *requested;
static unsigned requested_count,requested_capacity;
static int ident(const char *s);
#include "linux-workspace-version.reference.h"
#ifdef CAO_TARGET_REPLAY
#include "linux-armrv-object-limits.reference.h"
#define OBJECT_EXPLICIT 3
#define OBJECT_BASE discover_explicit
#ifdef CAO_ACTIVE_ROLE_VECTOR
#define OBJECT_CAP (CAO_ARM_RV_PLAN_ROLES-discover_explicit)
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
#define OBJECT_BASE OBJECT_EXPLICIT
/* Signed replay row count, including app and bounded mixed roles. */
#define OBJECT_CAP (0x7fffffffU-1-16)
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
#elif !defined(CAO_TARGET_REPLAY)
static struct discovered_object *discovered;
static unsigned discovered_capacity;
#else
static struct discovered_object discovered[OBJECT_DISCOVERED];
#endif
#ifndef CAO_TARGET_REPLAY
static struct discovered_object *discovered_dso,*discovered_arc;static unsigned dso_count,dso_capacity,arc_count,arc_capacity;
#endif
// Sparse adjacency and iterative DFS. All requirements are checked before
// traversal, including duplicate edges; no bit-width or recursion-depth quota.
struct graph_node {unsigned head;unsigned char root,state;};
struct graph_edge {unsigned to,next;};
struct graph_frame {unsigned node,edge;};
static struct graph_node *graph_nodes;
static struct graph_edge *graph_edges;
static unsigned graph_count,graph_capacity,graph_length,graph_edge_capacity;
static int graph_begin(unsigned count){
    if(!count||!grow_vector((void**)&graph_nodes,&graph_capacity,count,sizeof *graph_nodes))return 0;
    for(unsigned i=0;i<count;i++)graph_nodes[i]=(struct graph_node){0,0,0};
    graph_count=count;graph_length=0;return 1;
}
static int graph_add(unsigned to,int parent){
    if(to>=graph_count)return 0;
    if(parent<0){graph_nodes[to].root=1;return 1;}
    if((unsigned)parent>=graph_count||!grow_vector((void**)&graph_edges,&graph_edge_capacity,graph_length+1,sizeof *graph_edges))return 0;
    graph_edges[graph_length++]=(struct graph_edge){to,graph_nodes[parent].head};
    graph_nodes[parent].head=graph_length;return 1;
}
static int graph_complete(void){
    struct graph_frame *stack=role_alloc((unsigned long)graph_count*sizeof *stack);
    if(!stack)return 0;
    unsigned done=0,depth=0;int ok=0;
    for(unsigned i=0;i<graph_count;i++){
        if(!graph_nodes[i].root||graph_nodes[i].state)continue;
        graph_nodes[i].state=1;stack[depth++]=(struct graph_frame){i,graph_nodes[i].head};
        while(depth){
            struct graph_frame *f=stack+depth-1;
            if(!f->edge){graph_nodes[f->node].state=2;done++;depth--;continue;}
            struct graph_edge e=graph_edges[f->edge-1];f->edge=e.next;
            unsigned j=e.to;
            if(graph_nodes[j].state==1)goto out;
            if(!graph_nodes[j].state){
                graph_nodes[j].state=1;stack[depth++]=(struct graph_frame){j,graph_nodes[j].head};
            }
        }
    }
    ok=done==graph_count;
out:
    S(munmap,stack,(unsigned long)graph_count*sizeof *stack,0);
    return ok;
}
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
    if(!ident(name))return 0;
    for(unsigned i=0;i<graph_count;i++)if(eq(pins[i].name,name))
        return graph_matches(pins[i].version,spec)&&graph_add(i,parent);
    return 0;
}
static int graph_deps(int dir,const char *hash,const char *tool,unsigned parent){
    unsigned long size=0,len=0;
    if(!snapshot(regular(dir,"cao.deps"),locked_snapshot,&size)||!verify_hash(tool,locked_snapshot,hash))return 0;
    char *buf=read_table(AT_FDCWD,locked_snapshot,0,&len),*p=buf,*r[4];
    int ok=0;
    if(REMOVE_FILE(locked_snapshot)!=0||!p)goto out;
    char *head=row(&p);int v2=eq(head,"CAO-DEPS\t2");
    if(!v2&&!eq(head,"CAO-DEPS\t1"))goto out;
    while(*p){
        char *line=row(&p);
        if(v2&&same(line,"effect\t",7)){
            if(!columns(line,r,4)||!(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||
               !ident(r[2])||effect_mask(r[3])<0)goto out;
        }else if(!columns(line,r,3)||!eq(r[0],"require")||!graph_require(r[1],r[2],parent))goto out;
    }
    ok=1;
out:
    if(buf)S(munmap,buf,len+1,0);
    return ok;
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
    unsigned long len=0;
    char *buf=read_table(AT_FDCWD,locked_snapshot,0,&len),*p=buf,*r[4];
    struct meta_index idx={0};int ok=0;
    if(REMOVE_FILE(locked_snapshot)!=0||!p||!meta_init(&idx,buf,len)||!eq(row(&p),"CAO-PACKAGE\t1")||
       !columns(row(&p),r,3)||!eq(r[0],"package")||!eq(r[1],name)||!eq(r[2],version)||
       !ident(name)||!columns(row(&p),r,2)||!eq(r[0],"license")||!hex64(r[1])||!*p)goto out;
    while(*p){
        if(!columns(row(&p),r,4)||!eq(r[0],"file")||
           !(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||
           !ident(r[2])||!hex64(r[3]))goto out;
        if(!meta_insert(&idx,meta_kind(r[1]),r[2]))goto out;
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
        if(!reserve_discovered())goto out;
#else
        if(discovered_count>=OBJECT_CAP)goto out;
#endif
        unsigned j=discovered_count++;
        // Insertion ordering by (package, fragment), independent of manifest
        // row order and registry enumeration. The manifest hash still pins it.
        while(j){
            struct discovered_object *prev=discovered+j-1;
            int cmp=string_rank(prev->package,name);
            if(cmp<0||(cmp==0&&string_rank(prev->entry,r[2])<0))break;
            if(cmp==0&&eq(prev->entry,r[2]))goto out;
            string_copy(discovered[j].package,prev->package);
            string_copy(discovered[j].entry,prev->entry);
            string_copy(discovered[j].hash,prev->hash);j--;
        }
        string_copy(discovered[j].package,name);
        string_copy(discovered[j].entry,r[2]);
        string_copy(discovered[j].hash,r[3]);
#else
        if(!discover_mode||explicit||!r[2][0])continue;
        struct discovered_object *list;
        unsigned *count;
        if(same(r[2],"dso-",4)&&r[2][4]){
            if(dso_count>=OBJECT_CAP-discovered_count-arc_count||
               !grow_vector((void**)&discovered_dso,&dso_capacity,dso_count+1,sizeof *discovered_dso))goto out;
            list=discovered_dso;count=&dso_count;
        }else if(same(r[2],"arc-",4)&&r[2][4]){
            if(arc_count>=OBJECT_CAP-discovered_count-dso_count||
               !grow_vector((void**)&discovered_arc,&arc_capacity,arc_count+1,sizeof *discovered_arc))goto out;
            list=discovered_arc;count=&arc_count;
        }else{
            if(!same(r[2],"obj-",4)||!r[2][4])continue;
            if(discovered_count>=OBJECT_CAP-arc_count-dso_count||
               !grow_vector((void**)&discovered,&discovered_capacity,discovered_count+1,sizeof *discovered))goto out;
            list=discovered;count=&discovered_count;
        }
        unsigned j=(*count)++;
        // Each group is canonical by (package, fragment).
        while(j){
            struct discovered_object *prev=list+j-1;
            int cmp=string_rank(prev->package,name);
            if(cmp<0||(cmp==0&&string_rank(prev->entry,r[2])<0))break;
            if(cmp==0&&eq(prev->entry,r[2]))goto out;
            list[j]=*prev;j--;
        }
        string_copy(list[j].package,name);
        string_copy(list[j].entry,r[2]);
        string_copy(list[j].hash,r[3]);
#endif

    }
    ok=1;
out:
    meta_release(&idx);if(buf)S(munmap,buf,len+1,0);
    return ok;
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
    char *p=read_table(AT_FDCWD,locked_snapshot,0,0);
    if(REMOVE_FILE(locked_snapshot)!=0 || !p)return 0;
    char *head=row(&p),*r[4];
    int v1=eq(head,"CAO-WORKSPACE\t1");
    if(eq(head,"CAO-OBJECT-WORKSPACE\t1")){
        int roots=0;
        discover_mode=1;
        if(!graph_count)return 0;
        while(*p){
            char *line=row(&p);
            if(same(line,"require\t",8)){
                if(!columns(line,r,3)||!graph_require(r[1],r[2],-1))return 0;
                roots=1;
            }else{
                if(discover_explicit==OBJECT_EXPLICIT||!grow_vector((void**)&requested,&requested_capacity,discover_explicit+1,sizeof *requested)||!columns(line,r,4)||!eq(r[0],"use")||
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
    while(*p) {
        char *line=row(&p);
        if(same(line,"require\t",8)){
            if(!columns(line,r,3)||!graph_require(r[1],r[2],-1))return 0;
            roots=1;
        }else{
            if(!grow_vector((void**)&requested,&requested_capacity,(unsigned)n+1,sizeof *requested)||!columns(line,r,4)||!eq(r[0],"use")||!ident(r[1])||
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
    unsigned long len=0;
    char *buf=read_table(AT_FDCWD,locked_snapshot,0,&len),*p=buf;
    int ok=0;
    if(REMOVE_FILE(locked_snapshot)!=0 || !p || !eq(row(&p),"CAO-DEPS\t2"))goto out;
    int selected=-1;
    while(*p) {
        char *line=row(&p),*r[4];
        if(same(line,"require\t",8)){
            if(!columns(line,r,3)||!word(r[1],0))goto out;
        }else{
            if(!columns(line,r,4)||!eq(r[0],"effect")||
               !(eq(r[1],"fragment")||eq(r[1],"tool")||eq(r[1],"example"))||!word(r[2],0))goto out;
            int mask=effect_mask(r[3]);
            if(mask<0)goto out;
            if(eq(r[1],"fragment")&&eq(r[2],entry)){
                if(selected>=0)goto out;
                selected=mask;
            }
        }
    }
    ok=selected>=0 && !(selected&~budget);
out:
    if(buf)S(munmap,buf,len+1,0);
    return ok;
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
    unsigned pin_capacity=0;
    p=read_dependency_lock(AT_FDCWD,a[5],0);
    if(!p || !eq(row(&p),"CAO-DEPS-LOCK\t1") ||
       !columns(row(&p),r,2) || !eq(r[0],"workspace") || !hex64(r[1]))goto done;
    char *workspace_hash=r[1];
    while(*p && !same(p,"use\t",4)) {
        line=row(&p);
        if(!grow_vector((void**)&pins,&pin_capacity,(unsigned)n+1,sizeof *pins) || !columns(line,r,5) || !eq(r[0],"package") ||
           !word(r[1],0) || !word(r[2],1) || !hex64(r[3]) ||
           !(hex64(r[4])||eq(r[4],"-")))goto done;
        for(int i=0;i<n;i++)if(eq(pins[i].name,r[1]))goto done;
        pins[n++]=(struct pin){r[1],r[2],r[3],r[4],0};
    }
    if(!n || !*p || !graph_begin((unsigned)n))goto done;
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
        if(discover_mode&&uses==CAO_ARM_RV_PLAN_ROLES)goto done;
        if(!columns(row(&p),r,6)||!eq(r[0],"use")||
#else
        if(!columns(row(&p),r,6)||!eq(r[0],"use")||
#endif
           !eq(r[3],"fragment")||!word(r[4],0)||!hex64(r[5]))goto done;
        if(uses==0x7fffffff)goto done;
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
        char filename[134],name[CSP_NAME_BYTES]; unsigned k=0;
        while(r[4][k]){filename[k]=r[4][k];k++;}
        for(int j=0;j<5;j++)filename[k+j]=".cao"[j];
        csp_name(name,(unsigned long)uses,1);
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
            char name[CSP_NAME_BYTES];csp_name(name,(unsigned long)i,1);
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
struct candidate {char *name,*version,*path;unsigned long group;};
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
static struct candidate *candidates;
#else
static struct candidate candidates[128];
#endif
static unsigned candidates_len, selected_len;
static struct fresh_pin {
    struct candidate *c;
    char manifest[65],deps[65];
} *fresh_pins;
static unsigned long name_mask;
static unsigned *name_slots,*selected_by_name;
struct raw_use {char *name,*entry;char digest[65];};
static struct raw_use *raw_use;
static unsigned use_len,use_capacity;
static char fresh_lock[4096], fresh_plan[4096], workspace_digest[65];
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
static int selected_name(const char *name);
static int select_exact(const char *name,const char *version) {
    if(!ident(name)||!core_version(version))return -1;
    int prior=selected_name(name);
    if(prior>=0)return eq(fresh_pins[prior].c->version,version)?prior:-1;
    if(selected_len>=candidates_len)return -1;
    for(unsigned i=0;i<candidates_len;i++)if(eq(candidates[i].name,name)&&eq(candidates[i].version,version)){
        fresh_pins[selected_len].c=candidates+i;
        selected_by_name[candidates[i].group]=selected_len+1;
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
static char *fresh_read_dynamic(int fd,const char *tool,char *out,unsigned long *len){
    unsigned long size=0;
    if(!snapshot(fd,locked_snapshot,&size)||!lock_fresh_hash(tool))return 0;
    for(int i=0;i<65;i++)out[i]=sum[i];
    char *p=read_table(AT_FDCWD,locked_snapshot,0,len);
    if(REMOVE_FILE(locked_snapshot)!=0)return 0;
    return p;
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
static int setup_selection(void){
    unsigned long count=2;
    while(count<2UL*candidates_len)count*=2;
    name_mask=count-1;
    name_slots=role_alloc(count*sizeof *name_slots);
    selected_by_name=role_alloc(count*sizeof *selected_by_name);
    fresh_pins=role_alloc((unsigned long)candidates_len*sizeof *fresh_pins);
    if(!name_slots||!selected_by_name||!fresh_pins)return 0;
    for(unsigned i=0;i<candidates_len;i++){
        unsigned long h=14695981039346656037UL;
        const char *p=candidates[i].name;
        while(*p){h^=(unsigned char)*p++;h*=1099511628211UL;}
        unsigned long slot=h&name_mask;
        while(name_slots[slot]&&!eq(candidates[name_slots[slot]-1].name,candidates[i].name))slot=(slot+1)&name_mask;
        if(!name_slots[slot])name_slots[slot]=i+1;
        candidates[i].group=slot;
    }
    return 1;
}
static int selected_name(const char *name){
    unsigned long h=14695981039346656037UL;
    const char *p=name;
    while(*p){h^=(unsigned char)*p++;h*=1099511628211UL;}
    unsigned long slot=h&name_mask;
    while(name_slots[slot]){
        if(eq(candidates[name_slots[slot]-1].name,name))return (int)selected_by_name[slot]-1;
        slot=(slot+1)&name_mask;
    }
    return -1;
}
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
        candidates[candidates_len++]=(struct candidate){r[1],r[2],r[3],0};
    }
#ifdef CAO_ACTIVE_REGISTRY_VECTOR
    S(munmap,keys,slots*sizeof *keys,0);
    S(munmap,paths,slots*sizeof *paths,0);
#endif
    return candidates_len>0&&setup_selection();
}
static int workspace_exact(const char *path,const char *tool) {
    char *p=fresh_read_dynamic(regular(AT_FDCWD,path),tool,workspace_digest,0),*r[4];
    if(!p)return 0;
    char *head=row(&p);
    if(eq(head,"CAO-WORKSPACE\t2")) {
        if(!columns(row(&p),r,2)||!eq(r[0],"allow")||effect_mask(r[1])<0)return 0;
    }else if(!eq(head,"CAO-WORKSPACE\t1"))return 0;
    while(*p) {
        char *line=row(&p);
        if(same(line,"require\t",8)){
            if(!columns(line,r,3))return 0;
            int i=select_exact(r[1],r[2]);
            if(i<0||!graph_add((unsigned)i,-1))return 0;
        }else{
            if(!grow_vector((void**)&raw_use,&use_capacity,use_len+1,sizeof *raw_use)||!columns(line,r,4)||!eq(r[0],"use")||!ident(r[1])||
               !eq(r[2],"fragment")||!ident(r[3]))return 0;
            raw_use[use_len].name=r[1];
            raw_use[use_len++].entry=r[3];
        }
    }
    return selected_len&&use_len;
}
static int fresh_manifest(struct fresh_pin *b,int dir,const char *tool,int reset){
    unsigned long len=0;
    char *buf=fresh_read_dynamic(regular(dir,"cao.package"),tool,b->manifest,&len),*p=buf,*r[4];
    struct meta_index idx={0};int ok=0;
    if(!p||!meta_init(&idx,buf,len)||!eq(row(&p),"CAO-PACKAGE\t1")||!columns(row(&p),r,3)||
       !eq(r[0],"package")||!eq(r[1],b->c->name)||!eq(r[2],b->c->version)||
       !columns(row(&p),r,2)||!eq(r[0],"license")||!hex64(r[1])||!*p)goto out;
    if(reset)for(unsigned u=0;u<use_len;u++)if(eq(raw_use[u].name,b->c->name))raw_use[u].digest[0]=0;
    while(*p){
        if(!columns(row(&p),r,4)||!eq(r[0],"file")||!ident(r[2])||!hex64(r[3])||
           !meta_insert(&idx,meta_kind(r[1]),r[2]))goto out;
        if(eq(r[1],"fragment"))for(unsigned u=0;u<use_len;u++)
            if(eq(raw_use[u].name,b->c->name)&&eq(raw_use[u].entry,r[2]))
                for(int j=0;j<65;j++)raw_use[u].digest[j]=r[3][j];
    }
    for(unsigned u=0;u<use_len;u++)
        if(eq(raw_use[u].name,b->c->name)&&!raw_use[u].digest[0])goto out;
    ok=1;
out:
    meta_release(&idx);if(buf)S(munmap,buf,len+1,0);
    return ok;
}
static int fresh_package(struct fresh_pin *b,int dir,const char *tool) {
    if(!fresh_manifest(b,dir,tool,0))return 0;
    int d=S(openat,dir,"cao.deps",O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(d==-2){b->deps[0]='-';return 1;}
    if(d<0)return 0;
    S(close,d,0,0);
    unsigned long len=0;
    char *buf=fresh_read_dynamic(regular(dir,"cao.deps"),tool,b->deps,&len);
    char *p=buf,*r[4];int ok=0;
    if(!p)goto out;
    char *head=row(&p);
    int v2=eq(head,"CAO-DEPS\t2");
    if(!v2&&!eq(head,"CAO-DEPS\t1"))goto out;
    while(*p){
        char *line=row(&p);
        if(v2&&same(line,"effect\t",7)){
            if(!columns(line,r,4)||effect_mask(r[3])<0)goto out;
        }else{
            if(!columns(line,r,3)||!eq(r[0],"require"))goto out;
            int i=select_exact(r[1],r[2]);
            if(i<0||!graph_add(i,(int)(b-fresh_pins)))goto out;
        }
    }
    ok=1;
out:
    if(buf)S(munmap,buf,len+1,0);
    return ok;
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
    unsigned *order=role_alloc((unsigned long)selected_len*sizeof *order);
    if(!order)return 0;
    for(unsigned i=0;i<selected_len;i++)order[i]=i;
    /* In-place heapsort by package name, preserving canonical lock ordering. */
    for(unsigned start=selected_len/2,end=selected_len;end>1;){
        unsigned root;
        if(start)root=--start;
        else{unsigned tmp=order[0];order[0]=order[--end];order[end]=tmp;root=0;}
        while(root<end/2){
            unsigned child=root*2+1;
            if(child+1<end&&rank(fresh_pins[order[child]].c->name,fresh_pins[order[child+1]].c->name)<0)child++;
            if(rank(fresh_pins[order[root]].c->name,fresh_pins[order[child]].c->name)>=0)break;
            unsigned tmp=order[root];order[root]=order[child];order[child]=tmp;root=child;
        }
    }
    for(unsigned i=0;i<selected_len;i++){
        struct fresh_pin *b=fresh_pins+order[i];
        if(!record(fd,(const char *[]){ "package",b->c->name,b->c->version,b->manifest,b->deps},5))return 0;
    }
    S(munmap,order,(unsigned long)selected_len*sizeof *order,0);
    for(unsigned i=0;i<use_len;i++) {
        struct raw_use *u=raw_use+i;
        int j=selected_name(u->name);
        struct candidate *c=j<0?0:fresh_pins[j].c;
        if(!c||!hex64(u->digest)||!record(fd,(const char *[]){"use",c->name,c->version,"fragment",u->entry,u->digest},6))return 0;
    }
    return 1;
}
static long first_lock(long argc,char **a) {
    int root=-1,fd=-1,staged=0,ok=0;
    if(argc!=6)return 1;
    for(int k=2;k<6;k++)if(a[k][0]!='/')return 1;
    root=S(openat,AT_FDCWD,a[3],DIRFLAGS);
    if(root<0||!registry_exact(root)||!graph_begin(candidates_len)||!set_stage(a[5]))goto out;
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
    graph_count=selected_len;
    if(!graph_complete())goto out;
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
            char name[CSP_NAME_BYTES];csp_name(name,(unsigned long)i,1);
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
    int root=-1,output=-1,staged=0,pass=0;
    unsigned long total=0,plan_size=0,plan_count=0;
    char *plan=0;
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
    plan=read_table(AT_FDCWD,a[3],0,&plan_size);
    if(!plan||!csp_count(plan_size,&plan_count)||!same(plan,"CSP1\n",5))goto done;
    for(unsigned long off=5;off<plan_size;off+=65) {
        for(int j=0;j<64;j++)if(!valid_hex(plan[off+j]))goto done;
        if(plan[off+64]!='\n')goto done;
    }
    root=S(openat,AT_FDCWD,a[4],O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(root<0 || !set_stage(a[5]))goto done;
    staged=1;
    if(!join(snap,stage,"/fragment.cao")||!join(composed,stage,"/app.cao")||
       !join(digest,stage,"/digest")||!join(image,stage,"/app"))goto done;
    output=create(composed);
    if(output<0)goto done;
    for(unsigned long k=0;k<plan_count;k++) {
        char name[CSP_NAME_BYTES];
        csp_name(name,k,0);
        int src=regular(root,name);
        if(src<0)goto done;
        int dest=create(snap);
        if(dest<0){S(close,src,0,0);goto done;}
        unsigned long size=0;
        int ok=copy(src,dest,&size);
        S(close,src,0,0);
        if(S(close,dest,0,0)<0 || !ok || size>~0UL-total)goto done;
        int fd=create(digest);
        if(fd<0)goto done;
        char *hash_args[]={a[2],"sha256",snap,0};
        ok=child(hash_args,fd);
        S(close,fd,0,0);
        if(!ok)goto done;
        fd=regular(AT_FDCWD,digest); if(fd<0)goto done;
        int z=f_read(fd,sum,sizeof sum);S(close,fd,0,0);
        if(z!=65 || sum[64]!='\n' || !same(sum,plan+5+k*65,64))goto done;
        fd=regular(AT_FDCWD,snap);if(fd<0)goto done;
        ok=copy(fd,output,&total);S(close,fd,0,0);
        if(!ok || REMOVE_FILE(digest)!=0 || REMOVE_FILE(snap)!=0)goto done;
    }
#ifdef CAO_TARGET_REPLAY
    int closed=S(close,output,0,0);output=-1;
    if(closed<0)goto done;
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
    if(plan)S(munmap,plan,plan_size+1,0);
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
