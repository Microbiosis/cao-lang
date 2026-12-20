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
        if(n<0 || (unsigned)n>4*1024*1024-*total) return 0;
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
static void number_name(char *name,int k) {
    name[0]='0'+k/100; name[1]='0'+(k/10)%10; name[2]='0'+k%10;
}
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
static char fresh_lock[4096],fresh_plan[4096],bundle[4096],bundle_csp[4096],bundle_app[4096];
static long build_bundle(long argc,char **a,int mode) {
    int end=mode?8:7;
    if(argc!=end+1)return 1;
    for(int i=2;i<=end;i++)if(a[i][0]!='/')return 1;
    if(!set_stage(a[end]))return 1;
    int ok=0,owned=0,ready=0;
    if(!join(bundle,stage,"/build")||
       !join(fresh_lock,bundle,"/cao.resolved")||
       !join(fresh_plan,bundle,"/plan")||
       !join(bundle_app,bundle,"/app")||
       !join(bundle_csp,fresh_plan,"/build.csp"))goto out;
    if(mode==1) {
        unsigned long total=0;
        if(S(mkdir,bundle,0700,0)!=0)goto out;
        owned=1;
        // Retain and use the same private lock snapshot, not two input reads.
        if(!snapshot(regular(AT_FDCWD,a[7]),fresh_lock,&total)||total>65536)goto out;
        char *cmd[]={a[2],"--locked",a[4],a[5],a[6],fresh_lock,fresh_plan,0};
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
    if(!child(compile,-1))goto out;
    int app=regular(AT_FDCWD,bundle_app);
    struct stat st;
    if(app<0)goto out;
    int executable=S(fstat,app,&st,0)==0 && st.st_size>0 && (st.st_mode&S_IXUSR);
    S(close,app,0,0);
    if(executable&&sc(__NR_renameat2,AT_FDCWD,(long)bundle,AT_FDCWD,(long)a[end],1)==0)ok=1;
out:
    if(!ok&&owned) {
        {
            for(int i=0;i<128;i++){
                char name[]="/000.cao";number_name(name+1,i);
                if(join(snap,fresh_plan,name))S(unlink,snap,0,0);
            }
            S(unlink,bundle_csp,0,0);
            S(rmdir,fresh_plan,0,0);
        }
        S(unlink,bundle_app,0,0);
        S(unlink,fresh_lock,0,0);
        S(rmdir,bundle,0,0);
    }
    S(rmdir,stage,0,0);
    return !ok;
}
__attribute__((used,noinline)) static long main_entry(long argc,char **a){
    if(argc>1 && eq(a[1],"--exact"))return build_bundle(argc,a,0);
    if(argc>1 && eq(a[1],"--locked"))return build_bundle(argc,a,1);
    if(argc>1 && eq(a[1],"--range"))return build_bundle(argc,a,2);
    return 1;
}
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall main_entry\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
