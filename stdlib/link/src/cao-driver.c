// SPDX-License-Identifier: MIT
#define _POSIX_C_SOURCE 200809L
// Locked native package calls; no VM or transport path.
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cao-sha.h"
#include "cao-object.h"
#include "cao-machine.h"
#include "cao-image.h"
#include "cao-lex-wire.h"
#include "cao-native.h"
#ifndef _WIN32
#include <sys/stat.h>
#include <unistd.h>
#include <sys/wait.h>
#include <fcntl.h>
#else
#include <sys/stat.h>
#endif
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

enum { INPUT=262144, WORDS=48, PACKAGES=32, METHODS=512, BINDINGS=512, CELLS=16384, OUTPUT=33554432 };
enum { NOTHING, BYTES, SAME, U8, U16, I16, BOOL };
typedef struct { char *name, *version, *provider, *abi; char abi_hash[65]; int imported; } Package;
typedef struct { char *name; unsigned owner, service, method, args[32], argc, result; } Contract;
typedef struct {
    Contract *method;
    unsigned widths[32], result_width;
    int tags[32], result_tag;
} Binding;
typedef struct {
    Package packages[PACKAGES];
    Contract methods[METHODS];
    Binding bindings[BINDINGS];
    unsigned np, nm, nb, line;
    uint8_t *type_requests;
    size_t type_request_size, type_wire_size;
    const char *file;
    int failed;
} Link;
static int err(Link *l, const char *why) {
    if (!l->failed) fprintf(stderr,"cao: %s:%u: %s\n",l->file?l->file:"<build>",l->line,why);
    l->failed=1; return 0;
}
static int num(const char *s, unsigned max, unsigned *out) {
    unsigned n=0;
    if (!*s) return 0;
    for (;*s;++s) {
        unsigned d=(unsigned char)*s-'0';
        if (d>9 || d>max || n>(max-d)/10) return 0;
        n=n*10+d;
    }
    *out=n;return 1;
}
static int name(const char *s, int methods) {
    unsigned n=0;int nonempty=0;
    for (;*s;++s) {
        unsigned char a=(unsigned char)*s;
        if (++n>63) return 0;
        if (methods && (a=='.'||a=='-')) {if(!nonempty)return 0;nonempty=0;continue;}
        if ((a>='a'&&a<='z')||a=='_'||(nonempty&&a>='0'&&a<='9')) nonempty=1;
        else return 0;
    }
    return nonempty;
}
static unsigned kind(const char *s) {
    static const char *const names[]={"void","bytes","same","u8","u16","i16","bool"};
    for(unsigned i=0;i<sizeof names/sizeof *names;++i)if(!strcmp(s,names[i]))return i;
    return 99;
}
static int version(const char *s) {
    unsigned dots=0,digits=0,n=0;
    for(;*s;++s) {
        if(++n>31)return 0;
        if(*s=='.'){if(!digits)return 0;digits=0;++dots;}
        else if(*s>='0'&&*s<='9')++digits;
        else return 0;
    }
    return dots==2&&digits;
}
static char *readfile_n(Link*l,const char *path,size_t *size,size_t limit) {
    l->file=path;l->line=0;
    FILE *f=fopen(path,"rb");
    if(!f){err(l,"cannot open input");return NULL;}
    char *s=malloc(limit+2u);
    if(!s){fclose(f);err(l,"out of memory");return NULL;}
    *size=fread(s,1,limit+1u,f);
    int bad=ferror(f);fclose(f);
    if(bad||*size>limit||memchr(s,0,*size)){free(s);err(l,"unreadable input, NUL, or size limit");return NULL;}
    s[*size]=0;return s;
}
static char *readfile(Link *l,const char *path,size_t *size){return readfile_n(l,path,size,INPUT);}
static char *line(char **cursor) {
    if(!**cursor)return NULL;
    char *p=*cursor,*e=strchr(p,'\n');
    if(e){*e=0;*cursor=e+1;}else *cursor=p+strlen(p);
    return p;
}
static int split(char *s,char *words[WORDS]) {
    int n=0;
    while(*s){
        if(*s==' '||*s=='\t'||*s=='\r'){++s;continue;}
        if(*s=='#')break;
        if(n==WORDS)return -1;
        words[n++]=s;
        while(*s && *s!=' '&&*s!='\t'&&*s!='\r')++s;
        if(*s)*s++=0;
    }
    return n;
}
static Contract *find(Link*l,const char*s){
    for(unsigned i=0;i<l->nm;++i)if(!strcmp(l->methods[i].name,s))return &l->methods[i];
    return NULL;
}
static Package *package(Link *l,const char *s) {
    for(unsigned i=0;i<l->np;++i)if(!strcmp(l->packages[i].name,s))return &l->packages[i];
    return NULL;
}
static int c_identifier(const char *s) {
    static const char *const reserved[]={
        "auto","break","case","char","const","continue","default","do","double","else",
        "enum","extern","float","for","goto","if","inline","int","long","register",
        "restrict","return","short","signed","sizeof","static","struct","switch","typedef",
        "union","unsigned","void","volatile","while","asm","typeof","main","memcpy","size_t",
        "ptrdiff_t","wchar_t","NULL","offsetof","cao_native","cao_native_provider",
        "runtime","request","values","result","memmove","memset","memcmp","memchr","strcpy",
        "strlen","strncpy","strcat","strncat","strcmp","strncmp","strcoll","strxfrm","strchr",
        "strcspn","strpbrk","strrchr","strspn","strstr","strtok","strerror",
        "bool","true","false","alignas","alignof","thread_local","static_assert","constexpr",
    };
    unsigned n=0;
    const unsigned char *p=(const unsigned char *)s;
    for (;*p;++p) {
        if(++n>63)return 0;
        if((*p>='a'&&*p<='z')||(*p>='A'&&*p<='Z'))continue;
        if(n>1&&(*p=='_'||(*p>='0'&&*p<='9')))continue;
        return 0;
    }
    if(!n||!strncmp(s,"cao_native_",11)||!strncmp(s,"PRI",3)||!strncmp(s,"SCN",3)||
       !strncmp(s,"UINT",4)||!strncmp(s,"INT",3)||!strncmp(s,"SIZE_",5)||
       !strncmp(s,"PTRDIFF_",8)||!strncmp(s,"WCHAR_",6)||!strncmp(s,"WINT_",5)||
       !strncmp(s,"SIG_ATOMIC_",11)||!strncmp(s,"uint",4)||!strncmp(s,"int",3))
        return 0;
    for(unsigned i=0;i<sizeof reserved/sizeof *reserved;++i)if(!strcmp(reserved[i],s))return 0;
    return 1;
}
static int manifest(Link*l,char *in,size_t lex_n,Package *pkg,
                    const uint8_t *shapes,size_t sig_n) {
    char *w[WORDS],*p;
    uint8_t *cur=(uint8_t *)in;
    const uint8_t *end=cur+lex_n;
    int n=0;
    l->line=1;
    if(lex_n){
        if(lex_n<2||*cur++!=0xc9||cao_record_words(&cur,end,w,WORDS,&n)!=1)
            return err(l,"invalid Cao ABI token header");
        if(!shapes||sig_n<1u+CAO_ABI_SIG_WIDTH||sig_n>CAO_ABI_SIG_MAX||
           (sig_n-1u)%CAO_ABI_SIG_WIDTH||shapes[sig_n-1u]!=0xa8)
            return err(l,"invalid Cao ABI signature receipt");
        --sig_n;
    }else{
        p=line(&in);
        if(p)n=split(p,w);
    }
    if(n!=5||strcmp(w[0],"CAO-NATIVE-ABI")||strcmp(w[1],"1")||
       !name(w[2],1)||!version(w[3]))
        return err(l,"expected CAO-NATIVE-ABI 1 package version provider");
    if(package(l,w[2]))return err(l,"duplicate package declaration");
    int builtin=!strcmp(w[2],"cao-unified");
    if(builtin!=(!strcmp(w[4],"-"))||(!builtin&&!c_identifier(w[4])))
        return err(l,"invalid native provider (only cao-unified uses -)");
    for(unsigned i=0;i<l->np;++i)
        if(!strcmp(l->packages[i].provider,w[4]))return err(l,"duplicate native provider identifier");
    pkg->name=w[2];pkg->version=w[3];pkg->provider=w[4];
    unsigned first=l->nm;
    for(;;) {
        if(lex_n){
            int z=cao_record_words(&cur,end,w,WORDS,&n);
            if(z<0)return err(l,"invalid Cao ABI token row");
            if(!z)break;
        }else{
            p=line(&in);
            if(!p)break;
            n=split(p,w);
        }
        ++l->line;
        if(!n)continue;
        unsigned s,m;
        if(n!=5||!name(w[0],1)||!strchr(w[0],'.')||find(l,w[0])||l->nm==METHODS)
            return err(l,"invalid or duplicate method declaration");
        if(lex_n){
            if(sig_n<CAO_ABI_SIG_WIDTH)return err(l,"missing Cao ABI contract");
            s=cao_image_u16(shapes);m=cao_image_u16(shapes+2u);
        }else if(!num(w[1],65535,&s)||!num(w[2],65535,&m))
            return err(l,"invalid ABI method route");
        if(!s||!m)return err(l,"invalid ABI method route");
        if((s<=CAO_NATIVE_BUILTIN_LAST_SERVICE)!=builtin)return err(l,"service outside package namespace (reserved builtin service range)");
        for(unsigned i=0;i<l->nm;++i)
            if(l->methods[i].service==s){
                if(l->methods[i].owner!=l->np)return err(l,"service belongs to a different package");
                if(l->methods[i].method==m)return err(l,"duplicate route");
            }
        Contract *a=&l->methods[l->nm++];
        a->name=w[0];a->owner=l->np;a->service=s;a->method=m;
        if(lex_n){
            a->argc=shapes[4];a->result=shapes[5];
            if(a->argc>32u||a->result>BOOL)return err(l,"invalid Cao ABI signature fields");
            for(unsigned j=0;j<32u;++j){
                const unsigned t=shapes[j+6u];
                if(j<a->argc){
                    if(t==SAME||t==NOTHING||t>BOOL)return err(l,"invalid Cao ABI signature argument");
                    a->args[j]=t;
                }else if(t)return err(l,"nonzero Cao ABI signature padding");
            }
            shapes+=CAO_ABI_SIG_WIDTH;
            sig_n-=CAO_ABI_SIG_WIDTH;
        }else{
            a->result=kind(w[4]);
            if(a->result>BOOL)return err(l,"unknown result type");
            if(strcmp(w[3],"-")){
                char *q=w[3];
                for(;;){
                    char *e=strchr(q,',');
                    if(e)*e=0;
                    unsigned t=kind(q);
                    if(a->argc==32||t==SAME||t==NOTHING||t>BOOL)return err(l,"invalid argument type list");
                    a->args[a->argc++]=t;
                    if(!e)break;
                    q=e+1;
                }
            }
        }
        if(a->result==SAME && (a->argc!=1||a->args[0]!=BYTES))return err(l,"same requires one bytes argument");
    }
    if(lex_n&&sig_n)return err(l,"extra Cao ABI signature records");
    return l->nm>first?1:err(l,"no methods");
}
static void digest(const char *s,size_t n,char out[65]) {
    CaoSha256 h;
    cao_sha256_init(&h);
    cao_sha256_update(&h,s,n);
    cao_sha256_hex(&h,out);
}
static int verify(Link*l,char *lock,const char *pkg,const char *ver,const char *hash) {
    char *w[WORDS],*p=line(&lock);
    l->line=1;
    if(!p||split(p,w)!=5||strcmp(w[0],"CAO-NATIVE-LOCK")||strcmp(w[1],"1")||
       strcmp(w[2],pkg)||strcmp(w[3],ver)||strcmp(w[4],hash)||*lock)
       return err(l,"lock does not match package, version and ABI SHA-256");
    return 1;
}
/* Raw width tokens are transported to Cao. Native image builds validate
 * the final type receipt against the exact raw declarations a second time. */
static int typed_bind_line(Link *l,Binding *b,const Contract *c,int n,char **w,
                           int type_query,const uint8_t **receipt,size_t *left) {
    if(type_query||l->type_requests){
        if(!l->type_requests||n<3||n>35||c->argc>32||
           l->type_request_size+3u+c->argc>=CAO_LEX_WIRE_MAX)return 0;
        uint8_t *row=l->type_requests+l->type_request_size;
        *row++=(uint8_t)c->argc;
        *row++=(uint8_t)c->result;
        *row++=(uint8_t)(n-2);
        for(unsigned k=0;k<c->argc;++k)*row++=(uint8_t)c->args[k];
        for(int k=2;k<n;++k){
            size_t len=strlen(w[k]),at=(size_t)(row-l->type_requests);
            if(!len||at+4u+len>=CAO_LEX_WIRE_MAX)return 0;
            cao_image_p32(row,(uint32_t)len);
            row+=4;
            memcpy(row,w[k],len);
            row+=len;
        }
        l->type_request_size=(size_t)(row-l->type_requests);
        l->type_wire_size+=6u+3u*c->argc;
        if(type_query)return 1;
    }
    const int native=l->type_requests!=NULL;
    unsigned raw_arg[32],result_raw=65535u;
    if(!native){
        if(c->result==BYTES){
            if(!num(w[2],CELLS,&result_raw))return err(l,"raw bytes result needs its expected width");
        }else if(strcmp(w[2],"-"))return err(l,"typed or same results require -");
        int next=3;
        for(unsigned i=0;i<c->argc;++i){
            raw_arg[i]=65535u;
            if(c->args[i]==BYTES&&(next>=n||!num(w[next++],CELLS,&raw_arg[i])))
                return err(l,"each raw bytes argument needs one width");
        }
        if(next!=n)return err(l,"extra raw argument widths");
    }
    const size_t end=3u+5u*c->argc, size=end+5u;
    const uint8_t *r=*receipt;
    if(*left<size||r[0]!=0xb0||r[1]!=c->argc||r[2]!=c->result||r[size-1]!=0xb1)
        return err(l,"invalid Cao call type receipt");
    for(unsigned i=0;i<c->argc;++i){
        const uint8_t *a=r+3+5u*i;
        const unsigned w_arg=cao_image_u16(a+1),tag_arg=cao_image_u16(a+3);
        if(a[0]!=c->args[i]||w_arg>4096u||
           (a[0]==BYTES?(tag_arg!=65535u||(!native&&w_arg!=raw_arg[i])):tag_arg>127u))
            return err(l,"Cao call argument type receipt does not match binding");
        b->widths[i]=w_arg;b->tags[i]=tag_arg==65535u?-1:(int)tag_arg;
    }
    const unsigned result=cao_image_u16(r+end), tag_result=cao_image_u16(r+end+2);
    if(result>4096u||(c->result>=U8?tag_result>127u:tag_result!=65535u)||
       (!native&&c->result==BYTES&&result!=result_raw))
        return err(l,"Cao call result type receipt does not match binding");
    b->result_width=result;b->result_tag=tag_result==65535u?-1:(int)tag_result;
    *receipt+=size;*left-=size;
    return 1;
}
static int bindings(Link *l,char *in,size_t lex_n,const char *source_hash,
                    const uint8_t *choices,size_t choice_count,
                    const uint8_t *types,size_t type_n,
                    const uint8_t *imports,size_t import_count) {
    char *w[WORDS];int header=0,started=0;unsigned imported=0;
    uint8_t *cur=(uint8_t *)in;
    const uint8_t *end=cur+lex_n;
    if(lex_n){
        if(lex_n<2||*cur++!=0xc9)return err(l,"invalid Cao binding lexer header");
    }
    for(;;){
        int n=0;
        if(lex_n){
            const int z=cao_record_words(&cur,end,w,WORDS,&n);
            if(z<0)return err(l,"invalid Cao binding lexer record");
            if(!z)break;
        }else{
            char *p=line(&in);
            if(!p)break;
            n=split(p,w);
            if(n<0)return err(l,"too many fields");
        }
        ++l->line;
        if(!n)continue;
        if(!header){
            if(n!=3||strcmp(w[0],"CAO-SOURCE-BIND")||strcmp(w[1],"1"))return err(l,"expected CAO-SOURCE-BIND 1 SHA256");
            if(strcmp(w[2],source_hash))return err(l,"call site binding hash does not match the Cao source");
            header=1;continue;
        }
        if(!strcmp(w[0],"import")){
            if(started)return err(l,"imports must precede call-site bindings");
            if(n!=3||imported>=import_count)return err(l,"missing Cao import choice");
            unsigned i=cao_image_u16(imports+2u*imported);
            if(i>=l->np||strcmp(l->packages[i].name,w[1])||strcmp(l->packages[i].version,w[2]))
                return err(l,"Cao import choice does not match the package and version");
            Package *p=l->packages+i;
            if(!p||strcmp(p->version,w[2]))return err(l,"import must match the locked package and version");
            if(p->imported)return err(l,"duplicate import");
            p->imported=1;++imported;continue;
        }
        started=1;
        if(!imported||n<3||strcmp(w[0],"bind")||l->nb>=choice_count)
            return err(l,"invalid call-site binding");
        unsigned i=cao_image_u16(choices+2u*l->nb);
        if(i>=l->nm||strcmp(l->methods[i].name,w[1]))
            return err(l,"Cao binding choice does not match the call-site name");
        Contract *c=l->methods+i;
        if(!l->packages[c->owner].imported)return err(l,"method has not been imported");
        Binding *binding=&l->bindings[l->nb];
        binding->method=c;
        if(!typed_bind_line(l,binding,c,n,w,0,&types,&type_n))return 0;
        ++l->nb;
    }
    if(!header)return err(l,"missing binding header");
    if(choices&&l->nb!=choice_count)return err(l,"extra Cao binding choices");
    if(types&&type_n)return err(l,"extra Cao call type receipts");
    if(imports&&imported!=import_count)return err(l,"extra Cao import choices");
    return 1;
}
static int source_action(int argc,char **argv) {
    int check=argc>1&&!strcmp(argv[1],"source-check");
    int bind=argc>1&&!strcmp(argv[1],"bind-header");
    if(!check&&!bind&&(argc<2||strcmp(argv[1],"source-lock")))return -1;
    if(argc!=(check?5:3)){
        fputs("usage: cao source-lock SOURCE | cao source-check SOURCE LOCK OUTPUT | cao bind-header SOURCE.cao\n",stderr);
        return 2;
    }
    Link *l=calloc(1,sizeof *l);
    if(!l)return 2;
    size_t n=0,h=0;
    char *source=readfile_n(l,argv[2],&n,4u*1024u*1024u),*lock=NULL;
    int rc=1;
    if(!source)goto done;
    char sum[65];digest(source,n,sum);
    if(!check){
        rc=printf("%s\t1\t%s\n",bind?"CAO-SOURCE-BIND":"CAO-SOURCE-SHA256",sum)<0||fflush(stdout)?2:0;
        goto done;
    }
    if(!(lock=readfile(l,argv[3],&h)))goto done;
    char *cursor=lock,*p=line(&cursor),*w[WORDS];
    l->line=1;
    if(!p||split(p,w)!=3||strcmp(w[0],"CAO-SOURCE-SHA256")||strcmp(w[1],"1")||
        strcmp(w[2],sum)||*cursor) {err(l,"source lock does not match the bytes to be linked");goto done;}
    FILE *dest=fopen(argv[4],"wb");
    if(!dest){err(l,"could not open verified source output");rc=2;goto done;}
    rc=fwrite(source,1,n,dest)!=n;
    if(fclose(dest))rc=1;
    if(rc){err(l,"could not write verified source");rc=2;}
done:
    free(source);free(lock);free(l);return rc;
}
static uint8_t *read_binary(Link *l,const char *path,size_t *out,unsigned long limit) {
    l->file=path;l->line=0;
    FILE *f=fopen(path,"rb");
    if(!f){err(l,"cannot open native binary input");return NULL;}
    if(fseek(f,0,SEEK_END)){fclose(f);err(l,"cannot size native binary input");return NULL;}
    long len=ftell(f);
    if(len<0||(unsigned long)len>limit||fseek(f,0,SEEK_SET)){
        fclose(f);err(l,"native binary exceeds input limit");return NULL;
    }
    uint8_t *buf=malloc(len?(size_t)len:1u);
    if(!buf){fclose(f);err(l,"no memory for native binary input");return NULL;}
    int ok=fread(buf,1,(size_t)len,f)==(size_t)len&&!ferror(f);
    fclose(f);
    if(!ok){free(buf);err(l,"cannot read native binary input");return NULL;}
    *out=(size_t)len;return buf;
}
static uint8_t *read_image(Link *l,const char *path,size_t *out){
    return read_binary(l,path,out,32u*1024u*1024u);
}
static const char *machine_target_name(int target) {
    static const char *const names[]={"linux-x64","win64","linux-arm64","linux-riscv64"};
    return names[target];
}
static int image_lock(Link *l,const char *path) {
    size_t len=0,slot=0;int target=0;
    uint8_t *image=read_image(l,path,&len);
    if(!image)return 1;
    if(cao_machine_slot(image,len,&slot,&target)){
        free(image);err(l,"expected a supported pristine native runtime seed");return 1;
    }
    char hash[65];digest((const char*)image,len,hash);free(image);
    return printf("CAO-IMAGE-LOCK\t1\t%s\t%s\n",machine_target_name(target),hash)<0||fflush(stdout)?2:0;
}
typedef struct {
    uint8_t *data;
    cao_object object;
    uint32_t offset;
    uint16_t first, last;
} StaticObject;
static int reserved_package(const Package *p){return !strcmp(p->name,"cao-unified")||!strcmp(p->name,"cao-lab");}
static int builtin_package(const Package *p){
    return (!strcmp(p->name,"cao-unified")&&!strcmp(p->version,CAO_NATIVE_BUILTIN_VERSION)&&!strcmp(p->provider,"-"))||
           (!strcmp(p->name,"cao-lab")&&!strcmp(p->version,"1.0.0")&&!strcmp(p->provider,"cao_lab_provider"));
}
enum { FRAMED_OBJECT_ARGS=12, PATCH_TOOL_ARG=6, LAYOUT_TOOL_ARG=7, COMPOSE_TOOL_ARG=8, ENTRY_TOOL_ARG=9, RELOC_TOOL_ARG=10, OWNER_TOOL_ARG=11 };
/* Launch an SDK Cao tool with a bounded, exact result frame. */
static int provider_capture(char *const args[],const uint8_t *input,size_t length,
                            uint8_t *result,size_t expected,uint8_t seal,size_t *actual) {
#ifdef _WIN32
    (void)args;(void)input;(void)length;(void)result;(void)expected;(void)seal;(void)actual;
    return 1; /* Bound provider frames are Linux x86-64 only. */
#else
    const char *program=args[0];
    if(!program||program[0]!='/')return 1;
    FILE *in=tmpfile(),*out=tmpfile();
    int bad=1;
    if(!in||!out)goto done;
    const int ifd=fileno(in),ofd=fileno(out);
    if(ifd<3||ofd<3||fcntl(ifd,F_SETFD,FD_CLOEXEC)<0||fcntl(ofd,F_SETFD,FD_CLOEXEC)<0||
       (length&&fwrite(input,1,length,in)!=length)||fflush(in)||fseek(in,0,SEEK_SET))goto done;
    pid_t child=fork();
    if(child<0)goto done;
    if(child==0){
        if(dup2(ifd,STDIN_FILENO)<0||dup2(ofd,STDOUT_FILENO)<0)_exit(125);
        char *const env[]={"PATH=/nonexistent","LC_ALL=C",NULL};
        execve(program,args,env);
        _exit(126);
    }
    int status=0;
    pid_t got;
    do got=waitpid(child,&status,0);while(got<0&&errno==EINTR);
    if(got!=child||!WIFEXITED(status)||WEXITSTATUS(status)||fseek(out,0,SEEK_SET))goto done;
    if(expected){
        const size_t got_n=fread(result,1,expected,out);
        bad=(!actual&&got_n!=expected)||!got_n||result[got_n-1u]!=seal||
            fgetc(out)!=EOF||ferror(out);
        if(actual&&!bad)*actual=got_n;
    }else{
        if(fseek(out,0,SEEK_END))goto done;
        const long size=ftell(out);
        if(size<3||size>35000000L||fseek(out,-2,SEEK_END)||
           fgetc(out)!=0xa7||fgetc(out)!=0xa8||fseek(out,0,SEEK_SET))goto done;
        size_t left=(size_t)size-1u;
        uint8_t buf[4096];
        while(left){
            const size_t n=left<sizeof buf?left:sizeof buf;
            if(fread(buf,1,n,out)!=n||fwrite(buf,1,n,stdout)!=n)goto done;
            left-=n;
        }
        bad=fflush(stdout)!=0;
    }
done:
    if(in&&fclose(in))bad=1;
    if(out&&fclose(out))bad=1;
    if(bad)fputs("cao: provider frame tool failed or gave an invalid receipt\n",stderr);
    return bad;
#endif
}
static int provider_frame_receipt(char *const args[],const uint8_t *input,size_t length,
                                  uint8_t *result,size_t expected,uint8_t seal) {
    return provider_capture(args,input,length,result,expected,seal,NULL);
}
static int provider_frame_args(char *const args[],const uint8_t *input,size_t length,
                               uint8_t *result,size_t expected) {
    return provider_frame_receipt(args,input,length,result,expected,0xa8);
}
/* Hash only bytes already read by this stage. Do not reopen a path whose
 * contents might differ from the bytes actually being consumed. */
static int native_snapshot_digest(const uint8_t *data,size_t size,char out[65],
                                  const char *sha_tool,const char *sha_dir) {
    uint8_t receipt[33];
    char *const args[]={(char *)sha_tool,(char *)sha_dir,"-",NULL};
    static const char digits[]="0123456789abcdef";
    if(!sha_tool||!sha_dir||
       provider_frame_receipt(args,data,size,receipt,sizeof receipt,0xa6))return 0;
    for(size_t i=0;i<32;++i){
        out[2*i]=digits[receipt[i]>>4];
        out[2*i+1]=digits[receipt[i]&15u];
    }
    out[64]=0;
    return 1;
}
static int provider_snapshot_matches(const uint8_t *data,size_t size,const char *hex,
                                     const char *sha_tool,const char *sha_dir) {
    char hash[65];
    if(strlen(hex)!=64||!native_snapshot_digest(data,size,hash,sha_tool,sha_dir))return 0;
    unsigned diff=0;
    for(size_t i=0;i<64;++i)diff|=(unsigned char)hex[i]^(unsigned char)hash[i];
    return !diff;
}
static int provider_frame(const void *context,const uint8_t *input,size_t length,
                          uint8_t *result,size_t expected) {
    char *const args[]={(char *)context,NULL};
    return provider_frame_args(args,input,length,result,expected);
}
static int native_verify_bound_types(Link *l,const char *query,const char *validator,
                                     const uint8_t *expected,size_t expected_n){
    if(!l->nb||!l->type_requests||!expected||!expected_n||!validator)return 0;
    const size_t wire_n=l->type_wire_size+2u;
    uint8_t *wire=malloc(wire_n),*receipt=malloc(expected_n);
    if(!wire||!receipt){free(wire);free(receipt);return 0;}
    cao_image_p16(l->type_requests+4,(uint16_t)l->nb);
    l->type_requests[l->type_request_size]=0xa7;
    char *const token_args[]={(char *)query,"t",NULL};
    const int ok=!provider_frame_receipt(token_args,l->type_requests,l->type_request_size+1u,
                         wire,wire_n,0xa7)&&
                 !provider_frame(validator,wire,wire_n,receipt,expected_n)&&
                 !memcmp(receipt,expected,expected_n);
    free(receipt);free(wire);
    return ok;
}
enum { OWNER_KEY=160, OWNER_ROW=161, OWNER_PREFIX=168 };
static int export_owner_key(uint8_t *dest,const char *name,const char *version,const char *hash){
    const size_t n=strlen(name),v=strlen(version);
    if(!n||n>=64u||!v||v>=32u||strlen(hash)!=64u)return 0;
    memset(dest,0,OWNER_KEY);
    memcpy(dest,name,n);
    memcpy(dest+64,version,v);
    memcpy(dest+96,hash,64);
    return 1;
}
static int native_object_owner(const Link *l,const StaticObject *objs,char **w,const char *tool){
    uint8_t frame[OWNER_PREFIX+PACKAGES*OWNER_ROW+1u],reply[2];
    if(!l->np||l->np>PACKAGES||!export_owner_key(frame+8,w[2],w[3],w[4]))return -1;
    memcpy(frame,"COW1",4);
    cao_image_p32(frame+4,l->np);
    uint8_t *row=frame+OWNER_PREFIX;
    for(unsigned j=0;j<l->np;++j,row+=OWNER_ROW){
        const Package *a=&l->packages[j];
        row[0]=(a->imported?1u:0u)|(reserved_package(a)?2u:0u)|
               (!strcmp(a->provider,"-")?4u:0u)|(objs[j].data?8u:0u);
        if(!export_owner_key(row+1,a->name,a->version,a->abi_hash))return -1;
    }
    *row=0xa7;
    if(provider_frame(tool,frame,(size_t)(row-frame)+1u,reply,sizeof reply)||reply[0]>=l->np)return -1;
    return reply[0];
}
static int native_object_service(const Link *l,const StaticObject *objs,unsigned index,
                                 const char *tool,uint16_t *service){
    uint8_t frame[13u+2u*PACKAGES+4u*METHODS],reply[3];
    unsigned lab=0;
    memcpy(frame,"CSO1",4);
    cao_image_p16(frame+4,(uint16_t)l->np);
    cao_image_p16(frame+6,(uint16_t)l->nm);
    cao_image_p16(frame+8,(uint16_t)index);
    uint8_t *row=frame+12;
    for(unsigned j=0;j<l->np;++j,row+=2){
        cao_image_p16(row,objs[j].first);
        lab|=l->packages[j].imported&&!strcmp(l->packages[j].name,"cao-lab");
    }
    cao_image_p16(frame+10,(uint16_t)lab);
    for(unsigned j=0;j<l->nm;++j,row+=4){
        cao_image_p16(row,(uint16_t)l->methods[j].owner);
        cao_image_p16(row+2,(uint16_t)l->methods[j].service);
    }
    *row=0xa7;
    if(provider_frame(tool,frame,(size_t)(row-frame)+1u,reply,sizeof reply))return 0;
    *service=cao_image_u16(reply);
    return *service>CAO_NATIVE_BUILTIN_LAST_SERVICE;
}
/* Single call to the source-built provider transaction, which owns all
 * section, entry, relocation and composition tool execution. */
static int materialize_provider(StaticObject *o,size_t raw,const char *entry,char **args,
                                const uint8_t *symbol,size_t sym_n,const uint8_t *reloc,size_t rel_n){
    size_t nm=strlen(entry),received=0;
    if(!nm||nm>1024u||sym_n<1||rel_n<1||
       symbol[sym_n-1u]!=0xa8||reloc[rel_n-1u]!=0xa8||
       (sym_n-1u)%CAO_PROVIDER_SYMBOL_RECORD||(rel_n-1u)%CAO_PROVIDER_RELA_RECORD||raw<64u)return 1;
    size_t request_n=24u+raw+nm+sym_n;
    uint8_t *wire=malloc(request_n),*reply=malloc(CAO_IMAGE_SLOT+13u);
    if(!wire||!reply){free(wire);free(reply);return 1;}
    memcpy(wire,"CPD1",4);
    cao_image_p32(wire+4,(uint32_t)raw);
    cao_image_p32(wire+8,(uint32_t)nm);
    cao_image_p32(wire+12,(uint32_t)(sym_n-1u));
    cao_image_p32(wire+16,(uint32_t)((rel_n-1u)/CAO_PROVIDER_RELA_RECORD));
    cao_image_p32(wire+20,cao_image_u16(o->data+60u));
    memcpy(wire+24u,o->data,raw);
    memcpy(wire+24u+raw,entry,nm);
    memcpy(wire+24u+raw+nm,symbol,sym_n-1u);
    wire[request_n-1u]=0xa7;
    char *const argv[]={args[ENTRY_TOOL_ARG],"d",args[RELOC_TOOL_ARG],args[COMPOSE_TOOL_ARG],NULL};
    int bad=provider_capture(argv,wire,request_n,reply,CAO_IMAGE_SLOT+13u,0xa8,&received);
    free(wire);
    if(bad||received<14u||memcmp(reply,"CPR1",4)){free(reply);return 1;}
    size_t used=cao_image_u32(reply+4u),at=cao_image_u32(reply+8u);
    if(!used||used>CAO_IMAGE_SLOT-CAO_IMAGE_HEADER||received!=13u+used||at>=used){
        free(reply);return 1;
    }
    memmove(reply,reply+12u,used);
    o->object=(cao_object){.text=reply,.size=used,.entry=at};
    return 0;
}

static int verify_objects(Link *l,StaticObject *objs,int count,char **args,
                          const char *sha_tool,const char *sha_dir){
    for(int i=0;i<count;i+=FRAMED_OBJECT_ARGS){
        size_t n=0;
        char *lock=readfile(l,args[i+1],&n);
        if(!lock)return 0;
        char *cursor=lock,*line0=line(&cursor),*w[WORDS];
        int index=-1;
        if(line0&&split(line0,w)==6&&!strcmp(w[0],"CAO-STATIC-OBJECT")&&!strcmp(w[1],"1")&&!*cursor)
            index=native_object_owner(l,objs,w,args[i+OWNER_TOOL_ARG]);
        if(index<0||objs[index].data){free(lock);return err(l,"invalid, unexpected, or duplicate native object lock");}
        StaticObject *o=objs+index;
        o->data=read_binary(l,args[i],&n,CAO_IMAGE_SLOT);
        int bad=!o->data||!provider_snapshot_matches(o->data,n,w[5],sha_tool,sha_dir);
        free(lock);
        if(!bad){
            size_t syms_n=0,relocs_n=0;
            uint8_t *syms=read_binary(l,args[i+4],&syms_n,CAO_PROVIDER_SYMBOL_LIMIT*CAO_PROVIDER_SYMBOL_RECORD+1u);
            uint8_t *relocs=read_binary(l,args[i+5],&relocs_n,CAO_PROVIDER_RELA_LIMIT*CAO_PROVIDER_RELA_RECORD+1u);
            bad=!syms||!relocs||materialize_provider(o,n,l->packages[index].provider,args+i,syms,syms_n,relocs,relocs_n);
            free(syms);free(relocs);
        }
        if(bad)return err(l,"object hash mismatch or unsupported native object");
        if(!native_object_service(l,objs,(unsigned)index,args[i+OWNER_TOOL_ARG],&o->first))
            return err(l,"invalid or overlapping native provider service");
        o->last=o->first;
    }
    return 1;
}
static int object_lock(Link *l,const char *abi,const char *obj){
    size_t n=0;
    Package *p=l->packages;
    int rc=1;
    if(!(p->abi=readfile(l,abi,&n)))return rc;
    digest(p->abi,n,p->abi_hash);
    if(!manifest(l,p->abi,0,p,NULL,0))goto done;
    if(!strcmp(p->provider,"-")||reserved_package(p)){err(l,"expected an external native provider ABI");goto done;}
    uint8_t *data=read_binary(l,obj,&n,CAO_IMAGE_SLOT);
    if(data){
        cao_object parsed;
        if(cao_object_parse(data,n,p->provider,&parsed))err(l,"unsupported native object; expected x86-64 RX/RO sections, internal PC32/PLT32 relocations and ABI entry");
        else{
            char hash[65];digest((const char *)data,n,hash);
            rc=printf("CAO-STATIC-OBJECT\t1\t%s\t%s\t%s\t%s\n",p->name,p->version,p->abi_hash,hash)<0||fflush(stdout)?2:0;
        }
        cao_object_free(&parsed);
        free(data);
    }
done:
    free(p->abi);return rc;
}
typedef struct {
    const char *tool,*bind,*builtin,*provider,*decisions,*typed;
} NativeBindingInput;
static uint8_t *native_binding_metadata(const Link *l,const StaticObject *provider,
                                         unsigned packages,const NativeBindingInput *input,
                                         size_t *size){
    enum { PKG_ROW=102, BIND_ROW=140 };
    if(!input->tool||!packages||packages>PACKAGES||!l->nb||l->nb>BINDINGS||
       (provider&&provider->first!=provider->last))return NULL;
    char service[5];
    if(snprintf(service,sizeof service,"%04x",provider?(unsigned)provider->first:0u)!=4)
        return NULL;
    char *const args[]={(char *)input->tool,"m",(char *)input->bind,(char *)input->builtin,
        (char *)input->decisions,(char *)input->typed,service,(char *)input->provider,NULL};
    const size_t len=10u+packages*PKG_ROW+l->nb*BIND_ROW;
    uint8_t *rows=malloc(len);
    if(!rows)return NULL;
    const int ok=!provider_frame_args(args,NULL,0,rows,len)&&!memcmp(rows,"CBR1",4)&&
        cao_image_u16(rows+4)==packages&&cao_image_u16(rows+6)==l->nb&&rows[len-2u]==0xa7;
    if(!ok){free(rows);return NULL;}
    *size=len;
    return rows;
}
static int native_image_plan(const char *tool,const char *out,const uint8_t *machine,
                             size_t used,const StaticObject *one,const uint8_t *rows,size_t rows_len){
    /* Raw transport only; the Cao packer derives package slots and routes. */
    const size_t pn=one?one->object.size:0u,len=21u+rows_len+used+pn;
    uint8_t *wire=malloc(len),*reply=malloc(25u+used+pn);
    if(!wire||!reply){free(wire);free(reply);return 0;}
    memcpy(wire,"CIF1",4);
    cao_image_p32(wire+4,(uint32_t)rows_len);
    cao_image_p32(wire+8,(uint32_t)used);
    cao_image_p32(wire+12,(uint32_t)pn);
    cao_image_p32(wire+16,one?(uint32_t)one->object.entry:0);
    memcpy(wire+20,rows,rows_len);
    memcpy(wire+20+rows_len,machine,used);
    if(one)memcpy(wire+20+rows_len+used,one->object.text,pn);
    wire[len-1]=0xa7;
    char *const args[]={(char *)tool,"p",NULL};
    int ok=!provider_frame_args(args,wire,len,reply,25u+used+pn);
    if(ok){
        FILE *f=fopen(out,"wbx");
        if(!f)ok=0;
        else{
            ok=fwrite(reply,1,24u+used+pn,f)==24u+used+pn;
            if(fclose(f))ok=0;
            if(!ok)remove(out);
        }
    }
    free(reply);free(wire);
    return ok;
}
static int join_image(Link *l,const char *out,int object_argc,char **objects,
                      const char *abi_tool,const char *query_plan_tool,const NativeBindingInput *native_bind,
                      const char *sha_tool,const char *sha_dir){
    int result=1;
    uint8_t *machine=NULL;
    StaticObject objs[PACKAGES]={{0}};
    if(!verify_objects(l,objs,object_argc,objects,sha_tool,sha_dir))goto done;
    unsigned reqs=0;
    const StaticObject *one=NULL;
    size_t reserve=0;
    for(unsigned i=0;i<l->np;++i)if(l->packages[i].imported){
        const Package *a=&l->packages[i];
        if(!builtin_package(a)&&!objs[i].data){err(l,"external package requires a locked native provider object");goto done;}
        if(objs[i].data){
            if(one){err(l,"native image plan accepts at most one provider");goto done;}
            one=objs+i;
            const size_t add=objs[i].object.size+15u;
            if(add>CAO_IMAGE_SLOT-reserve){err(l,"native provider objects exceed executable image slot");goto done;}
            reserve+=add;
        }
        ++reqs;
    }
    const unsigned pkg_meta=CAO_IMAGE_LOOKUP+CAO_IMAGE_PROVIDER;
    const size_t meta=(size_t)reqs*pkg_meta+(size_t)l->nb*CAO_IMAGE_BIND;
    if(meta+reserve>=CAO_IMAGE_SLOT-CAO_IMAGE_HEADER){err(l,"native providers and bindings exceed executable image slot");goto done;}
    const size_t budget=CAO_IMAGE_SLOT-CAO_IMAGE_HEADER-meta-reserve;
    machine=malloc(budget+2u);
    if(!machine){err(l,"could not allocate application code buffer");goto done;}
    size_t got=fread(machine,1,budget+2u,stdin);
    if(ferror(stdin)||!feof(stdin)||got<=13u||got>budget+1u||machine[got-1]!=0xa8){
        err(l,"invalid or oversized Cao application machine code");goto done;
    }
    {
        size_t rows_len=0;
        uint8_t *rows=native_binding_metadata(l,one,reqs,native_bind,&rows_len);
        if(!rows){err(l,"could not build ABI rows");goto done;}
        if(!native_image_plan(query_plan_tool,out,machine,got-1u,one,rows,rows_len)){
            free(rows);err(l,"could not create native image plan");goto done;
        }
        const int ok=!provider_frame(abi_tool,rows,rows_len-1u,NULL,0);
        free(rows);
        if(!ok){remove(out);err(l,"could not write ABI rows");goto done;}
        result=0;goto done;
    }
done:
    for(unsigned i=0;i<PACKAGES;++i){cao_object_free(&objs[i].object);free(objs[i].data);}
    free(machine);return result;
}
int cao_driver(int argc,char **argv) {
#ifdef _WIN32
    if(_setmode(_fileno(stdout),_O_BINARY)==-1)return 2;
#endif
    if(argc==4&&!strcmp(argv[1],"object-lock")){
        Link *l=calloc(1,sizeof *l);
        if(!l)return 2;
        int rc=object_lock(l,argv[2],argv[3]);free(l);return rc;
    }
    if(argc==3&&!strcmp(argv[1],"image-lock")){
        Link *l=calloc(1,sizeof *l);
        if(!l)return 2;
        int rc=image_lock(l,argv[2]);free(l);return rc;
    }
    int act=cao_integrity_command(argc,argv);
    if(act>=0)return act;
    act=source_action(argc,argv);
    if(act>=0)return act;
    if(argc==2&&!strcmp(argv[1],"--version"))
        return puts("cao 2.5.1 (unified Cao16 compiler / native ABI 1)")<0||fflush(stdout)?2:0;
    int pin=argc==3&&!strcmp(argv[1],"lock");
#ifdef CAO_LOCK_TOOLS_ONLY
    const int img_plan=0;
#else
    const int img_plan=argc>=7&&!strcmp(argv[1],"build")&&!strcmp(argv[2],"image-plan");
#endif
    if(!pin&&!img_plan){
        int help=argc==2&&!strcmp(argv[1],"--help");
        fputs("usage: cao sha256 FILE | cao verify-dist SHA256SUMS | cao lock ABI | cao bind-header SOURCE\n"
              "Use the native scheduler for bound builds.\n",help?stdout:stderr);
        return help?0:2;
    }
    const char *query_plan_tool=NULL,*abi_tool=NULL,*metadata_tool=NULL,*sha_tool=NULL,*sha_dir=NULL,*type_validator=NULL;
    if(img_plan){
        if(argc<9||strcmp(argv[argc-2],"--native-query-plan")||argv[argc-1][0]!='/')
            return 2;
        query_plan_tool=argv[argc-1];argc-=2;
    }
    if(img_plan){
        if(argc<11||strcmp(argv[argc-2],"--native-binding-metadata")||argv[argc-1][0]!='/'){
            fputs("cao: native image plan requires an absolute binding metadata tool path\n",stderr);
            return 2;
        }
        metadata_tool=argv[argc-1];argc-=2;
        if(argc<9||strcmp(argv[argc-2],"--native-abi-records")||argv[argc-1][0]!='/'){
            fputs("cao: native image plan requires an absolute ABI records tool path\n",stderr);
            return 2;
        }
        abi_tool=argv[argc-1];argc-=2;
        if(argc<9||strcmp(argv[argc-2],"--native-binding-types")||argv[argc-1][0]!='/')
            return 2;
        type_validator=argv[argc-1];argc-=2;
    }
    if(img_plan){
        if(argc<10||strcmp(argv[argc-3],"--native-snapshot-sha")||
           argv[argc-2][0]!='/'||argv[argc-1][0]!='/'){
            fputs("cao: native binding requires pinned snapshot SHA tool paths\n",stderr);
            return 2;
        }
        sha_tool=argv[argc-2];sha_dir=argv[argc-1];argc-=3;
    }
    const int src_index=6;
    int obj_at=argc;
    if(img_plan)for(int i=src_index+1;i<argc;++i)
        if(!strcmp(argv[i],"--framed-objects")){obj_at=i;break;}
    int obj_n=obj_at==argc?0:argc-obj_at-1;
    int extra=obj_at-src_index-1;
    if(img_plan&&(extra<3||!(extra&1)||extra/2>PACKAGES||
       (obj_at!=argc&&(!obj_n||obj_n%FRAMED_OBJECT_ARGS||obj_n>FRAMED_OBJECT_ARGS*PACKAGES))))return 2;
    if(img_plan)for(int i=obj_at+1;i<argc;i+=FRAMED_OBJECT_ARGS){
        if(argv[i+COMPOSE_TOOL_ARG][0]!='/'||argv[i+ENTRY_TOOL_ARG][0]!='/'||
           argv[i+RELOC_TOOL_ARG][0]!='/'||argv[i+OWNER_TOOL_ARG][0]!='/')return 2;
    }
    int first=pin?2:src_index+2;
    Link *l=calloc(1,sizeof *l);
    if(!l)return 2;
    char *input=NULL,*bind=NULL;
    uint8_t *decisions=NULL,*types=NULL;
    const uint8_t *choices=NULL,*imports=NULL;
    size_t choice_count=0,import_count=0,type_n=0;
    size_t n=0;
    int rc=1,lim=pin?3:obj_at;
    for(int i=first;i<lim;i+=2){
        char hash[65];
        Package *p=&l->packages[l->np];
        if(img_plan){
            uint8_t *wire=read_binary(l,argv[i],&n,CAO_ABI_WIRE_HEADER+CAO_ABI_RAW_MAX+CAO_LEX_WIRE_MAX+CAO_ABI_SIG_MAX);
            p->abi=(char *)wire;
            if(!wire||n<CAO_ABI_WIRE_HEADER||memcmp(wire,CAO_ABI_WIRE_MAGIC,4)){
                err(l,"invalid Cao ABI carrier");goto done;
            }
            const size_t raw=cao_image_u32(wire+4),lex=cao_image_u32(wire+8),sig=cao_image_u32(wire+12);
            if(!raw||raw>CAO_ABI_RAW_MAX||lex<2||lex>3u*raw+3u||
               sig<1u+CAO_ABI_SIG_WIDTH||sig>CAO_ABI_SIG_MAX||
               n!=CAO_ABI_WIRE_HEADER+raw+lex+sig||memchr(wire+CAO_ABI_WIRE_HEADER,0,raw)){
                err(l,"invalid Cao ABI carrier lengths");goto done;
            }
            const uint8_t *raw_bytes=wire+CAO_ABI_WIRE_HEADER;
            unsigned lines=0;
            for(size_t j=0;j<raw;++j)if(raw_bytes[j]=='\n')++lines;
            if(img_plan){
                if(!native_snapshot_digest(raw_bytes,raw,hash,sha_tool,sha_dir)){
                    err(l,"native ABI snapshot digest failed");goto done;
                }
            }else digest((const char*)raw_bytes,raw,hash);
            if(!manifest(l,(char*)raw_bytes+raw,lex,p,raw_bytes+raw+lex,sig))goto done;
            if(raw_bytes[raw-1]!='\n'||lines!=(unsigned)l->line){
                err(l,"Cao ABI token record count does not match raw declaration");goto done;
            }
        }else{
            if(!(p->abi=readfile(l,argv[i],&n)))goto done;
            digest(p->abi,n,hash);
            if(!manifest(l,p->abi,0,p,NULL,0))goto done;
        }
        memcpy(p->abi_hash,hash,sizeof hash);
        ++l->np;
        if(pin){
            rc=printf("CAO-NATIVE-LOCK\t1\t%s\t%s\t%s\n",p->name,p->version,hash)<0||fflush(stdout)?2:0;
            goto done;
        }
        char *lock=readfile(l,argv[i+1],&n);
        int valid=lock&&verify(l,lock,p->name,p->version,hash);
        free(lock);
        if(!valid)goto done;
    }
    if(!(input=readfile_n(l,argv[src_index],&n,4u*1024u*1024u)))goto done;
    l->type_requests=malloc(CAO_LEX_WIRE_MAX);
    if(!l->type_requests)goto done;
    memcpy(l->type_requests,"CTQ1",4);
    l->type_request_size=6;
    char source_hash[65];
    if(!native_snapshot_digest((const uint8_t *)input,n,source_hash,sha_tool,sha_dir))goto done;
    size_t decision_n=0;
    decisions=read_binary(l,argv[3],&decision_n,2u*(PACKAGES+BINDINGS)+9u);
    if(!decisions||decision_n<11||memcmp(decisions,"CBR1",4)||decisions[decision_n-1]!=0xa8)
        goto done;
    import_count=cao_image_u16(decisions+4);
    choice_count=cao_image_u16(decisions+6);
    if(!import_count||import_count>PACKAGES||!choice_count||choice_count>BINDINGS||
       decision_n!=9u+2u*(import_count+choice_count))goto done;
    imports=decisions+8;
    choices=imports+2u*import_count;
    types=read_binary(l,argv[4],&type_n,(8u+5u*32u)*BINDINGS+1u);
    if(!types||type_n<9||types[type_n-1u]!=0xa8)goto done;
    --type_n;
    size_t bind_size=0;
    bind=(char *)read_binary(l,argv[src_index+1],&bind_size,3u*INPUT+3u);
    if(!bind||bind_size<2u)goto done;
    if(!bindings(l,bind,bind_size,source_hash,choices,choice_count,types,type_n,imports,import_count))
        goto done;
    if(!native_verify_bound_types(l,query_plan_tool,type_validator,types,type_n+1u)){
        err(l,"native final binding type receipt does not match locked declarations");goto done;
    }
    const NativeBindingInput metadata={metadata_tool,argv[src_index+1],argv[src_index+2],
        extra>=5?argv[src_index+4]:NULL,argv[3],argv[4]};
    rc=join_image(l,argv[5],obj_n,obj_n?argv+obj_at+1:NULL,
                  abi_tool,query_plan_tool,&metadata,sha_tool,sha_dir);

done:
    free(input);free(bind);free(decisions);free(types);
    for(unsigned i=0;i<PACKAGES;++i)free(l->packages[i].abi);
    free(l->type_requests);free(l);return rc;
}

int main(int argc,char **argv){return cao_driver(argc,argv);}
