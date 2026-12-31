// SPDX-License-Identifier: MIT
// Development reference for package authoring, pinned install and isolated local registry build.
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#include "linux-workspace-version.reference.h"
enum { PKG_MAX=65536, PKG_ROWS=128 };
static char input[PKG_MAX+1], source[PKG_MAX+1], candidate[4096], helper[4096];
static char *entries[PKG_ROWS];static unsigned kinds[PKG_ROWS], source_len;
static int snap_live;
static char deps_input[PKG_MAX+1], target_file[4096], target_dir[4096];
static const char *const labels[]={"fragment","tool","example"};
static const char *const folders[]={"fragments","tools","examples"};
static const char *const tokens[]={"草·","草艹","艹草","艹艹","？草","？？","·草","·艹","？艹","··",
"曹操","曹·","操·","曹草","操草","曹？","操？","曹曹","操操","草曹","草操","艹曹","艹操","·曹","·操","？曹","？操","屮·","槽·","䒑·","糙·","嘈·","襙·","曺·","漕·","艚·","螬·"};
static unsigned length(const char *s){unsigned n=0;while(s[n])n++;return n;}
static int layout(char c){return c==' '||c=='\t'||c=='\r'||c=='\n';}
// Keep at most one incomplete six-byte token between chunks. A chunk
// boundary is not a source boundary. Validate the exact bytes we snapshot.
static int snapshot_source(int in,int out){
    char chunk[16384+6];
    unsigned carry=0,seen=0;
    unsigned long depth=0,total=0;
    for(;;){
        int n=f_read(in,chunk+carry,16384);
        if(n<0||(unsigned long)n>((~0UL)>>3)-total)return 0;
        if(n&&!write_full(out,chunk+carry,(unsigned)n))return 0;
        total+=(unsigned)n;
        unsigned end=carry+(unsigned)n,i=0;
        while(i<end){
            if(layout(chunk[i])){i++;continue;}
            unsigned j=0,k=0;
            for(;j<sizeof tokens/sizeof *tokens;j++){
                k=length(tokens[j]);
                if(k<=end-i&&same(chunk+i,tokens[j],k))break;
            }
            if(j==sizeof tokens/sizeof *tokens){
                if(n&&end-i<6)break;
                return 0;
            }
            if(j==4){if(depth==~0UL)return 0;depth++;}
            if(j==5){if(!depth)return 0;depth--;}
            i+=k;seen=1;
        }
        carry=end-i;
        for(unsigned j=0;j<carry;j++)chunk[j]=chunk[i+j];
        if(!n)return seen&&!carry&&!depth;
    }
}
static int check_tool(const char *path){
#ifdef CAO_TARGET_REPLAY
    if(!target_helper(path))return 0;
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    struct statx st;
    int ok=sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_MODE,(long)&st)==0&&
        (st.stx_mask&STATX_MODE)&&(st.stx_mode&S_IXUSR);
    S(close,fd,0,0);return ok;
#else
    int fd=regular(AT_FDCWD,path);
    if(fd<0)return 0;
    struct stat st;char h[20];
    int ok=f_read(fd,h,sizeof h)==sizeof h&&S(fstat,fd,&st,0)==0&&
        (st.st_mode&S_IXUSR)&&same(h,"\177ELF\2\1\1",7)&&
        (h[16]==2||h[16]==3)&&!h[17]&&h[18]==62&&!h[19];
    S(close,fd,0,0);return ok;
#endif
}
static int check_helper(const char *sdk){
#ifdef CAO_TARGET_REPLAY
    return join(helper,sdk,"/cao-workspace-integrity")&&check_tool(helper);
#else
    return join(helper,sdk,"/cao-integrity")&&check_tool(helper);
#endif
}
// Validation and hashing consume one exact read; the digest helper reads
// only the immutable private copy, rather than the package's live file.
static int read_hash(int root,const char *name,unsigned limit,int cao){
    // Metadata still has its independent grammar/row limits, while source
    // payloads are streamed and bounded only by the actual SHA length.
    if(snap_live){if(REMOVE_FILE(snap)!=0)return 0;snap_live=0;}
    int fd=regular(root,name);
    if(fd<0)return 0;
    int out=create(snap);
    if(out<0){S(close,fd,0,0);return 0;}
    snap_live=1;
    int ok;
    if(cao){
        unsigned long n=0;
        ok=cao==1?snapshot_source(fd,out):copy(fd,out,&n)&&n&&n<=(~0UL>>3);
        source_len=0;
    }else{
        if(limit>PKG_MAX){S(close,fd,0,0);S(close,out,0,0);return 0;}
        int n=f_read(fd,source,limit+1);
        ok=n>0&&(unsigned)n<=limit&&write_full(out,source,(unsigned)n);
        source_len=ok?(unsigned)n:0;
    }
    if(S(close,fd,0,0)<0)ok=0;
    if(S(close,out,0,0)<0||!ok)return 0;
    fd=create(digest);
    if(fd<0)return 0;
    char *args[]={helper,"sha256",snap,0};
    ok=child(args,fd);
    if(S(close,fd,0,0)<0||!ok)return 0;
    fd=regular(AT_FDCWD,digest);
    if(fd<0)return 0;
    int m=f_read(fd,sum,sizeof sum);
    S(close,fd,0,0);
    if(REMOVE_FILE(digest)!=0||m!=65||sum[64]!='\n')return 0;
    sum[64]=0;
    return hex64(sum);
}
// Install exactly the private snapshot which validation and hashing consumed.
// Metadata-only registry authoring can also write its ordinary bounded buffer.
static int save_source(const char *path) {
    if(snap_live){
        if(sc(__NR_renameat2,AT_FDCWD,(long)snap,AT_FDCWD,(long)path,1)!=0)return 0;
        snap_live=0;return 1;
    }
    int fd=create(path);
    if(fd<0)return 0;
    int ok=write_full(fd,source,source_len);
    return S(close,fd,0,0)==0&&ok;
}
static char *copy_rows(char *out) {
    if(!source_len||source_len>PKG_MAX||source[source_len-1]!='\n')return 0;
    for(unsigned i=0;i<source_len;i++){
        char c=source[i];
        if((unsigned char)c<32&&c!='\n'&&c!='\t')return 0;
        out[i]=c;
    }
    out[source_len]=0;
    return out;
}
static int child_name(char *name,const char *entry) {
    unsigned n=length(entry);
    if(n>64)return 0;
    name[0]='/';
    for(unsigned j=0;j<n;j++)name[j+1]=entry[j];
    for(unsigned j=0;j<5;j++)name[n+j+1]=".cao"[j];
    return 1;
}
static int install_path(unsigned k,const char *entry) {
    const char *const paths[]={"/fragments","/tools","/examples"};
    char name[70];
    return k<3&&child_name(name,entry)&&join(target_dir,stage,paths[k])&&join(target_file,target_dir,name);
}
static int validate_deps(unsigned count) {
    char *p=copy_rows(deps_input);
    if(!p)return 0;
    char *header=row(&p),*r[4];
    int v2=eq(header,"CAO-DEPS\t2");
    if(!v2&&!eq(header,"CAO-DEPS\t1"))return 0;
    unsigned char seen[PKG_ROWS]={0};
    for(unsigned n=0;*p;n++){
        if(n==PKG_ROWS)return 0;
        char *line=row(&p);
        if(v2&&same(line,"effect\t",7)){
            if(!columns(line,r,4)||!eq(r[0],"effect")||!ident(r[2])||effect_mask(r[3])<0)return 0;
            unsigned j=0;
            while(j<count&&(!eq(labels[kinds[j]],r[1])||!eq(entries[j],r[2])))j++;
            if(j==count||seen[j])return 0;
            seen[j]=1;
        }else{
            if(!columns(line,r,3)||!eq(r[0],"require")||!ident(r[1]))return 0;
            const char *v=r[2];
            unsigned range=*v=='^'||*v=='~';
            struct parsed_version parsed;
            if(length(v)>64+range||!parse_version(v+range,&parsed)||(range&&(parsed.pre||parsed.build)))return 0;
        }
    }
    return 1;
}
static int package_mkdir(const char *p){
#ifdef CAO_TARGET_REPLAY
    return S(mkdirat,AT_FDCWD,p,0700)==0;
#else
    return S(mkdir,p,0700,0)==0;
#endif
}
static int package_deps_absent(int root){
#ifdef CAO_TARGET_REPLAY
    struct statx st;
    return sc(__NR_statx,root,(long)"cao.deps",AT_SYMLINK_NOFOLLOW,STATX_TYPE,(long)&st)==-2;
#else
    struct stat st;
    return sc(__NR_newfstatat,root,(long)"cao.deps",(long)&st,AT_SYMLINK_NOFOLLOW,0)==-2;
#endif
}
static long install(long argc,char **a) {
    // --install SDK SOURCE NEW_DIR APPROVED_MANIFEST_SHA APPROVED_DEPS_SHA_OR_DASH
    if(argc!=7)return 1;
    for(int i=2;i<=4;i++)if(a[i][0]!='/')return 1;
    if(!check_helper(a[2])||!hex64(a[5])||(!eq(a[6],"-")&&!hex64(a[6])))return 1;
    int root=S(openat,AT_FDCWD,a[3],DIRFLAGS);
    if(root<0)return 1;
    if(!set_stage(a[4])){S(close,root,0,0);return 1;}
    const char *const dirs[]={"/fragments","/tools","/examples"};
    unsigned made=0,count=0;int ok=0;
    if(!join(snap,stage,"/source")||!join(digest,stage,"/digest"))goto cleanup;
    if(!read_hash(root,"cao.package",PKG_MAX,0)||!eq(sum,a[5]))goto cleanup;
    struct parsed_version ver;char *r[4],*p=copy_rows(input);
    if(!p||!eq(row(&p),"CAO-PACKAGE\t1")||!columns(row(&p),r,3)||
       !eq(r[0],"package")||!ident(r[1])||length(r[2])>64||!parse_version(r[2],&ver)||
       !columns(row(&p),r,2)||!eq(r[0],"license")||!hex64(r[1])||!*p)goto cleanup;
    const char *license=r[1];
    if(!join(candidate,stage,"/cao.package")||!save_source(candidate))goto cleanup;
    if(!read_hash(root,"LICENSE",0,2)||!eq(sum,license)||
       !join(candidate,stage,"/LICENSE")||!save_source(candidate))goto cleanup;
    for(;made<3;made++)
        if(!join(target_dir,stage,dirs[made])||!package_mkdir(target_dir))goto cleanup;
    while(*p){
        if(count==PKG_ROWS||!columns(row(&p),r,4)||!eq(r[0],"file")||!ident(r[2])||!hex64(r[3]))goto cleanup;
        unsigned k=0;while(k<3&&!eq(r[1],labels[k]))k++;
        if(k==3)goto cleanup;
        for(unsigned j=0;j<count;j++)if(kinds[j]==k&&eq(entries[j],r[2]))goto cleanup;
        entries[count]=r[2];kinds[count++]=k;
        int dir=S(openat,root,folders[k],DIRFLAGS);
        if(dir<0)goto cleanup;
        char name[70];child_name(name,r[2]);
        int good=read_hash(dir,name+1,0,1);
        S(close,dir,0,0);
        if(!good||!eq(sum,r[3])||!install_path(k,r[2])||!save_source(target_file))goto cleanup;
    }
    if(eq(a[6],"-")){
        if(!package_deps_absent(root))goto cleanup;
    }else if(!read_hash(root,"cao.deps",PKG_MAX,0)||!eq(sum,a[6])||!validate_deps(count)||
             !join(candidate,stage,"/cao.deps")||!save_source(candidate))goto cleanup;
    if(sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[4],1)==0)ok=1;
cleanup:
    S(close,root,0,0);
    if(!ok){
        if(*snap)REMOVE_FILE(snap);
        if(*digest)REMOVE_FILE(digest);
        for(unsigned i=0;i<count;i++)if(install_path(kinds[i],entries[i]))REMOVE_FILE(target_file);
        for(unsigned i=0;i<made;i++)if(join(target_dir,stage,dirs[i]))REMOVE_DIR(target_dir);
        const char *const fixed[]={"/cao.package","/LICENSE","/cao.deps"};
        for(unsigned i=0;i<3;i++)if(join(candidate,stage,fixed[i]))REMOVE_FILE(candidate);
        REMOVE_DIR(stage);
    }
    return !ok;
}
static char pack_tool[4096], build_tool[4096], reg_index[4096], reg_package[4096], reg_build[4096], reg_workspace[4096];
struct registry_key { char name[65],version[65]; const char *path; };
static struct registry_key *reg_keys;
static unsigned *reg_identity,*reg_paths;
static unsigned long reg_mask;
static unsigned long reg_hash(unsigned long h,const char *s){
    while(*s){h^=(unsigned char)*s++;h*=1099511628211UL;}
    return (h^255)*1099511628211UL;
}
static int registry_vectors(unsigned long count){
    if(!count||count>0x7fffffffUL||count>~0UL/sizeof *reg_keys)return 0;
    unsigned long slots=2;
    while(slots<2*count)slots*=2;
    if(slots>~0UL/sizeof *reg_identity)return 0;
    reg_keys=role_alloc(count*sizeof *reg_keys);
    reg_identity=role_alloc(slots*sizeof *reg_identity);
    reg_paths=role_alloc(slots*sizeof *reg_paths);
    reg_mask=slots-1;
    return reg_keys&&reg_identity&&reg_paths;
}
static int add_registry_key(unsigned count,const char *name,const char *version,const char *path){
    unsigned long i=reg_hash(reg_hash(14695981039346656037UL,name),version)&reg_mask;
    unsigned long j=reg_hash(14695981039346656037UL,path)&reg_mask;
    while(reg_identity[i]){
        struct registry_key *k=reg_keys+reg_identity[i]-1;
        if(eq(k->name,name)&&eq(k->version,version))return 0;
        i=(i+1)&reg_mask;
    }
    while(reg_paths[j]){
        if(eq(reg_keys[reg_paths[j]-1].path,path))return 0;
        j=(j+1)&reg_mask;
    }
    string_copy(reg_keys[count].name,name);
    string_copy(reg_keys[count].version,version);
    reg_keys[count].path=path;
    reg_identity[i]=reg_paths[j]=count+1;
    return 1;
}
// Preserve pkg-000..pkg-999 and use the full decimal number thereafter.
static void registry_alias(char *out,unsigned n){
    char reversed[10];unsigned digits=0;
    do{reversed[digits++]=(char)('0'+n%10);n/=10;}while(n);
    while(digits<3)reversed[digits++]='0';
    string_copy(out,"/pkg-");
    unsigned i=5;
    while(digits)out[i++]=reversed[--digits];
    out[i]=0;
}
// Walk only an already-open private stage or its installed package. Never
// follow symlinks. On measurement, reject special files and bound bytes.
static int walk_private(int fd,unsigned depth,int remove,unsigned long *total){
    if(depth>8)return 0;
    unsigned char data[8192];
    for(;;){
        long n=S(getdents64,fd,data,sizeof data);
        if(n==-4)continue;
        if(n<0)return 0;
        if(!n)return 1;
        for(long off=0;off<n;){
            if(n-off<20)return 0;
            unsigned char *d=data+off;
            unsigned reclen=d[16]|(d[17]<<8);
            if(reclen<20||reclen>(unsigned long)(n-off))return 0;
            char *name=(char*)d+19;
            unsigned len=0;while(19+len<reclen&&name[len])len++;
            if(19+len==reclen||!len)return 0;
            off+=reclen;
            if(eq(name,".")||eq(name,".."))continue;
#ifdef CAO_TARGET_REPLAY
            struct statx st;
            if(sc(__NR_statx,fd,(long)name,AT_SYMLINK_NOFOLLOW,STATX_TYPE|STATX_SIZE,(long)&st)!=0||
               !(st.stx_mask&STATX_TYPE)||!(st.stx_mask&STATX_SIZE))return 0;
            unsigned mode=st.stx_mode;unsigned long file_size=st.stx_size;
#else
            struct stat st;
            if(sc(__NR_newfstatat,fd,(long)name,(long)&st,AT_SYMLINK_NOFOLLOW,0)!=0||st.st_size<0)return 0;
            unsigned mode=st.st_mode;unsigned long file_size=(unsigned long)st.st_size;
#endif
            if((mode&S_IFMT)==S_IFDIR){
                int sub=S(openat,fd,name,DIRFLAGS);
                if(sub<0)return 0;
                int good=walk_private(sub,depth+1,remove,total);
                S(close,sub,0,0);
                if(!good||(remove&&S(unlinkat,fd,name,AT_REMOVEDIR)!=0))return 0;
            }else if(remove){
                if(S(unlinkat,fd,name,0)!=0)return 0;
            }else{
                if((mode&S_IFMT)!=S_IFREG||file_size>~0UL-*total)return 0;
                *total+=file_size;
            }
        }
    }
}
static void clean_private(void){
    int fd=S(openat,AT_FDCWD,stage,DIRFLAGS);
    unsigned long ignored=0;
    if(fd>=0){walk_private(fd,0,1,&ignored);S(close,fd,0,0);REMOVE_DIR(stage);}
}
static int triples(long argc,char **a,int first) {
    if(argc-first<3||(argc-first)%3||(unsigned long)(argc-first)/3>0x7fffffffUL)return 0;
    for(long i=first;i<argc;i+=3)
        if(a[i][0]!='/'||!hex64(a[i+1])||(!eq(a[i+2],"-")&&!hex64(a[i+2])))return 0;
    return 1;
}
static int package_child(char *const argv[]){
#ifdef CAO_TARGET_REPLAY
    if(runner){
        unsigned long argc=0,n=0;
        while(argv[argc])argc++;
        if(argc>~0UL/sizeof(char*)-4||!target_helper(argv[0]))return 0;
        unsigned long size=(argc+4)*sizeof(char*);
        char **args=role_alloc(size);
        if(!args)return 0;
        args[n++]=runner;args[n++]=argv[0];args[n++]="--runner";args[n++]=runner;
        for(unsigned long i=1;argv[i];i++)args[n++]=argv[i];
        args[n]=0;
        long pid=sc(__NR_clone,17,0,0,0,0);
        if(!pid){S(execve,args[0],args,clean_env);S(exit,127,0,0);__builtin_unreachable();}
        if(pid<0){S(munmap,args,size,0);return 0;}
        int status;long r;do {r=S(wait4,pid,&status,0);}while(r==-4);
        S(munmap,args,size,0);
        return r==pid&&status==0;
    }
#endif
    return child(argv,-1);
}
static int local_registry(long argc,char **a){
    // --registry SDK NEW_REGISTRY ROOT MANIFEST_SHA DEPS_SHA_OR_DASH ...
    if(argc<7||a[2][0]!='/'||a[3][0]!='/'||!triples(argc,a,4)||
       !join(pack_tool,a[2],"/cao-package-pack")||!check_tool(pack_tool)||
       !registry_vectors((unsigned long)(argc-4)/3)||!set_stage(a[3]))return 1;
    int out=-1,ok=0;
    unsigned long total=0;
    if(!join(reg_index,stage,"/cao.registry"))goto done;
    out=create(reg_index);
    if(out<0||!write_text(out,"CAO-REGISTRY\t1\n"))goto done;
    unsigned count=0;
    for(long i=4;i<argc;i+=3,count++){
        char alias[16];registry_alias(alias,count);
        if(!join(reg_package,stage,alias))goto done;
        char *cmd[]={pack_tool,"--install",a[2],a[i],reg_package,a[i+1],a[i+2],0};
        if(!package_child(cmd))goto done;
        int fd=S(openat,AT_FDCWD,reg_package,DIRFLAGS);
        if(fd<0)goto done;
        int measured=walk_private(fd,0,0,&total);
        char *p=measured?read_rows(fd,"cao.package",input,sizeof input):0,*r[3];
        S(close,fd,0,0);
        struct parsed_version v;
        if(!p||!eq(row(&p),"CAO-PACKAGE\t1")||!columns(row(&p),r,3)||
           !eq(r[0],"package")||!ident(r[1])||length(r[2])>64||!parse_version(r[2],&v))goto done;
        if(!add_registry_key(count,r[1],r[2],a[i]))goto done;
        if(!record(out,(const char*[]){"package",r[1],r[2],alias+1},4))goto done;
    }
    if(S(close,out,0,0)<0){out=-1;goto done;}out=-1;
    if(sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[3],1)==0)ok=1;
done:
    if(out>=0)S(close,out,0,0);
    if(!ok)clean_private();
    return !ok;
}
static int registry_build(long argc,char **a){
    // --registry-build SDK WORKSPACE NEW_RESULT ROOT M D ...
    if(argc<8||a[2][0]!='/'||a[3][0]!='/'||a[4][0]!='/'||!triples(argc,a,5)||
       !join(pack_tool,a[2],"/cao-package-pack")||!check_tool(pack_tool)||
#ifdef CAO_TARGET_REPLAY
       !join(build_tool,a[2],"/cao-workspace-sdk")||
#else
       !join(build_tool,a[2],"/cao-workspace-build")||
#endif
       !check_tool(build_tool)||!set_stage(a[4]))return 1;
    int ok=0;
    if(!join(reg_workspace,stage,"/workspace")||!join(reg_package,stage,"/registry")||
       !join(reg_build,stage,"/build"))goto done;
    int fd=regular(AT_FDCWD,a[3]);
    if(fd<0)goto done;
    int ws=create(reg_workspace);
    unsigned long copied=0;
    int saved=ws>=0&&copy(fd,ws,&copied)&&copied;
    if(S(close,fd,0,0)<0)saved=0;
    if(ws>=0&&S(close,ws,0,0)<0)saved=0;
    if(!saved||(unsigned long)argc>~0UL/sizeof(char*))goto done;
    unsigned long args_size=(unsigned long)argc*sizeof(char*);
    char **install_args=role_alloc(args_size);
    if(!install_args)goto done;
    install_args[0]=pack_tool;install_args[1]="--registry";install_args[2]=a[2];install_args[3]=reg_package;
    for(long i=5;i<argc;i++)install_args[i-1]=a[i];
    int installed=package_child(install_args);
    S(munmap,install_args,args_size,0);
    if(!installed)goto done;
#ifdef CAO_TARGET_REPLAY
    char *cmd[]={build_tool,"--source",a[2],reg_package,reg_workspace,reg_build,0};
#else
    char *cmd[]={build_tool,"--sdk-range",a[2],reg_package,reg_workspace,reg_build,0};
#endif
    if(!package_child(cmd))goto done;
    if(sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[4],1)==0)ok=1;
done:
    if(!ok)clean_private();
    return !ok;
}
__attribute__((used,noinline)) static long pack_main(long argc,char **a){
#ifdef CAO_TARGET_REPLAY
    if(argc>=3&&eq(a[1],"--runner")){
        if(a[2][0]!='/')return 1;
        runner=a[2];a+=2;argc-=2;
    }
#endif
    if(argc>1&&eq(a[1],"--install"))return install(argc,a);
    if(argc>1&&eq(a[1],"--registry"))return local_registry(argc,a);
    if(argc>1&&eq(a[1],"--registry-build"))return registry_build(argc,a);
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
    if(!read_hash(root,"LICENSE",0,2))goto done;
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
        int good=read_hash(dir,name,0,1);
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
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl pack_main\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall pack_main\nli a7,93\necall\n");
#else
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall pack_main\nmov %rax,%rdi\nmov $60,%rax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
#endif
