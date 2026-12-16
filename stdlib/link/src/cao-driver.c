// SPDX-License-Identifier: MIT
#define _POSIX_C_SOURCE 200809L
// Standalone integrity and historical lock utility; no build entry.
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
#else
#include <sys/stat.h>
#endif
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

enum { INPUT=262144, WORDS=48, PACKAGES=32, METHODS=512 };
enum { NOTHING, BYTES, SAME, U8, U16, I16, BOOL };
typedef struct { char *name, *version, *provider, *abi; char abi_hash[65]; } Package;
typedef struct { char *name; unsigned owner, service, method, args[32], argc, result; } Contract;
typedef struct {
    Package packages[PACKAGES];
    Contract methods[METHODS];
    unsigned np, nm, line;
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
static int reserved_package(const Package *p){return !strcmp(p->name,"cao-unified")||!strcmp(p->name,"cao-lab");}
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

    if(argc==3&&!strcmp(argv[1],"lock")){
        Link *l=calloc(1,sizeof *l);
        if(!l)return 2;
        size_t n=0;
        char *abi=readfile(l,argv[2],&n);
        int rc=1;
        if(abi){
            char hash[65];
            digest(abi,n,hash);
            Package *p=&l->packages[0];
            if(manifest(l,abi,0,p,NULL,0))
                rc=printf("CAO-NATIVE-LOCK\t1\t%s\t%s\t%s\n",p->name,p->version,hash)<0||fflush(stdout)?2:0;
        }
        free(abi);free(l);return rc;
    }
    int help=argc==2&&!strcmp(argv[1],"--help");
    fputs("usage: cao sha256 FILE | cao verify-dist SHA256SUMS | cao lock ABI | cao bind-header SOURCE\n"
          "Use the native scheduler for bound builds.\n",help?stdout:stderr);
    return help?0:2;
}

int main(int argc,char **argv){return cao_driver(argc,argv);}
