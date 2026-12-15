// SPDX-License-Identifier: MIT
// Build driver only. The generated executable does not link this file.
#define _POSIX_C_SOURCE 200809L
#include "cao-build.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#include <direct.h>
#else
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

static int error(const char *s) {fprintf(stderr,"cao build link: %s\n",s);return 2;}
static int run(char *const a[]) {
#ifdef _WIN32
    // Quote only for the Windows process API, not for cmd.exe or a shell.
    char buf[32767];size_t n=0;
#define PUT(c) do{if(n>=sizeof buf-1u)return error("compiler arguments exceed Windows limit");buf[n++]=(char)(c);}while(0)
    for(size_t i=0;a[i];++i) {
        if(i)PUT(' ');
        PUT('"');
        const char *p=a[i];
        while(*p){
            size_t slash=0;
            while(*p=='\\'){++slash;++p;}
            if(!*p||*p=='"'){
                for(size_t k=0;k<slash*2u;++k)PUT('\\');
                if(*p) {PUT('\\');PUT(*p++);}
            }else{
                for(size_t k=0;k<slash;++k)PUT('\\');
                PUT(*p++);
            }
        }
        PUT('"');
    }
    buf[n]=0;
#undef PUT
    STARTUPINFOA si; PROCESS_INFORMATION pi;
    ZeroMemory(&si,sizeof si);ZeroMemory(&pi,sizeof pi);si.cb=sizeof si;
    if(!CreateProcessA(NULL,buf,NULL,NULL,TRUE,0,NULL,NULL,&si,&pi))
        return error("could not start local build tool");
    CloseHandle(pi.hThread);
    DWORD status=1;
    if(WaitForSingleObject(pi.hProcess,INFINITE)==WAIT_OBJECT_0)
        (void)GetExitCodeProcess(pi.hProcess,&status);
    CloseHandle(pi.hProcess);
    return status?1:0;
#else
    pid_t p=fork();
    if(p<0)return error("could not start local build tool");
    if(!p){execvp(a[0],a);perror(a[0]);_exit(127);}
    int status;
    pid_t got;
    do {got=waitpid(p,&status,0);}while(got<0&&errno==EINTR);
    return got!=p||!WIFEXITED(status)||WEXITSTATUS(status)!=0;
#endif
}
static char *join(const char *a,const char *b) {
    const size_t x=strlen(a),y=strlen(b);
    if(x>16384||y>16384)return NULL;
    char *p=malloc(x+y+1u);
    if(p){memcpy(p,a,x);memcpy(p+x,b,y+1u);}
    return p;
}
int cao_link_build(int argc,char **argv) {
    enum {MAX_PROVIDERS=31, PATHS=180};
    if(argc<7||argc>8+MAX_PROVIDERS){
        fputs("usage: cao build link ZIG REPO TARGET NEW_DIR SOURCE.cao BINDINGS [PROVIDER_PREFIX ...]\n",stderr);
        return 2;
    }
    const char *root=argv[3],*target=argv[4],*dir=argv[5];
    const int win=!strcmp(target,"x86_64-windows-gnu");
    if(!win&&strcmp(target,"x86_64-linux-musl")&&strcmp(target,"aarch64-linux-musl")&&
       strcmp(target,"riscv64-linux-musl"))return error("unsupported build target");
    if(!*root||root[0]=='-'||!dir[0]||dir[0]=='-'||!argv[2][0]||argv[2][0]=='-')
        return error("explicit Zig, repository and fresh output paths are required");
#ifdef _WIN32
    int made=_mkdir(dir);
#else
    int made=mkdir(dir,0777);
#endif
    if(made)return error("output directory could not be created; it must not already exist");
    char *alloc[PATHS];unsigned used=0;int result=2;
#define PATH(dst,a,b) do{if(used==PATHS||!(alloc[used]=join(a,b)))goto done;(dst)=alloc[used++];}while(0)
    char *generated,*built,*abi,*lock,*include;
    PATH(generated,dir,"/program.c");
    PATH(built,dir,win?"/cao-program.exe":"/cao-program");
    PATH(abi,root,"/stdlib/native/abi.tsv");
    PATH(lock,root,"/stdlib/native/abi.lock");
    PATH(include,root,"/stdlib/native/include");
    char *gen[2*MAX_PROVIDERS+10]={argv[0],"emit-c",generated,argv[6]};
    unsigned g=4;
    if(argc>=8){gen[g++]=argv[7];gen[g++]=abi;gen[g++]=lock;}
    char *copies[MAX_PROVIDERS];
    unsigned providers=0;
    for(int i=8;i<argc;++i){
        char *decl,*binding;
        PATH(decl,argv[i],".tsv");PATH(binding,argv[i],".lock");
        gen[g++]=decl;gen[g++]=binding;
    }
    gen[g]=NULL;
    if(cao_driver((int)g,gen))goto done;
    for(int i=8;i<argc;++i){
        char *src,*hash,*output,suffix[40];
        int n=snprintf(suffix,sizeof suffix,"/provider-%u.c",providers);
        if(n<0||(size_t)n>=sizeof suffix)goto done;
        PATH(src,argv[i],".c");PATH(hash,argv[i],".c.lock");PATH(output,dir,suffix);
        char *verify[]={argv[0],"source-check",src,hash,output,NULL};
        if(cao_driver(5,verify))goto done;
        copies[providers++]=output;
    }
    char *cc[2*MAX_PROVIDERS+40]={argv[2],"cc","-target",argv[4],"-std=c11","-O2","-s","-I",include};
    unsigned c=9;
    if(!win){cc[c++]="-static";cc[c++]="-pthread";}
    cc[c++]=generated;
    for(unsigned i=0;i<providers;++i)cc[c++]=copies[i];
    const char *const runtime[]={
        "/stdlib/native/src/cao-native.c", "/stdlib/native/src/cao-tape.c",
        "/stdlib/unified/src/cao-unified.c", "/stdlib/unified/src/cao-concurrency.c",
        "/stdlib/unified/src/direct-int.c", "/stdlib/unified/src/direct-float.c",
        "/stdlib/unified/src/direct-ct.c", "/stdlib/unified/src/direct-cr.c",
        "/stdlib/unified/src/direct-spatial.c"
    };
    for(unsigned i=0;i<sizeof runtime/sizeof *runtime;++i){PATH(cc[c],root,runtime[i]);++c;}
    cc[c++]="-o";cc[c++]=built;cc[c]=NULL;
    if(run(cc))goto done;
    printf("%s\n",built);result=0;
done:
    for(unsigned i=0;i<used;++i)free(alloc[i]);
    if(result)fputs("cao build link: build did not complete\n",stderr);
    return result;
#undef PATH
}
