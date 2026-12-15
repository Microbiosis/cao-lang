// SPDX-License-Identifier: MIT
#define _POSIX_C_SOURCE 200809L
// Locked native package calls; no VM or transport path.
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cao-source.h"
#include "cao-build.h"
#include "cao-machine.h"
#include "cao-image.h"
#ifndef _WIN32
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#else
#include <sys/stat.h>
#endif
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

extern void cao_link_sha256(const unsigned char *, size_t, unsigned char (*)[32]);
enum { INPUT=262144, WORDS=48, PACKAGES=32, METHODS=512, BINDINGS=512, CELLS=16384, OUTPUT=33554432 };
enum { NOTHING, BYTES, SAME, U8, U16, I16, BOOL };
typedef struct { char *name, *version, *provider, *abi; int imported; } Package;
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
    char *code;
    size_t size, cap;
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
static unsigned tag(unsigned t) {
    static const unsigned types[]={0,0,0,1,2,3,8};
    return types[t];
}
static unsigned width(unsigned t){return t==U16||t==I16?2u:1u;}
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
static int manifest(Link*l,char *in,Package *pkg) {
    char *w[WORDS],*p=line(&in);
    l->line=1;
    if(!p||split(p,w)!=5||strcmp(w[0],"CAO-NATIVE-ABI")||strcmp(w[1],"1")||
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
    for(; (p=line(&in));) {
        ++l->line;int n=split(p,w);
        if(!n)continue;
        unsigned s,m;
        if(n!=5||!name(w[0],1)||!strchr(w[0],'.')||!num(w[1],65535,&s)||!s||
           !num(w[2],65535,&m)||!m||find(l,w[0])||l->nm==METHODS)
            return err(l,"invalid or duplicate method declaration");
        if((s<=9)!=builtin)return err(l,"service outside package namespace (1..9 are builtin)");
        for(unsigned i=0;i<l->nm;++i)
            if(l->methods[i].service==s){
                if(l->methods[i].owner!=l->np)return err(l,"service belongs to a different package");
                if(l->methods[i].method==m)return err(l,"duplicate route");
            }
        Contract *a=&l->methods[l->nm++];
        a->name=w[0];a->owner=l->np;a->service=s;a->method=m;a->result=kind(w[4]);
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
        if(a->result==SAME && (a->argc!=1||a->args[0]!=BYTES))return err(l,"same requires one bytes argument");
    }
    return l->nm>first?1:err(l,"no methods");
}
static void digest(const char *s,size_t n,char out[65]) {
    static const char h[]="0123456789abcdef";unsigned char d[32];
    cao_link_sha256((const unsigned char *)s,n,&d);
    for(size_t i=0;i<sizeof d;++i){out[2*i]=h[d[i]>>4];out[2*i+1]=h[d[i]&15];}
    out[64]=0;
}
static int verify(Link*l,char *lock,const char *pkg,const char *ver,const char *hash) {
    char *w[WORDS],*p=line(&lock);
    l->line=1;
    if(!p||split(p,w)!=5||strcmp(w[0],"CAO-NATIVE-LOCK")||strcmp(w[1],"1")||
       strcmp(w[2],pkg)||strcmp(w[3],ver)||strcmp(w[4],hash)||*lock)
       return err(l,"lock does not match package, version and ABI SHA-256");
    return 1;
}
static int write_c(Link *l,const char *fmt,...) {
    if(l->failed)return 0;
    va_list args,dupe;
    va_start(args,fmt);va_copy(dupe,args);
    int n=vsnprintf(NULL,0,fmt,dupe);
    va_end(dupe);
    if(n<0||(size_t)n>OUTPUT-l->size){va_end(args);return err(l,"generated C exceeds output budget");}
    size_t need=l->size+(size_t)n+1;
    if(need>l->cap){
        size_t next=l->cap?l->cap:1024;
        while(next<need)next*=2;
        char *v=realloc(l->code,next);
        if(!v){va_end(args);return err(l,"out of memory");}
        l->code=v;l->cap=next;
    }
    if(vsnprintf(l->code+l->size,l->cap-l->size,fmt,args)!=n){
        va_end(args);return err(l,"could not format generated C");
    }
    va_end(args);l->size+=(size_t)n;
    return 1;
}
static int bind_line(Link *l,int n,char **w) {
    if(n<3||l->nb>=BINDINGS)return err(l,"expected bind METHOD RESULT_BYTES_OR_DASH [RAW_ARG_BYTES]");
    Contract *c=find(l,w[1]);
    if(!c||!l->packages[c->owner].imported)return err(l,"method has not been imported");
    Binding *b=&l->bindings[l->nb];b->method=c;
    unsigned input=0;int next=3;
    for(unsigned i=0;i<c->argc;++i) {
        unsigned t=c->args[i],w_arg;
        if(t==BYTES){
            if(next>=n||!num(w[next++],CELLS,&w_arg))return err(l,"each raw bytes argument needs one width");
        }else w_arg=width(t);
        if(w_arg>CELLS-input)return err(l,"request exceeds the binding size budget");
        input+=w_arg;
        b->widths[i]=w_arg;b->tags[i]=t==BYTES?-1:(int)tag(t);
    }
    if(next!=n)return err(l,"extra raw argument widths");
    b->result_tag=-1;
    if(c->result==BYTES){
        if(!num(w[2],CELLS,&b->result_width))return err(l,"raw bytes result needs its expected width");
    }else{
        if(strcmp(w[2],"-"))return err(l,"fixed-width, same, and void results require -");
        if(c->result==SAME)b->result_width=input;
        else if(c->result!=NOTHING){
            b->result_width=width(c->result);b->result_tag=(int)tag(c->result);
        }
    }
    ++l->nb;
    return 1;
}
static int bindings(Link *l,char *in,const char *source_hash) {
    char *w[WORDS],*s;int header=0,started=0;unsigned imported=0;
    while((s=line(&in))){
        ++l->line;const int n=split(s,w);
        if(n<0)return err(l,"too many fields");
        if(!n)continue;
        if(!header){
            if(n!=3||strcmp(w[0],"CAO-SOURCE-BIND")||strcmp(w[1],"1"))return err(l,"expected CAO-SOURCE-BIND 1 SHA256");
            if(strcmp(w[2],source_hash))return err(l,"call site binding hash does not match the Cao source");
            header=1;continue;
        }
        if(!strcmp(w[0],"import")){
            if(started)return err(l,"imports must precede call-site bindings");
            Package *p=n==3?package(l,w[1]):NULL;
            if(!p||strcmp(p->version,w[2]))return err(l,"import must match the locked package and version");
            if(p->imported)return err(l,"duplicate import");
            p->imported=1;++imported;continue;
        }
        started=1;
        if(!imported||strcmp(w[0],"bind")||!bind_line(l,n,w))return err(l,"invalid call-site binding");
    }
    if(!header)return err(l,"missing binding header");
    return 1;
}
static int preamble(Link *l) {
    if(!write_c(l,"/* Generated from Cao16 source by Cao unified compiler 2.1.0. */\n"
                  "#include <cao-tape.h>\n"))return 0;
    if(l->nb){
        if(!write_c(l,"static const cao_tape_binding cao_bindings[] = {\n"))return 0;
        for(unsigned k=0;k<l->nb;++k){
            Binding *b=&l->bindings[k];Contract *c=b->method;Package *p=&l->packages[c->owner];
            if(!write_c(l,"    {\"%s\", %uu, %uu, %uu, {",p->name,c->service,c->method,c->argc))return 0;
            if(!c->argc&&!write_c(l,"0"))return 0;
            for(unsigned i=0;i<c->argc;++i)if(!write_c(l,"%uu,",b->widths[i]))return 0;
            if(!write_c(l,"}, {"))return 0;
            if(!c->argc&&!write_c(l,"0"))return 0;
            for(unsigned i=0;i<c->argc;++i)if(!write_c(l,"%d,",b->tags[i]))return 0;
            if(!write_c(l,"}, %uu, %d},\n",b->result_width,b->result_tag))return 0;
        }
        if(!write_c(l,"};\n"))return 0;
    }
    if(!write_c(l,"int main(void) {\n"
                  "    cao_native *runtime = cao_native_open();\n"
                  "    if (!runtime) return 1;\n"
                  "    cao_tape tape;\n"
                  "    int result = 1;\n"
                  "    if (cao_tape_open(&tape)) { cao_native_close(runtime); return 1; }\n"))return 0;
    for(unsigned i=0;i<l->np;++i){
        Package *p=&l->packages[i];
        if(!p->imported)continue;
        if(strcmp(p->provider,"-")&&!write_c(l,"    extern const cao_native_provider %s;\n"
                "    if (cao_native_register(runtime, &%s)) goto done;\n",p->provider,p->provider))return 0;
        if(!write_c(l,"    if (cao_native_require(runtime, \"%s\", \"%s\")) goto done;\n",p->name,p->version))return 0;
    }
    return 1;
}
static int write_slice(void *ctx,const char *s,size_t n) {
    Link *l=ctx;
    if(n>OUTPUT-l->size)return !err(l,"generated C exceeds output budget");
    const size_t need=l->size+n+1;
    if(need>l->cap){
        size_t next=l->cap?l->cap:1024;
        while(next<need)next*=2;
        char *v=realloc(l->code,next);
        if(!v)return !err(l,"out of memory");
        l->code=v;l->cap=next;
    }
    memcpy(l->code+l->size,s,n);l->size+=n;l->code[l->size]=0;
    return 0;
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
static uint8_t *read_image(Link *l,const char *path,size_t *out) {
    l->file=path;l->line=0;
    FILE *f=fopen(path,"rb");
    if(!f){err(l,"cannot open native seed");return NULL;}
    if(fseek(f,0,SEEK_END)){fclose(f);err(l,"cannot size native seed");return NULL;}
    long len=ftell(f);
    if(len<0||(unsigned long)len>32u*1024u*1024u||fseek(f,0,SEEK_SET)){
        fclose(f);err(l,"native seed exceeds input limit");return NULL;
    }
    uint8_t *buf=malloc(len?(size_t)len:1u);
    if(!buf){fclose(f);err(l,"no memory for native seed");return NULL;}
    int ok=fread(buf,1,(size_t)len,f)==(size_t)len&&!ferror(f);
    fclose(f);
    if(!ok){free(buf);err(l,"cannot read native seed");return NULL;}
    *out=(size_t)len;return buf;
}
static int image_lock(Link *l,const char *path) {
    size_t len=0,slot=0;int win=0;
    uint8_t *image=read_image(l,path,&len);
    if(!image)return 1;
    if(cao_machine_slot(image,len,&slot,&win)){
        free(image);err(l,"expected a supported pristine x86-64 runtime seed");return 1;
    }
    char hash[65];digest((const char*)image,len,hash);free(image);
    return printf("CAO-IMAGE-LOCK\t1\t%s\t%s\n",win?"win64":"linux-x64",hash)<0||fflush(stdout)?2:0;
}
static int join_image(Link *l,const char *seed_path,const char *lock_path,const char *out,
                      const char *src_path,const uint8_t *src,size_t source_n) {
    int result=1,win=0;
    size_t len=0,slot=0,nlock=0,used=0;
    uint8_t *image=read_image(l,seed_path,&len);
    char *lock=NULL,*w[WORDS],hash[65];
    if(!image)goto done;
    if(cao_machine_slot(image,len,&slot,&win)){err(l,"invalid or unsupported native executable seed");goto done;}
    digest((const char*)image,len,hash);
    if(!(lock=readfile(l,lock_path,&nlock)))goto done;
    char *cursor=lock,*line0=line(&cursor);
    l->line=1;
    if(!line0||split(line0,w)!=4||strcmp(w[0],"CAO-IMAGE-LOCK")||strcmp(w[1],"1")||
       strcmp(w[2],win?"win64":"linux-x64")||strcmp(w[3],hash)||*cursor) {
        err(l,"native seed does not match its target and SHA-256 lock");goto done;
    }
    unsigned reqs=0;
    for(unsigned i=0;i<l->np;++i)if(l->packages[i].imported){
        const Package *p=&l->packages[i];
        if((strcmp(p->name,"cao-unified")||strcmp(p->version,"0.3.0")||strcmp(p->provider,"-"))&&
           (strcmp(p->name,"cao-lab")||strcmp(p->version,"1.0.0")||strcmp(p->provider,"cao_lab_provider"))){
            err(l,"package is not part of the supplied x86-64 runtime seed; use explicit native linking for other providers");
            goto done;
        }
        ++reqs;
    }
    uint8_t *p=image+slot;
    const size_t meta=(size_t)reqs*CAO_IMAGE_LOOKUP+(size_t)l->nb*CAO_IMAGE_BIND;
    if(cao_machine_emit(src_path,src,source_n,l->nb,win,p+CAO_IMAGE_HEADER,
                        CAO_IMAGE_SLOT-CAO_IMAGE_HEADER-meta,&used))goto done;
    cao_image_p32(p+16,(uint32_t)(CAO_IMAGE_HEADER+used+meta));
    cao_image_p32(p+20,(uint32_t)used);
    cao_image_p32(p+24,l->nb);
    cao_image_p32(p+28,reqs);
    uint8_t *m=p+CAO_IMAGE_HEADER+used;
    memset(m,0,meta);
    for(unsigned i=0;i<l->np;++i)if(l->packages[i].imported){
        Package *a=&l->packages[i];
        memcpy(m,a->name,strlen(a->name));memcpy(m+64,a->version,strlen(a->version));
        m+=CAO_IMAGE_LOOKUP;
    }
    for(unsigned i=0;i<l->nb;++i){
        Binding *b=&l->bindings[i];Contract *c=b->method;Package *a=&l->packages[c->owner];
        memcpy(m,a->name,strlen(a->name));
        cao_image_p16(m+64,(uint16_t)c->service);cao_image_p16(m+66,(uint16_t)c->method);
        cao_image_p16(m+68,(uint16_t)c->argc);cao_image_p16(m+70,(uint16_t)b->result_width);
        cao_image_p16(m+72,(uint16_t)b->result_tag);
        for(unsigned j=0;j<c->argc;++j){
            cao_image_p16(m+74+j*4u,(uint16_t)b->widths[j]);cao_image_p16(m+76+j*4u,(uint16_t)b->tags[j]);
        }
        m+=CAO_IMAGE_BIND;
    }
#ifdef _WIN32
    int fd=_open(out,_O_CREAT|_O_EXCL|_O_WRONLY|_O_BINARY,_S_IREAD|_S_IWRITE);
    FILE *f=fd<0?NULL:_fdopen(fd,"wb");
#else
    int fd=open(out,O_CREAT|O_EXCL|O_WRONLY,0644);
    FILE *f=fd<0?NULL:fdopen(fd,"wb");
#endif
    if(!f){
#ifdef _WIN32
        if(fd>=0)_close(fd);
#else
        if(fd>=0)close(fd);
#endif
        err(l,"cannot create executable output; existing files are not replaced");result=2;goto done;
    }
    int fail=fwrite(image,1,len,f)!=len||fflush(f);
#ifndef _WIN32
    if(!fail&&fchmod(fd,0755))fail=1;
#endif
    if(fclose(f))fail=1;
    if(fail){err(l,"could not write or mark the native executable");result=2;goto done;}
    result=0;
done:
    free(lock);free(image);return result;
}
int cao_driver(int argc,char **argv) {
#ifdef _WIN32
    if(_setmode(_fileno(stdout),_O_BINARY)==-1)return 2;
#endif
    if(argc>=3&&!strcmp(argv[1],"build")&&!strcmp(argv[2],"link"))
        return cao_link_build(argc-1,argv+1);
    if(argc==3&&!strcmp(argv[1],"image-lock")){
        Link *l=calloc(1,sizeof *l);
        if(!l)return 2;
        int rc=image_lock(l,argv[2]);free(l);return rc;
    }
    int act=source_action(argc,argv);
    if(act>=0)return act;
    if(argc==2&&!strcmp(argv[1],"--version"))
        return puts("cao 2.1.0 (unified Cao16 compiler / native ABI 1)")<0||fflush(stdout)?2:0;
    int pin=argc==3&&!strcmp(argv[1],"lock");
    int img=argc>=7&&!strcmp(argv[1],"build")&&!strcmp(argv[2],"image");
    int emit=argc>=4&&!strcmp(argv[1],"emit-c");
    int src_index=img?6:3;
    int extra=argc-src_index-1;
    int first=pin?2:src_index+2;
    if(!pin&&((!img&&!emit)||(extra&&(extra<3||!(extra&1)||extra/2>PACKAGES)))){
        int help=argc==2&&!strcmp(argv[1],"--help");
        fputs("usage:\n"
              "  cao build image SEED SEED_LOCK OUTPUT SOURCE.cao [BINDINGS ABI LOCK ...]\n"
              "  cao build link ZIG REPO TARGET NEW_DIR SOURCE.cao [BINDINGS PROVIDER_PREFIX ...]\n"
              "  cao emit-c OUTPUT SOURCE.cao [BINDINGS ABI LOCK ...]\n"
              "  cao lock ABI | cao image-lock SEED | cao bind-header SOURCE.cao\n"
              "  cao source-lock SOURCE | cao --version\n",help?stdout:stderr);
        return help?0:2;
    }
    Link *l=calloc(1,sizeof *l);
    if(!l)return 2;
    char *input=NULL,*bind=NULL;
    size_t n=0;
    int rc=1,lim=pin?3:argc;
    for(int i=first;i<lim;i+=2){
        char hash[65];
        Package *p=&l->packages[l->np];
        if(!(p->abi=readfile(l,argv[i],&n)))goto done;
        digest(p->abi,n,hash);
        if(!manifest(l,p->abi,p))goto done;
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
    if(extra){
        char source_hash[65];digest(input,n,source_hash);
        size_t bind_size=0;
        if(!(bind=readfile(l,argv[src_index+1],&bind_size))||!bindings(l,bind,source_hash))goto done;
    }
    if(img){rc=join_image(l,argv[3],argv[4],argv[5],argv[src_index],(const uint8_t*)input,n);goto done;}
    if(!preamble(l))goto done;
    if(cao_source_codegen(argv[src_index],(const unsigned char *)input,n,l->nb,write_slice,l))goto done;
    if(!write_c(l,"    result = 0;\n    goto done;\ndone:\n    cao_tape_close(&tape);\n    cao_native_close(runtime);\n    return result;\n}\n"))goto done;
    FILE *dest=fopen(argv[2],"wbx");
    if(!dest){fputs("cao: cannot create new C output\n",stderr);rc=2;goto done;}
    rc=fwrite(l->code,1,l->size,dest)!=l->size;
    if(fclose(dest))rc=1;
    if(rc){fputs("cao: cannot write output\n",stderr);rc=2;}

done:
    free(input);free(bind);
    for(unsigned i=0;i<PACKAGES;++i)free(l->packages[i].abi);
    free(l->code);free(l);return rc;
}

int main(int argc,char **argv){return cao_driver(argc,argv);}
