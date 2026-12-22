// SPDX-License-Identifier: MIT
// Development reference for native canonical package manifest authoring.
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#include "linux-workspace-version.reference.h"
enum { PKG_MAX=65536, SRC_MAX=262144, PKG_ROWS=128 };
static char input[PKG_MAX+1], source[SRC_MAX+1], candidate[4096], helper[4096];
static char *entries[PKG_ROWS];static unsigned kinds[PKG_ROWS];
static const char *const labels[]={"fragment","tool","example"};
static const char *const folders[]={"fragments","tools","examples"};
static const char *const tokens[]={"草·","草艹","艹草","艹艹","？草","？？","·草","·艹","？艹","··",
"曹操","曹·","操·","曹草","操草","曹？","操？","曹曹","操操","草曹","草操","艹曹","艹操","·曹","·操","？曹","？操","屮·","槽·","䒑·","糙·","嘈·","襙·","曺·","漕·","艚·","螬·"};
static unsigned length(const char *s){unsigned n=0;while(s[n])n++;return n;}
static int layout(char c){return c==' '||c=='\t'||c=='\r'||c=='\n';}
static int valid_source(const char *s,unsigned n){
    unsigned i=0,depth=0,ops=0;
    while(i<n){
        if(layout(s[i])){i++;continue;}
        unsigned j=0,k=0;
        for(;j<sizeof tokens/sizeof *tokens;j++){
            k=length(tokens[j]);
            if(k<=n-i&&same(s+i,tokens[j],k))break;
        }
        if(j==sizeof tokens/sizeof *tokens)return 0;
        if(j==4)depth++;
        if(j==5){if(!depth)return 0;depth--;}
        i+=k;ops++;
    }
    return ops&&!depth;
}
static int check_helper(const char *sdk){
    if(!join(helper,sdk,"/cao-integrity"))return 0;
    int fd=regular(AT_FDCWD,helper);
    if(fd<0)return 0;
    struct stat st;char h[20];
    int ok=f_read(fd,h,sizeof h)==sizeof h&&S(fstat,fd,&st,0)==0&&
        (st.st_mode&S_IXUSR)&&same(h,"\177ELF\2\1\1",7)&&
        (h[16]==2||h[16]==3)&&!h[17]&&h[18]==62&&!h[19];
    S(close,fd,0,0);return ok;
}
// Validation and hashing consume one exact read; the digest helper reads
// only the immutable private copy, rather than the package's live file.
static int read_hash(int root,const char *name,unsigned limit,int cao){
    int fd=regular(root,name);
    if(fd<0)return 0;
    int n=f_read(fd,source,limit+1);
    S(close,fd,0,0);
    if(n<=0||(unsigned)n>limit||(cao&&!valid_source(source,(unsigned)n)))return 0;
    fd=create(snap);
    if(fd<0)return 0;
    int ok=write_full(fd,source,n);
    if(S(close,fd,0,0)<0||!ok)return 0;
    fd=create(digest);
    if(fd<0)return 0;
    char *args[]={helper,"sha256",snap,0};
    ok=child(args,fd);
    if(S(close,fd,0,0)<0||!ok)return 0;
    fd=regular(AT_FDCWD,digest);
    if(fd<0)return 0;
    int m=f_read(fd,sum,sizeof sum);
    S(close,fd,0,0);
    if(REMOVE_FILE(snap)!=0||REMOVE_FILE(digest)!=0||m!=65||sum[64]!='\n')return 0;
    sum[64]=0;
    return hex64(sum);
}
__attribute__((used,noinline)) static long pack_main(long argc,char **a){
    if(argc!=5)return 1;
    for(int i=1;i<argc;i++)if(a[i][0]!='/')return 1;
    if(!check_helper(a[1]))return 1;
    struct parsed_version ver;char *r[3];
    char *p=read_rows(AT_FDCWD,a[3],input,sizeof input);
    if(!p||!eq(row(&p),"CAO-INDEX\t1")||!columns(row(&p),r,3)||
        !eq(r[0],"package")||!ident(r[1])||length(r[2])>64||!parse_version(r[2],&ver)||!*p)return 1;
    int root=S(openat,AT_FDCWD,a[2],DIRFLAGS);
    if(root<0)return 1;
    int out=-1,ok=0;
    if(!set_stage(a[4])){S(close,root,0,0);return 1;}
    if(!join(candidate,stage,"/candidate")||!join(snap,stage,"/source")||!join(digest,stage,"/digest"))goto done;
    if(!read_hash(root,"LICENSE",PKG_MAX,0))goto done;
    out=create(candidate);
    if(out<0||!write_text(out,"CAO-PACKAGE\t1\n")||
        !record(out,(const char*[]){"package",r[1],r[2]},3)||
        !record(out,(const char*[]){"license",sum},2))goto done;
    for(unsigned count=0;*p;count++){
        if(count==PKG_ROWS||!columns(row(&p),r,3)||!eq(r[0],"file")||!ident(r[2]))goto done;
        unsigned k=0;while(k<3&&!eq(r[1],labels[k]))k++;
        if(k==3)goto done;
        for(unsigned j=0;j<count;j++)if(kinds[j]==k&&eq(entries[j],r[2]))goto done;
        entries[count]=r[2];kinds[count]=k;
        int dir=S(openat,root,folders[k],DIRFLAGS);
        if(dir<0)goto done;
        char name[69];unsigned l=length(r[2]);
        for(unsigned j=0;j<l;j++)name[j]=r[2][j];
        for(unsigned j=0;j<5;j++)name[l+j]=".cao"[j];
        int good=read_hash(dir,name,SRC_MAX,1);
        S(close,dir,0,0);
        if(!good||!record(out,(const char*[]){"file",labels[k],r[2],sum},4))goto done;
    }
    if(S(close,out,0,0)<0){out=-1;goto done;}
    out=-1;
    if(sc(__NR_renameat2,AT_FDCWD,(long)candidate,AT_FDCWD,(long)a[4],1)==0)ok=1;
done:
    if(out>=0)S(close,out,0,0);
    S(close,root,0,0);
    if(*candidate)REMOVE_FILE(candidate);
    if(*snap)REMOVE_FILE(snap);
    if(*digest)REMOVE_FILE(digest);
    REMOVE_DIR(stage);
    return !ok;
}
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall pack_main\nmov %rax,%rdi\nmov $60,%rax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
