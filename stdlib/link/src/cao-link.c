// SPDX-License-Identifier: MIT
// Locked native package calls lowered to ordinary C; no VM or transport path.
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

extern void cao_link_sha256(const unsigned char *, size_t, unsigned char (*)[32]);
enum { INPUT=262144, WORDS=48, PACKAGES=32, METHODS=512, SYMBOLS=512, CELLS=16384, OUTPUT=33554432 };
enum { NOTHING, BYTES, SAME, U8, U16, I16, BOOL };
typedef struct { char *name, *version, *provider, *abi; int imported; } Package;
typedef struct { char *name; unsigned owner, service, method, args[32], argc, result; } Contract;
typedef struct { char *name; unsigned type, start, size; } Symbol;
typedef struct { unsigned start, size, type; } Value;
typedef struct {
    Package packages[PACKAGES];
    Contract methods[METHODS];
    Symbol symbols[SYMBOLS];
    unsigned np, nm, ns, used, line;
    char *code;
    size_t size, cap;
    const char *file;
    int failed;
} Link;
static int err(Link *l, const char *why) {
    if (!l->failed) fprintf(stderr,"cao-link: %s:%u: %s\n",l->file,l->line,why);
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
static int hex(unsigned char a) {
    if(a>='0'&&a<='9')return a-'0';
    if(a>='a'&&a<='f')return a-'a'+10;
    if(a>='A'&&a<='F')return a-'A'+10;
    return -1;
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
static char *readfile(Link*l,const char *path,size_t *size) {
    l->file=path;l->line=0;
    FILE *f=fopen(path,"rb");
    if(!f){err(l,"cannot open input");return NULL;}
    char *s=malloc(INPUT+2u);
    if(!s){fclose(f);err(l,"out of memory");return NULL;}
    *size=fread(s,1,INPUT+1u,f);
    int bad=ferror(f);fclose(f);
    if(bad||*size>INPUT||memchr(s,0,*size)){free(s);err(l,"unreadable input, NUL, or size limit");return NULL;}
    s[*size]=0;return s;
}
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
static Symbol *symbol(Link*l,const char*s){
    for(unsigned i=0;i<l->ns;++i)if(!strcmp(l->symbols[i].name,s))return &l->symbols[i];
    return NULL;
}
static int add_symbol(Link*l,char*s,unsigned t,unsigned size,unsigned *start) {
    if(!name(s,0)||symbol(l,s)||l->ns==SYMBOLS||size>CELLS-l->used)
        return err(l,"invalid or duplicate result name, or tape budget exceeded");
    *start=l->used;l->used+=size;
    l->symbols[l->ns++]=(Symbol){s,t,*start,size};
    return 1;
}
static int value(Link*l,char *arg,unsigned type,Value*v) {
    *v=(Value){0,0,0};
    if(*arg=='$'){
        char*s=arg+1,*p=strchr(s,':');unsigned off=0,len=0;
        if(p)*p=0;
        Symbol *ref=symbol(l,s);
        if(!ref)return err(l,"unknown result reference");
        if(p){
            char *q=strchr(p+1,':');
            if(!q)return err(l,"slice must be $name:offset:length");
            *q=0;
            if(!num(p+1,ref->size,&off)||!num(q+1,ref->size-off,&len))
                return err(l,"slice outside the result");
            v->type=BYTES;v->size=len;
        }else{v->type=ref->type;v->size=ref->size;}
        v->start=ref->start+off;
        if(type!=v->type && type!=NOTHING)return err(l,"argument type mismatch");
        return 1;
    }
    return err(l,"expected result reference");
}
static int argument(Link*l,char *word,unsigned type,Value*v){
    if(*word=='$')return value(l,word,type,v);
    *v=(Value){0,0,type};
    if(type==BYTES){
        if(strncmp(word,"hex:",4))return err(l,"expected hex:... or a bytes result");
        const char *p=word+4;size_t n=strlen(p);
        if(n%2||n/2>CELLS)return err(l,"invalid hex bytes length");
        for(size_t i=0;i<n;++i)if(hex((unsigned char)p[i])<0)return err(l,"invalid hex byte");
        v->size=(unsigned)(n/2);return 1;
    }
    unsigned a=0,neg=type==I16&&*word=='-';
    unsigned max=type==U8?255:type==BOOL?1:type==I16?32767+neg:65535;
    if(!num(word+neg,max,&a))return err(l,"invalid scalar literal or range");
    v->start=neg?(65536-a)&65535:a;v->size=width(type);return 1;
}
static void request_piece(Link*l,const char *token,Value v,unsigned *off) {
    if(v.type>=U8){write_c(l,"    request[%uu] = %uu;\n",*off,tag(v.type));++*off;}
    if(*token=='$'){
        if(v.size)write_c(l,"    memcpy(request + %uu, values + %uu, %uu);\n",*off,v.start,v.size);
    }else if(v.type==BYTES){
        if(v.size){
            write_c(l,"    memcpy(request + %uu, (const uint8_t[]){",*off);
            for(unsigned i=0;i<v.size&&!l->failed;++i){
                if(i%16==0)write_c(l,"\n        ");
                unsigned byte=(unsigned)(hex((unsigned char)token[4+2*i])*16+
                                      hex((unsigned char)token[5+2*i]));
                write_c(l,"0x%02x,",byte);
            }
            write_c(l,"\n    }, %uu);\n",v.size);
        }
    }else{
        for(unsigned i=0;i<v.size;++i)
            write_c(l,"    request[%uu] = %uu;\n",*off+i,(v.start>>(8*i))&255u);
    }
    *off+=v.size;
}
static int call(Link*l,int count,char **w) {
    if(count<4)return err(l,"usage: call name args... -> result");
    Contract *c=find(l,w[1]);
    if(!c)return err(l,"method is not declared by a locked package");
    Package *p=&l->packages[c->owner];
    if(!p->imported)return err(l,"method package has not been imported");
    if(count!=(int)c->argc+4||strcmp(w[count-2],"->"))return err(l,"wrong argument count or missing ->");
    Value parts[256];char *tokens[256];
    unsigned np=0,req=0;
    for(unsigned i=0;i<c->argc;++i){
        char *token=w[i+2];
        for(;;){
            char *next=c->args[i]==BYTES?strchr(token,'+'):NULL;
            if(next)*next=0;
            if(np==256)return err(l,"too many byte fragments");
            if(!argument(l,token,c->args[i],&parts[np]))return 0;
            req+=parts[np].size+(c->args[i]>=U8);
            if(req>CELLS)return err(l,"request exceeds static limit");
            tokens[np++]=token;
            if(!next)break;
            token=next+1;
        }
    }
    char *out=w[count-1],*colon=strchr(out,':');
    unsigned t=c->result,n=0;
    if(t==BYTES){
        if(!colon)return err(l,"bytes result requires name:length");
        *colon++=0;
        if(!num(colon,CELLS,&n))return err(l,"invalid response length");
    }else if(colon)return err(l,"length override only applies to bytes results");
    if(t==SAME){t=BYTES;n=req;}
    else if(t>=U8)n=width(t);
    if(t==NOTHING&&strcmp(out,"-"))return err(l,"void calls must use -> -");
    unsigned at=0,off=0;
    if(t!=NOTHING&&!add_symbol(l,out,t,n,&at))return 0;
    for(unsigned i=0;i<np;++i)request_piece(l,tokens[i],parts[i],&off);
    return write_c(l,
        "    if (cao_native_call(runtime, \"%s\", %uu, %uu, request, %uu, values + %uu, %uu, %d)) goto done;\n",
        p->name,c->service,c->method,req,at,n,t>=U8?(int)tag(t):-1);
}
static int preamble(Link*l) {
    if(!write_c(l,"/* Generated by cao-link 0.2.0; direct native library calls. */\n"
                  "#include <cao-native.h>\n#include <string.h>\n"
                  "int main(void) {\n"
                  "    cao_native *runtime = cao_native_open();\n"
                  "    if (!runtime) return 1;\n"
                  "    uint8_t request[%u], values[%u];\n"
                  "    (void)request; (void)values;\n"
                  "    int result = 1;\n",(unsigned)CELLS,(unsigned)CELLS))return 0;
    for(unsigned i=0;i<l->np;++i){
        Package *p=&l->packages[i];
        if(!p->imported)continue;
        if(strcmp(p->provider,"-")&&!write_c(l,"    extern const cao_native_provider %s;\n"
              "    if (cao_native_register(runtime, &%s)) goto done;\n",p->provider,p->provider))return 0;
        if(!write_c(l,"    if (cao_native_require(runtime, \"%s\", \"%s\")) goto done;\n",
                    p->name,p->version))return 0;
    }
    return 1;
}
static int compile(Link*l,char *in) {
    char *w[WORDS],*s;unsigned imported=0;int started=0;
    while((s=line(&in))){
        ++l->line;int n=split(s,w);
        if(n<0)return err(l,"too many fields");
        if(!n)continue;
        if(!strcmp(w[0],"import")){
            if(started)return err(l,"imports must precede executable statements");
            Package *p=n==3?package(l,w[1]):NULL;
            if(!p||strcmp(w[2],p->version))return err(l,"import must match a locked package and version");
            if(p->imported)return err(l,"duplicate import");
            p->imported=1;++imported;continue;
        }
        if(!imported)return err(l,"missing import");
        if(!started){if(!preamble(l))return 0;started=1;}
        if(!strcmp(w[0],"call")){
            if(!call(l,n,w))return 0;
        }else if(!strcmp(w[0],"emit")){
            Value b;
            if(n!=2)return err(l,"usage: emit $result");
            if(!value(l,w[1],NOTHING,&b))return 0;
            if(!write_c(l,"    if (cao_native_emit(values + %uu, %uu)) goto done;\n",b.start,b.size))return 0;
        }else if(!strcmp(w[0],"read")){
            unsigned q,at;
            if(n!=3||!num(w[2],CELLS,&q))return err(l,"usage: read name length");
            if(!add_symbol(l,w[1],BYTES,q,&at))return 0;
            if(!write_c(l,"    if (cao_native_read(values + %uu, %uu)) goto done;\n",at,q))return 0;
        }else return err(l,"unknown statement");
    }
    if(!imported)return err(l,"missing import");
    if(!started&&!preamble(l))return 0;
    return write_c(l,"    result = 0;\ndone:\n    cao_native_close(runtime);\n    return result;\n}\n");
}
int main(int argc,char **argv) {
#ifdef _WIN32
    if(_setmode(_fileno(stdout),_O_BINARY)==-1)return 2;
#endif
    if(argc==2&&!strcmp(argv[1],"--version"))
        return puts("cao-link 0.2.0 (native ABI 1)")<0||fflush(stdout)?2:0;
    int pin=argc==3&&!strcmp(argv[1],"lock");
    if(!pin&&(argc<5||!(argc%2)||strcmp(argv[1],"compile")||((argc-3)/2)>PACKAGES)){
        fputs("usage: cao-link lock ABI | cao-link compile ABI LOCK [ABI LOCK ...] file.caolink\n",stderr);
        return 2;
    }
    Link *l=calloc(1,sizeof *l);
    if(!l)return 2;
    char *input=NULL;
    size_t n=0;
    int rc=1,lim=pin?3:argc-1;
    for(int i=2;i<lim;i+=2){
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
    if(!(input=readfile(l,argv[argc-1],&n))||!compile(l,input))goto done;
    rc=fwrite(l->code,1,l->size,stdout)!=l->size||fflush(stdout)?2:0;
done:
    free(input);
    for(unsigned i=0;i<PACKAGES;++i)free(l->packages[i].abi);
    free(l->code);free(l);return rc;
}
